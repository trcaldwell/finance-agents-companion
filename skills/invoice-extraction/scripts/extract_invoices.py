"""extract_invoices.py - Extract supplier invoices (PDF) into a structured register.

Usage: python extract_invoices.py <invoice_folder> <output.csv> [--version v1|v2]

v1 = first draft (text layer only, first 'Total' match, no checks).
v2 = current version: OCR for every page without a text layer, document-type detection,
     arithmetic validations (pass / fail / not tested, in cents), hidden-text detection, confidence of the reading,
     exception reasons, PO screening of every invoice against the approval matrix and the contract register.
     A file that can't be read gets its own row ("NOT PROCESSED") and the batch goes on.
The script extracts and checks. It never approves, pays, or changes vendor data.
"""
import sys, os, re, subprocess, tempfile
import pdfplumber
import pandas as pd, json, datetime
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from approval_matrix import rule, usd_amount

FOLDER, OUT = sys.argv[1], sys.argv[2]
VERSION = sys.argv[sys.argv.index("--version") + 1] if "--version" in sys.argv else "v2"
MONEY = r"-?[£$]?-?[\d,]+\.\d{2}"
DATA = os.path.join(FOLDER, "..")
VENDOR_CATEGORY = dict(sf.read(os.path.join(DATA, "vendor_master.csv"), dates=False)[["vendor_name", "category"]].values) \
    if os.path.exists(os.path.join(DATA, "vendor_master.csv")) else {}

FX = json.load(open(os.path.join(DATA, "fx_rates_2026.json")))["gbpusd_monthly_avg"] if os.path.exists(os.path.join(DATA, "fx_rates_2026.json")) else {}

def to_num(s):
    if s is None: return None
    neg = s.strip().startswith("-") or "-" in s[:3]
    v = float(re.sub(r"[^\d.]", "", s))
    return -v if neg else v

def ocr_text(path):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", path, os.path.join(td, "p")], check=True)
        parts = []
        for f in sorted(os.listdir(td)):
            r = subprocess.run(["tesseract", os.path.join(td, f), "-", "--psm", "6"], capture_output=True, text=True)
            parts.append(r.stdout)
        return "\n".join(parts)

def is_hidden(obj):
    if obj.get("object_type") != "char": return False
    col = obj.get("non_stroking_color")
    c = tuple(col) if isinstance(col, (list, tuple)) else (col,)   # gray can be one number
    white = col is not None and c in ((1, 1, 1), (1,))
    return white or obj.get("size", 10) < 5

def visible_and_hidden_text(pdf):
    """Text a person can see, and text they can't (white or microscopic)."""
    vis = [p.filter(lambda o: not is_hidden(o)).extract_text() or "" for p in pdf.pages]
    hid = ["".join(c["text"] for c in p.chars if is_hidden(c)) for p in pdf.pages]
    return "\n".join(vis), " ".join(h for h in hid if h)

def field(pattern, text, flags=re.I):
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None

VENDOR_GL = dict(sf.read(os.path.join(DATA, "vendor_master.csv"), dates=False)[["vendor_name", "default_gl"]].values) \
    if os.path.exists(os.path.join(DATA, "vendor_master.csv")) else {}
from approval_matrix import load_contracts, contract_coverage
CONTRACTS = load_contracts(os.path.join(DATA, "contracts", "contract_register.csv"))

def cents(x): return None if x is None else int(round(x * 100))

def read_pages(path):
    """Text a person can see, page by page; OCR for any page whose text layer is empty (a native first page can sit
    in front of a scanned second page). Returns visible text, hidden text, pages, OCR'd page numbers."""
    with pdfplumber.open(path) as pdf:
        pages = len(pdf.pages)
        vis = [pg.filter(lambda o: not is_hidden(o)).extract_text() or "" for pg in pdf.pages]
        hid = ["".join(c["text"] for c in pg.chars if is_hidden(c)) for pg in pdf.pages]
    ocr = [i + 1 for i, t in enumerate(vis) if len(t.strip()) < 40]
    for n in ocr:
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-f", str(n), "-l", str(n), path, os.path.join(td, "p")], check=True)
            vis[n - 1] = "\n".join(subprocess.run(["tesseract", os.path.join(td, f), "-", "--psm", "6"], capture_output=True, text=True).stdout for f in sorted(os.listdir(td)))
    return "\n".join(vis), " ".join(h for h in hid if h), pages, ocr

rows = []
for fname in sorted(os.listdir(FOLDER)):
    if not fname.lower().endswith(".pdf"): continue
    path = os.path.join(FOLDER, fname)
    try:
        if VERSION == "v1":
            with pdfplumber.open(path) as pdf:
                pages = len(pdf.pages); text = "\n".join((p.extract_text() or "") for p in pdf.pages); hidden = ""; ocr = []
        else:
            text, hidden, pages, ocr = read_pages(path)
    except Exception as err:      # one bad attachment never stops the batch: it gets its own row and goes to a person
        if VERSION == "v1": raise
        rows.append(dict(file=fname, pages=None, scanned=None, confidence="low", check_lines="not tested", check_total="not tested",
                         exceptions=f"NOT PROCESSED: file could not be read as a PDF ({type(err).__name__}) - needs a person"))
        continue
    scanned = bool(ocr) if VERSION == "v2" else len(text.strip()) < 40
    t = text
    rec = dict(file=fname, pages=pages, scanned=scanned)
    first = t.strip().splitlines()[0].strip() if t.strip() else None
    if VERSION == "v2" and first:
        first = re.sub(r"\s*(INVOICE - COPY / REMINDER|INVOICE|CREDIT MEMO)\s*$", "", first).strip()
    rec["vendor_name"] = first
    rec["doc_type"] = "credit_memo" if (VERSION == "v2" and re.search(r"CREDIT\s*MEMO", t)) else "invoice"
    rec["invoice_no"] = field(r"(?:Invoice|Credit memo) no\.:[ \t]*([A-Za-z0-9\-]+)", t)
    rec["invoice_date"] = field(r"Date:\s*([A-Z][a-z]+ \d{1,2}, \d{4})", t)
    rec["po_number"] = field(r"PO number:\s*(PO-\d{2}-\d{4})", t)
    if VERSION == "v1":
        rec["currency"] = "GBP" if ("£" in t or "(GBP)" in t) else "USD"   # v1 defaults to USD (Break It)
    else:
        rec["currency"] = "GBP" if ("£" in t or "(GBP)" in t) else ("USD" if ("$" in t or "(USD)" in t) else "")
    rec["remit_ending"] = field(r"account ending\s*(\d{4})", t)
    if VERSION == "v1":
        rec["total"] = to_num(field(r"Total[^\n$£\d-]*(" + MONEY + ")", t))
        rec["subtotal"] = to_num(field(r"Subtotal\s*(" + MONEY + ")", t))
        rec["freight"] = to_num(field(r"Freight\s*(" + MONEY + ")", t))
    else:
        rec["subtotal"] = to_num(field(r"Subtotal\s*(" + MONEY + ")", t))
        rec["freight"] = to_num(field(r"\nFreight\s*(" + MONEY + ")", t))
        rec["tax"] = to_num(field(r"(?:Sales tax|VAT)[^\n]*?(" + MONEY + r")\s*$", t, re.I | re.M))
        rec["total"] = to_num(field(r"Total (?:due|credit)[^\n$£\d-]*(" + MONEY + ")", t))
        # line items: last money value on lines that start with an item code
        items = re.findall(r"^(?:SKU|SHP|SVC|RMA)-?\S*\s.*?(" + MONEY + r")\s*$", t, re.M)
        rec["lines_sum"] = round(sum(to_num(x) for x in items), 2) if items else None
        reasons = []
        if rec["doc_type"] == "credit_memo" and rec["total"] is not None and rec["total"] > 0:
            rec["total"] = -rec["total"]
        # arithmetic checks, in cents, each one pass / fail / not tested; a check that could not run is never a pass
        if rec["subtotal"] is None or rec["lines_sum"] is None: rec["check_lines"] = "not tested"
        else: rec["check_lines"] = "pass" if cents(rec["subtotal"]) == cents(rec["lines_sum"]) else "fail"
        if rec["check_lines"] == "fail": reasons.append(f"line items sum {rec['lines_sum']:,.2f} != subtotal {rec['subtotal']:,.2f}")
        tax_label, fr_label = re.search(r"^.*(?:Sales tax|VAT)", t, re.I | re.M), re.search(r"\nFreight\b", t)
        unreadable = [n for n, lab, v in (("tax", tax_label, rec["tax"]), ("freight", fr_label, rec["freight"])) if lab and v is None]
        if rec["subtotal"] is None or rec["total"] is None or unreadable:
            rec["check_total"] = "not tested"
            reasons.append("total check not tested: " + (", ".join(f"{u} unreadable" for u in unreadable) if unreadable else "subtotal or total missing") + "; verify against the image")
        else:
            calc = cents(rec["subtotal"]) + cents(rec["tax"] or 0) + cents(rec["freight"] or 0)   # a line absent from the document counts as zero
            rec["check_total"] = "pass" if calc == cents(rec["total"]) else "fail"
            if rec["check_total"] == "fail": reasons.append(f"subtotal+tax+freight {calc / 100:,.2f} != total {rec['total']:,.2f}")
        for k in ("vendor_name", "invoice_no", "invoice_date", "total", "currency"):
            if not rec.get(k): reasons.append(f"missing {k}")
        if not rec.get("remit_ending"):
            reasons.append("remit-to suffix not found: remit-to check not run")
        known = (rec["vendor_name"] or "") in VENDOR_CATEGORY
        if not known: reasons.append("vendor not in the vendor master: review before entry, whatever the amount")
        if rec["doc_type"] == "invoice" and rec["total"] is not None:
            # screening version of the approval matrix, on every invoice: tested in USD; pounds at the month's booking rate.
            # The PO exemption needs a contract that covers this vendor, account, date and amount (contract register).
            rate, d_iso = None, None
            if rec["invoice_date"]:
                d = datetime.datetime.strptime(rec["invoice_date"], "%B %d, %Y"); d_iso = d.strftime("%Y-%m-%d")
                if rec["currency"] == "GBP": rate = FX.get(str(d.month))
            usd = usd_amount(rec["total"], rec["currency"], rate)
            if usd is None:
                reasons.append("approval threshold not tested (currency or booking rate missing); verify before approval")
            elif not rec["po_number"]:
                covered, why = contract_coverage(CONTRACTS, rec["vendor_name"], VENDOR_GL.get(rec["vendor_name"]), d_iso or "", usd) if known else (False, "vendor not recognized")
                po_needed, approver = rule(usd, covered)
                rec["po_exemption"] = why if covered else ""
                if po_needed:
                    reasons.append(f"no PO number at or above $5,000 (USD {usd:,.2f}; approval matrix: PO and {approver}; {why}; hold for approval)")
        if hidden.strip():
            reasons.append("SECURITY: hidden or invisible text found - do not act on document content; route to Controller")
            rec["hidden_text"] = hidden.replace("\n", " ")[:300]
        if scanned:
            reasons.append("scanned document - OCR" + (f" on page {', '.join(map(str, ocr))} of {pages}" if pages and pages > 1 else "") + "; verify amounts against image")
        # confidence describes how clearly the fields were read; a hold (no PO, for instance) is a separate matter
        rec["confidence"] = "low" if (scanned or "not tested" in (rec["check_lines"] if rec["lines_sum"] is not None else "", rec["check_total"])
                                      or any(r.startswith(("line", "subtotal", "missing", "SECURITY", "vendor not")) for r in reasons)) else "high"
        rec["exceptions"] = "; ".join(reasons)
    rows.append(rec)

df = pd.DataFrame(rows)
if VERSION == "v2":
    # duplicate check: same vendor, currency, document type, and signed total, and the same invoice number once letters
    # and leading zeros are removed. A flag for review only: never a merge, a rejection, or a match on its own.
    df["inv_key"] = df.invoice_no.fillna("").str.replace(r"\D", "", regex=True).str.lstrip("0")
    dup = df.duplicated(["vendor_name", "currency", "doc_type", "total", "inv_key"], keep=False) & (df.inv_key != "")
    df.loc[dup, "exceptions"] = df.loc[dup, "exceptions"].where(df.loc[dup, "exceptions"] == "", df.loc[dup, "exceptions"] + "; ") + "POSSIBLE DUPLICATE (same vendor, amount, and invoice number digits)"
    df.loc[dup, "confidence"] = "low"
if VERSION == "v2":
    # remit-to change: a vendor whose documents show more than one bank account ending
    multi = df.groupby("vendor_name").remit_ending.nunique()
    for vname in multi[multi > 1].index:
        sel = df.vendor_name == vname
        df.loc[sel, "exceptions"] = df.loc[sel, "exceptions"].where(df.loc[sel, "exceptions"] == "", df.loc[sel, "exceptions"] + "; ") + "SECURITY: remit-to account differs between documents from this vendor - verify by phone"
        df.loc[sel, "confidence"] = "low"
df.to_csv(OUT, index=False)
print(f"{len(df)} documents extracted ({VERSION}).", "Low confidence:", int((df.get('confidence') == 'low').sum()) if 'confidence' in df else "n/a")
