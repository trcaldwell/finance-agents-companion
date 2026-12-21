"""tie_out.py - Check that the commentary table ties to the trial balance.
Usage: python tie_out.py 2026-08 commentary_table.csv [data_dir]
commentary_table.csv: columns account, budget, actual, variance and variance_pct are all required; one row per material
account and exactly one row with account 'OTHER'. On an account row, budget, actual and variance are numbers and the
percentage is a number, left empty only where the budget is zero. On the OTHER row only the variance is filled in (the
net effect on profit, with its sign): its budget, actual and percentage stay empty. An empty cell is empty; text in a
number's place ('n/a', 'not a number') is refused, never read as empty.
The base is computed here, independently, from the trial balance and the budget, both read whole and by contract
(skills/_shared/source_files.py) before the month is selected. When the calculation ran with --missing-rows-are-zero,
the budget used is the normalized file named in variances_<month>.json, and four things are checked before it is
trusted: its hash; the hash of the source budget it was built from (a budget changed since the calculation means
recompute first); row by row, that every source row of the month is in it unchanged and that each added zero stands for
an account with no source row at all; and that the confirmation on each added row (what, who, when, where filed) is the
one recorded for the calculation, with a valid date. Those checks show the record is consistent; whether the confirmation
is genuine is for the reviewer to see in the document it points to. The hash proves the two programs
read the same file; only the row-by-row comparison proves the file didn't lose a row on the way.
The population is checked next, against the chart of accounts: an account the chart does not know stops the tie-out,
because a total that ties on the known accounts says nothing about the others.
The calculation file (variances_<month>.csv) must agree with the base on every field it has: one row per account;
budget, actual and variance to the cent; the percentage within its display precision; favorable, material and test_met
written out and equal to what the unrounded figures give; type and account_name equal to the chart of accounts.
The checks on the table:
  - structure: one row per account, exactly one OTHER row, required cells filled with finite numbers;
  - names: an account_name column, if the table has one, equal to the chart of accounts on each account row;
  - population: the listed accounts are exactly the material accounts, no more and no fewer;
  - values: budget, actual and variance equal to the base to the cent; the percentage equal to the base within the
    declared display precision (0.05 percentage points for one decimal), and empty only where the budget is zero;
    materiality is tested on the full-precision figures, never on the displayed ones;
  - totals: the amounts received in the table (listed lines and 'Other, net', with their profit sign) add up to the
    actual profit minus the budgeted profit; both sides are printed.
It checks the table only: the driver text and the evidence cited are the reviewer's and check_narrative.py's. Run
check_narrative.py on the final text, after any edit."""
import sys, os, math, json, hashlib
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import completeness
month, table = sys.argv[1], sys.argv[2]
data = sys.argv[3] if len(sys.argv) > 3 else "."
def fail(problems): print("TIE-OUT FAILED\n- " + "\n- ".join(problems)); sys.exit(1)
def cents(x): return int(round(float(x) * 100))
def blank(x): return x is None or (isinstance(x, float) and math.isnan(x)) or str(x).strip() == ""
def num(x):   # a finite number written as a number; an empty cell and text are both "not a number", told apart by blank()
    return None if blank(x) else sf._num(str(x).strip())
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()

# independent base, from the trial balance and the budget
side = f"variances_{month}.json"; src = os.path.join(data, "budget_2026.csv")
try:
    tb = sf.read(os.path.join(data, "trial_balance_monthly.csv"), dates=False); coa = sf.read(os.path.join(data, "chart_of_accounts.csv"), dates=False)
    bud = sf.read(src, dates=False)
    meta = json.load(open(side)) if os.path.exists(side) else {}
    if meta.get("missing_rows_are_zero"):
        bfile = meta.get("budget_file", "")
        if not os.path.exists(bfile) or sha(bfile) != meta.get("budget_sha256"): fail([f"the normalized budget named in {side} is missing or changed since the calculation"])
        if sha(src) != meta.get("source_budget_sha256"): fail([f"budget_2026.csv changed since the calculation that wrote {bfile}: recompute the variances from the current budget, then tie out"])
        lacking = [k for k in ("reason", "confirmed_by", "confirmed_on", "reference") if not str(meta.get(k) or "").strip()]
        if lacking: fail([f"{side}: the confirmation that the budget export omits zero rows lacks {', '.join(lacking)}; zeros can't be accepted without it"])
        if not sf._date(str(meta["confirmed_on"])): fail([f"{side}: confirmed_on '{meta['confirmed_on']}' is not a date written YYYY-MM-DD"])
        norm = sf.read(bfile, kind="budget", dates=False)
        if "source" not in norm: fail([f"{bfile} has no source column: the origin of each row can't be traced"])
        # every source row of the month is in the normalized file unchanged; each added zero stands for an account with no source row
        s_rows = sorted((int(a), cents(v)) for a, v in zip(bud[bud.period == month].account, bud[bud.period == month].budget_usd) if not blank(a) and not blank(v))
        kept = norm[norm.source == "budget_2026.csv"]; added = norm[norm.source != "budget_2026.csv"]
        CONF = dict(confirmation_reason="reason", confirmed_by="confirmed_by", confirmed_on="confirmed_on", confirmation_reference="reference")
        if any(c not in norm for c in CONF): fail([f"{bfile} lacks the confirmation fields {', '.join(c for c in CONF if c not in norm)}: who confirmed the zeros can't be traced"])
        n_rows = sorted((int(a), cents(v)) for a, v in zip(kept.account, kept.budget_usd) if not blank(a) and not blank(v))
        trace = []
        if len(norm[norm.period != month]): trace.append(f"{bfile} holds rows of another month")
        if s_rows != n_rows or len(kept) != len(bud[bud.period == month]): trace.append(f"{bfile} doesn't carry the {len(bud[bud.period == month])} budget rows of {month} unchanged (it has {len(kept)} rows marked as source rows)")
        src_accts = {a for a, _ in s_rows}
        for r in added.itertuples():
            if blank(r.account) or int(r.account) in src_accts: trace.append(f"{bfile}: the added row for account {r.account} replaces a row the source budget has")
            elif blank(r.budget_usd) or cents(r.budget_usd) != 0 or str(r.source) != "explicit zero": trace.append(f"{bfile}: the added row for account {int(r.account)} is not an explicit zero")
            else:   # the same confirmation, field by field, on the row and in the record of the calculation
                differ = [f"{k} ('{getattr(r, k) or ''}' on the row, '{meta.get(m)}' in {side})" for k, m in CONF.items() if str(getattr(r, k) or "").strip() != str(meta.get(m) or "").strip()]
                if differ: trace.append(f"{bfile}: the confirmation on the added row for account {int(r.account)} differs from the one recorded for the calculation: {'; '.join(differ)}")
        if sorted(int(r.account) for r in added.itertuples() if not blank(r.account)) != sorted(meta.get("zero_rows", [])): trace.append(f"{bfile}: the accounts set to zero differ from those recorded in {side}")
        if trace: fail(trace)
        bud = norm
except sf.SourceError as e: fail([str(e)])
pop = completeness.pl_month(tb, bud, coa, month)
if pop: fail(pop)
base = (bud[bud.period == month][["account", "budget_usd"]].merge(tb[tb.period == month][["account", "period_activity"]], on="account")
        .merge(coa[coa.type.isin(["Revenue", "Expense"])][["account", "account_name", "type"]], on="account"))
base["actual"] = base.apply(lambda r: -r.period_activity if r.type == "Revenue" else r.period_activity, axis=1).round(2)
base["budget"] = base.budget_usd.round(2); base["variance"] = (base.actual - base.budget).round(2)
base["pct_full"] = base.apply(lambda r: r.variance / abs(r.budget) * 100 if r.budget else float("nan"), axis=1)
dual = (base.variance.abs() >= 10000) & (base.pct_full.abs() >= 10); absolute = base.variance.abs() >= 25000
base["material"] = dual | absolute; base["test_met"] = ["absolute" if a else ("dual" if d else "") for d, a in zip(dual, absolute)]
base["favorable"] = base.apply(lambda r: (r.variance >= 0) if r.type == "Revenue" else (r.variance <= 0), axis=1)
base["account"] = base.account.astype(int); base = base.set_index("account")
def impact(r_type, variance): return variance if r_type == "Revenue" else -variance

# the calculation file, cell by cell as written
problems = []
CALC = ["account", "account_name", "type", "budget", "actual", "variance", "variance_pct", "favorable", "material", "test_met"]
try: v = sf.table(f"variances_{month}.csv", dtype=str, keep_default_na=False)
except sf.SourceError as e: fail([f"calculation file: {e}"])
lack = [c for c in CALC if c not in v.columns]
if lack: fail([f"calculation file: required column(s) {', '.join(lack)} missing"])
v["account"] = v.account.str.strip()
odd = [a for a in v.account if not a.isdigit()]
if odd: problems.append(f"calculation file: account codes that are not whole numbers: {odd}")
twice = sorted({a for a in v.account if list(v.account).count(a) > 1})
if twice: problems.append(f"calculation file: accounts listed more than once: {twice}; one row per account, or the comparison is ambiguous")
if problems: fail(problems)
v = v.assign(account=v.account.astype(int)).set_index("account")
BOOL = {"True": True, "False": False}
for a, r in base.iterrows():
    if a not in v.index: problems.append(f"calculation file: account {a} missing"); continue
    x = v.loc[a]; bad = [k for k in ("budget", "actual", "variance") if num(x[k]) is None or cents(num(x[k])) != cents(r[k])]
    for k in ("favorable", "material"):
        if x[k].strip() not in BOOL: bad.append(f"{k} (must be written True or False; found '{x[k]}')")
        elif BOOL[x[k].strip()] != bool(r[k]): bad.append(k)
    if x.test_met.strip() != r.test_met: bad.append(f"test_met ('{x.test_met}' where the figures give '{r.test_met}')")
    if x["type"].strip() != r["type"]: bad.append(f"type ('{x['type']}'; the chart of accounts says {r['type']})")
    if x.account_name.strip() != str(r.account_name).strip(): bad.append(f"account_name ('{x.account_name}'; the chart of accounts says {r.account_name})")
    p_ = num(x.variance_pct)
    if not blank(x.variance_pct) and p_ is None: bad.append(f"variance_pct ('{x.variance_pct}' is not a number)")
    elif (r.budget == 0) != (p_ is None) or (p_ is not None and abs(p_ - r.pct_full) > 0.05 + 1e-9): bad.append("variance_pct")
    if bad: problems.append(f"calculation file differs from the trial balance, budget and chart of accounts on account {a}: {', '.join(bad)}")
for a in sorted(set(v.index) - set(base.index)): problems.append(f"calculation file: account {a} is not a P&L account of the base")

# the commentary table, cell by cell as written
try: c = sf.table(table, dtype=str, keep_default_na=False)
except sf.SourceError as e: fail([f"commentary table: {e}"])
for col in ("account", "budget", "actual", "variance", "variance_pct"):
    if col not in c.columns: problems.append(f"required column '{col}' missing")
if problems: fail(problems)
c["account"] = c.account.astype(str).str.strip()
others = c[c.account == "OTHER"]; listed = c[c.account != "OTHER"]
if len(others) != 1: problems.append(f"{len(others)} 'Other, net' rows (needs exactly one)")
for r in others.itertuples():
    filled = [col for col in ("budget", "actual", "variance_pct") if not blank(getattr(r, col))]
    if filled: problems.append(f"row OTHER: {', '.join(filled)} must be empty (found {', '.join(repr(getattr(r, col)) for col in filled)}); the row carries only the net effect on profit, in the variance column")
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
    if "account_name" in c.columns and str(r.account_name).strip() != str(b.account_name).strip(): problems.append(f"account {r.account}: table name '{r.account_name}' vs chart of accounts '{b.account_name}'")
    for col in ("budget", "actual", "variance"):
        x = num(getattr(r, col))
        if x is None: problems.append(f"account {r.account}: {col} is empty or not a number ('{getattr(r, col)}')")
        elif cents(x) != cents(b[col]): problems.append(f"account {r.account}: table {col} {x:,.2f} vs {b[col]:,.2f}")
    x = num(r.variance_pct)
    if not blank(r.variance_pct) and x is None: problems.append(f"account {r.account}: percentage '{r.variance_pct}' is not a number")
    elif b.budget == 0:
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
