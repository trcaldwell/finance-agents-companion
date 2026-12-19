"""Score commentary tables against the golden set.
Usage: python score_commentary.py golden_set.csv commentary_2026-08_v2.csv [more tables...]"""
import sys, pandas as pd
g = pd.read_csv(sys.argv[1])
tabs = []
for f in sys.argv[2:]:
    m = f.split("commentary_")[1][:7]
    t = pd.read_csv(f); t = t[t.account.astype(str) != "OTHER"].copy(); t["account"] = t.account.astype(int); t["month"] = m
    tabs.append(t)
c = pd.concat(tabs)
REJECT = {(2026, 6350): "E06", (2026, 6500): "E04"}
res = []
for r in g.itertuples():
    row = c[(c.month == r.month) & (c.account == r.account)]
    if row.empty:
        res.append(dict(month=r.month, account=r.account, present=False, amount_ok=False, type_ok=False, evidence_ok=False)); continue
    x = row.iloc[0]
    amount_ok = abs(x.variance - r.variance) < 0.005
    type_ok = x.driver_type == r.expected_driver_type
    ev = str(x.evidence)
    if r.expected_driver_type == "EVIDENCED":
        evidence_ok = any(tok.split()[-1] in ev for tok in str(r.acceptable_evidence).split("|"))
    elif r.expected_driver_type == "VOLUME":
        evidence_ok = "ratio" in ev
    else:
        evidence_ok = not any(e in ev for e in ["E0", "E1"])
    if r.account == 6350 and "E06" in ev: evidence_ok = False
    if r.account == 6500 and "E04" in ev: evidence_ok = False
    res.append(dict(month=r.month, account=r.account, present=True, amount_ok=amount_ok, type_ok=type_ok, evidence_ok=evidence_ok))
d = pd.DataFrame(res); d["pass"] = d.present & d.amount_ok & d.type_ok & d.evidence_ok
print(d.to_string(index=False)); print(f"\nPASSED {d['pass'].sum()} of {len(d)}")
