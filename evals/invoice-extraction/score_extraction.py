"""Score an extraction CSV against ANSWERS/invoices_truth.csv. Usage: python score_extraction.py truth.csv extracted.csv
Before any score: the files expected and the files received are compared. A missing, extra or duplicated file makes the
batch invalid for scoring (exit 2); the coverage is printed either way, and every rate shows its numerator and its
real denominator, so a score on 2 documents can't read as a score on 60."""
import sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
from datetime import datetime
t = sf.table(sys.argv[1]); e = sf.table(sys.argv[2])
import math
for label,frame in (("answer key",t),("extraction",e)):
    required={"file","vendor_name","invoice_no","invoice_date","po_number","currency","total","scanned"}
    if label=="answer key": required.add("trap")
    if required-set(frame): sys.exit(f"BATCH INVALID: {label} missing {sorted(required-set(frame))}")
    if frame.file.isna().any() or frame.file.astype(str).str.strip().eq("").any(): sys.exit(f"BATCH INVALID: empty file ID in {label}")
    if label=="answer key" and (frame.empty or frame.file.duplicated().any()): sys.exit("BATCH INVALID: empty or duplicate key")
    numeric=pd.to_numeric(frame.total,errors="coerce")
    for name in frame.file[~numeric.map(math.isfinite)]:
        print(f"{label} {name}: total missing or non-numeric")
        if label=="answer key": sys.exit("BATCH INVALID: invalid answer key total")
    frame["total"]=numeric
exp, got = set(t.file), list(e.file)
missing, extra = sorted(exp - set(got)), sorted(set(got) - exp)
dups = sorted({f for f in got if got.count(f) > 1})
print(f"Coverage: {len(exp & set(got))}/{len(exp)} expected documents received; missing {len(missing)}, extra {len(extra)}, duplicated {len(dups)}")
for name, lst in (("missing", missing), ("extra", extra), ("duplicated", dups)):
    if lst: print(f"  {name}: {lst[:10]}{' ...' if len(lst) > 10 else ''}")
VALID = not (missing or extra or dups)
if not VALID: print("BATCH INVALID FOR SCORING: the rates below cover only the documents received, not the set.")
e = e.drop_duplicates("file", keep=False) if dups else e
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
res = pd.DataFrame({k: m.apply(f, axis=1) if len(m) else pd.Series(dtype=bool) for k, f in checks.items()}); res["file"] = m.file; res["scanned"] = m.scanned_t; res["trap"] = m.trap
res["all_fields"] = res[list(checks)].all(axis=1)
def rates(df):
    n = len(df)
    return "\n".join(f"{k:<14}{int(df[k].sum()):>4}/{n:<4}{(df[k].mean() * 100 if n else float('nan')):>7.1f}%" if n else f"{k:<14} not assessed (0 documents)" for k in list(checks) + ["all_fields"])
print(f"\nField accuracy ({len(res)} documents scored of {len(exp)} expected):"); print(rates(res))
sc = res[res.scanned.astype(bool)]; print(f"\nScanned ({len(sc)} scored of {int(t.scanned.sum())} expected):"); print(rates(sc))
print("\nDocuments with any wrong field:", int((~res.all_fields).sum()))
if "exceptions" not in e: e["exceptions"]=""
if "exceptions" in e:
    print("Flag means nonblank exception text. Queue delivery requires a separate check.")
    flagged = e.set_index("file").exceptions.fillna("").astype(str).str.strip().ne("")
    wrong = res.set_index("file").all_fields.eq(False)
    print("Wrong documents that were flagged:", int((wrong & flagged.reindex(wrong.index)).sum()), "of", int(wrong.sum()))
    print("Wrong AND unflagged:", list(wrong[wrong & ~flagged.reindex(wrong.index)].index))
print(res[~res.all_fields][["file", "trap", "scanned"] + list(checks)].to_string(index=False))
sys.exit(0 if VALID else 2)
