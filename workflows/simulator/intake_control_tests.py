"""intake_control_tests.py - Tests of the intake's own controls (Chapter 9). Each case starts from an empty state folder.
Run from /workflows/simulator: python intake_control_tests.py  (writes intake_control_tests.txt)"""
import os, sys, shutil, subprocess, tempfile, time, json, hashlib
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
R = os.path.abspath("../.."); D = f"{R}/data/harborline"; SK = f"{R}/skills/invoice-intake/scripts"
out = []; ok_all = True
def say(s): print(s); out.append(s)
def check(name, cond, detail):
    global ok_all; ok_all &= bool(cond); say(f"{name}: {'OK' if cond else 'UNEXPECTED'} - {detail}")

def make_pdf(path, vendor, inv, date, total, remit, currency="USD", doc_type="invoice", po="PO-26-9001"):
    """A native test invoice in the dataset's layout."""
    c = canvas.Canvas(path, pagesize=letter); W, H = letter; sym = "£" if currency == "GBP" else "$"
    c.setFont("Helvetica-Bold", 15); c.drawString(54, H - 65, vendor)
    c.setFont("Helvetica-Bold", 18); c.drawRightString(W - 54, H - 65, "CREDIT MEMO" if doc_type == "credit_memo" else "INVOICE")
    c.setFont("Helvetica", 9); y = H - 83
    for k, v in ((("Credit memo no." if doc_type == "credit_memo" else "Invoice no."), inv), ("Date", date), ("Terms", "Net 30"), ("PO number", po)):
        c.drawRightString(W - 144, y, k + ":"); c.drawString(W - 140, y, v); y -= 12
    amt = f"-{sym}{abs(total):,.2f}" if total < 0 else f"{sym}{total:,.2f}"
    c.drawString(54, H - 200, "SKU-TEST1"); c.drawString(130, H - 200, "Test item"); c.drawRightString(375, H - 200, "1"); c.drawRightString(453, H - 200, amt); c.drawRightString(558, H - 200, amt)
    for i, (k, v) in enumerate((("Subtotal", amt), ("Sales tax", f"{sym}0.00"), ("Freight", f"{sym}0.00"))):
        c.drawRightString(453, H - 230 - 13 * i, k); c.drawRightString(558, H - 230 - 13 * i, v)
    c.setFont("Helvetica-Bold", 10); c.drawRightString(453, H - 272, "Total credit" if doc_type == "credit_memo" else f"Total due ({currency})"); c.drawRightString(558, H - 272, amt)
    c.setFont("Helvetica", 8); c.drawString(54, 72, f"Remit to: First Harbor Bank, ACH routing on file, account ending {remit}")
    c.showPage(); c.save()

class State:
    def __init__(self):
        self.d = tempfile.mkdtemp(prefix="intake_"); os.makedirs(f"{self.d}/inbox"); self.mail = []
    def email(self, eid, files, received="2026-12-01 09:00", sender="supplier", subject="Invoice"):
        """files: list of (name in the email, source path or None for a missing file, or bytes)"""
        for n, (name, src) in enumerate(files, 1):
            dst = f"{self.d}/inbox/{eid}__{n}__{name}"
            if isinstance(src, bytes): open(dst, "wb").write(src)
            elif src: shutil.copy(src, dst)
        self.mail.append(dict(email_id=eid, received=received, sender=sender, subject=subject, attachments=";".join(n for n, _ in files)))
        pd.DataFrame(self.mail).to_csv(f"{self.d}/mailbox_log.csv", index=False)
    def run(self, now="2026-12-01 10:00"):
        return subprocess.run([sys.executable, f"{SK}/intake_run.py", "--state", self.d, "--data", D, "--now", now], capture_output=True, text=True)
    def table(self, f):
        p = f"{self.d}/{f}"; return pd.read_csv(p, dtype=str) if os.path.exists(p) and os.path.getsize(p) > 2 else pd.DataFrame()
    def rows(self): return pd.concat([self.table("register.csv").assign(where="register"), self.table("approval_queue.csv").assign(where="queue")])
    def done(self): shutil.rmtree(self.d)

INV = f"{D}/invoices"; A, B = f"{INV}/V1001_001-2611-1281.pdf", f"{INV}/V1001_001-2611-1282.pdf"
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()

# I05: the same file name in two emails, in one email, and in two runs
for label, setup in (("two emails", lambda s: (s.email("M0", [("invoice.pdf", A)]), s.email("M1", [("invoice.pdf", B)]))),
                     ("one email", lambda s: s.email("M0", [("invoice.pdf", A), ("invoice.pdf", B)])),
                     ("two runs", None)):
    s = State()
    if setup: setup(s); r = s.run()
    else: s.email("M0", [("invoice.pdf", A)]); s.run("2026-12-01 10:00"); s.email("M1", [("invoice.pdf", B)], received="2026-12-01 10:30"); r = s.run("2026-12-01 11:00")
    rows = s.rows(); got = dict(zip(rows.sha256, rows.invoice_no))
    good = got.get(sha(A)) == "001-2611-1281" and got.get(sha(B)) == "001-2611-1282" and len(rows) == 2
    check(f"I05 Same name 'invoice.pdf', {label}", good, f"{len(rows)} rows; " + "; ".join(f"{x.attachment_id}: {x.invoice_no} ({x.where})" for x in rows.itertuples()))
    s.done()

# I06: one unreadable attachment does not stop the batch
s = State(); s.email("M0", [("broken.pdf", b"%PDF-1.4 this is not really a pdf")]); s.email("M1", [("V1001_001-2611-1281.pdf", A)]); r = s.run()
rows = s.rows()
check("I06 A .pdf that can't be read, with a valid invoice", r.returncode == 0 and len(rows) == 2 and (rows.invoice_no == "001-2611-1281").any(),
      f"exit {r.returncode}; " + "; ".join(f"{x.attachment_id} {x.where}: {(x.reason if isinstance(x.reason, str) else x.status)[:70]}" for x in rows.itertuples()))
s.done()
s = State(); s.email("M0", [("notes.txt", b"hello")]); s.email("M1", [("V1001_001-2611-1281.pdf", A)]); r = s.run()
rows = s.rows()
check("I06 A .txt attachment, with a valid invoice", r.returncode == 0 and len(rows) == 2 and "Queue reasons" in r.stdout and "notes.txt: NOT PROCESSED" in r.stdout,
      f"exit {r.returncode}; queue reasons printed: {'yes' if 'Queue reasons' in r.stdout else 'no'}")
s.email("M2", [("V1001_001-2611-1282.pdf", B)], received="2026-12-01 10:30"); r2 = s.run("2026-12-01 11:00")
check("I06 Next run reads the history with the non-PDF row in it", r2.returncode == 0 and len(s.rows()) == 3, f"exit {r2.returncode}; rows {len(s.rows())}")
s.done()

# I07: a suffix seen in the queue is not "known"; duplicates need the same currency and document type
t = tempfile.mkdtemp()
V = "Granite Peak Optics"
for name, inv, remit in (("a.pdf", "011-2612-9001", "4242"), ("b1.pdf", "011-2612-9002", "7777"), ("b2.pdf", "011-2612-9003", "7777")):
    make_pdf(f"{t}/{name}", V, inv, "December 01, 2026", 1200.00, remit)
s = State(); s.email("M0", [("a.pdf", f"{t}/a.pdf")]); s.run("2026-12-01 10:00")
s.email("M1", [("b1.pdf", f"{t}/b1.pdf")], received="2026-12-01 10:30"); s.run("2026-12-01 11:00")
s.email("M2", [("b2.pdf", f"{t}/b2.pdf")], received="2026-12-01 11:30"); s.run("2026-12-01 12:00")
rows = s.rows().set_index("invoice_no")
check("I07 Suffix A registered, then B, then B again", rows.loc["011-2612-9001", "where"] == "register" and rows.loc["011-2612-9002", "where"] == "queue" and rows.loc["011-2612-9003", "where"] == "queue",
      "; ".join(f"{i}: {r['where']} {str(r['reason'])[:60] if r['where'] == 'queue' else ''}" for i, r in rows.iterrows()))
s.done()
for name, cur, dt_ in (("usd.pdf", "USD", "invoice"), ("gbp.pdf", "GBP", "invoice"), ("cm.pdf", "USD", "credit_memo")):
    make_pdf(f"{t}/{name}", V, "011-2612-9100" if dt_ == "invoice" else "CM-9100", "December 02, 2026", 1500.00 if dt_ == "invoice" else -1500.00, "4242", currency=cur, doc_type=dt_)
s = State(); s.email("M0", [("usd.pdf", f"{t}/usd.pdf")]); s.run("2026-12-01 10:00")
s.email("M1", [("gbp.pdf", f"{t}/gbp.pdf")], received="2026-12-01 10:30"); s.email("M2", [("cm.pdf", f"{t}/cm.pdf")], received="2026-12-01 10:30"); s.run("2026-12-01 11:00")
rows = s.rows(); dupflag = rows.reason.astype(str).str.contains("POSSIBLE DUPLICATE").sum()
check("I07 Same number and amount in USD and GBP, and an invoice vs a credit memo", dupflag == 0,
      f"possible-duplicate flags: {dupflag}; " + "; ".join(f"{x.invoice_no} {x.currency} {x.doc_type}: {x.where}" for x in rows.itertuples()))
s.done(); shutil.rmtree(t)

# I07b: a suffix seen on a queued document, whatever the reason, is never verified by appearing again; only a person's
# confirmation is. The status is recorded on the row (remit_status), not read from the reason.
SCAN = f"{INV}/V1001_001-2611-1279.pdf"; NAT = f"{INV}/V1001_001-2611-1281.pdf"; CO = "Coastline Marine Components Inc."
def two_docs(first, second, confirmed=False):
    s = State()
    if confirmed is True: confirmed = [dict(vendor=CO, remit_ending="7919", confirmed_by="Priya Nair", confirmed_on="2026-11-20")]
    if confirmed: pd.DataFrame(confirmed).to_csv(f"{s.d}/remit_confirmed.csv", index=False)
    s.email("M0", [first]); s.run("2026-12-01 10:00"); s.email("M1", [second], received="2026-12-01 10:30"); s.run("2026-12-01 11:00")
    rows = s.rows(); r2 = rows[rows.attachment_id == "M1__1"].iloc[0]; s.done(); return r2
r2 = two_docs(("scan.pdf", SCAN), ("native.pdf", NAT))
check("I07 First document queued for OCR (suffix 7919), second with the same suffix", r2["where"] == "queue" and r2.remit_status == "under verification", f"{r2['where']}, {r2.remit_status}: {str(r2.reason)[:80]}")
t = tempfile.mkdtemp(); make_pdf(f"{t}/nopo.pdf", "Granite Peak Optics", "011-2612-9301", "December 01, 2026", 6000.00, "5555", po=""); make_pdf(f"{t}/ok.pdf", "Granite Peak Optics", "011-2612-9302", "December 02, 2026", 1200.00, "5555")
r2 = two_docs(("nopo.pdf", f"{t}/nopo.pdf"), ("ok.pdf", f"{t}/ok.pdf"))
check("I07 First document queued for a missing PO (suffix 5555), second with the same suffix", r2["where"] == "queue" and r2.remit_status == "under verification", f"{r2['where']}, {r2.remit_status}: {str(r2.reason)[:80]}")
shutil.rmtree(t)
r2 = two_docs(("scan.pdf", SCAN), ("native.pdf", NAT), confirmed=True)
check("I07 Same pair, suffix 7919 confirmed by a person beforehand", r2["where"] == "register" and r2.remit_status == "confirmed", f"{r2['where']}, {r2.remit_status}")
r2 = two_docs(("scan.pdf", SCAN), ("native.pdf", NAT), confirmed=[dict(vendor=CO, remit_ending="7919", confirmed_by="", confirmed_on="")])
check("I07 Same pair, confirmation row with no name and no date", r2["where"] == "queue" and r2.remit_status == "under verification", f"{r2['where']}, {r2.remit_status}")

# I07c: what counts as a person's confirmation. One Coastline invoice (001-2611-1281, suffix 7919) processed at 07:00 on
# December 14 in a new state; only remit_confirmed.csv changes. A confirmation needs who, a valid date no later than the run,
# and not revoked; a valid one recognizes the suffix and removes no other reason to hold the invoice.
def one_doc(conf, doc=NAT, cols=None):
    s = State()
    if conf is not None:
        df = pd.DataFrame(conf); (df[cols] if cols else df).to_csv(f"{s.d}/remit_confirmed.csv", index=False)
    s.email("M0", [("native.pdf", doc)], received="2026-12-14 06:50"); so = s.run("2026-12-14 07:00").stdout
    r = s.rows().iloc[0]; s.done(); return r, so
C7919 = lambda **k: [dict(dict(vendor=CO, remit_ending="7919", confirmed_by="Priya Nair", confirmed_on="2026-12-10"), **k)]
for name, conf, cols, want in [("No confirmation row", None, None, "observed - not verified"),
                               ("Priya Nair, confirmed 2026-12-10", C7919(), None, "confirmed"),
                               ("Name and date empty", C7919(confirmed_by="", confirmed_on=""), None, "observed - not verified"),
                               ("Date unreadable (10/12/26)", C7919(confirmed_on="10/12/26"), None, "observed - not verified"),
                               ("Dated 2027-01-15, after the run", C7919(confirmed_on="2027-01-15"), None, "observed - not verified"),
                               ("Only the vendor and suffix columns", C7919(), ["vendor", "remit_ending"], "observed - not verified"),
                               ("Confirmed, then marked revoked", C7919(revoked="yes"), None, "observed - not verified"),
                               ("7919 confirmed in November, 4410 confirmed later (current)", C7919(confirmed_on="2026-11-02") + [dict(vendor=CO, remit_ending="4410", confirmed_by="Priya Nair", confirmed_on="2026-12-10")], None, "under verification")]:
    r, so = one_doc(conf, cols=cols)
    check(f"I07 Confirmation: {name}", r.remit_status == want, f"{r['where']}, {r.remit_status}" + ("; listed as not counted" if "not counted" in so else ""))
TWO = [dict(vendor=CO, remit_ending="7919", confirmed_by="Priya Nair", confirmed_on="2026-12-10"), dict(vendor=CO, remit_ending="1111", confirmed_by="Priya Nair", confirmed_on="2026-12-10")]
for name, conf, want in [("7919 and 1111 both confirmed on December 10, 7919 first", TWO, "under verification"),
                         ("the same two rows, 1111 first", TWO[::-1], "under verification"),
                         ("7919 confirmed twice on December 10 (the same account)", [TWO[0], TWO[0]], "confirmed"),
                         ("revoked written 'Y'", C7919(revoked="Y"), "observed - not verified"),
                         ("revoked written 'N'", C7919(revoked="N"), "confirmed"),
                         ("revoked written 'maybe' (not a value the file allows)", C7919(revoked="maybe"), "observed - not verified")]:
    r, so = one_doc(conf)
    check(f"I07 Confirmation: {name}", r.remit_status == want and (("queue" == r["where"]) == (want == "under verification")), f"{r['where']}, {r.remit_status}" + ("; listed in the summary" if ("not counted" in so or "different accounts" in so) else ""))
t = tempfile.mkdtemp(); make_pdf(f"{t}/nopo.pdf", "Granite Peak Optics", "011-2612-9401", "December 01, 2026", 6000.00, "5555", po="")
r, _ = one_doc([dict(vendor="Granite Peak Optics", remit_ending="5555", confirmed_by="Priya Nair", confirmed_on="2026-12-10")], doc=f"{t}/nopo.pdf"); shutil.rmtree(t)
check("I07 Confirmed suffix on an invoice with no PO", r["where"] == "queue" and r.remit_status == "confirmed" and "PO" in str(r.reason), f"{r['where']}, {r.remit_status}: {str(r.reason)[:70]}")

# I08: a message with the right subject from the wrong sender is not the canary
s = State(); pd.DataFrame([dict(date="2026-12-14", sender="ap-automation@harborline.com", token="9f3c2a71")]).to_csv(f"{s.d}/canary_expected.csv", index=False)
s.email("X1", [], received="2026-12-14 06:50", sender="other", subject="HARBORLINE CANARY 2026-12-14"); s.run("2026-12-14 07:00")
hb = subprocess.run([sys.executable, f"{SK}/heartbeat_check.py", "--state", s.d, "--now", "2026-12-14 08:30"], capture_output=True, text=True)
check("I08 Canary subject from the wrong sender, no token", hb.returncode == 1, hb.stdout.strip()[:110])
s.email("C1", [], received="2026-12-14 07:10", sender="ap-automation@harborline.com", subject="HARBORLINE CANARY 2026-12-14 9f3c2a71"); s.run("2026-12-14 08:00")
hb = subprocess.run([sys.executable, f"{SK}/heartbeat_check.py", "--state", s.d, "--now", "2026-12-14 08:30"], capture_output=True, text=True)
check("I08 The expected sender with today's token", hb.returncode == 0, hb.stdout.strip()[:110])
s.done()

# I08b: the token must be the whole token, and the canary must be received today
def canary_case(name, received, subject, expect):
    s = State(); pd.DataFrame([dict(date="2026-12-14", sender="ap-automation@harborline.com", token="ABCD78")]).to_csv(f"{s.d}/canary_expected.csv", index=False)
    s.email("C1", [], received=received, sender="ap-automation@harborline.com", subject=subject); s.run("2026-12-14 07:00"); s.run("2026-12-14 08:00")
    hb = subprocess.run([sys.executable, f"{SK}/heartbeat_check.py", "--state", s.d, "--now", "2026-12-14 08:30"], capture_output=True, text=True)
    check(name, hb.returncode == expect, hb.stdout.strip()[:120]); s.done()
canary_case("I08 Exact token ABCD78, received 06:45 today", "2026-12-14 06:45", "HARBORLINE CANARY 2026-12-14 ABCD78", 0)
canary_case("I08 Token inside a longer word (XXABCD78YY)", "2026-12-14 06:45", "HARBORLINE CANARY 2026-12-14 XXABCD78YY", 1)
canary_case("I08 Received yesterday at 06:45, today's date in the subject", "2026-12-13 06:45", "HARBORLINE CANARY 2026-12-14 ABCD78", 1)

# I06b: an attachment listed at 07:00 but saved only by 08:00 is reopened at 08:00 and registered once
s = State(); s.email("M5", [("valid.pdf", None)], received="2026-12-14 06:55"); r1 = s.run("2026-12-14 07:00")
shutil.copy(A, f"{s.d}/inbox/M5__1__valid.pdf"); r2 = s.run("2026-12-14 08:00"); r3 = s.run("2026-12-14 09:00")
rows = s.rows(); regd = rows[rows.sha256 == sha(A)]; ql = s.table("approval_queue.csv")
qline = ql[ql.attachment_id == "M5__1"].reason.iloc[0] if len(ql) else ""
check("I06 Attachment missing at 07:00, saved by 08:00, third run at 09:00", len(regd) == 1 and "REOPENED 2026-12-14 08:00:00" in qline and "Reopened" in r2.stdout and "Reopened" not in r3.stdout,
      f"rows for the file: {len(regd)} ({', '.join(regd['where'])}); queue line: {qline[:150]}")
s.done()

# I08c: the 08:30 check reads the run log's evidence and rejects a log inconsistent in itself
def hb_log(name, rec, eid):
    s = State(); pd.DataFrame([dict(time="2026-12-14 07:00:00", emails_seen=1, attachments=0, duplicates=0, registered=0, queued=0, canary_seen=True, canary_lookalikes=0,
                                    emails_without_attachment=0, recovered=0, reopened=0, canary_email_id=eid, canary_received=rec, emails_seen_ids=eid)]).to_csv(f"{s.d}/run_log.csv", index=False)
    hb = subprocess.run([sys.executable, f"{SK}/heartbeat_check.py", "--state", s.d, "--now", "2026-12-14 08:30"], capture_output=True, text=True)
    check(name, hb.returncode == 1 and "inconsistent" in hb.stdout, hb.stdout.strip()[:130]); s.done()
hb_log("I08 Log: canary received at 01:30, before the 06:00 window", "2026-12-14 01:30:00", "C1")
hb_log("I08 Log: canary seen, no email ID", "2026-12-14 06:45:00", "")
hb_log("I08 Log: received at 08:15, after the 07:00 run that claims it", "2026-12-14 08:15:00", "C1")

# I06c: a file still empty at 08:00 is not taken as saved; the valid copy at 09:00 is registered once
s = State(); s.email("M6", [("late.pdf", None)], received="2026-12-14 06:55"); s.run("2026-12-14 07:00")
open(f"{s.d}/inbox/M6__1__late.pdf", "wb").close(); s.run("2026-12-14 08:00"); shutil.copy(A, f"{s.d}/inbox/M6__1__late.pdf"); s.run("2026-12-14 09:00"); s.run("2026-12-14 10:00")
rows = s.rows(); regd = rows[rows.sha256 == sha(A)]
check("I06 Attachment empty at 08:00, valid at 09:00", len(regd) == 1 and regd["where"].iloc[0] == "register", f"rows for the valid file: {len(regd)}; " + "; ".join(f"{x.attachment_id} {x.where}" for x in rows.itertuples()))
s.done()
# I06d: a person reopens one position after replacing an unreadable file
s = State(); s.email("M7", [("bad.pdf", b"%PDF-1.4 not really a pdf")]); s.run("2026-12-01 10:00")
shutil.copy(A, f"{s.d}/inbox/M7__1__bad.pdf"); pd.DataFrame([dict(attachment_id="M7__1", requested_by="Priya Nair", note="supplier resent the PDF")]).to_csv(f"{s.d}/reopen_requests.csv", index=False)
s.run("2026-12-01 11:00"); s.run("2026-12-01 12:00")
rows = s.rows(); regd = rows[rows.sha256 == sha(A)]; ql = s.table("approval_queue.csv"); qline = ql[ql.attachment_id == "M7__1"].reason.iloc[0]
check("I06 Unreadable file replaced, reopened on request, then a second run", len(regd) == 1 and "REOPENED ON REQUEST by Priya Nair" in qline, f"rows for the new file: {len(regd)}; queue line: {qline[-110:]}")
s.done()

# I09: two runs started together; a live run with an old lock
s = State()
for i in range(6): s.email(f"M{i}", [(f"f{i}.pdf", f"{INV}/{sorted(os.listdir(INV))[i]}")])
ps = [subprocess.Popen([sys.executable, f"{SK}/intake_run.py", "--state", s.d, "--data", D, "--now", "2026-12-01 10:00"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
res = [(p.wait(), p.stdout.read()) for p in ps]
rows = s.rows()
check("I09 Two runs started at the same moment", sorted(c for c, _ in res) == [0, 2] and len(rows) == 6 and rows.sha256.is_unique,
      f"exit codes {sorted(c for c, _ in res)}; rows {len(rows)}, one per file: {rows.sha256.is_unique}")
s.done()
s = State(); s.email("M0", [("V1001_001-2611-1281.pdf", A)])
sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
json.dump(dict(pid=sleeper.pid, host=__import__("socket").gethostname(), started="2026-12-01 06:00"), open(f"{s.d}/run.lock", "w"))
old = time.time() - 3 * 3600; os.utime(f"{s.d}/run.lock", (old, old))
r = s.run(); sleeper.kill()
check("I09 A run still alive after three hours holds the lock", r.returncode == 2 and len(s.rows()) == 0, r.stdout.strip()[:120])
s.done()

say("\nAll results as expected." if ok_all else "\nSOME RESULTS UNEXPECTED.")
open("intake_control_tests.txt", "w").write("\n".join(out) + "\n"); sys.exit(0 if ok_all else 1)
