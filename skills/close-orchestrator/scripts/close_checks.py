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

# ---------------------------------------------------------------- T3 (capitalization)
# The threshold and its effective date come from the policy file itself, never from the code: an empty or unreadable
# policy stops T3. Quantity and unit cost come from what the record states; if either is missing the addition is
# NOT VERIFIED and becomes a question, never a fallback to the invoice amount. Useful life is not in the ledger:
# below the threshold an item is expensed whatever its life; at or above it, capitalization waits on the life.
def load_cap_policy(path):
    text = open(path, encoding="utf-8").read() if path else ""
    th = re.search(r"unit cost of \*{0,2}\$([\d,]+) or more", text)
    eff = re.search(r"Effective:\s*\*{0,2}([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if not th or not eff: raise ValueError(f"{path}: no threshold or effective date found; T3 cannot apply this policy")
    return dict(file=path.split("/")[-1], threshold=float(th.group(1).replace(",", "")), effective=pd.Timestamp(eff.group(1)),
                min_life_months=life_rule(text, path), per_unit="per unit" in text or "Individual items" in text)

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
def life_rule(text, path=""):
    """The useful-life condition, read from the policy: 'useful life over <n> year(s)' or '<n> months'. Any other wording
    is not supported and stops T3, rather than falling back to a fixed rule."""
    m = re.search(r"useful life (?:of )?(?:over|more than|exceeding) (\w+) (year|month)s?", text, re.I)
    if not m: raise ValueError(f"{path}: useful-life condition not in a supported form ('useful life over <n> years'); T3 cannot apply this policy")
    n = WORDS.get(m.group(1).lower()) or (int(m.group(1)) if m.group(1).isdigit() else None)
    if n is None: raise ValueError(f"{path}: useful-life condition '{m.group(0)}' not understood")
    return n * (12 if m.group(2).lower() == "year" else 1)

def policy_in_force(policies, date):
    live = [p for p in policies if p["effective"] <= pd.Timestamp(date)]
    if not live: raise ValueError(f"no capitalization policy in force on {pd.Timestamp(date).date()}")
    return max(live, key=lambda p: p["effective"])

NUM = r"(?:USD|US\$|\$)?\s*([\d,]+(?:\.\d+)?)"
def parse_units(description):
    """(quantity, unit_cost, how) from the wording of the record; None where the record does not say it."""
    d = str(description)
    m = re.search(r"(\d+)\s*x\s.*?" + NUM + r"\s*each", d, re.I)
    if m: return int(m.group(1)), float(m.group(2).replace(",", "")), "N x ... each"
    q = re.search(r"\b(?:quantity|qty)\.?\s*:?\s*(\d+)", d, re.I) or re.search(r"\b(\d+)\s*(?:units|pcs|pieces)\b", d, re.I)
    u = re.search(r"\bunit (?:cost|price)\s*:?\s*" + NUM, d, re.I) or re.search(NUM + r"\s*(?:each|per unit|/unit)", d, re.I) or re.search(r"@\s*" + NUM, d)
    qty = int(q.group(1)) if q else None; unit = float(u.group(1).replace(",", "")) if u else None
    return qty, unit, "quantity and unit cost stated" if qty and unit else ("unit cost stated, quantity not" if unit else ("quantity stated, unit cost not" if qty else "neither stated"))

def parse_life(description):
    m = re.search(r"useful life\s*(?:of\s*)?(\d+)\s*(month|year)s?", str(description), re.I)
    return None if not m else int(m.group(1)) * (12 if m.group(2).lower() == "year" else 1)

def capitalization_decision(qty, unit, total, policy, life_months=None):
    """Quantity and unit cost must both be stated and account for the whole amount posted: a unit price without a quantity
    (even one that divides the total) or with a remainder (freight, set-up) leaves the addition open until the purchase
    document explains it. The life condition is the policy's own."""
    if unit is None: return "NOT VERIFIED", "unit cost not stated in the record; ask for the purchase document or asset card"
    if qty is None: return "NOT VERIFIED", f"unit cost {unit:,.2f} but no quantity stated ({total / unit:,.2f} units implied): leave it open until the purchase document accounts for the full amount"
    if abs(qty * unit - total) > 0.005: return "NOT VERIFIED", f"{qty} x {unit:,.2f} = {qty * unit:,.2f} does not equal the amount posted {total:,.2f}: other costs or a different quantity, to explain from the purchase document"
    if unit < policy["threshold"]: return "EXPENSE", f"unit cost {unit:,.2f} below {policy['threshold']:,.0f} ({policy['file']})"
    need = policy.get("min_life_months", 12)
    if life_months is not None: return ("CAPITALIZE", f"unit cost {unit:,.2f} at or above {policy['threshold']:,.0f}, useful life {life_months} months, over the policy's {need}") if life_months > need else ("EXPENSE", f"useful life {life_months} months, not over the policy's {need} ({policy['file']})")
    return f"CAPITALIZE IF LIFE > {need} MONTHS", f"unit cost {unit:,.2f} at or above {policy['threshold']:,.0f}; useful life not in the record, to confirm against the policy's {need} months"

# ---------------------------------------------------------------- T1 credit memo: correction vs recovery
def credit_memo_correction(gl, ref, document_total):
    """The correction is required minus recorded, from the memo's own lines: it does not depend on any payment."""
    rec = gl[(gl.doc_ref == ref) & (gl.account == 2000) & (gl.source == "AP")]
    recorded = round(float(rec.credit.sum() - rec.debit.sum()), 2)          # + = posted as a liability (an invoice)
    required = round(-abs(float(document_total)), 2)                        # a credit memo reduces the liability
    return round(recorded - required, 2), recorded, required

def trace_payment(gl, ref, party):
    """Payments of this document followed through both legs of each payment journal. Returns paid, status, detail."""
    ap_leg = gl[(gl.account == 2000) & (gl.source == "AP_PAYMENT") & (gl.party == party) & (gl.doc_ref == ref)]
    cash = gl[(gl.account.isin([1000, 1020])) & (gl.source == "AP_PAYMENT") & (gl.party == party)]
    cash_ref = cash[cash.doc_ref == ref]
    paid, issues = 0.0, []
    for je, g in ap_leg.groupby("je_id"):
        c = cash[cash.je_id == je]
        if not len(c): issues.append(f"{je}: no cash leg"); continue
        if set(c.doc_ref.astype(str)) != {ref}: issues.append(f"{je}: cash leg reference {', '.join(sorted(set(c.doc_ref.astype(str))))} differs from {ref}")
        if cents(c.credit.sum() - c.debit.sum()) != cents(g.debit.sum() - g.credit.sum()): issues.append(f"{je}: legs differ in amount")
        paid += float(g.debit.sum() - g.credit.sum())
    for je in sorted(set(cash_ref.je_id) - set(ap_leg.je_id)): issues.append(f"{je}: cash leg for {ref} without the AP leg")
    status = "traced" if not issues else "EXCEPTION"
    return round(paid, 2), status, "; ".join(issues) if issues else (f"{len(set(ap_leg.je_id))} payment(s) traced on both legs" if len(ap_leg) else "no payment found")

def tb_matches_ledger(tb, gl, period):
    """The trial balance must carry the ledger: for every account and month up to the period, period activity = the
    ledger's debits less credits (opening lines excluded). An entry posted to the ledger but not to the trial balance,
    or the reverse, makes every figure downstream unreliable."""
    g = gl[gl.source != "OPENING"].assign(period=pd.to_datetime(gl.date).dt.strftime("%Y-%m"))
    g = g[g.period <= period].groupby(["period", "account"]).apply(lambda x: round(float(x.debit.sum() - x.credit.sum()), 2)).rename("ledger")
    t = tb[tb.period <= period].set_index(["period", "account"]).period_activity
    m = pd.concat([t, g], axis=1).fillna(0.0)
    bad = m[(m.period_activity.round(2) - m.ledger.round(2)).abs() > 0.005]
    return [f"trial balance does not carry the ledger: {len(bad)} account-months differ, first {bad.index[0][1]} in {bad.index[0][0]} "
            f"(trial balance {bad.period_activity.iloc[0]:+,.2f}, ledger {bad.ledger.iloc[0]:+,.2f})"] if len(bad) else []

def bank_tie(gl, bank, je_ids, party, days=5):
    """Each payment journal's cash leg found in the bank statement: the supplier's payment journals of that day are paid in
    one batch, so the bank debit (description naming the supplier, dated 0-5 days later) must equal the day's total. A
    reversal must show the money coming back. Returns (ok, detail)."""
    key = str(party).split()[0].upper(); b = bank.assign(date=pd.to_datetime(bank.date))
    cash = gl[(gl.account.isin([1000, 1020])) & gl.source.astype(str).str.startswith("AP_PAYMENT") & (gl.party == party)].copy()
    cash["date"] = pd.to_datetime(cash.date); cash["out"] = cash.credit - cash.debit
    miss, hits = [], []
    for je in je_ids:
        c = cash[cash.je_id == je]
        if not len(c): miss.append(f"{je}: no cash leg"); continue
        day_ = c.date.iloc[0]; batch = round(float(cash[(cash.date == day_) & (cash.out.round(2) * c.out.iloc[0] > 0)].out.sum()), 2)
        cand = b[b.description.astype(str).str.upper().str.contains(key) & ((b.date - day_).dt.days.between(0, days)) & (b.amount.round(2) == -batch)]
        if len(cand): hits.append(f"{je} in {cand.bank_txn_id.iloc[0]} ({batch:,.2f} batch)")
        else: miss.append(f"{je}: no bank {'debit' if batch > 0 else 'credit'} of {abs(batch):,.2f} for {key} within {days} days of {day_.date()}")
    return not miss, "; ".join(miss) if miss else "; ".join(hits)

def duplicate_recovery(gl, bank, twins, party, total):
    """Three separate conclusions for a duplicate invoice: the liability is recorded twice (always, from the register);
    each document's payment journals traced on both legs, with the NET amount linked to each document (instalments add up,
    reversals take away); and each payment found in the bank. A refund is requested only if every document is linked to
    payments that add up to its total and every payment is in the bank. Returns (refund, per-twin detail, message)."""
    rows, refund = [], True
    for t in twins:
        paid, st, det = trace_payment(gl, t, party)
        jes = sorted(set(gl[(gl.account == 2000) & gl.source.astype(str).str.startswith("AP_PAYMENT") & (gl.party == party) & (gl.doc_ref.astype(str) == t)].je_id))
        btie, bdet = bank_tie(gl, bank, jes, party) if jes else (False, "no payment journal")
        full = st == "traced" and cents(paid) == cents(total)
        refund &= full and btie
        rows.append(dict(document=t, net_linked=paid, trace=st, journals=";".join(jes), bank=bdet, paid_in_full=full and btie))
    if refund: msg = None
    elif all(r["trace"] == "traced" and r["net_linked"] > 0 for r in rows):
        off = [r for r in rows if cents(r["net_linked"]) != cents(total)]
        msg = (f"Both invoice records are linked to payment journals, but the amount linked to invoice {off[0]['document']} differs from the invoice total "
               f"(${off[0]['net_linked']:,.2f} against ${total:,.2f}). Reconcile the disbursements before requesting a refund.") if off else \
              "Both invoice records are linked to payments of the full amount, but not every payment is in the bank statement. Reconcile the disbursements before requesting a refund."
    else: msg = f"only {sum(1 for r in rows if r['trace'] == 'traced' and r['net_linked'] > 0)} of {len(rows)} documents could be linked to a payment. Reconcile the second disbursement before requesting a refund."
    return refund, rows, msg
