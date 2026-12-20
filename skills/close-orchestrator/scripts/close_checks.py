"""close_checks.py - The deterministic checks the Close Orchestrator runs on T1 and T5 (Chapter 10).

T1 cut-off decision (cutoff_decision): an accrual follows the service period on the document or in the receiving
record, never the invoice date or the arrival date. A document not found in the register, or an amount that differs,
opens an exception first; only a proven case gets a proposed entry, and no case inherits the sample entry.

T5 application (validate_tb, apply_adjustments, verify_application): three separate checks.
  1. The trial balance copy is usable: one row per period and account, balances roll forward, the period balances.
  2. Every adjustment line lands on exactly one existing account row; a missing or duplicated account blocks T5.
  3. After applying: debits = credits rebuilt from the ledger lines actually written, entry by entry; the change on each
     account of the trial balance equals the change the approved list implies; the adjusted trial balance still balances.
     A counter-entry moved to a valid but wrong account stays in balance and still fails test 3."""
import re
from collections import defaultdict
import pandas as pd

def cents(x): return int(round(float(x) * 100))

# ---------------------------------------------------------------- T1
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}

def service_period(text):
    """Reads 'Services rendered December 1-28, 2026' or 'Service period: January 4-29, 2027' -> (start, end) or None."""
    m = re.search(r"[Ss]ervice(?:s rendered| period:?)\s+([A-Z][a-z]+)\s+(\d{1,2})\s*[-\u2013]\s*(\d{1,2}),\s*(\d{4})", text or "")
    if not m or m.group(1).lower() not in MONTHS: return None
    mo, y = MONTHS[m.group(1).lower()], int(m.group(4))
    return pd.Timestamp(y, mo, int(m.group(2))), pd.Timestamp(y, mo, int(m.group(3)))

def cutoff_decision(doc, period_end):
    """doc: register_status, document_total, register_amount, doc_type, service (tuple or None).
    Returns (decision, reason). decision: NONE, ACCRUE, NO ACCRUAL, CORRECT SIGN, EXCEPTION."""
    st = doc["register_status"]; pe = pd.Timestamp(period_end)
    if st == "matched": return "NONE", "in the register at the same amount"
    if st == "NOT IN REGISTER":
        sv = doc.get("service")
        if not sv: return "EXCEPTION", "not in the register and no service period on the document: obtain the receiving record before any accrual"
        start, end = sv
        if end <= pe: return "ACCRUE", f"services {start.date()} to {end.date()}, received in the period, not in the register"
        if start > pe: return "NO ACCRUAL", f"services {start.date()} to {end.date()} fall after the period: not a liability at {pe.date()}"
        return "EXCEPTION", "service period spans the period end: split by the receiving record"
    if st == "AMOUNT DIFFERS":
        reg, tot = doc.get("register_amount"), doc["document_total"]
        if doc.get("doc_type") == "credit_memo" and reg is not None and cents(reg) == -cents(tot):
            return "CORRECT SIGN", "credit memo posted as an invoice: same amount, opposite sign"
        return "EXCEPTION", "amount differs from the register for a reason not proven (tax, freight, partial invoice): investigate before any entry"
    return "EXCEPTION", f"register status '{st}': resolve before any entry"

# ---------------------------------------------------------------- T5
def acct(side): return int(str(side).split()[0])

def validate_tb(tb, period, prior):
    """Errors that make the trial balance copy unusable for T5."""
    err = []
    dup = tb[tb.duplicated(["period", "account"], keep=False)]
    if len(dup): err.append(f"duplicate period/account rows: {sorted(set(zip(dup.period, dup.account)))}")
    cur = tb[tb.period == period]
    if not len(cur): err.append(f"no rows for {period}"); return err
    if cents(cur.period_activity.sum()) != 0: err.append(f"{period} activity does not balance: {cur.period_activity.sum():,.2f}")
    if cents(cur.ending_balance.sum()) != 0: err.append(f"{period} ending balances do not balance: {cur.ending_balance.sum():,.2f}")
    if prior is not None and not tb[tb.period == prior].empty and not dup.size:
        p = tb[tb.period == prior].set_index("account").ending_balance
        c = cur.set_index("account")
        roll = [a for a in c.index if cents(p.get(a, 0.0) + c.loc[a, "period_activity"]) != cents(c.loc[a, "ending_balance"])]
        if roll: err.append(f"opening balances do not roll forward from {prior} on accounts {roll}")
        gone = sorted(set(p.index) - set(c.index))
        if gone: err.append(f"accounts in {prior} missing from {period}: {gone}")
    return err

def apply_adjustments(tb, adjustments, period):
    """Applies each line to exactly one row. Returns (adjusted copy, errors); any error means nothing may be used."""
    out, err = tb.copy(), []
    for a in adjustments:
        for side, sign in (("debit", 1), ("credit", -1)):
            m = (out.period == period) & (out.account == acct(a[side]))
            if m.sum() != 1:
                err.append(f"{a['id']}: account {acct(a[side])} has {int(m.sum())} rows in {period} (needs exactly 1)"); continue
            out.loc[m, "period_activity"] += sign * a["amount"]; out.loc[m, "ending_balance"] += sign * a["amount"]
    return out, err

def verify_application(tb, adj_tb, adjustments, gl_rows, period):
    """Independent of apply_adjustments: rebuilds what should have changed and compares."""
    err = []
    per_entry = defaultdict(lambda: [0, 0]); per_acct_written = defaultdict(int)
    for r in gl_rows:
        per_entry[r["je_id"]][0] += cents(r["debit"]); per_entry[r["je_id"]][1] += cents(r["credit"])
        per_acct_written[int(r["account"])] += cents(r["debit"]) - cents(r["credit"])
    for je, (d, c) in per_entry.items():
        if d != c: err.append(f"{je}: written debits {d/100:,.2f} vs credits {c/100:,.2f}")
    expected = defaultdict(int)
    for a in adjustments:
        expected[acct(a["debit"])] += cents(a["amount"]); expected[acct(a["credit"])] -= cents(a["amount"])
        if f"ADJ-{a['id']}" not in per_entry: err.append(f"{a['id']}: no ledger lines written")
    expected = {k: v for k, v in expected.items() if v}
    written = {k: v for k, v in per_acct_written.items() if v}
    b = tb[tb.period == period].groupby("account").period_activity.sum(); n = adj_tb[adj_tb.period == period].groupby("account").period_activity.sum()
    delta = {a: cents(n.get(a, 0.0)) - cents(b.get(a, 0.0)) for a in set(b.index) | set(n.index)}
    delta = {k: v for k, v in delta.items() if v}
    if delta != expected: err.append(f"trial balance change by account {fmt(delta)} differs from the approved list {fmt(expected)}")
    if written != expected: err.append(f"ledger lines written by account {fmt(written)} differ from the approved list {fmt(expected)}")
    cur = adj_tb[adj_tb.period == period]
    if cents(cur.period_activity.sum()) != 0 or cents(cur.ending_balance.sum()) != 0:
        err.append("adjusted trial balance does not balance")
    return err

def fmt(d): return "{" + ", ".join(f"{k}: {v/100:+,.2f}" for k, v in sorted(d.items())) + "}"
