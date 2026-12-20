"""completeness.py - The population check shared by Chapter 4 (variances, tie-out) and Chapter 8 (forecast budget).
Before anything is filtered to the P&L accounts, every account code that appears in the sources for the month is
compared with the chart of accounts: a code the chart does not know, or knows twice, is reported with its balance and
period, because a total that ties on the known accounts proves nothing about the ones left out.
Then, for the accounts expected, every source must have exactly one row with a finite amount. A budget of zero is a
number; a missing row or an empty cell is not. missing_is_zero=True fills absent rows with an explicit zero: use it
only when the owner of the export has confirmed that the export omits zero rows.
Before a month is declared absent from a file, its period labels are read (period_problems): a month that can't be read
is not evidence that the month isn't there."""
import math, re
import pandas as pd

PERIOD_RX = r"\d{4}-(0[1-9]|1[0-2])"   # a month is written YYYY-MM and nothing else
def period_problems(d, name, window, col="period"):
    """The period labels of a monthly file, read once, before anyone asks whether a month has rows. `window` is the list of
    months (YYYY-MM) the caller is about to use. Three cases, kept apart:
    - a label that is no month at all (empty, 2027-00, text): the row can't be placed in time, so it could belong to the
      window: reported with its file line, whatever the window;
    - a month of the window written another way (2027-1, '2027-01 ' with a space, 2027/01): reported by name with its file
      lines and accounts, and never read as "no row for that month". If the same account also has a row written the
      regular way, the message says so: once the label is read, that is a duplicate;
    - a readable month outside the window, however written: not this caller's business, left alone.
    Returns a list of problems (empty = every label that matters is a regular month)."""
    per = d[col].map(lambda v: "" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
    canon = per.map(lambda v: bool(re.fullmatch(PERIOD_RX, v)))
    def loose(v):
        m = re.fullmatch(r"(\d{4})[-/.]?(\d{1,2})", v.strip())
        return f"{m.group(1)}-{int(m.group(2)):02d}" if m and 1 <= int(m.group(2)) <= 12 else None
    norm = per.map(loose); out = []
    lines = lambda idx: ", ".join(str(i + 2) for i in idx[:6]) + ("..." if len(idx) > 6 else "")
    undated = d.index[~canon & norm.isna()]
    if len(undated): out.append(f"{name}: {len(undated)} rows with no period or an impossible one, e.g. '{per[undated[0]]}' (file lines {lines(undated)}): they can't be placed in time")
    for m in window:
        var = d.index[~canon & (norm == m)]
        if not len(var): continue
        accts = sorted(set(d.loc[var, "account"])) if "account" in d else []
        regular = set(d.loc[canon & (per == m), "account"]) if "account" in d else set()
        both = sorted(set(accts) & regular)
        out.append(f"{name}: {len(var)} rows write {m} another way, e.g. '{per[var[0]]}' (file lines {lines(var)}" + (f"; accounts {', '.join(str(a) for a in accts[:8])}{'...' if len(accts) > 8 else ''}" if accts else "") + "): write YYYY-MM"
                   + (f"; accounts {', '.join(str(a) for a in both)} also have a row written {m}, a duplicate once the label is read" if both else ""))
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

def pl_month(tb, bud, coa, month, missing_is_zero=False):
    """All the checks for one month of actual vs budget. Returns a list of problems (empty = complete)."""
    act = tb[tb.period == month]; b = bud[bud.period == month]   # whole rows: the row number and the name go into any message
    pl = coa[coa.type.isin(["Revenue", "Expense"])]
    probs = chart_problems(coa, [("trial balance", act, "period_activity"), ("budget", b, "budget_usd")], month)
    probs += population_problems([("trial balance", act, "period_activity"), ("budget", b, "budget_usd")], set(pl.account), month, missing_is_zero)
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
