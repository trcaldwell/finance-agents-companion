"""monitor_reconciler.py - Monthly monitoring metrics for the Reconciler, from a run folder.
Usage (from /chapters/ch13): python monitor_reconciler.py run_2026
(The run folder is produced by: reconcile.py ../../data/harborline ../../skills/bank-reconciliation/references/aliases.csv run_2026 --version v2.1 --months 2026-01,...,2026-12)"""
import sys, pandas as pd
run = sys.argv[1] if len(sys.argv) > 1 else "run_2026"
rec = pd.read_csv(f"{run}/reconciliations_v2.1.csv"); it = pd.read_csv(f"{run}/reconciling_items_v2.1.csv", parse_dates=["date"]); bm = pd.read_csv(f"{run}/bank_matched_v2.1.csv", parse_dates=["date"])
rows = []
for r in rec.itertuples():
    m = r.month; b = bm[bm.date.dt.strftime("%Y-%m") == m]; i = it[it.month == m]; end = pd.Timestamp(m) + pd.offsets.MonthEnd(0)
    rows.append(dict(month=m, bank_lines=len(b), matched_pct=round(b.match.notna().mean() * 100, 1), difference=r.difference,
                     ledger_items=int(r.n_ledger_items), bank_items=int(r.n_bank_items), items_amount=round(i.amount.abs().sum(), 2),
                     max_item_age_days=int((end - i.date).dt.days.max()) if len(i) else 0, items_over_30_days=int(((end - i.date).dt.days > 30).sum())))
d = pd.DataFrame(rows); d.to_csv("monitoring_reconciler_2026.csv", index=False); print(d.to_string(index=False))
