"""check_posting.py - The post-posting comparison Marcus signs (Chapter 10, second pass).
Usage: python check_posting.py <proposals.csv> <decisions.csv> <posting_register.csv> [--period 2026-12] [--out comparison.csv]
       [--ledger gl_2026.csv]
It starts from the frozen list of proposals (the run's adjustments.csv), not from the decisions, so an entry that
disappears from both the decisions and the posting register is still on the list and still needs an answer.
proposals.csv:  id, debit, credit, amount, status, entity (blank = HSC-US); an FX remeasurement (recognized by its schema: a GBP
                currency, a linked ledger line or the GBP cash account 1020, never by the word in its status) also carries
                link_line (a positive whole number), link_direction (payment or receipt), link_amount_local, booked_rate
                and basis_rate. Its direction is derived, never copied: for a payment booked at more dollars than the
                pounds are worth at the basis rate, cash was credited too much, so the entry debits 1020 and credits 7100;
                the reverse when it was booked at fewer. A proposal with the two accounts the other way round is refused
                even if the register repeats it. With --ledger, link_line must be the GBP cash line it claims to be (account
                1020, currency GBP, not an opening or remeasurement line, same entity, pounds, booked rate, the dollars on the
                payment's side only and equal to pounds x booked rate to the cent, dated on or before the end of the period
                being closed; the account is read as written, so 1020.9 or an empty account is refused, and each mismatch is
                named). A currency stated in the proposal must be GBP. The date tested is the original payment's: the day a
                correction is posted is a different fact, tested against the decision. Without it
                this script can't tell line 7842 from line 1: the identity of the line was verified upstream, by T2 and
                R2 on the run that wrote adjustments.csv, and the comparison says that it was not checked here.
decisions.csv:  entry, decision, decided_by, decided_on, reason, evidence, confirmed_rate
                decision is one of: approved, rejected, pending. Anything else makes the file invalid.
                approved and rejected both need decided_by and a valid decided_on; rejected needs a reason (spaces alone are
                no reason); a decision dated on or before the period's last day is an exception (the close that proposed it
                ran after the period end). An FX remeasurement needs the evidence and the rate it confirms to be approved,
                and is recomputed: amount = |pounds x booked rate - pounds x confirmed rate|, each rounded to the cent. A
                proposal whose own amount doesn't follow from its rates, a confirmation different from the rate it assumes,
                or a confirmation of the booked rate itself (no correction due: the proposal should be rejected) is an
                exception. Missing proof leaves the entry open; if it is already posted, it is an exception.
                pending is an open decision: it is listed, counted, and the exit code is not 0 while any remains.
posting_register.csv: je_id, entry, account, debit, credit, posted_by, posted_on, period, entity
                every line needs a journal ID, an entry, an account code of exactly four digits (1020.9 is refused, not read
                as 1020), a person and a valid date. A journal ID is one journal header: all its lines, whatever entries it
                holds, agree on person, date, period and entity. One journal can hold several entries of the same entity;
                the detail key is (je_id, entry).
Checks, entry by entry: one decision per proposal; nothing posted unless approved; each approved entry posted exactly
once, as the two lines the lab's entries have (one debit line and one credit line, each with one finite positive amount
on one side), on its two accounts, for its amount, in the accounting period and entity of the proposal, not on a day before
the decision, by someone other than the approver. People are compared on a normalized name (case and spaces ignored).
The sample compares names: a role label can make the same person look like two different users ("Marcus Webb" and
"Marcus Webb (controller)"), so a posting whose poster and approver differ only by a label in parentheses is an exception for a
person to resolve: the names are never treated as the same person on that basis, and never as two; in a live process compare verified user IDs and keep job titles in a
separate field. A confirmed rate is compared through the amount it gives, to the cent: 1.352 and 1.35200001 are the same entry.
The comparison is by line for the lab's two-line entries: a journal with further lines for the same entry (a duplicate and
its reversal, a split, lines that offset on another account) is an exception for a person even when its totals by account
agree, and a negative or two-sided amount is invalid input. Another organization may allow splits and reversals in one
journal: then compare totals by account, and review those lines separately;
the register records days, not times, so the order is proven to the day only, and the proposals carry no date of
their own, so a decision is tested against the period end, not against the day the run proposed it. A posting with no proposal is an exception.
Then approved (complete approvals only: one still missing its evidence or rate is open) and posted totals. The file of decisions is a record of decisions, not their evidence: the bank
confirmation for F6 is inspected by Marcus; this script checks that it is referenced and what rate it states.
Exit 0 every line agrees and no decision is open; 2 exceptions or open items; 3 input invalid."""
import math, re, sys
from collections import defaultdict
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

ALLOWED = {"approved", "rejected", "pending"}
def cents(x): return int(round(float(x) * 100))
def acct(s): return int(str(s).split()[0])
def blank(x): return x is None or (isinstance(x, float) and pd.isna(x)) or str(x).strip() == ""
def person(x): return " ".join(str(x).split()).casefold()
def bare(x): return person(re.sub(r"\([^)]*\)", " ", str(x)))   # the name without a label in parentheses: used to flag, never to equate
def day(x):
    if blank(x): return None
    d = pd.to_datetime(str(x).strip(), format="%Y-%m-%d", errors="coerce")
    return None if pd.isna(d) else d
def num(x):
    try: return float(x) if not blank(x) else None
    except (TypeError, ValueError): return None
def rate(x):   # a usable rate or pounds amount: positive and finite, otherwise None
    v = num(x); return v if v is not None and math.isfinite(v) and v > 0 else None
def code(x):   # an account code exactly as written: four digits (an integer-valued number from a numeric column is the same code)
    if isinstance(x, float): return int(x) if math.isfinite(x) and x.is_integer() and 1000 <= x <= 9999 else None
    s = str(x).strip(); return int(s) if re.fullmatch(r"\d{4}", s) else None
def fx_amount(local, booked, other): return abs(round(local * booked, 2) - round(local * other, 2))
def fx_signed(local, booked, other, direction):   # dollars to add to cash (+: debit 1020, credit 7100; -: debit 7100, credit 1020)
    return (1 if direction == "payment" else -1) * (round(local * booked, 2) - round(local * other, 2))
def whole(x):   # a line ID: a positive whole number, finite
    v = num(x); return int(v) if v is not None and math.isfinite(v) and v >= 1 and float(v).is_integer() else None
def is_fx(pr):   # by schema, not by the status word
    return (str(getattr(pr, "currency", "") or "").strip().upper() == "GBP" or not blank(getattr(pr, "link_line", None))
            or 1020 in (acct(pr.debit), acct(pr.credit)))
def fx_schema(pr, gl=None, period_end=None):
    """The FX proposal's own fields, or what is missing or inconsistent in them."""
    drc = str(getattr(pr, "link_direction", "") or "").strip().lower()
    f = dict(line=whole(getattr(pr, "link_line", None)), local=rate(getattr(pr, "link_amount_local", None)), direction=drc if drc in ("payment", "receipt") else None,
             booked=rate(getattr(pr, "booked_rate", None)), basis=rate(getattr(pr, "basis_rate", None)))
    miss = [k for k, v in (("link_line (a positive whole number)", f["line"]), ("link_direction (payment or receipt)", f["direction"]), ("link_amount_local", f["local"]),
                           ("booked_rate", f["booked"]), ("basis_rate", f["basis"])) if v is None]
    if miss: return f, miss
    cur = str(getattr(pr, "currency", "") or "").strip().upper()
    if cur not in ("", "NAN", "GBP"): miss.append(f"currency (the proposal states {cur}; a remeasurement of the GBP cash account is in GBP)")
    if cents(fx_amount(f["local"], f["booked"], f["basis"])) != cents(pr.amount):
        miss.append(f"amount ({pr.amount:,.2f} does not follow from its rates: {fx_amount(f['local'], f['booked'], f['basis']):,.2f})")
    want = (1020, 7100) if fx_signed(f["local"], f["booked"], f["basis"], f["direction"]) > 0 else (7100, 1020)
    if (acct(pr.debit), acct(pr.credit)) != want:
        miss.append(f"direction (a {f['direction']} booked at {f['booked']} and corrected to {f['basis']} debits {want[0]} and credits {want[1]}; the proposal debits {acct(pr.debit)} and credits {acct(pr.credit)})")
    if gl is not None:
        o = gl[gl.line_id == f["line"]]
        if len(o) != 1: miss.append(f"link_line {f['line']} is not one line of the ledger")
        else:
            o = o.iloc[0]; entity = "HSC-US" if blank(getattr(pr, "entity", None)) else pr.entity
            active, other = (o.credit, o.debit) if f["direction"] == "payment" else (o.debit, o.credit)   # a payment credits cash, a receipt debits it
            side = "credit" if f["direction"] == "payment" else "debit"; when = day(str(o.date)[:10]) if "date" in o.index else None
            # each fact about the ledger line is tested on the value as written, and each failure is named: an account of 1020.9
            # is not 1020, an empty account is a missing account, and the payment being corrected can't be dated after the period
            why = [w for w, bad in [
                (f"account '{'' if blank(o.account) else o.account}' is {'missing' if blank(o.account) else 'not the GBP cash account 1020'}", code(o.account) != 1020),
                (f"source {o.source} is not a bank movement", str(o.source) in ("OPENING", "CLOSE_ADJ", "FX_REMEASURE")),
                (f"entity {o.entity}, the proposal is for {entity}", str(o.entity) != str(entity)),
                (f"currency {o.currency}, not GBP", str(o.currency).strip().upper() != "GBP"),
                (f"pounds {o.amount_local}, the proposal says {f['local']}", num(o.amount_local) is None or cents(o.amount_local) != cents(f["local"])),
                (f"booked rate {o.fx_rate}, the proposal says {f['booked']}", rate(o.fx_rate) is None or abs(float(o.fx_rate) - f["booked"]) >= 1e-9),
                (f"debit {o.debit} credit {o.credit}: a {f['direction']} has {round(f['local'] * f['booked'], 2):,.2f} (pounds x booked rate) on the {side} side only",
                 num(active) is None or num(other) is None or not float(active) > 0 or cents(other) != 0 or cents(active) != cents(round(f["local"] * f["booked"], 2))),
                (f"date '{o.date if 'date' in o.index else ''}' is {'not a date' if when is None else 'after ' + (str(period_end.date()) if period_end is not None else '') + ', the end of the period being closed'}",
                 when is None or (period_end is not None and when > period_end))] if bad]
            if why: miss.append(f"link_line {f['line']} is not the GBP cash line the proposal describes ({'; '.join(why)})")
    return f, miss

def validate(prop, dec, post):
    errs = []
    if prop.id.duplicated().any(): errs.append(f"proposals listed twice: {sorted(prop[prop.id.duplicated()].id)}")
    d = dec.copy(); d["decision"] = d.decision.map(lambda x: "" if blank(x) else str(x).strip())
    for r in d[~d.decision.isin(ALLOWED)].itertuples(): errs.append(f"{r.entry}: decision '{r.decision}' is not one of {sorted(ALLOWED)}")
    for i, r in d.iterrows():
        if "decided_on" in d and not blank(r.decided_on) and day(r.decided_on) is None: errs.append(f"{r.entry}: decided_on '{r.decided_on}' is not a valid date (YYYY-MM-DD)")
    dup = d[d.entry.duplicated(keep=False)]
    if len(dup): errs.append(f"more than one decision for {sorted(set(dup.entry))}")
    unknown = sorted(set(d.entry) - set(prop.id))
    if unknown: errs.append(f"decisions for entries that are not proposals: {unknown}")
    for i, r in post.iterrows():   # every posting line identified; the row number is the line of the file
        miss = [c for c in ("je_id", "entry", "account", "posted_by", "posted_on", "period", "entity") if c not in post or blank(r[c])]
        if miss: errs.append(f"posting register line {i + 2}: {', '.join(miss)} empty")
        elif day(r.posted_on) is None: errs.append(f"posting register line {i + 2}: posted_on '{r.posted_on}' is not a valid date")
        elif code(r.account) is None: errs.append(f"posting register line {i + 2}: account '{r.account}' is not a four-digit account code")
        else:   # one amount per line, finite and positive, on one side: a reversal is its own line on the other side, never a negative amount
            dv, cv = num(r.debit) if "debit" in post else None, num(r.credit) if "credit" in post else None
            if dv is None or cv is None or not (math.isfinite(dv) and math.isfinite(cv)): errs.append(f"posting register line {i + 2}: debit '{r.get('debit', '')}' and credit '{r.get('credit', '')}' must both be numbers (0 for the side not used)")
            elif dv < 0 or cv < 0: errs.append(f"posting register line {i + 2}: negative amount ({dv if dv < 0 else cv:,.2f}); a reversal is posted as its own line on the other side")
            elif (dv > 0) == (cv > 0): errs.append(f"posting register line {i + 2}: a line has an amount on one side only (debit {dv:,.2f}, credit {cv:,.2f})")
    for r in prop.itertuples():
        for side in ("debit", "credit"):
            if code(str(getattr(r, side)).split()[0] if not blank(getattr(r, side)) else "") is None: errs.append(f"proposal {r.id}: {side} account '{getattr(r, side)}' has no four-digit code")
    if not errs:
        for je, g in post.groupby("je_id"):   # one journal header: every line, whatever entry, agrees
            for c, f in (("posted_by", person), ("posted_on", str), ("period", str), ("entity", str)):
                if g[c].map(f).nunique() > 1: errs.append(f"{je}: its lines disagree on {c}" + (f" (entries {', '.join(sorted(set(g.entry.astype(str))))})" if g.entry.nunique() > 1 else ""))
    return errs

def compare(prop, dec, post, period="2026-12", gl=None):
    errs = validate(prop, dec, post)
    if errs: return None, None, errs
    PERIOD_END = pd.Period(period, "M").end_time.normalize()
    rows, by_entry = [], defaultdict(list)
    for p in post.itertuples(): by_entry[str(p.entry)].append(p)
    D = dec.set_index("entry")
    for pr in prop.itertuples():
        lines = by_entry.pop(str(pr.id), []); jes = sorted({p.je_id for p in lines})
        entity = "HSC-US" if blank(getattr(pr, "entity", None)) else pr.entity
        if pr.id not in D.index:
            res = "OPEN: no decision recorded for this proposal" + (f"; posted ({', '.join(jes)})" if lines else ""); dcs = ""
        else:
            d = D.loc[pr.id]; dcs = str(d.decision).strip()
            fx = is_fx(pr); f, miss = fx_schema(pr, gl, PERIOD_END) if fx else ({}, [])
            conditional = fx or "conditional" in str(pr.status).lower()
            confirmed = rate(d.get("confirmed_rate"))
            posted_txt = f" ({', '.join(jes)})" if lines else ""
            def gap(msg): return f"EXCEPTION: {msg}, and already posted{posted_txt}" if lines else f"OPEN: {msg}"
            if dcs in ("approved", "rejected") and (blank(d.decided_by) or day(d.decided_on) is None):
                res = f"EXCEPTION: {dcs} without an identified decision maker and date" if not lines or dcs == "approved" else f"EXCEPTION: rejected entry posted ({', '.join(jes)})"
            elif dcs in ("approved", "rejected") and day(d.decided_on) <= PERIOD_END:
                res = f"EXCEPTION: decided on {day(d.decided_on).date()}, on or before the end of the period {period} the close belongs to"
            elif dcs == "rejected" and blank(d.reason): res = "OPEN: rejection without a reason" if not lines else f"EXCEPTION: rejected entry posted ({', '.join(jes)})"
            elif dcs in ("rejected", "pending") and lines: res = f"EXCEPTION: {dcs} entry posted ({', '.join(jes)})"
            elif dcs == "rejected": res = "agrees: rejected, not posted"
            elif dcs == "pending": res = "OPEN: decision pending, not posted"
            elif fx and miss: res = gap(f"FX remeasurement without a complete proposal: {', '.join(miss)}")
            elif conditional and blank(d.get("evidence")): res = gap("conditional approval without the evidence the condition requires")
            elif conditional and confirmed is None: res = gap("conditional approval without a valid rate (positive, finite) confirmed by the evidence")
            elif fx and cents(fx_amount(f["local"], f["booked"], confirmed)) == 0:
                res = f"EXCEPTION: the evidence confirms the booked rate {confirmed}: no correction is due; reject the proposal instead of approving it"
            elif fx and cents(fx_signed(f["local"], f["booked"], confirmed, f["direction"])) != cents(fx_signed(f["local"], f["booked"], f["basis"], f["direction"])):
                res = (f"EXCEPTION: the evidence confirms {confirmed}, the entry assumes {f['basis']}: recompute the entry before posting "
                       f"(${fx_amount(f['local'], f['booked'], confirmed):,.2f} at the confirmed rate, ${pr.amount:,.2f} proposed)")
            elif not fx and conditional and num(getattr(pr, "basis_rate", None)) is not None and abs(confirmed - num(pr.basis_rate)) > 1e-9:
                res = f"EXCEPTION: the evidence confirms {confirmed}, the entry assumes {num(pr.basis_rate)}: recompute the entry before posting"
            elif not lines: res = "EXCEPTION: approved entry not posted"
            else:
                dr, cr = defaultdict(int), defaultdict(int)
                for p in lines: dr[code(p.account)] += cents(p.debit); cr[code(p.account)] += cents(p.credit)
                when = min(day(p.posted_on) for p in lines); pers = {str(p.period) for p in lines}; ents = {str(p.entity) for p in lines}
                shape = sorted((code(p.account), "debit" if float(p.debit) > 0 else "credit", cents(p.debit) + cents(p.credit)) for p in lines)
                if len(jes) > 1: res = f"EXCEPTION: posted {len(jes)} times ({', '.join(jes)})"
                elif {k: v for k, v in dr.items() if v} != {acct(pr.debit): cents(pr.amount)} or {k: v for k, v in cr.items() if v} != {acct(pr.credit): cents(pr.amount)}:
                    res = "EXCEPTION: posted accounts or amounts differ from the approved entry"
                elif shape != sorted([(acct(pr.debit), "debit", cents(pr.amount)), (acct(pr.credit), "credit", cents(pr.amount))]):
                    # the totals by account agree, but the journal holds more than the entry's two lines (a duplicate with its reversal, a split,
                    # lines that offset on another account): the lab's entry is two lines, and anything else is a person's to review
                    res = (f"EXCEPTION: posted with {len(lines)} lines in {', '.join(jes)} where the approved entry has two (one debit, one credit); the totals by account agree, "
                           "so review the reversals, splits or offsetting lines before concluding that the entry was posted only once")
                elif pers != {period}: res = f"EXCEPTION: posted to period {', '.join(sorted(pers))}, the entry belongs to {period}"
                elif ents != {entity}: res = f"EXCEPTION: posted to entity {', '.join(sorted(ents))}, the proposal is for {entity}"
                elif when < day(d.decided_on): res = f"EXCEPTION: posted on {when.date()}, before the decision of {day(d.decided_on).date()}"
                elif any(person(p.posted_by) == person(d.decided_by) for p in lines): res = "EXCEPTION: posted by the approver"
                elif any(bare(p.posted_by) == bare(d.decided_by) for p in lines):
                    res = (f"EXCEPTION: posted, and poster and approver differ only by a label in parentheses ('{sorted({str(p.posted_by) for p in lines})[0]}' / '{d.decided_by}'): "
                           "the names can't show whether they are one person; compare their user IDs")
                else: res = "agrees" + ("; the linked ledger line was not checked here (no --ledger): verified upstream by T2 and R2" if fx and gl is None else "")
        rows.append(dict(entry=pr.id, decision=dcs, amount=pr.amount, posted_je=";".join(jes), posted_by=";".join(sorted({str(p.posted_by) for p in lines})), result=res))
    for e, lines in by_entry.items():
        rows.append(dict(entry=e, decision="none", amount=None, posted_je=";".join(sorted({p.je_id for p in lines})), posted_by="", result="EXCEPTION: posting with no proposal"))
    out = pd.DataFrame(rows)
    dd = dec.assign(decision=dec.decision.astype(str).str.strip())
    # an approval still missing what it requires (evidence, rate, a complete proposal) is open, not approved: it isn't in the approved total
    open_ids = set(out[out.result.str.startswith("OPEN")].entry)
    approved_ids = set(dd[dd.decision == "approved"].entry) - open_ids; rejected_ids = set(dd[dd.decision == "rejected"].entry)
    totals = dict(proposals=len(prop), proposed=round(float(prop.amount.sum()), 2), rejected=round(float(prop[prop.id.isin(rejected_ids)].amount.sum()), 2),
                  approved=round(float(prop[prop.id.isin(approved_ids)].amount.sum()), 2), posted=round(sum(cents(p.debit) for p in post.itertuples()) / 100, 2),
                  open_decisions=int(out.result.str.startswith("OPEN").sum()))
    totals["approved_minus_posted"] = round(totals["approved"] - totals["posted"], 2)
    if cents(totals["approved_minus_posted"]) != 0:
        out = pd.concat([out, pd.DataFrame([dict(entry="TOTAL", decision="", amount=totals["approved_minus_posted"], posted_je="", posted_by="",
                                                 result="EXCEPTION: approved and posted totals differ")])], ignore_index=True)
    return out, totals, []

if __name__ == "__main__":
    a = [x for i, x in enumerate(sys.argv[1:], 1) if not x.startswith("--") and sys.argv[i - 1] not in ("--period", "--out", "--ledger")]
    gl = sf.table(sys.argv[sys.argv.index("--ledger") + 1]) if "--ledger" in sys.argv else None
    period = sys.argv[sys.argv.index("--period") + 1] if "--period" in sys.argv else "2026-12"
    prop, dec, post = sf.table(a[0]), sf.table(a[1]), sf.table(a[2])
    out, totals, errs = compare(prop, dec, post, period, gl)
    if errs: print("INPUT INVALID\n- " + "\n- ".join(errs)); sys.exit(3)
    if "--out" in sys.argv: out.to_csv(sys.argv[sys.argv.index("--out") + 1], index=False)
    print(out.to_string(index=False)); print(totals)
    if totals["open_decisions"]: print(f"{totals['open_decisions']} decision(s) open: not ready to sign")
    sys.exit(0 if out.result.str.startswith("agrees").all() else 2)
