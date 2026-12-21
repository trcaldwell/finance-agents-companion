"""Score commentary tables against the golden set.
Usage: python score_commentary.py golden_set.csv commentary_2026-08_v2.csv [more tables...] [--strict]
Default rubric: evidence is acceptable if it cites any one pertinent source (acceptable_evidence, "|" = or).
--strict: each claim needs a sufficient source (sufficient_evidence: groups joined by "&" must all be cited,
"|" inside a group = or). For freight, the cause (email or amendment) and the amount (Seaboard ledger lines).
What it measures: the amount, the driver type, and whether the required evidence references are present. It does not
read the reason: a line that cites the right codes with a cause the email contradicts still scores. Causality and the
correctness of each sentence are the reviewer's judgment (see chapters/ch04/score_limits_test.txt)."""
import re,sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
g = sf.table(sys.argv[1])
tabs = []
strict = "--strict" in sys.argv
for f in [a for a in sys.argv[2:] if a != "--strict"]:
    match = re.match(r"commentary_(\d{4}-\d{2})",_os.path.basename(f))
    if not match: sys.exit("NOT SCORED: expected commentary_YYYY-MM filename")
    m = match.group(1)
    t = sf.table(f)
    if t.account.duplicated().any(): sys.exit("NOT SCORED: duplicate account in "+f)
    t = t[t.account.astype(str) != "OTHER"].copy(); t["account"] = t.account.astype(int); t["month"] = m
    tabs.append(t)
c = pd.concat(tabs)
if c.duplicated(["month","account"]).any() or g.duplicated(["month","account"]).any():
    sys.exit("NOT SCORED: duplicate month/account")
def cites(text,token):
    return bool(re.search(r"(?<![A-Za-z0-9])"+r"\s+".join(map(re.escape,token.strip().split()))+r"(?![A-Za-z0-9])",text,re.I))
res = []
for r in g.itertuples():
    row = c[(c.month == r.month) & (c.account == r.account)]
    if row.empty:
        res.append(dict(month=r.month, account=r.account, present=False, amount_ok=False, type_ok=False, refs_present=False)); continue
    x = row.iloc[0]
    amount_ok = abs(x.variance - r.variance) < 0.005
    type_ok = x.driver_type == r.expected_driver_type
    ev = str(x.evidence)
    if r.expected_driver_type == "EVIDENCED":
        spec = str(r.sufficient_evidence if strict else r.acceptable_evidence)
        groups = [grp.strip() for grp in spec.split("&")] if strict else [spec]
        refs_present = all(any(cites(ev,tok) for tok in grp.split("|")) for grp in groups)
    elif r.expected_driver_type == "VOLUME":
        refs_present = cites(ev,"computed ratio")
    else:
        refs_present = not re.search(r"(?<!\w)E\d+",ev,re.I)
    if r.account == 6350 and cites(ev,"E06"): refs_present = False
    if r.account == 6500 and cites(ev,"E04"): refs_present = False
    res.append(dict(month=r.month, account=r.account, present=True, amount_ok=amount_ok, type_ok=type_ok, refs_present=refs_present))
d = pd.DataFrame(res); d["pass"] = d.present & d.amount_ok & d.type_ok & d.refs_present
print(d.to_string(index=False)); print(f"\nRubric: {'strict (sufficient source per claim)' if strict else 'default (one pertinent source)'}. PASSED {d['pass'].sum()} of {len(d)}")
print("Scored: amount, driver type, required evidence references present. Not scored: whether the stated cause is right.")
