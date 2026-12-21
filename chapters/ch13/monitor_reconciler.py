"""monitor_reconciler.py - Monthly monitoring metrics for the Reconciler, from a run folder.
Usage (from /chapters/ch13): python monitor_reconciler.py run_2026
(The run folder is produced by: reconcile.py ../../data/harborline ../../skills/bank-reconciliation/references/aliases.csv run_2026 --version v2.1 --months 2026-01,...,2026-12)"""
import sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
run = sys.argv[1] if len(sys.argv) > 1 else "run_2026"
rec = sf.table(f"{run}/reconciliations_v2.1.csv"); it = sf.table(f"{run}/reconciling_items_v2.1.csv", parse_dates=["date"]); bm = sf.table(f"{run}/bank_matched_v2.1.csv", parse_dates=["date"])
lm = sf.table(f"{run}/ledger_matched_v2.1.csv", parse_dates=["date"]); last_gl = lm.groupby("match").date.max()
# Two views of each month: matched at the close (every matched ledger line dated on or before the month end, so the
# match existed when the reconciliation was signed) and matched by December 31 (later ledger entries included).
rows = []
for r in rec.itertuples():
    m = r.month; b = bm[bm.date.dt.strftime("%Y-%m") == m]; i = it[it.month == m]; end = pd.Timestamp(m) + pd.offsets.MonthEnd(0)
    rows.append(dict(month=m, bank_lines=len(b), matched_at_close_pct=round((b.match.notna() & b.match.map(last_gl).le(end)).mean() * 100, 1),
                     matched_by_dec31_pct=round(b.match.notna().mean() * 100, 1), difference=r.difference,
                     ledger_items=int(r.n_ledger_items), bank_items=int(r.n_bank_items), items_amount=round(i.amount.abs().sum(), 2),
                     max_item_age_days=int((end - i.date).dt.days.max()) if len(i) else 0, items_over_30_days=int(((end - i.date).dt.days > 30).sum())))
d = pd.DataFrame(rows); d.to_csv("monitoring_reconciler_2026.csv", index=False); print(d.to_string(index=False))
