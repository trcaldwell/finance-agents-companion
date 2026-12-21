"""earnings_delta.py - Quarter-over-quarter and year-over-year changes from a cited facts table.
Usage: python earnings_delta.py facts.csv UBER "Q3 2026" "Q2 2026" "Q3 2025"
Every input number must already be in facts.csv with its source. The script only computes."""
import sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
f = sf.table(sys.argv[1]); t, cur, prev, ly = sys.argv[2:6]
f = f[f.ticker == t]
rows = []
for m in f.metric.unique():
    g = f[f.metric == m].set_index("period")
    if cur not in g.index: continue
    try: c = float(g.loc[cur, "value"])
    except ValueError: continue            # dates and labels are not deltas
    unit = g.loc[cur, "unit"]
    def ch(p):
        if p not in g.index: return None, None
        v = float(g.loc[p, "value"]); return round(c - v, 2), (round((c - v) / abs(v) * 100, 1) if v else None)
    qd, qp = ch(prev); yd, yp = ch(ly)
    rows.append(dict(metric=m, unit=unit, current=c, prior_quarter=g.value.get(prev), qoq_change=qd, qoq_pct=qp,
                     year_ago=g.value.get(ly), yoy_change=yd, yoy_pct=yp, source=g.loc[cur, "source"]))
out = pd.DataFrame(rows); print(out.drop(columns=["source"]).to_string(index=False)); out.to_csv(f"earnings_delta_{t}_{cur.replace(' ', '')}.csv", index=False)
