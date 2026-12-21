"""find_evidence.py - List candidate evidence for each material variance.
Usage: python find_evidence.py 2026-08 [data_dir] [cutoff YYYY-MM-DD]
The cutoff is the day the draft is prepared (live run): pass it explicitly, e.g. 2026-09-08 for the August draft.
Default, for test replays: the last day of the following month (September 30 for August). A cutoff that isn't a real
date written YYYY-MM-DD stops the run: dates are compared as dates, never as text (2026-9-08 is refused, not read as a
date after 2026-09-30). The run prints the mode and the date applied, and the count of email files found, read, set
aside as dated after the cutoff, and set aside because their name carries no date.
The emails must be Markdown files directly under <data_dir>/emails/. If that folder is missing, or holds only a ZIP or
another emails/ folder, the run stops (exit 2): a source that isn't there is not the same as no matching evidence. A
readable folder with no email dated by the cutoff is a legitimate result: zero candidates.
Run compute_variances.py first. Prints, for each material account:
  (a) vendors/parties whose spend this month differs most from their prior-3-month average (GL),
  (b) emails dated on or before the cutoff that mention the account's keywords,
  (c) for cost of goods sold: volume effect at the budget ratio, rate effect, budget-file rounding.
It proposes evidence; it does not decide the driver."""
import sys, os, glob, re
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

RATE_LIMIT = 1000.00
def cogs_rule(rate_effect):
    """VOLUME if abs(rate_effect) < 1,000; otherwise the rate effect needs evidence of its own."""
    return "VOLUME" if abs(rate_effect) < RATE_LIMIT else "RATE_NEEDS_EVIDENCE"

import calendar, datetime as dt
def stop(why): print(f"EVIDENCE SEARCH NOT RUN: {why}"); sys.exit(2)
month = sys.argv[1]; data = sys.argv[2] if len(sys.argv) > 2 else "."
if not re.fullmatch(sf.PERIOD_RX, month): stop(f"the month must be written YYYY-MM; got '{month}'")
v = sf.table(f"variances_{month}.csv")
gl = sf.read(os.path.join(data, "gl_2026.csv"), dates=False)
gl = gl[gl.source != "OPENING"].copy(); gl["period"] = gl.date.str[:7]; gl["net"] = gl.debit - gl.credit
KEYWORDS = {4000: ["marine", "dealer", "sales"], 4010: ["outdoor", "dealer", "sales"], 5000: ["cogs", "margin", "inventory"],
            5100: ["freight", "carrier", "shipping", "seaboard", "ups", "fedex", "logistics"],
            6200: ["software", "subscription", "northbeam", "planning platform"], 6300: ["marketing", "campaign", "saltwater", "media"],
            6350: ["amazon", "marketplace", "fees"], 6500: ["legal", "audit", "professional", "dunmore", "mercer"]}
y, mo = map(int, month.split("-"))
if len(sys.argv) > 3:
    if not sf._date(sys.argv[3]): stop(f"the cutoff '{sys.argv[3]}' is not a date written YYYY-MM-DD; for the live August draft pass 2026-09-08")
    cutoff, mode = sf._date(sys.argv[3]).date(), "live run, cutoff given"
else:
    ny, nm = (y + 1, 1) if mo == 12 else (y, mo + 1)
    cutoff, mode = dt.date(ny, nm, calendar.monthrange(ny, nm)[1]), "replay, last day of the following month"
folder = os.path.join(data, "emails")
if not os.path.isdir(folder):
    zipped = [f for f in os.listdir(data) if f.lower().endswith(".zip")] if os.path.isdir(data) else []
    stop(f"no emails/ folder in {data}" + (f"; found {', '.join(zipped)}: extract it so the Markdown files are directly under emails/, check the file count, then run again" if zipped else ": the source is unavailable, which is not the same as no matching evidence"))
files = sorted(glob.glob(os.path.join(folder, "*.md")))
if not files and (os.path.isdir(os.path.join(folder, "emails")) or glob.glob(os.path.join(folder, "*.zip"))):
    stop(f"{folder} holds {'another emails/ folder' if os.path.isdir(os.path.join(folder, 'emails')) else 'a ZIP'} and no Markdown file: extract or move the files so they are directly under emails/, then run again")
emails, late, undated = [], [], []
for f in files:
    m = re.search(r"_(\d{4}-\d{2}-\d{2})_", os.path.basename(f)); d = sf._date(m.group(1)) if m else None
    if d is None: undated.append(os.path.basename(f)); continue
    if d.date() <= cutoff: emails.append((os.path.basename(f), str(d.date()), open(f, encoding="utf-8").read().lower()))
    else: late.append(os.path.basename(f))
print(f"Evidence cutoff {cutoff} ({mode}). Emails: {len(files)} found in emails/, {len(emails)} read, {len(late)} dated after the cutoff (set aside), "
      f"{len(undated)} with no date in the name (set aside{': ' + ', '.join(undated) if undated else ''}).")
print(f"Reporting period {month}.")
prev = [f"{y}-{m:02d}" for m in range(mo - 3, mo) if m >= 1]
# Check all months used by the party comparison, including the current period.
if len(v):
    tb = sf.read(os.path.join(data, "trial_balance_monthly.csv"), dates=False)
    if v.account.duplicated().any(): stop("duplicate variance account")
    for period in prev+[month]:
        trial = tb[tb.period==period].set_index("account")
        if trial.empty or trial.index.has_duplicates: stop(f"{period}: missing or duplicate trial balance")
        monthly = gl[gl.period==period].groupby("account").net.sum()
        for item in v.itertuples():
            posted = monthly.get(item.account,0.0)
            balance = trial.period_activity.get(item.account,0.0)
            if abs(posted-balance)>.005:
                stop(f"{period} account {item.account}: ledger {posted:,.2f} vs trial balance {balance:,.2f}")
            if period==month and abs(item.actual-(-balance if item.type=="Revenue" else balance))>.005:
                stop(f"{period} account {item.account}: variance actual disagrees with trial balance")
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
            if abs(rev)<.005: stop("5000: zero revenue, COGS ratio undefined. Review separately.")
            print(f"  ratio: COGS / revenue this month = {cogs / rev * 100:.2f}% (budget assumption 57.50%)")
            rnd = round(brev * 0.575 - v.loc[v.account == 5000, "budget"].iloc[0], 2) + 0.0   # + 0.0 avoids printing -0.00
            if abs(round(vol,2)+round(rate,2)+rnd-r.variance)>.01001:
                stop("5000: volume, rate and budget rounding do not reconcile to the reported variance")
            print(f"  split: volume effect {vol:,.2f} (revenue vs budget x 57.50%); rate effect {rate:,.2f} (actual revenue x ratio difference); budget-file rounding {rnd:,.2f}")
            lab = cogs_rule(rate)
            print(f"  rule: abs(rate effect) {'< 1,000' if lab == 'VOLUME' else '>= 1,000'} -> {'VOLUME' if lab == 'VOLUME' else 'rate effect is a driver of its own; needs evidence'}")
    for party, dv in delta.items():
        print(f"  GL: {party}: {cur.get(party, 0):,.2f} this month vs prior-3-month avg {base.get(party, 0):,.2f} (change {dv:,.2f})")
    hits = [(n, d) for n, d, t in emails if any(k in t for k in KEYWORDS.get(r.account, []))]
    print("  emails mentioning keywords:", ", ".join(f"{n}" for n, d in hits) or "none")
