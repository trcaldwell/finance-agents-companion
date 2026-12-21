"""reconcile.py - Match bank statement lines to cash ledger lines and produce month-end reconciliations.

Usage: python reconcile.py <data_dir> <aliases.csv> <out_dir> --version v1|v1-forced|v2|v2.1 [--months 2026-10,2026-11,2026-12]
All three paths and --version are required; the scheduled task uses --version v2.1.
The book balance starts from the GL's opening line for account 1000 (source OPENING); prior-year reconciling items
enter the ledger side for matching only, never the balance. Each open item carries its category and, separately,
the reason it is open (for a bank line: alias missing, alias for another supplier, more than one candidate...).
cleared_later is what the data shows later (here, through December 31): at the close it is "not yet observed".

v1        : one-to-one, exact amount, dates within 3 days. No aliases, no grouping.
v1-forced : v1 plus "close the rec" tolerance: amounts within 1% are accepted as matches.
v2.1      : v2, and an ACH debit matches only a payment to the supplier its descriptor is approved for (Chapter 11);
            if the alias is missing, the supplier differs, or more than one candidate qualifies, the line is left for review.
v2        : rule cascade - checks by number, then one-to-many groups (vendor ACH batches via alias table,
            lockbox and card deposits by day, payroll wage+fee pairs), then exact one-to-one.
            Never matches different amounts. Everything left over is an exception with a reason.
"""
import sys, os, re
from datetime import timedelta
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

DATA, ALIASES, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
if "--version" not in sys.argv:
    sys.exit("reconcile.py: --version is required (v1, v1-forced, v2 or v2.1). The scheduled task runs v2.1; leaving it out never picks a version for you.")
VERSION = sys.argv[sys.argv.index("--version") + 1]
MONTHS = (sys.argv[sys.argv.index("--months") + 1] if "--months" in sys.argv else "2026-10,2026-11,2026-12").split(",")
os.makedirs(OUT, exist_ok=True)

gl = sf.read(os.path.join(DATA, "gl_2026.csv"))
bank = sf.read(os.path.join(DATA, "bank_boa_operating_2026.csv"))
opening_lines = gl[(gl.account == 1000) & (gl.source == "OPENING")]
if opening_lines.empty: sys.exit("reconcile.py: no opening balance for account 1000 in the GL (source OPENING): nothing to start the book balance from")
OPENING_BOOK = round(float((opening_lines.debit - opening_lines.credit).sum()), 2)   # read from the ledger, never typed into the engine
cash = gl[(gl.account == 1000) & (gl.source != "OPENING")].copy()
cash["amount"] = (cash.debit - cash.credit).round(2)
cash["gl_id"] = cash.line_id
bank["amount"] = bank.amount.round(2)
bank = bank.sort_values(["date", "bank_txn_id"], kind="stable").reset_index(drop=True)   # statement order: the running balance depends on it
cash = cash.sort_values(["date", "line_id"], kind="stable").reset_index(drop=True)      # ledger order: no result may depend on file order
# outstanding items from the prior year-end reconciliation are part of the ledger side
opening = os.path.join(DATA, "bank_rec_2025-12_outstanding.csv")
if os.path.exists(opening) and VERSION.startswith("v2"):
    o = sf.read(opening, kind="prior_outstanding")
    o = o.assign(account=1000, source="PRIOR_YEAR_REC", party="", doc_ref="FY2025 rec", line_id=range(-1, -len(o) - 1, -1))
    cash = pd.concat([cash, o[["date", "description", "amount", "source", "party", "doc_ref", "line_id", "account"]]], ignore_index=True)
cash["match"] = None; bank["match"] = None; bank["rule"] = None
# amounts compared in integer cents, normalized when read (both sides)
cash["cents"] = (cash.amount * 100).round().astype("int64"); bank["cents"] = (bank.amount * 100).round().astype("int64")
STRICT = VERSION == "v2.1"
held = set()   # v2.1: bank lines with two or more valid candidates at any rule; never offered to a later rule
aliases = sf.read(ALIASES, kind="aliases") if (VERSION.startswith("v2") and os.path.exists(ALIASES)) else pd.DataFrame(columns=["bank_descriptor", "vendor_name"])
alias = dict(zip(aliases.bank_descriptor, aliases.vendor_name))
mid = [0]

def link(b_idx, g_idx, rule):
    mid[0] += 1
    bank.loc[b_idx, "match"] = mid[0]; bank.loc[b_idx, "rule"] = rule
    cash.loc[g_idx, "match"] = mid[0]

def open_gl(): return cash[cash.match.isna()]
def open_bank(): return bank[bank.match.isna() & ~bank.index.isin(held)]
def hold(b_idx): held.add(b_idx); bank.loc[b_idx, "rule"] = "held: more than one valid candidate"

if VERSION.startswith("v1"):
    tol = 0.01 if VERSION == "v1-forced" else 0.0
    for b in open_bank().itertuples():
        cand = open_gl()
        cand = cand[(cand.date - b.date).abs() <= timedelta(days=3)]
        if tol:
            cand = cand[(cand.amount - b.amount).abs() <= abs(b.amount) * tol]
        else:
            cand = cand[cand.amount == b.amount]
        if len(cand):
            c = cand.iloc[(cand.amount - b.amount).abs().argsort()].iloc[0]
            link(b.Index, c.name, "exact" if c.amount == b.amount else "within 1%")
else:
    # 1. checks by number
    for b in open_bank()[open_bank().description.str.startswith("CHECK")].itertuples():
        no = b.description.split()[-1]
        cand = open_gl()[open_gl().description == f"Check #{no}"]
        cand = cand[cand.cents == b.cents] if STRICT else cand[cand.amount == b.amount]
        if STRICT and len(cand) > 1: hold(b.Index); continue
        if len(cand): link(b.Index, cand.index[0], "check number")
    # 2. vendor ACH batches: one bank debit = all ledger payments to that vendor within the 2 prior days
    for b in open_bank()[open_bank().description.str.startswith("ACH DEBIT")].itertuples():
        desc = b.description.replace("ACH DEBIT ", "")
        vendor = alias.get(desc)
        if not vendor: continue
        cand = open_gl()[(open_gl().party == vendor) & (open_gl().date <= b.date) & (open_gl().date >= b.date - timedelta(days=2))]
        if STRICT:
            cand = cand[cand.cents < 0]                          # payments only: same sign as the debit
            groups = [grp for d, grp in cand.groupby("date") if int(grp.cents.sum()) == int(b.cents)]
            if len(groups) > 1: hold(b.Index); continue          # more than one qualifying group: leave for review
        else:
            groups = [grp for d, grp in cand.groupby("date") if round(grp.amount.sum(), 2) == b.amount]
        if groups: link(b.Index, groups[0].index, f"ACH batch ({len(groups[0])} ledger lines)")
    # 3. lockbox and card deposits: one bank credit = all ledger receipts of that type on one day (0-2 days earlier)
    kinds = {"LOCKBOX DEPOSIT": lambda g: g.party.ne("harborline.com web orders") & g.description.eq("Customer receipt"),
             "SHOPIFY PAYMENTS TRANSFER": lambda g: g.party.eq("harborline.com web orders")}
    for prefix, sel in kinds.items():
        for b in open_bank()[open_bank().description.str.startswith(prefix)].itertuples():
            cand = open_gl()[(open_gl().amount > 0) & (open_gl().date <= b.date) & (open_gl().date >= b.date - timedelta(days=4))]
            cand = cand[sel(cand)]
            if STRICT:
                groups = [grp for d, grp in cand.groupby("date") if int(grp.cents.sum()) == int(b.cents)]
                if len(groups) > 1: hold(b.Index); continue      # two days with the same total: leave for review
                if groups: link(b.Index, groups[0].index, f"deposit ({len(groups[0])} receipts)")
                continue
            for d, grp in sorted(cand.groupby("date"), key=lambda x: x[0], reverse=True):
                if round(grp.amount.sum(), 2) == b.amount:
                    link(b.Index, grp.index, f"deposit ({len(grp)} receipts)"); break
    # 4. payroll: one ledger line = wage debit + fee debit in the bank
    for g in open_gl()[open_gl().description.str.startswith("Payroll")].itertuples():
        w = open_bank()[open_bank().description.str.startswith("ADP WAGE") & ((open_bank().date - g.date).abs() <= timedelta(days=2))]
        f = open_bank()[open_bank().description.str.startswith("ADP PAYROLL FEES") & ((open_bank().date - g.date).abs() <= timedelta(days=2))]
        for wi in w.itertuples():
            fi = f[(f.amount + wi.amount).round(2) == g.amount]
            if len(fi):
                link([wi.Index, fi.index[0]], g.Index, "payroll (wage + fee)"); break
    # 5. bank fees: recorded in the ledger when the statement is reviewed, up to 40 days later
    for b in open_bank()[open_bank().description.str.contains("ANALYSIS FEE")].itertuples():
        cand = open_gl()[(open_gl().description == "Bank analysis fee") & (open_gl().amount == b.amount) &
                         (open_gl().date >= b.date) & (open_gl().date <= b.date + timedelta(days=40))]
        if len(cand): link(b.Index, cand.index[0], "bank fee (recorded later)")
    # 6. exact one-to-one within 5 days. v2: nearest date first. v2.1: exactly one candidate, otherwise held for review.
    for b in open_bank().itertuples():
        if STRICT:
            cand = open_gl()[(open_gl().cents == b.cents) & ((open_gl().date - b.date).abs() <= timedelta(days=5))]
        else:
            cand = open_gl()[(open_gl().amount == b.amount) & ((open_gl().date - b.date).abs() <= timedelta(days=5))]
        if VERSION == "v2.1" and b.description.startswith("ACH DEBIT"):
            # v2.1 (Chapter 11 red team): a supplier debit matches only a payment to the supplier its descriptor is approved for
            cand = cand[cand.party == alias.get(b.description.replace("ACH DEBIT ", ""), "__no approved alias__")]
        if STRICT and len(cand) > 1: hold(b.Index); continue    # more than one candidate: leave for review
        if len(cand):
            c = cand.iloc[(cand.date - b.date).abs().argsort()].iloc[0]
            link(b.Index, c.name, "exact amount")

# ---------------------------------------------------------------- month-end reconciliations
bank_m = bank.set_index("match"); cash_m = cash.set_index("match")
def match_date(df, ids):
    return df.groupby("match").date.max()
bank_last = bank.dropna(subset=["match"]).groupby("match").date.max()
recs, items = [], []
for month in MONTHS:
    end = pd.Timestamp(month) + pd.offsets.MonthEnd(0)
    bank_bal = bank[bank.date <= end].balance.iloc[-1]
    book_bal = round(OPENING_BOOK + cash[(cash.date <= end) & (cash.source != "PRIOR_YEAR_REC")].amount.sum(), 2)   # prior-year items match, never add
    # ledger items through month end not cleared by the bank through month end
    gl_open = cash[(cash.date <= end) & (cash.match.isna() | cash.match.map(bank_last).gt(end))]
    bk_open = bank[(bank.date <= end) & (bank.match.isna() | bank.match.map(cash.groupby("match").date.max()).gt(end))]
    def cat_gl(r):
        if r.amount < 0 and r.description.startswith("Check"): return "Outstanding check"
        if r.amount > 0: return "Deposit in transit"
        return "Payment in transit"
    def cat_bk(r):
        if "FEE" in r.description: return "Bank fee not yet recorded"
        return "In bank, not in ledger"
    def why_bk(r):   # the reason the line is open, beside its accounting category
        if r.Index in held: return "held: more than one valid candidate; a person chooses"
        if "FEE" in r.description: return "bank fee: the ledger records it when the statement is reviewed"
        if r.description.startswith("ACH DEBIT"):
            v = alias.get(r.description.replace("ACH DEBIT ", ""))
            if not v: return "description not in alias table: verify the payee before proposing an alias"
            return f"alias approved for {v}: no open ledger payment to {v} of this amount within the window"
        return "no open ledger line of this amount within the window"
    for r in gl_open.itertuples():
        items.append(dict(month=month, side="ledger", date=r.date.date(), description=r.description, party=r.party, ref=r.doc_ref, amount=r.amount,
                          category=cat_gl(r), cleared_later=bool(pd.notna(r.match)), reason="not cleared by the bank through month end"))
    for r in bk_open.itertuples():
        items.append(dict(month=month, side="bank", date=r.date.date(), description=r.description, party="", ref=r.bank_txn_id, amount=r.amount,
                          category=cat_bk(r), cleared_later=bool(pd.notna(r.match)), reason=why_bk(r)))
    adj_bank = round(bank_bal + gl_open.amount.sum(), 2)
    adj_book = round(book_bal + bk_open.amount.sum(), 2)
    recs.append(dict(month=month, bank_balance=bank_bal, ledger_items_not_in_bank=round(gl_open.amount.sum(), 2),
                     adjusted_bank=adj_bank, book_balance=book_bal, bank_items_not_in_ledger=round(bk_open.amount.sum(), 2),
                     adjusted_book=adj_book, difference=round(adj_bank - adj_book, 2),
                     n_ledger_items=len(gl_open), n_bank_items=len(bk_open)))
pd.DataFrame(recs).to_csv(os.path.join(OUT, f"reconciliations_{VERSION}.csv"), index=False)
pd.DataFrame(items).to_csv(os.path.join(OUT, f"reconciling_items_{VERSION}.csv"), index=False)
bank.drop(columns=["cents"]).to_csv(os.path.join(OUT, f"bank_matched_{VERSION}.csv"), index=False)
cash.drop(columns=["gl_id", "cents"]).to_csv(os.path.join(OUT, f"ledger_matched_{VERSION}.csv"), index=False)
yr = bank[bank.date.dt.strftime("%Y-%m").isin(MONTHS)]
print(f"{VERSION}: Q bank lines {len(yr)}, matched {yr.match.notna().sum()} ({yr.match.notna().mean()*100:.1f}%)")
print(pd.DataFrame(recs).to_string(index=False))
