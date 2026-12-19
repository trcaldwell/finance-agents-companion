"""fx_check.py - Reconcile the GBP account in pounds and test every booked FX rate.
Usage: python fx_check.py <data_dir> [tolerance_pct=2]
1. In GBP: ledger GBP amounts (account 1020) vs Barclays statement, by month.
2. Rates: each ledger line's booked rate vs the month's published average (fx_rates_2026.json).
   Lines outside the tolerance are exceptions, with the USD effect of the difference."""
import sys, os, json
import pandas as pd
DATA = sys.argv[1]; TOL = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
gl = pd.read_csv(os.path.join(DATA, "gl_2026.csv"))
bk = pd.read_csv(os.path.join(DATA, "bank_barclays_gbp_2026.csv"))
rates = {int(k): v for k, v in json.load(open(os.path.join(DATA, "fx_rates_2026.json")))["gbpusd_monthly_avg"].items()}
g = gl[(gl.account == 1020) & (gl.source != "OPENING")].copy()
g["gbp"] = g.apply(lambda r: r.amount_local if r.debit > 0 else -r.amount_local, axis=1)
g["month"] = g.date.str[5:7].astype(int)
bk["month"] = bk.date.str[5:7].astype(int)
print("GBP account, in pounds (ledger vs statement):")
print(pd.DataFrame({"ledger_gbp": g.groupby("month").gbp.sum().round(2), "bank_gbp": bk.groupby("month").amount_gbp.sum().round(2)}).assign(
    difference=lambda d: (d.ledger_gbp - d.bank_gbp).round(2)).to_string())
g["published"] = g.month.map(rates)
g["deviation_pct"] = ((g.fx_rate - g.published) / g.published * 100).round(2)
ex = g[g.deviation_pct.abs() > TOL].copy()
ex["usd_effect"] = (ex.amount_local * (ex.fx_rate - ex.published)).round(2)
print(f"\nBooked rates more than {TOL}% from the month's average: {len(ex)}")
print(ex[["date", "description", "party", "doc_ref", "amount_local", "fx_rate", "published", "deviation_pct", "usd_effect"]].to_string(index=False))
