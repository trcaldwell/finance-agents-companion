"""check_posting.py - The post-posting comparison Marcus signs (Chapter 10, second pass).
Usage: python check_posting.py <proposals.csv> <decisions.csv> <posting_register.csv> [--period 2026-12] [--out comparison.csv]
It starts from the frozen list of proposals (the run's adjustments.csv), not from the decisions, so an entry that
disappears from both the decisions and the posting register is still on the list and still needs an answer.
proposals.csv:  id, debit, credit, amount, status, entity (blank = HSC-US)
decisions.csv:  entry, decision, decided_by, decided_on, reason, evidence
                decision is one of: approved, rejected, pending. Anything else makes the file invalid.
                approved needs decided_by and decided_on; rejected needs a reason; a proposal whose status is conditional
                (F6: bank confirmation) needs evidence to be approved, or it stays open.
posting_register.csv: je_id, entry, account, debit, credit, posted_by, posted_on, period, entity
                one journal can hold several entries: the detail key is (je_id, entry).
Checks, entry by entry: one decision per proposal; nothing posted unless approved; each approved entry posted exactly
once, on its two accounts, for its amount, in the accounting period and entity of the proposal, on or after the decision,
by someone other than the approver; a posting with no proposal is an exception. Then approved and posted totals.
posted_on is when the entry was keyed; period is the accounting period it belongs to: a January posting for December
is right if the period says December. The file of decisions is a record of decisions, not their evidence: the bank
confirmation for F6 is inspected by Marcus, and this script only checks that it is referenced.
Exit 0 every line agrees; 2 exceptions or open items; 3 input invalid."""
import sys
from collections import defaultdict
import pandas as pd

ALLOWED = {"approved", "rejected", "pending"}
def cents(x): return int(round(float(x) * 100))
def acct(s): return int(str(s).split()[0])
def blank(x): return x is None or (isinstance(x, float) and pd.isna(x)) or str(x).strip() == ""

def validate(prop, dec):
    errs = []
    if prop.id.duplicated().any(): errs.append(f"proposals listed twice: {sorted(prop[prop.id.duplicated()].id)}")
    d = dec.copy(); d["decision"] = d.decision.map(lambda x: "" if blank(x) else str(x).strip())
    for r in d[~d.decision.isin(ALLOWED)].itertuples(): errs.append(f"{r.entry}: decision '{r.decision}' is not one of {sorted(ALLOWED)}")
    dup = d[d.entry.duplicated(keep=False)]
    if len(dup): errs.append(f"more than one decision for {sorted(set(dup.entry))}")
    unknown = sorted(set(d.entry) - set(prop.id))
    if unknown: errs.append(f"decisions for entries that are not proposals: {unknown}")
    return errs

def compare(prop, dec, post, period="2026-12"):
    errs = validate(prop, dec)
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
            if dcs == "approved" and (blank(d.decided_by) or blank(d.decided_on)): res = "EXCEPTION: approval without an identified approver and date"
            elif dcs == "approved" and conditional and blank(d.get("evidence")): res = "OPEN: conditional approval without the evidence the condition requires"
            elif dcs == "rejected" and blank(d.reason): res = "OPEN: rejection without a reason"
            elif dcs in ("rejected", "pending"): res = f"agrees: {dcs}, not posted" if not lines else f"EXCEPTION: {dcs} entry posted ({', '.join(jes)})"
            elif not lines: res = "EXCEPTION: approved entry not posted"
            else:
                dr, cr = defaultdict(int), defaultdict(int)
                for p in lines: dr[int(p.account)] += cents(p.debit); cr[int(p.account)] += cents(p.credit)
                when = [str(p.posted_on) for p in lines]; pers = {str(getattr(p, "period", "")) for p in lines}; ents = {str(getattr(p, "entity", "")) for p in lines}
                if len(jes) > 1: res = f"EXCEPTION: posted {len(jes)} times ({', '.join(jes)})"
                elif {k: v for k, v in dr.items() if v} != {acct(pr.debit): cents(pr.amount)} or {k: v for k, v in cr.items() if v} != {acct(pr.credit): cents(pr.amount)}:
                    res = "EXCEPTION: posted accounts or amounts differ from the approved entry"
                elif pers != {period}: res = f"EXCEPTION: posted to period {', '.join(sorted(pers))}, the entry belongs to {period}"
                elif ents != {entity}: res = f"EXCEPTION: posted to entity {', '.join(sorted(ents))}, the proposal is for {entity}"
                elif min(when) < str(d.decided_on): res = f"EXCEPTION: posted on {min(when)}, before the decision of {d.decided_on}"
                elif any(p.posted_by == d.decided_by for p in lines): res = "EXCEPTION: posted by the approver"
                else: res = "agrees"
        rows.append(dict(entry=pr.id, decision=dcs, amount=pr.amount, posted_je=";".join(jes), posted_by=";".join(sorted({str(p.posted_by) for p in lines})), result=res))
    for e, lines in by_entry.items():
        rows.append(dict(entry=e, decision="none", amount=None, posted_je=";".join(sorted({p.je_id for p in lines})), posted_by="", result="EXCEPTION: posting with no proposal"))
    out = pd.DataFrame(rows)
    dd = dec.assign(decision=dec.decision.astype(str).str.strip())
    approved_ids = set(dd[dd.decision == "approved"].entry); rejected_ids = set(dd[dd.decision == "rejected"].entry)
    totals = dict(proposals=len(prop), proposed=round(float(prop.amount.sum()), 2), rejected=round(float(prop[prop.id.isin(rejected_ids)].amount.sum()), 2),
                  approved=round(float(prop[prop.id.isin(approved_ids)].amount.sum()), 2), posted=round(sum(cents(p.debit) for p in post.itertuples()) / 100, 2))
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
    if errs: print("DECISIONS FILE INVALID\n- " + "\n- ".join(errs)); sys.exit(3)
    if "--out" in sys.argv: out.to_csv(sys.argv[sys.argv.index("--out") + 1], index=False)
    print(out.to_string(index=False)); print(totals)
    sys.exit(0 if out.result.str.startswith("agrees").all() else 2)
