"""credit_evidence.py - Evidence pack for a dealer credit-limit request (Chapter 10, structured debate).
Usage (from /chapters/ch10): python ../../skills/close-orchestrator/scripts/credit_evidence.py "Gulf Coast Chandlery"
Every figure the committee agents may use comes from this file. They may not compute new figures."""
import sys, json, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
cust = sys.argv[1]; D = "../../data/harborline"
g = sf.read(f"{D}/gl_2026.csv")
inv = g[(g.source == "AR") & (g.account == 1100) & (g.party == cust)][["date", "doc_ref", "debit"]]
rec = g[(g.source == "CASH_RECEIPT") & (g.account == 1100) & (g.party == cust)][["date", "doc_ref", "credit"]]
paid = rec.groupby("doc_ref").agg(rdate=("date", "max"), received=("credit", "sum"))
m = inv.merge(paid, left_on="doc_ref", right_index=True, how="left"); m["days"] = (m.rdate - m.date).dt.days
full = m[m.received.round(2) >= m.debit.round(2)]
dealers = g[(g.source == "AR") & (g.account == 1100) & ~g.party.isin(["Amazon Marketplace", "harborline.com web orders", "UK dealers (various)"])]
ar = sf.read(f"{D}/ar_aging_2026-12-31.csv", dates=False); a = ar[ar.customer == cust]
short = m[(m.received.notna()) & (m.received.round(2) < m.debit.round(2))]
h1 = full[full.date < "2026-07-01"].days.median(); h2 = full[full.date >= "2026-07-01"].days.median()
peers = dealers.groupby("party").debit.sum().sort_values(ascending=False)
ev = {
 "customer": cust,
 "P1 2026 invoiced sales (USD)": round(inv.debit.sum(), 2), "P2 invoices issued": len(inv),
 "P3 rank among 8 US dealers by 2026 sales": int(list(peers.index).index(cust) + 1), "P4 share of US dealer sales": round(inv.debit.sum() / dealers.debit.sum() * 100, 1),
 "P5 median days to pay, invoices paid in full": float(full.days.median()), "P6 median days to pay, all dealers": None,
 "P7 median days to pay, invoices issued Jan-Jun": float(h1), "P8 median days to pay, invoices issued Jul-Dec": float(h2),
 "P9 invoices paid after 50 days": int((full.days > 50).sum()), "P10 short payments": [dict(invoice=r.doc_ref, invoiced=r.debit, received=r.received, received_on=str(r.rdate.date())) for r in short.itertuples()],
 "P11 open AR at 2026-12-31 (USD)": round(a.open_amount.sum(), 2), "P12 open AR by bucket": a.groupby("bucket").open_amount.sum().round(2).to_dict(),
 "P13 oldest open invoice": a.sort_values("days_outstanding", ascending=False).head(1)[["invoice", "days_outstanding", "open_amount"]].to_dict("records"),
}
allm = dealers.merge(g[(g.source == "CASH_RECEIPT") & (g.account == 1100)].groupby("doc_ref").date.max().rename("rdate"), left_on="doc_ref", right_index=True)
ev["P6 median days to pay, all dealers"] = float(((allm.rdate - allm.date).dt.days).median())
json.dump(ev, open(f"credit_evidence_{cust.split()[0]}.json", "w"), indent=1, default=str)
for k, v in ev.items(): print(k, ":", v)
