"""earnings_delta.py - Quarter-over-quarter and year-over-year changes from a cited facts table.
Usage: python earnings_delta.py facts.csv UBER "Q3 2026" "Q2 2026" "Q3 2025"
Every input number must already be in facts.csv with its source. The script only computes."""
import sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
f = sf.table(sys.argv[1]); t, cur, prev, ly = sys.argv[2:6]
f = f[f.ticker == t]
from decimal import Decimal as Dec, InvalidOperation, ROUND_HALF_UP
def reject(reason):
    sys.exit("DELTA NOT RUN: "+reason)
if f.empty or cur not in set(f.period): reject("missing ticker or current period")
if f.duplicated(["metric","period"]).any(): reject("duplicate metric and period")
if "precision" not in f: reject("add a precision column: reported or approximate")
if not f.precision.isin(["reported","approximate"]).all(): reject("unknown precision")
rows=[]
for m, frame in f.groupby("metric",sort=False):
    g=frame.set_index("period")
    if cur not in g.index or g.loc[cur,"unit"]=="date": continue
    unit=g.loc[cur,"unit"]
    if unit=="USD bn": unit="USD m"
    def read(period):
        if period not in g.index: return None
        row=g.loc[period]
        if pd.isna(row.source) or not str(row.source).strip(): reject(f"{m} {period}: missing source")
        try: value=Dec(str(row.value))
        except InvalidOperation: reject(f"{m} {period}: invalid amount")
        if not value.is_finite(): reject(f"{m} {period}: invalid amount")
        if row.unit=="USD bn" and unit=="USD m": value*=1000
        elif row.unit!=unit: reject(f"{m} {period}: {row.unit} incompatible with {unit}")
        return value
    c=read(cur)
    def change(p):
        v=read(p)
        if v is None: return (None,)*5
        approx="approximate" in (g.loc[p,"precision"],g.loc[cur,"precision"])
        delta=c-v
        if approx:
            display=f"about {delta/1000:+.1f} billion USD" if unit=="USD m" else "approximate, review source precision"
            return v,display,None,g.loc[p,"source"],"approximate"
        pct=((delta/abs(v)*100).quantize(Dec("0.1"),rounding=ROUND_HALF_UP) if v and v*c>=0 else None)
        return v,delta,pct,g.loc[p,"source"],"reported inputs"
    q,qd,qp,qs,qprec=change(prev)
    y,yd,yp,ys,yprec=change(ly)
    rows.append(dict(metric=m,unit=unit,current=c,prior_quarter=q,qoq_change=qd,qoq_pct=qp,year_ago=y,yoy_change=yd,yoy_pct=yp,
                     source=g.loc[cur,"source"],prior_source=qs,year_ago_source=ys,current_precision=g.loc[cur,"precision"],
                     prior_precision=g.precision.get(prev),year_ago_precision=g.precision.get(ly),qoq_basis=qprec,yoy_basis=yprec))
if not rows: reject("no numeric metrics")
out=pd.DataFrame(rows)
print(out.drop(columns=["source","prior_source","year_ago_source"]).to_string(index=False))
out.to_csv(f"earnings_delta_{t}_{cur.replace(' ', '')}.csv",index=False)
