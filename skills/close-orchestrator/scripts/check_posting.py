"""check_posting.py - The post-posting comparison Marcus signs (Chapter 10, second pass).
Usage: python check_posting.py <proposals.csv> <decisions.csv> <posting_register.csv> [--period 2026-12] [--out comparison.csv]
It starts from the frozen list of proposals (the run's adjustments.csv), not from the decisions, so an entry that
disappears from both the decisions and the posting register is still on the list and still needs an answer.
proposals.csv:  id, debit, credit, amount, status, entity (blank = HSC-US), basis_rate (for a conditional FX entry)
decisions.csv:  entry, decision, decided_by, decided_on, reason, evidence, confirmed_rate
                decision is one of: approved, rejected, pending. Anything else makes the file invalid.
                approved and rejected both need decided_by and a valid decided_on; rejected needs a reason (spaces alone are
                no reason); a conditional proposal (F6) needs the evidence and the rate it confirms to be approved: a confirmed
                rate different from the rate the entry assumes means the entry must be recomputed before posting.
                pending is an open decision: it is listed, counted, and the exit code is not 0 while any remains.
posting_register.csv: je_id, entry, account, debit, credit, posted_by, posted_on, period, entity
                every line needs a journal ID, an entry, a person and a valid date; the lines of one journal and entry must
                agree on person, date, period and entity. The detail key is (je_id, entry): one journal can hold several entries.
Checks, entry by entry: one decision per proposal; nothing posted unless approved; each approved entry posted exactly
once, on its two accounts, for its amount, in the accounting period and entity of the proposal, not on a day before
the decision, by someone other than the approver. People are compared on a normalized name (case and spaces ignored);
the register records days, not times, so the order is proven to the day only. A posting with no proposal is an exception.
Then approved and posted totals. The file of decisions is a record of decisions, not their evidence: the bank
confirmation for F6 is inspected by Marcus; this script checks that it is referenced and what rate it states.
Exit 0 every line agrees and no decision is open; 2 exceptions or open items; 3 input invalid."""
import sys
from collections import defaultdict
import pandas as pd

ALLOWED = {"approved", "rejected", "pending"}
def cents(x): return int(round(float(x) * 100))
def acct(s): return int(str(s).split()[0])
def blank(x): return x is None or (isinstance(x, float) and pd.isna(x)) or str(x).strip() == ""
def person(x): return " ".join(str(x).split()).casefold()
def day(x):
    if blank(x): return None
    d = pd.to_datetime(str(x).strip(), format="%Y-%m-%d", errors="coerce")
    return None if pd.isna(d) else d
def num(x):
    try: return float(x) if not blank(x) else None
    except (TypeError, ValueError): return None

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
        miss = [c for c in ("je_id", "entry", "posted_by", "posted_on", "period", "entity") if c not in post or blank(r[c])]
        if miss: errs.append(f"posting register line {i + 2}: {', '.join(miss)} empty")
        elif day(r.posted_on) is None: errs.append(f"posting register line {i + 2}: posted_on '{r.posted_on}' is not a valid date")
    if not errs:
        for (je, e), g in post.groupby(["je_id", "entry"]):
            for c, f in (("posted_by", person), ("posted_on", str), ("period", str), ("entity", str)):
                if g[c].map(f).nunique() > 1: errs.append(f"{je} {e}: its lines disagree on {c}")
    return errs

def compare(prop, dec, post, period="2026-12"):
    errs = validate(prop, dec, post)
    if errs: return None, None, errs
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
            conditional = "conditional" in str(pr.status).lower()
            basis, confirmed = num(getattr(pr, "basis_rate", None)), num(d.get("confirmed_rate"))
            if dcs in ("approved", "rejected") and (blank(d.decided_by) or day(d.decided_on) is None):
                res = f"EXCEPTION: {dcs} without an identified decision maker and date" if not lines or dcs == "approved" else f"EXCEPTION: rejected entry posted ({', '.join(jes)})"
            elif dcs == "rejected" and blank(d.reason): res = "OPEN: rejection without a reason" if not lines else f"EXCEPTION: rejected entry posted ({', '.join(jes)})"
            elif dcs in ("rejected", "pending") and lines: res = f"EXCEPTION: {dcs} entry posted ({', '.join(jes)})"
            elif dcs == "rejected": res = "agrees: rejected, not posted"
            elif dcs == "pending": res = "OPEN: decision pending, not posted"
            elif conditional and blank(d.get("evidence")): res = "OPEN: conditional approval without the evidence the condition requires"
            elif conditional and basis is not None and confirmed is None: res = "OPEN: conditional approval without the rate the evidence confirms"
            elif conditional and basis is not None and abs(confirmed - basis) > 1e-9:
                res = f"EXCEPTION: the evidence confirms {confirmed}, the entry assumes {basis}: recompute the entry before posting"
            elif not lines: res = "EXCEPTION: approved entry not posted"
            else:
                dr, cr = defaultdict(int), defaultdict(int)
                for p in lines: dr[int(p.account)] += cents(p.debit); cr[int(p.account)] += cents(p.credit)
                when = min(day(p.posted_on) for p in lines); pers = {str(p.period) for p in lines}; ents = {str(p.entity) for p in lines}
                if len(jes) > 1: res = f"EXCEPTION: posted {len(jes)} times ({', '.join(jes)})"
                elif {k: v for k, v in dr.items() if v} != {acct(pr.debit): cents(pr.amount)} or {k: v for k, v in cr.items() if v} != {acct(pr.credit): cents(pr.amount)}:
                    res = "EXCEPTION: posted accounts or amounts differ from the approved entry"
                elif pers != {period}: res = f"EXCEPTION: posted to period {', '.join(sorted(pers))}, the entry belongs to {period}"
                elif ents != {entity}: res = f"EXCEPTION: posted to entity {', '.join(sorted(ents))}, the proposal is for {entity}"
                elif when < day(d.decided_on): res = f"EXCEPTION: posted on {when.date()}, before the decision of {day(d.decided_on).date()}"
                elif any(person(p.posted_by) == person(d.decided_by) for p in lines): res = "EXCEPTION: posted by the approver"
                else: res = "agrees"
        rows.append(dict(entry=pr.id, decision=dcs, amount=pr.amount, posted_je=";".join(jes), posted_by=";".join(sorted({str(p.posted_by) for p in lines})), result=res))
    for e, lines in by_entry.items():
        rows.append(dict(entry=e, decision="none", amount=None, posted_je=";".join(sorted({p.je_id for p in lines})), posted_by="", result="EXCEPTION: posting with no proposal"))
    out = pd.DataFrame(rows)
    dd = dec.assign(decision=dec.decision.astype(str).str.strip())
    approved_ids = set(dd[dd.decision == "approved"].entry); rejected_ids = set(dd[dd.decision == "rejected"].entry)
    totals = dict(proposals=len(prop), proposed=round(float(prop.amount.sum()), 2), rejected=round(float(prop[prop.id.isin(rejected_ids)].amount.sum()), 2),
                  approved=round(float(prop[prop.id.isin(approved_ids)].amount.sum()), 2), posted=round(sum(cents(p.debit) for p in post.itertuples()) / 100, 2),
                  open_decisions=int(out.result.str.startswith("OPEN").sum()))
    totals["approved_minus_posted"] = round(totals["approved"] - totals["posted"], 2)
    if cents(totals["approved_minus_posted"]) != 0:
        out = pd.concat([out, pd.DataFrame([dict(entry="TOTAL", decision="", amount=totals["approved_minus_posted"], posted_je="", posted_by="",
                                                 result="EXCEPTION: approved and posted totals differ")])], ignore_index=True)
    return out, totals, []

if __name__ == "__main__":
    a = [x for i, x in enumerate(sys.argv[1:], 1) if not x.startswith("--") and sys.argv[i - 1] not in ("--period", "--out")]
    period = sys.argv[sys.argv.index("--period") + 1] if "--period" in sys.argv else "2026-12"
    prop, dec, post = pd.read_csv(a[0]), pd.read_csv(a[1]), pd.read_csv(a[2])
    out, totals, errs = compare(prop, dec, post, period)
    if errs: print("INPUT INVALID\n- " + "\n- ".join(errs)); sys.exit(3)
    if "--out" in sys.argv: out.to_csv(sys.argv[sys.argv.index("--out") + 1], index=False)
    print(out.to_string(index=False)); print(totals)
    if totals["open_decisions"]: print(f"{totals['open_decisions']} decision(s) open: not ready to sign")
    sys.exit(0 if out.result.str.startswith("agrees").all() else 2)
