"""check_posting.py - The post-posting comparison Marcus signs (Chapter 10, second pass).
Usage: python check_posting.py <decisions.csv> <posting_register.csv> [--out comparison.csv]
decisions.csv: entry, debit, credit, amount, decision (approved | rejected), decided_by, reason
posting_register.csv: je_id, entry, account, debit, credit, posted_by, posted_on
Each approved entry must be posted exactly once, on its two accounts, for its amount; a rejected entry must not be
posted at all; a posting that matches no decision is an exception. The person who posted is shown, and must not be the
person who approved. Totals are kept apart: proposed, rejected, approved, posted. Exit 0 if every line agrees, 2 if not."""
import sys
from collections import defaultdict
import pandas as pd

def cents(x): return int(round(float(x) * 100))
def acct(s): return int(str(s).split()[0])

def compare(dec, post):
    rows, by_entry = [], defaultdict(list)
    for p in post.itertuples(): by_entry[str(p.entry)].append(p)
    for d in dec.itertuples():
        lines = by_entry.pop(str(d.entry), [])
        jes = sorted({p.je_id for p in lines})
        dr = defaultdict(int); cr = defaultdict(int)
        for p in lines: dr[int(p.account)] += cents(p.debit); cr[int(p.account)] += cents(p.credit)
        if d.decision == "rejected":
            res = "agrees: not posted" if not lines else f"EXCEPTION: rejected entry posted ({', '.join(jes)})"
        elif not lines: res = "EXCEPTION: approved entry not posted"
        elif len(jes) > 1: res = f"EXCEPTION: posted {len(jes)} times ({', '.join(jes)})"
        elif {k: v for k, v in dr.items() if v} != {acct(d.debit): cents(d.amount)} or {k: v for k, v in cr.items() if v} != {acct(d.credit): cents(d.amount)}:
            res = "EXCEPTION: posted accounts or amounts differ from the approved entry"
        elif any(p.posted_by == d.decided_by for p in lines): res = "EXCEPTION: posted by the approver"
        else: res = "agrees"
        rows.append(dict(entry=d.entry, decision=d.decision, amount=d.amount, posted_je=";".join(jes), posted_by=";".join(sorted({p.posted_by for p in lines})), result=res))
    for e, lines in by_entry.items():
        rows.append(dict(entry=e, decision="none", amount=None, posted_je=";".join(sorted({p.je_id for p in lines})), posted_by="", result="EXCEPTION: posting with no decision"))
    out = pd.DataFrame(rows)
    totals = dict(proposed=round(float(dec.amount.sum()), 2), rejected=round(float(dec[dec.decision == "rejected"].amount.sum()), 2),
                  approved=round(float(dec[dec.decision == "approved"].amount.sum()), 2),
                  posted=round(sum(cents(p.debit) for p in post.itertuples()) / 100, 2))
    return out, totals

if __name__ == "__main__":
    dec = pd.read_csv(sys.argv[1]); post = pd.read_csv(sys.argv[2])
    out, totals = compare(dec, post)
    if "--out" in sys.argv: out.to_csv(sys.argv[sys.argv.index("--out") + 1], index=False)
    print(out.to_string(index=False)); print(totals)
    sys.exit(0 if out.result.str.startswith("agrees").all() else 2)
