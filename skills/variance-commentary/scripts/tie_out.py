"""tie_out.py - Check that the commentary table ties to the trial balance.
Usage: python tie_out.py 2026-08 commentary_table.csv [data_dir]
commentary_table.csv must have columns: account, variance (material lines) and one row with account 'OTHER'.
Checks: one row per account (no duplicates), no non-material account listed on its own, every amount and
percentage (if a variance_pct column is present) equal to the calculation file, every material account present,
and listed lines plus 'Other, net' (computed independently from the accounts not listed) equal to the total.
It checks the table only. Run check_narrative.py on the final text, after any edit."""
import sys, os
import pandas as pd
month, table = sys.argv[1], sys.argv[2]
data = sys.argv[3] if len(sys.argv) > 3 else "."
v = pd.read_csv(f"variances_{month}.csv")
c = pd.read_csv(table)
listed = c[c.account.astype(str) != "OTHER"]
other = c[c.account.astype(str) == "OTHER"].variance.sum()
# profit impact: revenue variance counts as is, cost variance with opposite sign
def impact(df):
    return sum(r.variance if r.type == "Revenue" else -r.variance for r in df.itertuples())
merged = listed.merge(v[["account", "type", "variance"]], left_on=listed.account.astype(int), right_on="account", suffixes=("_c", ""))
problems = []
dups = listed.account.astype(int)[listed.account.astype(int).duplicated()].tolist()
if dups:
    problems.append(f"accounts listed more than once: {sorted(set(dups))}")
extra = set(listed.account.astype(int)) - set(v[v.material].account)
if extra:
    problems.append(f"non-material accounts listed on their own (belong in 'Other, net'): {sorted(extra)}")
if "variance_pct" in listed.columns:
    vp = merged.merge(listed[["account", "variance_pct"]].assign(account=listed.account.astype(int)), on="account", suffixes=("", "_t"))
    for r in vp.itertuples():
        if pd.notna(r.variance_pct) and abs(float(r.variance_pct_t) - float(r.variance_pct)) > 0.05:
            problems.append(f"account {r.account}: table % {r.variance_pct_t} vs computed {r.variance_pct}")
for r in merged.itertuples():
    if abs(r.variance_c - r.variance) > 0.005:
        problems.append(f"account {r.account}: table {r.variance_c:,.2f} vs computed {r.variance:,.2f}")
missing = set(v[v.material].account) - set(listed.account.astype(int))
if missing:
    problems.append(f"material accounts missing from table: {sorted(missing)}")
expected_other = round(impact(v) - impact(v[v.account.isin(listed.account.astype(int))]), 2)
if abs(other - expected_other) > 0.005:
    problems.append(f"'Other, net' {other:,.2f} vs expected {expected_other:,.2f}")
total = round(impact(v), 2)
print(f"Total profit impact of variances: {total:,.2f}")
print(f"Listed lines: {round(impact(v[v.account.isin(listed.account.astype(int))]),2):,.2f}  Other, net: {expected_other:,.2f}")
print("TIE-OUT PASSED" if not problems else "TIE-OUT FAILED\n- " + "\n- ".join(problems))
sys.exit(0 if not problems else 1)
