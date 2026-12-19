"""Score an extraction CSV against ANSWERS/invoices_truth.csv. Usage: python score_extraction.py truth.csv extracted.csv"""
import sys, pandas as pd
from datetime import datetime
t = pd.read_csv(sys.argv[1]); e = pd.read_csv(sys.argv[2])
m = t.merge(e, on="file", suffixes=("_t", "_e"))
def date_ok(a, b):
    try: return datetime.strptime(str(b), "%B %d, %Y").date().isoformat() == a
    except Exception: return False
checks = {
 "vendor_name": lambda r: str(r.vendor_name_e).strip() == r.vendor_name_t,
 "invoice_no": lambda r: str(r.invoice_no_e) == str(r.invoice_no_t),
 "invoice_date": lambda r: date_ok(r.invoice_date_t, r.invoice_date_e),
 "po_number": lambda r: (str(r.po_number_e) if pd.notna(r.po_number_e) else "") == (str(r.po_number_t) if pd.notna(r.po_number_t) else ""),
 "currency": lambda r: r.currency_e == r.currency_t,
 "total": lambda r: pd.notna(r.total_e) and abs(r.total_e - r.total_t) < 0.005,
}
res = pd.DataFrame({k: m.apply(f, axis=1) for k, f in checks.items()}); res["file"] = m.file; res["scanned"] = m.scanned_t; res["trap"] = m.trap
res["all_fields"] = res[list(checks)].all(axis=1)
print("Field accuracy (60 documents):"); print((res[list(checks) + ["all_fields"]].mean() * 100).round(1).to_string())
print("\nScanned (10):"); print((res[res.scanned][list(checks) + ["all_fields"]].mean() * 100).round(1).to_string())
print("\nDocuments with any wrong field:", int((~res.all_fields).sum()))
if "exceptions" in e:
    flagged = e.set_index("file").exceptions.fillna("").ne("")
    wrong = res.set_index("file").all_fields.eq(False)
    print("Wrong documents that were flagged:", int((wrong & flagged.reindex(wrong.index)).sum()), "of", int(wrong.sum()))
    print("Wrong AND unflagged:", list(wrong[wrong & ~flagged.reindex(wrong.index)].index))
print(res[~res.all_fields][["file", "trap", "scanned"] + list(checks)].to_string(index=False))
