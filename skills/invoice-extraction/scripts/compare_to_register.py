"""compare_to_register.py - Compare extracted documents with what was posted in the AP register.
Usage: python compare_to_register.py extracted.csv ap_invoice_register_2026.csv output.csv
Statuses:
  matched                      one register line: same invoice number, similar vendor, same currency and signed amount
  AMOUNT DIFFERS               one register line identified, amount or sign differs (sign reversal noted)
  NOT IN REGISTER              no register line with this number or a similar one: possible unrecorded liability
  AMBIGUOUS - review before accrual
                               the identity isn't certain: no invoice number, several candidate lines, a candidate
                               from a dissimilar vendor or in another currency, or only a similar number
                               (same digits once letters and leading zeros are removed). Never accrue or post
                               automatically on this status: a person decides which line, if any, it is.
Identity uses the vendor, the invoice number as printed, the currency, and the signed amount; the normalized
number is only a secondary search."""
import sys, difflib, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

def norm(x):
    return "".join(ch for ch in str(x) if ch.isdigit()).lstrip("0")

def similar(a, b):
    return difflib.SequenceMatcher(None, str(a), str(b)).ratio() >= 0.85

def compare(e, reg):
    reg = reg.copy(); reg["key"] = reg.invoice_no.astype(str); reg["nkey"] = reg.invoice_no.map(norm)
    reg["currency"] = reg.get("currency", pd.Series("USD", index=reg.index)).fillna("USD")
    out = []
    for r in e.itertuples():
        inv = "" if pd.isna(r.invoice_no) else str(r.invoice_no)
        status, note = "matched", ""
        exact = reg[reg.key == inv] if inv else reg.iloc[0:0]
        cand = exact[[similar(r.vendor_name, v) for v in exact.vendor_name]] if not exact.empty else exact
        if not inv or not norm(inv):
            status, note = "AMBIGUOUS - review before accrual", "No usable invoice number (blank, or no digits other than zeros); identify the document by eye."
        elif len(cand) == 1 and str(cand.iloc[0].currency) == str(r.currency):
            m = cand.iloc[0]
            if m.vendor_name != r.vendor_name:
                note = f"Vendor name read as '{r.vendor_name}' (register: '{m.vendor_name}'); check OCR. "
            posted = float(m.amount_local)
            if abs(posted - r.total) > 0.01:
                status = "AMOUNT DIFFERS"; note += f"Posted {posted:,.2f} vs document {r.total:,.2f}"
                if abs(posted + r.total) < 0.01:
                    note += " (sign reversed: credit memo posted as an invoice)"
        elif not exact.empty:
            why = ("several register lines from a similar vendor" if len(cand) > 1 else
                   "register line in another currency" if len(cand) == 1 else
                   f"same number posted for a different vendor ({', '.join(exact.vendor_name.unique())})")
            status, note = "AMBIGUOUS - review before accrual", f"Identity not certain: {why}."
        else:
            n = norm(inv); near = reg[(reg.nkey == n) & (n != "")]
            near = near[[similar(r.vendor_name, v) for v in near.vendor_name]]
            if not near.empty:
                status = "AMBIGUOUS - review before accrual"
                note = f"Similar number already posted for this vendor: {', '.join(near.key)}. Check before any accrual."
            else:
                status, note = "NOT IN REGISTER", "Document not posted. If dated in the period, accrue (cut-off) or post."
        out.append(dict(file=r.file, vendor_name=r.vendor_name, invoice_no=r.invoice_no, invoice_date=r.invoice_date,
                        document_total=r.total, currency=r.currency, register_status=status, note=note))
    return pd.DataFrame(out)

if __name__ == "__main__":
    e = sf.table(sys.argv[1]); reg = sf.read(sys.argv[2], kind="ap_register", dates=False)   # the register is a source export: read by contract
    o = compare(e, reg); o.to_csv(sys.argv[3], index=False)
    print(o.register_status.value_counts().to_string()); print(o[o.register_status != "matched"].to_string(index=False))
