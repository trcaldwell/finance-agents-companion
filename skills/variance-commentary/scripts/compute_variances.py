"""compute_variances.py - Actual vs budget for one month, with both materiality tests.
Usage: python compute_variances.py 2026-08 [data_dir] [--missing-rows-are-zero]
Stops (exit 2) if a P&L account has no row, an empty amount or two rows in the trial balance or the budget.
A budget of zero is valid. --missing-rows-are-zero treats an absent row as zero: use it only when the owner of the
export has confirmed that it omits zero rows.
Sign convention: variance = actual - budget. For revenue, actual is shown as a positive number;
a negative variance is unfavorable. For costs, a positive variance is unfavorable."""
import sys, os
import pandas as pd

month = sys.argv[1]
data = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "."
MISSING_IS_ZERO = "--missing-rows-are-zero" in sys.argv   # only when the owner confirms the export omits zero rows
tb = pd.read_csv(os.path.join(data, "trial_balance_monthly.csv"))
bud = pd.read_csv(os.path.join(data, "budget_2026.csv"))
coa = pd.read_csv(os.path.join(data, "chart_of_accounts.csv"))

# Completeness before the merge: a budget of zero is a number; a missing row or an empty cell is not.
pl = coa[coa.type.isin(["Revenue", "Expense"])]
act = tb[(tb.period == month) & tb.account.isin(pl.account)][["account", "period_activity"]]
b = bud[(bud.period == month) & bud.account.isin(pl.account)][["account", "budget_usd"]]
problems = []
for name, d, col in (("trial balance", act, "period_activity"), ("budget", b, "budget_usd")):
    dup = sorted(set(d[d.account.duplicated()].account))
    if dup: problems.append(f"{name}: duplicate rows for accounts {dup}")
    empty = sorted(d[d[col].isna()].account)
    if empty: problems.append(f"{name}: empty amount for accounts {empty}")
    missing = sorted(set(pl.account) - set(d.account))
    if missing and not MISSING_IS_ZERO: problems.append(f"{name}: no row for accounts {missing} in {month}")
other = sorted(set(bud[bud.period == month].account) - set(pl.account))
if other: problems.append(f"budget: accounts {other} are not P&L accounts in the chart of accounts")
if problems:
    print("VARIANCES NOT COMPUTED:\n- " + "\n- ".join(problems)); sys.exit(2)
df = b.merge(act, on="account", how="outer").fillna({"budget_usd": 0, "period_activity": 0})   # fills only with --missing-rows-are-zero
df = df.merge(coa[["account", "account_name", "type"]], on="account", how="left", suffixes=("_b", ""))
df["actual"] = df.apply(lambda r: -r.period_activity if r["type"] == "Revenue" else r.period_activity, axis=1).round(2)
df["budget"] = df["budget_usd"].round(2)
df["variance"] = (df.actual - df.budget).round(2)
# Thresholds are tested on the full-precision percentage; one decimal is for display only.
# Budget of zero or missing: no percentage, so only the absolute test can apply. Negative budget: percentage of |budget|.
pct_full = df.apply(lambda r: r.variance / abs(r.budget) * 100 if r.budget else float("nan"), axis=1)
df["variance_pct"] = pct_full.round(1)
df["favorable"] = df.apply(lambda r: (r.variance >= 0) if r["type"] == "Revenue" else (r.variance <= 0), axis=1)
dual = (df.variance.abs() >= 10000) & (pct_full.abs() >= 10)
absolute = df.variance.abs() >= 25000
df["material"] = dual | absolute
df["test_met"] = ["absolute" if a else ("dual" if d else "") for d, a in zip(dual, absolute)]
out = df[["account", "account_name", "type", "budget", "actual", "variance", "variance_pct", "favorable", "material", "test_met"]].sort_values("account")
out.to_csv(f"variances_{month}.csv", index=False)
print(out.to_string(index=False))
