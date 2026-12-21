"""compute_variances.py - Actual vs budget for one month, with both materiality tests.
Usage: python compute_variances.py 2026-08 [data_dir]
       [--missing-rows-are-zero --reason "what was confirmed" --confirmed-by "name, role" --confirmed-on YYYY-MM-DD --reference "where the confirmation is filed"]
The three source files are read whole and by contract (skills/_shared/source_files.py) before any month is selected: a
period that isn't written YYYY-MM, an amount that isn't a number, a column name used twice or a file that can't be read
stops the run (exit 2) and names the file, the lines and the column. Then the population: it stops if any account in the
trial balance or the budget for the month is not in the chart of accounts (it is listed with its balance), if the chart
lists a code twice, or if a P&L account has no row, an empty amount or two rows.
A budget of zero is valid. --missing-rows-are-zero applies to the budget export only: it reads an absent budget row as
zero, and only on a recorded confirmation that the export omits zero rows: what was confirmed (--reason), by whom, when,
and where the confirmation is filed, all four required and none blank. It never applies to the trial balance (a missing
actual balance always stops the run), and it never turns a row that is there but unreadable into a zero: the files are
checked first. The run then writes budget_<month>_normalized.csv with the zeros made explicit and the confirmation on
each added row (four fields: what, who, when, where filed); variances_<month>.json names that file and the source budget, each with its hash, and lists the accounts
set to zero. tie_out.py reads both and checks that no source row was dropped on the way.
Sign convention: variance = actual - budget. For revenue, actual is shown as a positive number;
a negative variance is unfavorable. For costs, a positive variance is unfavorable."""
import sys, os, json, hashlib, re
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import completeness

def stop(problems): print("VARIANCES NOT COMPUTED:\n- " + "\n- ".join(problems)); sys.exit(2)
month = sys.argv[1]
data = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "."
if not re.fullmatch(sf.PERIOD_RX, month): stop([f"the month must be written YYYY-MM; got '{month}'"])
def opt(name): return " ".join(sys.argv[sys.argv.index(name) + 1].split()) if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) and not sys.argv[sys.argv.index(name) + 1].startswith("--") else ""
MISSING_IS_ZERO = "--missing-rows-are-zero" in sys.argv   # budget export only, and only on a recorded confirmation
WAIVER = dict(reason=opt("--reason"), confirmed_by=opt("--confirmed-by"), confirmed_on=opt("--confirmed-on"), reference=opt("--reference"))
if MISSING_IS_ZERO:
    lacking = [f"--{k.replace('_', '-')}" for k, v in WAIVER.items() if not v]   # spaces alone are no confirmation
    if lacking: stop([f"--missing-rows-are-zero needs {', '.join(lacking)}: what was confirmed, by whom, when (YYYY-MM-DD) and where the confirmation is filed. Nothing was replaced by zero"])
    if not re.fullmatch(sf.DATE_RX, WAIVER["confirmed_on"]) or pd.isna(pd.to_datetime(WAIVER["confirmed_on"], format="%Y-%m-%d", errors="coerce")):
        stop([f"--confirmed-on must be a date written YYYY-MM-DD; got '{WAIVER['confirmed_on']}'"])
elif any(WAIVER.values()): stop(["--reason, --confirmed-by, --confirmed-on and --reference describe a confirmation that the budget export omits zero rows; without --missing-rows-are-zero they have nothing to describe"])
budget_src = os.path.join(data, "budget_2026.csv")
try:
    tb = sf.read(os.path.join(data, "trial_balance_monthly.csv"), dates=False); bud = sf.read(budget_src, dates=False); coa = sf.read(os.path.join(data, "chart_of_accounts.csv"), dates=False)
except sf.SourceError as e: stop([str(e)])

# Completeness before the merge: every code in the sources is known to the chart; a budget of zero is a number,
# a missing row or an empty cell is not (shared with Chapter 8 through completeness.py).
pl = coa[coa.type.isin(["Revenue", "Expense"])]
problems = completeness.pl_month(tb, bud, coa, month, budget_missing_is_zero=MISSING_IS_ZERO)
if problems: stop(problems)
act = tb[(tb.period == month) & tb.account.isin(pl.account)][["account", "period_activity"]]
b = bud[(bud.period == month) & bud.account.isin(pl.account)][["account", "budget_usd"]]
budget_file, zero_rows = budget_src, []
if MISSING_IS_ZERO:   # make the zeros explicit, keep the confirmation on each added row, and hand the same file to the tie-out
    zero_rows = sorted(int(a) for a in set(pl.account) - set(b.account))
    # each added row carries the confirmation in four fields of its own, the same four recorded in variances_<month>.json
    conf = dict(confirmation_reason=WAIVER["reason"], confirmed_by=WAIVER["confirmed_by"], confirmed_on=WAIVER["confirmed_on"], confirmation_reference=WAIVER["reference"])
    norm = pd.concat([bud[bud.period == month].assign(source="budget_2026.csv", **{k: "" for k in conf}),
                      pd.DataFrame([dict(period=month, account=a, budget_usd=0.0, source="explicit zero", **conf) for a in zero_rows])], ignore_index=True)
    budget_file = f"budget_{month}_normalized.csv"; norm.to_csv(budget_file, index=False); b = norm[norm.account.isin(pl.account)][["account", "budget_usd"]]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
json.dump(dict(month=month, budget_file=os.path.relpath(budget_file), budget_sha256=sha(budget_file), source_budget_file=os.path.relpath(budget_src), source_budget_sha256=sha(budget_src),
               missing_rows_are_zero=MISSING_IS_ZERO, zero_rows=zero_rows, reason=WAIVER["reason"], confirmed_by=WAIVER["confirmed_by"], confirmed_on=WAIVER["confirmed_on"],
               reference=WAIVER["reference"]), open(f"variances_{month}.json", "w"), indent=1)
df = b.merge(act, on="account", how="outer")
if df[["budget_usd", "period_activity"]].isna().any().any():   # can't happen after the population check; if it does, no zero is invented here
    stop([f"accounts {sorted(int(a) for a in df[df[['budget_usd', 'period_activity']].isna().any(axis=1)].account)} lack a budget or an actual after the population check: not computed"])
df = df.merge(coa[["account", "account_name", "type"]], on="account", how="left", suffixes=("_b", ""))
df["actual"] = df.apply(lambda r: -r.period_activity if r["type"] == "Revenue" else r.period_activity, axis=1).round(2)
df["budget"] = df["budget_usd"].round(2)
df["variance"] = (df.actual - df.budget).round(2)
# Thresholds are tested on the full-precision percentage; one decimal is for display only.
# Budget of zero: no percentage, so only the absolute test can apply. Negative budget: percentage of |budget|.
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
