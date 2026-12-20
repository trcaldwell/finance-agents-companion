"""tie_out.py - Check that the commentary table ties to the trial balance.
Usage: python tie_out.py 2026-08 commentary_table.csv [data_dir]
commentary_table.csv: columns account and variance (budget, actual and variance_pct are checked when present),
one row per material account and exactly one row with account 'OTHER'.
The base is computed here, independently, from the trial balance and the budget in data_dir; the calculation file
(variances_<month>.csv) must agree with it too. The checks:
  - structure: one row per account, exactly one OTHER row, every amount a finite number, no empty required field;
  - population: the listed accounts are exactly the material accounts, no more and no fewer;
  - values: budget, actual and variance equal to the base to the cent; the percentage equal to the base within the
    declared display precision (0.05 percentage points for one decimal), and blank only where the budget is zero;
    materiality is tested on the full-precision figures, never on the displayed ones;
  - totals: the amounts received in the table (listed lines and 'Other, net', with their profit sign) add up to the
    actual profit minus the budgeted profit; both sides are printed.
It checks the table only. Run check_narrative.py on the final text, after any edit."""
import sys, os, math
import pandas as pd
month, table = sys.argv[1], sys.argv[2]
data = sys.argv[3] if len(sys.argv) > 3 else "."
def cents(x): return int(round(float(x) * 100))
def num(x):
    try:
        f = float(x); return f if math.isfinite(f) else None
    except (TypeError, ValueError): return None

# independent base, from the trial balance and the budget
tb = pd.read_csv(os.path.join(data, "trial_balance_monthly.csv")); bud = pd.read_csv(os.path.join(data, "budget_2026.csv"))
coa = pd.read_csv(os.path.join(data, "chart_of_accounts.csv"))
base = (bud[bud.period == month][["account", "budget_usd"]].merge(tb[tb.period == month][["account", "period_activity"]], on="account")
        .merge(coa[coa.type.isin(["Revenue", "Expense"])][["account", "type"]], on="account"))
base["actual"] = base.apply(lambda r: -r.period_activity if r.type == "Revenue" else r.period_activity, axis=1).round(2)
base["budget"] = base.budget_usd.round(2); base["variance"] = (base.actual - base.budget).round(2)
base["pct_full"] = base.apply(lambda r: r.variance / abs(r.budget) * 100 if r.budget else float("nan"), axis=1)
base["material"] = (base.variance.abs() >= 25000) | ((base.variance.abs() >= 10000) & (base.pct_full.abs() >= 10))
base = base.set_index("account")
def impact(r_type, variance): return variance if r_type == "Revenue" else -variance

problems = []
v = pd.read_csv(f"variances_{month}.csv").set_index("account")
for a, r in base.iterrows():
    if a not in v.index or cents(v.loc[a, "variance"]) != cents(r.variance) or bool(v.loc[a, "material"]) != bool(r.material):
        problems.append(f"calculation file differs from the trial balance and budget on account {a}")
c = pd.read_csv(table, dtype={"account": str})
for col in ("account", "variance"):
    if col not in c.columns: problems.append(f"required column '{col}' missing")
if problems: print("TIE-OUT FAILED\n- " + "\n- ".join(problems)); sys.exit(1)
c["account"] = c.account.astype(str).str.strip()
others = c[c.account == "OTHER"]; listed = c[c.account != "OTHER"]
if len(others) != 1: problems.append(f"{len(others)} 'Other, net' rows (needs exactly one)")
bad_acct = [a for a in listed.account if not a.isdigit() or int(a) not in base.index]
if bad_acct: problems.append(f"rows with an unknown or non-numeric account: {bad_acct}")
listed = listed[~listed.account.isin(bad_acct)].assign(account=lambda d: d.account.astype(int))
dups = sorted(set(listed.account[listed.account.duplicated()]))
if dups: problems.append(f"accounts listed more than once: {dups}")
for r in c.itertuples():
    if num(r.variance) is None: problems.append(f"row {r.account}: variance is empty or not a number ('{r.variance}')")
mat = set(base[base.material].index)
if set(listed.account) - mat: problems.append(f"non-material accounts listed on their own (belong in 'Other, net'): {sorted(set(listed.account) - mat)}")
if mat - set(listed.account): problems.append(f"material accounts missing from table: {sorted(mat - set(listed.account))}")
for r in listed.itertuples():
    b = base.loc[r.account]
    for col in ("budget", "actual", "variance"):
        if col in c.columns:
            x = num(getattr(r, col))
            if x is None: problems.append(f"account {r.account}: {col} is empty or not a number")
            elif cents(x) != cents(b[col]): problems.append(f"account {r.account}: table {col} {x:,.2f} vs {b[col]:,.2f}")
    if "variance_pct" in c.columns:
        x = num(r.variance_pct)
        if b.budget == 0:
            if x is not None: problems.append(f"account {r.account}: percentage given for a zero budget")
        elif x is None: problems.append(f"account {r.account}: percentage is empty")
        elif abs(x - b.pct_full) > 0.05 + 1e-9: problems.append(f"account {r.account}: table % {x} vs computed {b.pct_full:.1f}")

total = round(sum(impact(r.type, r.variance) for r in base.itertuples()), 2)
listed_ok = listed[listed.variance.map(num).notna()]
recv_listed = round(sum(impact(base.loc[r.account, "type"], num(r.variance)) for r in listed_ok.itertuples() if r.account in base.index), 2)
recv_other = round(sum(num(x) for x in others.variance if num(x) is not None), 2)
exp_other = round(total - sum(impact(base.loc[a, "type"], base.loc[a, "variance"]) for a in set(listed.account) & set(base.index)), 2)
if len(others) == 1 and cents(recv_other) != cents(exp_other): problems.append(f"'Other, net' {recv_other:,.2f} vs expected {exp_other:,.2f}")
if cents(recv_listed + recv_other) != cents(total): problems.append(f"table total {recv_listed + recv_other:,.2f} vs actual minus budgeted profit {total:,.2f}")
print(f"Actual profit minus budgeted profit (trial balance and budget): {total:,.2f}")
print(f"Received in the table: listed lines {recv_listed:,.2f} + Other, net {recv_other:,.2f} = {recv_listed + recv_other:,.2f}")
print("TIE-OUT PASSED" if not problems else "TIE-OUT FAILED\n- " + "\n- ".join(problems))
sys.exit(0 if not problems else 1)
