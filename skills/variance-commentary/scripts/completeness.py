"""completeness.py - The population check shared by Chapter 4 (variances, tie-out) and Chapter 8 (forecast budget).
Before anything is filtered to the P&L accounts, every account code that appears in the sources for the month is
compared with the chart of accounts: a code the chart does not know, or knows twice, is reported with its balance and
period, because a total that ties on the known accounts proves nothing about the ones left out.
Then, for the accounts expected, every source must have exactly one row with a finite amount. A budget of zero is a
number; a missing row or an empty cell is not. missing_is_zero=True fills absent rows with an explicit zero: use it
only when the owner of the export has confirmed that the export omits zero rows."""
import math
import pandas as pd

def finite(x):
    try: return math.isfinite(float(x))
    except (TypeError, ValueError): return False

def chart_problems(coa, sources, period):
    """sources: list of (name, DataFrame with account and an amount column, amount column)."""
    out = []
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

def pl_month(tb, bud, coa, month, missing_is_zero=False):
    """All the checks for one month of actual vs budget. Returns a list of problems (empty = complete)."""
    act = tb[tb.period == month][["account", "period_activity"]]; b = bud[bud.period == month][["account", "budget_usd"]]
    pl = coa[coa.type.isin(["Revenue", "Expense"])]
    probs = chart_problems(coa, [("trial balance", act, "period_activity"), ("budget", b, "budget_usd")], month)
    probs += population_problems([("trial balance", act, "period_activity"), ("budget", b, "budget_usd")], set(pl.account), month, missing_is_zero)
    other = sorted(set(b.account) & set(coa.account) - set(pl.account))
    if other: probs.append(f"budget: accounts {other} are not P&L accounts in the chart of accounts")
    return probs

def budget_month(bud, accounts, month):
    """Chapter 8: the revenue budget for one month must be complete if the month is budgeted at all.
    Returns (status, problems): 'budgeted', 'not budgeted' (no row for the month in any account), or 'incomplete'."""
    rows = bud[bud.period == month]
    if not len(rows): return "not budgeted", []
    probs = population_problems([("budget", rows, "budget_usd")], set(accounts), month)
    return ("incomplete" if probs else "budgeted"), probs
