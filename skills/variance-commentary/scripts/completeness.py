"""completeness.py - The population check shared by Chapter 4 (variances, tie-out) and Chapter 8 (forecast budget).
Before anything is filtered to the P&L accounts, every account code that appears in the sources for the month is
compared with the chart of accounts: a code the chart does not know, or knows twice, is reported with its balance and
period, because a total that ties on the known accounts proves nothing about the ones left out.
Then, for the accounts expected, every source must have exactly one row with a finite amount. A budget of zero is a
number; a missing row or an empty cell is not. For the budget only, an absent row may be read as an explicit zero when
the owner of the export has confirmed, on record, that the export omits zero rows; an actual balance is never assumed.
Before a month is declared absent from a file, its period labels are read (period_problems): a month that can't be read
is not evidence that the month isn't there."""
import math, re
import pandas as pd

import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"))
from source_files import period_problems, PERIOD_RX   # the period check lives with the reader; kept here under its old name

def usable(sources):
    """Defence in depth for tables that didn't come through source_files.read: before a month is selected, every period
    label of each table must be a regular month and each amount column must be numbers (never text that 'adds' by being
    glued together). sources: (name, table, amount column). Returns a list of problems."""
    out = []
    for name, d, col in sources:
        if "period" in d: out += period_problems(d, name)
        if col in d and d[col].dtype.kind not in "fiu": out.append(f"{name}: column {col} was read as text, not as numbers; read the file with source_files.read")
    return out

def finite(x):
    try: return math.isfinite(float(x))
    except (TypeError, ValueError): return False

def blank_code(x):
    return x is None or (isinstance(x, float) and math.isnan(x)) or str(x).strip() == ""

def identity_problems(sources, period):
    """A row with no account code has no identity: it is reported with its row number and amount, before any grouping
    (grouping by code silently drops empty keys), and the calculation stops until its owner identifies the account."""
    out = []
    for name, d, col in sources:
        for i, r in d[d.account.map(blank_code)].iterrows():
            desc = next((str(r[c]) for c in ("account_name", "description") if c in d and not blank_code(r[c])), "no description")
            out.append(f"{name}: row {i + 2} has no account code ({desc}, {r[col] if col in d else ''} in {period}); ask the owner to identify the account")
    return out

def chart_problems(coa, sources, period):
    """sources: list of (name, DataFrame with account and an amount column, amount column)."""
    out = identity_problems([("chart of accounts", coa.assign(_amt=0.0), "_amt")], "the chart") + identity_problems(sources, period)
    sources = [(n, d[~d.account.map(blank_code)], c) for n, d, c in sources]
    dup = sorted(set(coa[coa.account.duplicated()].account))
    if dup: out.append(f"chart of accounts: codes listed more than once {dup}")
    known = set(coa.account)
    for name, d, col in sources:
        for a, g in d[~d.account.isin(known)].groupby("account"):
            out.append(f"{name}: account {a} is not in the chart of accounts ({g[col].sum():+,.2f} in {period}); classify it before any total is trusted")
    return out

def population_problems(sources, accounts, period, missing_is_zero=False):
    out = []
    for name, d, col in sources:
        d = d[d.account.isin(accounts)]
        dup = sorted(set(d[d.account.duplicated()].account))
        if dup: out.append(f"{name}: duplicate rows for accounts {dup} in {period}")
        empty = sorted(d[~d[col].map(finite)].account)
        if empty: out.append(f"{name}: empty or non-numeric amount for accounts {empty} in {period}")
        missing = sorted(set(accounts) - set(d.account))
        if missing and not missing_is_zero: out.append(f"{name}: no row for accounts {missing} in {period}")
    return out

def pl_month(tb, bud, coa, month, budget_missing_is_zero=False):
    """All the checks for one month of actual vs budget. Returns a list of problems (empty = complete).
    The period labels of both tables are read first, on every row: a row that could belong to the month but is written
    another way is a problem to fix, never a missing row. budget_missing_is_zero applies to the budget only: a trial
    balance with a missing account is never completed with a zero."""
    probs = usable([("trial balance", tb, "period_activity"), ("budget", bud, "budget_usd")])
    if probs: return probs
    act = tb[tb.period == month]; b = bud[bud.period == month]   # whole rows: the row number and the name go into any message
    pl = coa[coa.type.isin(["Revenue", "Expense"])]
    probs = chart_problems(coa, [("trial balance", act, "period_activity"), ("budget", b, "budget_usd")], month)
    probs += population_problems([("trial balance", act, "period_activity")], set(pl.account), month, False)
    probs += population_problems([("budget", b, "budget_usd")], set(pl.account), month, budget_missing_is_zero)
    other = sorted(set(b.account) & set(coa.account) - set(pl.account))
    if other: probs.append(f"budget: accounts {other} are not P&L accounts in the chart of accounts")
    return probs

def budget_month(bud, accounts, month, coa=None):
    """Chapter 8: the revenue budget for one month must be complete if the month is budgeted at all.
    Returns (status, problems): 'budgeted', 'not budgeted' (no row for the month in any account), or 'incomplete'.
    'not budgeted' means what it says only after period_problems has passed on the file for this month: the caller
    runs it first, so a month written 2027-1 is a problem to fix, never a missing budget."""
    rows = bud[bud.period == month]
    if not len(rows): return "not budgeted", []
    probs = identity_problems([("budget", rows, "budget_usd")], month)
    if coa is not None: probs += chart_problems(coa, [("budget", rows, "budget_usd")], month)
    probs += population_problems([("budget", rows, "budget_usd")], set(accounts), month)
    return ("incomplete" if probs else "budgeted"), probs
