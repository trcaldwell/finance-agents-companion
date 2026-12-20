"""extraction_check_tests.py - Tests of the extractor's checks and of the PO screening (Chapter 5), on test PDFs made here.
Each check reports pass, fail or not tested; a check that could not run is never a pass. Then two invoices from the
same software supplier (a standard monthly fee covered by contract C3, and an $8,000 extra) go through the intake, and
the final queue is checked, not just the rule on its own. Run from /chapters/ch05: python extraction_check_tests.py
T5 is a mixed document (native first page, scanned second page with the totals). Its PDF is distributed in
test_documents/ with the text expected on each page (T5_mixed_expected.txt), so every reader tests the same image;
--regenerate rebuilds it with ReportLab, Pillow and pdftoppm. OCR differs between Tesseract versions, so for T5 two
outcomes are correct: the total read right (4,000.00), or the checks "not tested" with low confidence and a request to
verify against the image. A wrong total, or "not tested" without the flag, is a failure. The tools used are printed.
Exit 1 if any result is unexpected. This synthetic case is outside the 60 documents used for the scores."""
import os, sys, shutil, subprocess, tempfile
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
R = os.path.abspath("../.."); D = f"{R}/data/harborline"; EX = f"{R}/skills/invoice-extraction/scripts/extract_invoices.py"
out = []; ok = True
def say(s): print(s); out.append(s)

def page(c, vendor, inv, date, items, subtotal, tax, freight, total, remit="4242", po="PO-26-9001", tax_text=None, header=True, totals=True):
    W, H = letter
    if header:
        c.setFont("Helvetica-Bold", 15); c.drawString(54, H - 65, vendor); c.setFont("Helvetica-Bold", 18); c.drawRightString(W - 54, H - 65, "INVOICE")
        c.setFont("Helvetica", 9); y = H - 83
        for k, v in (("Invoice no.", inv), ("Date", date), ("Terms", "Net 30"), ("PO number", po)):
            c.drawRightString(W - 144, y, k + ":"); c.drawString(W - 140, y, v); y -= 12
    c.setFont("Helvetica", 9); y = H - 200
    for sku, a in items:
        c.drawString(54, y, sku); c.drawString(130, y, "Service"); c.drawRightString(375, y, "1"); c.drawRightString(453, y, f"${a:,.2f}"); c.drawRightString(558, y, f"${a:,.2f}"); y -= 13
    if totals:
        y -= 17
        for k, v in (("Subtotal", subtotal), ("Sales tax", tax), ("Freight", freight)):
            if v is False: continue
            c.drawRightString(453, y, k); c.drawRightString(558, y, (tax_text if (k == "Sales tax" and tax_text) else ("" if v is None else f"${v:,.2f}"))); y -= 13
        c.setFont("Helvetica-Bold", 10); c.drawRightString(453, y, "Total due (USD)"); c.drawRightString(558, y, f"${total:,.2f}")
        c.setFont("Helvetica", 8); c.drawString(54, 72, f"Remit to: First Harbor Bank, ACH routing on file, account ending {remit}")
    c.showPage()

def pdf(path, **kw):
    c = canvas.Canvas(path, pagesize=letter); page(c, **kw); c.save()

t = tempfile.mkdtemp(); inv = os.path.join(t, "invoices"); os.makedirs(inv)
for f in ("vendor_master.csv", "fx_rates_2026.json"): shutil.copy(f"{D}/{f}", t)
shutil.copytree(f"{D}/contracts", f"{t}/contracts")
V = "Granite Peak Optics"; base = dict(vendor=V, date="December 03, 2026", items=[("SVC-1", 3000.00), ("SVC-2", 1000.00)])
pdf(f"{inv}/T1_ok.pdf", inv="011-2612-9201", subtotal=4000.00, tax=0.00, freight=0.00, total=4000.00, **base)
pdf(f"{inv}/T2_no_subtotal.pdf", inv="011-2612-9202", subtotal=False, tax=0.00, freight=0.00, total=4000.00, **base)
pdf(f"{inv}/T3_one_cent.pdf", inv="011-2612-9203", subtotal=4000.00, tax=0.00, freight=0.00, total=4000.01, **base)
pdf(f"{inv}/T4_tax_unreadable.pdf", inv="011-2612-9204", subtotal=4000.00, tax=None, freight=0.00, total=4280.00, tax_text="see note", **base)
# T5: native first page, scanned second page with the totals; the distributed copy unless --regenerate
TD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_documents")
if "--regenerate" in sys.argv or not os.path.exists(f"{TD}/T5_mixed.pdf"):
    os.makedirs(TD, exist_ok=True)
    c = canvas.Canvas(f"{t}/p2.pdf", pagesize=letter); page(c, inv="011-2612-9205", subtotal=4000.00, tax=0.00, freight=0.00, total=4000.00, header=False, **base); c.save()
    subprocess.run(["pdftoppm", "-r", "150", "-png", f"{t}/p2.pdf", f"{t}/p2"], check=True)
    c = canvas.Canvas(f"{TD}/T5_mixed.pdf", pagesize=letter); page(c, inv="011-2612-9205", subtotal=0, tax=0, freight=0, total=0, totals=False, **{**base, "items": []})
    c.drawImage(f"{t}/p2-1.png", 0, 0, *letter); c.showPage(); c.save()
    open(f"{TD}/T5_mixed_expected.txt", "w").write("Page 1 (text layer): Granite Peak Optics, INVOICE, Invoice no. 011-2612-9205, Date December 03, 2026, Terms Net 30, PO number PO-26-9001\n"
        "Page 2 (scanned image, no text layer): SVC-1 Service 1 $3,000.00; SVC-2 Service 1 $1,000.00; Subtotal $4,000.00; Sales tax $0.00; Freight $0.00; Total due (USD) $4,000.00\n")
shutil.copy(f"{TD}/T5_mixed.pdf", f"{inv}/T5_mixed.pdf")
tools = "; ".join(subprocess.run(c_, capture_output=True, text=True).stdout.splitlines()[0] if subprocess.run(c_, capture_output=True, text=True).stdout else
                  subprocess.run(c_, capture_output=True, text=True).stderr.splitlines()[0] for c_ in (["tesseract", "--version"], ["pdftoppm", "-v"]))
say(f"Tools: {tools}")
subprocess.run([sys.executable, EX, inv, f"{t}/x.csv", "--version", "v2"], capture_output=True, check=True)
x = pd.read_csv(f"{t}/x.csv").set_index("file")
exp = {"T1_ok.pdf": ("pass", "pass"), "T2_no_subtotal.pdf": ("not tested", "not tested"), "T3_one_cent.pdf": ("pass", "fail"),
       "T4_tax_unreadable.pdf": ("pass", "not tested"), "T5_mixed.pdf": ("pass", "pass")}
for f, (el, et) in exp.items():
    r = x.loc[f]; good = (r.check_lines, r.check_total) == (el, et); note = ""
    if f == "T5_mixed.pdf":
        read_right = good and bool(r.scanned) and pd.notna(r.total) and abs(r.total - 4000.00) < 0.005
        flagged = r.check_total == "not tested" and r.confidence == "low" and "verify" in str(r.exceptions)
        good = read_right or flagged; note = "read: total 4,000.00 recognized" if read_right else ("uncertain, flagged for human verification" if flagged else "WRONG")
    ok &= good
    say(f"{f:<24} lines {r.check_lines:<11} total {r.check_total:<11} confidence {r.confidence:<5} {'OK' if good else 'UNEXPECTED'}  {note + ' ' if note else ''}{str(r.exceptions)[:90] if isinstance(r.exceptions, str) else ''}")
sys.path.insert(0, f"{R}/skills/close-orchestrator/scripts"); from reread_documents import reread
rr = reread(f"{inv}/T5_mixed.pdf"); good = rr["pages"] == 2 and "OCR" in rr["method"] and (rr["total"] == 4000.0 or not rr["complete"]); ok &= good
say(f"{'T5 Reviewer reader':<24} pages {rr['pages']} method {rr['method']}; number {rr['invoice_no']}; total {rr['total']}; complete {rr['complete']} {'OK' if good else 'UNEXPECTED'}")

# PO screening in the flow: contract coverage needs vendor, account, date and amount
nb = "Northbeam Planning Cloud"
pdf(f"{t}/nb_std.pdf", vendor=nb, inv="NB-2612-001", date="December 01, 2026", items=[("SVC-SUB", 15000.00)], subtotal=15000.00, tax=0.00, freight=0.00, total=15000.00, po="", remit="5151")
pdf(f"{t}/nb_extra.pdf", vendor=nb, inv="NB-2612-002", date="December 10, 2026", items=[("SVC-IMPL", 8000.00)], subtotal=8000.00, tax=0.00, freight=0.00, total=8000.00, po="", remit="5151")
st = tempfile.mkdtemp(); os.makedirs(f"{st}/inbox")
shutil.copy(f"{t}/nb_std.pdf", f"{st}/inbox/N1__1__nb_std.pdf"); shutil.copy(f"{t}/nb_extra.pdf", f"{st}/inbox/N2__1__nb_extra.pdf")
pd.DataFrame([dict(email_id="N1", received="2026-12-02 09:00", sender=nb, subject="Invoice", attachments="nb_std.pdf"),
              dict(email_id="N2", received="2026-12-11 09:00", sender=nb, subject="Invoice", attachments="nb_extra.pdf")]).to_csv(f"{st}/mailbox_log.csv", index=False)
subprocess.run([sys.executable, f"{R}/skills/invoice-intake/scripts/intake_run.py", "--state", st, "--data", D, "--now", "2026-12-11 10:00"], capture_output=True, check=True)
reg = pd.read_csv(f"{st}/register.csv"); q = pd.read_csv(f"{st}/approval_queue.csv")
good = list(reg.invoice_no) == ["NB-2612-001"] and list(q.invoice_no) == ["NB-2612-002"]; ok &= good
say(f"\nNorthbeam $15,000.00 monthly fee (contract C3): {'register' if 'NB-2612-001' in set(reg.invoice_no) else 'queue'}")
say(f"Northbeam $8,000.00 extra, same supplier: {'queue: ' + q.reason.iloc[0][:110] if 'NB-2612-002' in set(q.invoice_no) else 'register'}  {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t); shutil.rmtree(st)
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("extraction_check_tests.txt", "w").write("\n".join(out) + "\n"); sys.exit(0 if ok else 1)
