"""compute_variances.py - Actual vs budget for one month, with both materiality tests.
Usage: python compute_variances.py 2026-08 [data_dir]
Sign convention: variance = actual - budget. For revenue, actual is shown as a positive number;
a negative variance is unfavorable. For costs, a positive variance is unfavorable."""
import sys, os
import pandas as pd

month = sys.argv[1]
data = sys.argv[2] if len(sys.argv) > 2 else "."
tb = pd.read_csv(os.path.join(data, "trial_balance_monthly.csv"))
bud = pd.read_csv(os.path.join(data, "budget_2026.csv"))
coa = pd.read_csv(os.path.join(data, "chart_of_accounts.csv"))

act = tb[(tb.period == month) & (tb.account >= 4000)][["account", "period_activity"]]
df = bud[bud.period == month].merge(act, on="account", how="outer").fillna({"budget_usd": 0, "period_activity": 0})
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
