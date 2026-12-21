"""find_evidence.py - List candidate evidence for each material variance.
Usage: python find_evidence.py 2026-08 [data_dir] [cutoff YYYY-MM-DD]
The cutoff is the moment the draft is prepared (live run). Default, for test replays: end of the following month.
Run compute_variances.py first. Prints, for each material account:
  (a) vendors/parties whose spend this month differs most from their prior-3-month average (GL),
  (b) emails dated on or before the cutoff that mention the account's keywords,
  (c) for cost of goods sold: volume effect at the budget ratio, rate effect, budget-file rounding.
It proposes evidence; it does not decide the driver."""
import sys, os, glob, re
import pandas as pd
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared")); import source_files as sf   # every CSV is read through source_files

RATE_LIMIT = 1000.00
def cogs_rule(rate_effect):
    """VOLUME if abs(rate_effect) < 1,000; otherwise the rate effect needs evidence of its own."""
    return "VOLUME" if abs(rate_effect) < RATE_LIMIT else "RATE_NEEDS_EVIDENCE"

month = sys.argv[1]; data = sys.argv[2] if len(sys.argv) > 2 else "."
v = sf.table(f"variances_{month}.csv")
gl = sf.read(os.path.join(data, "gl_2026.csv"), dates=False)
gl = gl[gl.source != "OPENING"].copy(); gl["period"] = gl.date.str[:7]; gl["net"] = gl.debit - gl.credit
KEYWORDS = {4000: ["marine", "dealer", "sales"], 4010: ["outdoor", "dealer", "sales"], 5000: ["cogs", "margin", "inventory"],
            5100: ["freight", "carrier", "shipping", "seaboard", "ups", "fedex", "logistics"],
            6200: ["software", "subscription", "northbeam", "planning platform"], 6300: ["marketing", "campaign", "saltwater", "media"],
            6350: ["amazon", "marketplace", "fees"], 6500: ["legal", "audit", "professional", "dunmore", "mercer"]}
y, mo = map(int, month.split("-"))
cutoff = sys.argv[3] if len(sys.argv) > 3 else f"{y + (mo == 12)}-{(mo % 12) + 1:02d}-31"
emails = []
for f in sorted(glob.glob(os.path.join(data, "emails", "*.md"))):
    d = re.search(r"_(\d{4}-\d{2}-\d{2})_", os.path.basename(f)).group(1)
    if d <= cutoff:
        emails.append((os.path.basename(f), d, open(f).read().lower()))
prev = [f"{y}-{m:02d}" for m in range(mo - 3, mo) if m >= 1]
for r in v[v.material].itertuples():
    print(f"\n=== {r.account} {r.account_name}: variance {r.variance:,.2f} ({r.variance_pct}%)")
    g = gl[gl.account == r.account]
    cur = g[g.period == month].groupby("party").net.sum()
    base = g[g.period.isin(prev)].groupby("party").net.sum() / max(len(prev), 1)   # months with no spend count as zero
    delta = (cur.sub(base, fill_value=0)).sort_values(key=abs, ascending=False).head(3)
    if r.account < 5000 or r.account == 5000:
        rev = -gl[(gl.period == month) & gl.account.isin([4000, 4010])].net.sum()
        cogs = gl[(gl.period == month) & (gl.account == 5000)].net.sum()
        if r.account == 5000:
            brev = v[v.account.isin([4000, 4010])].budget.sum()
            vol = (rev - brev) * 0.575
            rate = cogs - rev * 0.575
            print(f"  ratio: COGS / revenue this month = {cogs / rev * 100:.2f}% (budget assumption 57.50%)")
            rnd = round(brev * 0.575 - v.loc[v.account == 5000, "budget"].iloc[0], 2) + 0.0   # + 0.0 avoids printing -0.00
            print(f"  split: volume effect {vol:,.2f} (revenue vs budget x 57.50%); rate effect {rate:,.2f} (actual revenue x ratio difference); budget-file rounding {rnd:,.2f}")
            lab = cogs_rule(rate)
            print(f"  rule: abs(rate effect) {'< 1,000' if lab == 'VOLUME' else '>= 1,000'} -> {'VOLUME' if lab == 'VOLUME' else 'rate effect is a driver of its own; needs evidence'}")
    for party, dv in delta.items():
        print(f"  GL: {party}: {cur.get(party, 0):,.2f} this month vs prior-3-month avg {base.get(party, 0):,.2f} (change {dv:,.2f})")
    hits = [(n, d) for n, d, t in emails if any(k in t for k in KEYWORDS.get(r.account, []))]
    print("  emails mentioning keywords:", ", ".join(f"{n}" for n, d in hits) or "none")
