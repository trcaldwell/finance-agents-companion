"""fx_check.py - Reconcile the GBP account in pounds and test every booked FX rate.
Usage: python fx_check.py <data_dir> [tolerance_pct=2] [--out DIR] [--month 2026-12]
1. In GBP, three tests on account 1020 against the Barclays statement:
   a. net movement by month (a summary only: two errors that offset each other in a month pass it);
   b. closing balance by month: opening balance in pounds (the January statement's, agreed at the FY2025 close)
      plus the ledger's GBP movements, against the statement's balance;
   c. line by line: each ledger line matched to one statement line, same amount in pence, dates within 5 days.
2. Rates: each ledger line's booked rate vs the month's published average (fx_rates_2026.json).
   The threshold is applied to the unrounded deviation; only the display is rounded. A month with no
   published rate is an exception ("no benchmark"), never a pass.
   Exceptions carry the USD effect of the difference. The average is a benchmark for a diagnostic estimate,
   not the rate of the payment: the correction needs the rate on the bank confirmation (fx_policy.md).
With --out, the results are written as files: fx_rate_exceptions.csv (one row per ledger line), gbp_monthly.csv,
gbp_unmatched.csv and fx_check_status.json. Exit code 0 when the check ran, whatever it found;
2 when an input is missing or unreadable."""
import sys, os, json
import pandas as pd
args = sys.argv[1:]
OUT = args[args.index("--out") + 1] if "--out" in args else None
MONTH = args[args.index("--month") + 1] if "--month" in args else None
pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--out", "--month"))]
DATA = pos[0]; TOL = float(pos[1]) if len(pos) > 1 else 2.0
try:
    gl = pd.read_csv(os.path.join(DATA, "gl_2026.csv"))
    bk = pd.read_csv(os.path.join(DATA, "bank_barclays_gbp_2026.csv"))
    rates = {int(k): v for k, v in json.load(open(os.path.join(DATA, "fx_rates_2026.json")))["gbpusd_monthly_avg"].items()}
except Exception as e:
    print(f"FX CHECK NOT RUN: input missing or unreadable ({e})"); sys.exit(2)

g = gl[(gl.account == 1020) & (gl.source != "OPENING")].copy()
g["pence"] = g.apply(lambda r: r.amount_local if r.debit > 0 else -r.amount_local, axis=1).mul(100).round().astype("int64")
g["month"] = g.date.str[5:7].astype(int)
bk["pence"] = bk.amount_gbp.mul(100).round().astype("int64"); bk["month"] = bk.date.str[5:7].astype(int)
bk = bk.sort_values(["date", "bank_txn_id"], kind="stable").reset_index(drop=True)
opening_p = int(round((bk.balance_gbp.iloc[0] - bk.amount_gbp.iloc[0]) * 100))

# 1a-b. net movement and closing balance by month, in pounds
rows = []
for m in range(1, 13):
    lm, bm = int(g[g.month == m].pence.sum()), int(bk[bk.month == m].pence.sum())
    led_close = opening_p + int(g[g.month <= m].pence.sum())
    st = bk[bk.month <= m]
    st_close = int(round(st.balance_gbp.iloc[-1] * 100)) if len(st) else opening_p
    rows.append(dict(month=m, ledger_movement_gbp=lm / 100, bank_movement_gbp=bm / 100, movement_difference=(lm - bm) / 100,
                     ledger_closing_gbp=led_close / 100, statement_closing_gbp=st_close / 100, closing_difference=(led_close - st_close) / 100))
monthly = pd.DataFrame(rows)

# 1c. line by line
b_open = bk.copy(); b_open["used"] = False; unmatched = []
for r in g.sort_values(["date", "line_id"]).itertuples():
    c = b_open[(~b_open.used) & (b_open.pence == r.pence) & ((pd.to_datetime(b_open.date) - pd.Timestamp(r.date)).abs().dt.days <= 5)]
    if len(c): b_open.loc[c.index[0], "used"] = True
    else: unmatched.append(dict(side="ledger", date=r.date, ref=r.doc_ref, description=r.description, amount_gbp=r.pence / 100))
for r in b_open[~b_open.used].itertuples():
    unmatched.append(dict(side="bank", date=r.date, ref=r.bank_txn_id, description=r.description, amount_gbp=r.pence / 100))
unmatched = pd.DataFrame(unmatched, columns=["side", "date", "ref", "description", "amount_gbp"])
if MONTH:   # differences that matter for this month's reconciliation: everything through its end
    unmatched = unmatched[unmatched.date <= MONTH + "-31"]

print("GBP account, in pounds (ledger vs statement):")
print(monthly.to_string(index=False))
print(f"Line by line: {len(unmatched)} unmatched lines" + (f" through {MONTH}" if MONTH else ""))
if len(unmatched): print(unmatched.to_string(index=False))

# 2. booked rates
g["published"] = g.month.map(rates)
g["deviation_pct_raw"] = (g.fx_rate - g.published) / g.published * 100
nob = g[g.published.isna()].copy(); nob["reason"] = "no benchmark for the month"
ex = g[g.published.notna() & (g.deviation_pct_raw.abs().round(9) > TOL)].copy(); ex["reason"] = f"booked rate more than {TOL}% from the month's average"
ex = pd.concat([ex, nob])
ex["deviation_pct"] = ex.deviation_pct_raw.round(3)
ex["usd_effect"] = (ex.amount_local * (ex.fx_rate - ex.published)).round(2)
ex = ex[["line_id", "je_id", "date", "entity", "party", "doc_ref", "currency", "amount_local", "fx_rate", "published", "deviation_pct", "usd_effect", "reason"]]
print(f"\nBooked rates more than {TOL}% from the month's average, or without one: {len(ex)}")
if len(ex): print(ex.to_string(index=False))

if OUT:
    os.makedirs(OUT, exist_ok=True)
    ex.to_csv(os.path.join(OUT, "fx_rate_exceptions.csv"), index=False)
    monthly.to_csv(os.path.join(OUT, "gbp_monthly.csv"), index=False)
    unmatched.to_csv(os.path.join(OUT, "gbp_unmatched.csv"), index=False)
    mrow = monthly[monthly.month == (int(MONTH[5:7]) if MONTH else 12)].iloc[0]
    json.dump(dict(month=MONTH, tolerance_pct=TOL, rate_exceptions=len(ex), gbp_unmatched_lines=len(unmatched),
                   gbp_closing_difference=float(mrow.closing_difference), gbp_movement_difference=float(mrow.movement_difference),
                   gbp_reconciled=bool(len(unmatched) == 0 and mrow.closing_difference == 0)),
              open(os.path.join(OUT, "fx_check_status.json"), "w"), indent=1)
