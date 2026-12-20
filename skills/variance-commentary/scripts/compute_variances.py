"""compute_variances.py - Actual vs budget for one month, with both materiality tests.
Usage: python compute_variances.py 2026-08 [data_dir] [--missing-rows-are-zero --reason "who confirmed it, when"]
Stops (exit 2) if any account in the trial balance or the budget for the month is not in the chart of accounts (it is
listed with its balance), if the chart lists a code twice, or if a P&L account has no row, an empty amount or two rows.
A budget of zero is valid. --missing-rows-are-zero treats an absent row as zero: use it only when the owner of the
export has confirmed that it omits zero rows, and say so in --reason. The run then writes budget_<month>_normalized.csv
with the zeros made explicit and the reason on each added row; tie_out.py uses that same file (named, with its hash, in
variances_<month>.json), so the calculation and its check always read the same budget.
Sign convention: variance = actual - budget. For revenue, actual is shown as a positive number;
a negative variance is unfavorable. For costs, a positive variance is unfavorable."""
import sys, os, json, hashlib
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import completeness

month = sys.argv[1]
data = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "."
MISSING_IS_ZERO = "--missing-rows-are-zero" in sys.argv   # only when the owner confirms the export omits zero rows
REASON = sys.argv[sys.argv.index("--reason") + 1] if "--reason" in sys.argv else ""
if MISSING_IS_ZERO and not REASON: sys.exit("--missing-rows-are-zero needs --reason: who confirmed that the export omits zero rows")
tb = pd.read_csv(os.path.join(data, "trial_balance_monthly.csv"))
bud = pd.read_csv(os.path.join(data, "budget_2026.csv"))
coa = pd.read_csv(os.path.join(data, "chart_of_accounts.csv"))

# Completeness before the merge: every code in the sources is known to the chart; a budget of zero is a number,
# a missing row or an empty cell is not (shared with Chapter 8 through completeness.py).
pl = coa[coa.type.isin(["Revenue", "Expense"])]
problems = completeness.pl_month(tb, bud, coa, month, MISSING_IS_ZERO)
if problems:
    print("VARIANCES NOT COMPUTED:\n- " + "\n- ".join(problems)); sys.exit(2)
act = tb[(tb.period == month) & tb.account.isin(pl.account)][["account", "period_activity"]]
b = bud[(bud.period == month) & bud.account.isin(pl.account)][["account", "budget_usd"]]
budget_file = os.path.join(data, "budget_2026.csv")
if MISSING_IS_ZERO:   # make the zeros explicit, keep the reason, and hand the same file to the tie-out
    add = sorted(set(pl.account) - set(b.account))
    norm = pd.concat([bud[bud.period == month].assign(source="budget_2026.csv"),
                      pd.DataFrame([dict(period=month, account=a, budget_usd=0.0, source=f"explicit zero: {REASON}") for a in add])], ignore_index=True)
    budget_file = f"budget_{month}_normalized.csv"; norm.to_csv(budget_file, index=False); b = norm[norm.account.isin(pl.account)][["account", "budget_usd"]]
json.dump(dict(month=month, budget_file=os.path.relpath(budget_file), budget_sha256=hashlib.sha256(open(budget_file, "rb").read()).hexdigest(),
               missing_rows_are_zero=MISSING_IS_ZERO, reason=REASON), open(f"variances_{month}.json", "w"), indent=1)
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
