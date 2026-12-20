"""control_tests.py - Tests of the forecast's own controls (Chapter 8). One change per case, on copies.
Run from /chapters/ch08: python control_tests.py  (writes control_tests.txt)"""
import os, sys, shutil, subprocess, tempfile
import pandas as pd
REPO = os.path.abspath("../.."); sys.path.insert(0, f"{REPO}/skills/cash-forecast/scripts")
import forecast_engine as fe, contract_items as ci
D = f"{REPO}/data/harborline"; REC = f"{REPO}/chapters/ch06/reconciling_items_v2.csv"
out = []; ok = True
def say(s): print(s); out.append(s)
def check(name, cond, detail):
    global ok; ok &= cond; say(f"{name}: {'OK' if cond else 'UNEXPECTED'} - {detail}")

# F01: the aging tie-out runs before anything is delivered, and stops on an unexplained difference
t = tempfile.mkdtemp()
for p in ["data", "skills"]: shutil.copytree(f"{REPO}/{p}", f"{t}/{p}")
os.makedirs(f"{t}/chapters/ch06"); shutil.copy(REC, f"{t}/chapters/ch06/"); shutil.copy(REC.replace("reconciling_items_", "reconciliations_"), f"{t}/chapters/ch06/")
shutil.copytree(".", f"{t}/chapters/ch08", ignore=shutil.ignore_patterns("*.xlsx", "control_tests*"))
apg = pd.read_csv(f"{t}/data/harborline/ap_aging_2026-12-31.csv"); i = apg[apg.vendor.str.contains("Northfork")].index[0]; apg.loc[i, "open_amount_usd"] += 1000
apg.to_csv(f"{t}/data/harborline/ap_aging_2026-12-31.csv", index=False)
os.remove(f"{t}/chapters/ch08/forecast_lines_2026-12-31.csv")
r = subprocess.run([sys.executable, "run_all.py"], cwd=f"{t}/chapters/ch08", capture_output=True, text=True)
check("F01 AP aging: first Northfork item +$1,000", r.returncode == 2 and not os.path.exists(f"{t}/chapters/ch08/forecast_lines_2026-12-31.csv"),
      f"exit {r.returncode}; {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-200:]}; forward forecast written: {os.path.exists(f'{t}/chapters/ch08/forecast_lines_2026-12-31.csv')}")
shutil.rmtree(t)

# F03: a mid-month run reads only what existed on its date
try: fe.build(D, "2026-12-11", rec_items=REC); check("F03 December 11 run with the month-end reconciling items", False, "accepted")
except ValueError as e: check("F03 December 11 run with the month-end reconciling items", True, f"refused: {e}")
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d")
s = pd.read_csv(f"{t}/d/sales_by_region_channel_2026.csv"); s.loc[(s.period == "2026-09") & (s.region == "UK"), "revenue_usd"] *= 2; s.to_csv(f"{t}/d/sales_by_region_channel_2026.csv", index=False)
a_l, a_d, a_o = fe.build(D, "2026-09-11"); b_l, b_d, b_o = fe.build(f"{t}/d", "2026-09-11")
ea, eb = fe.weekly(a_l, a_o, "2026-09-11")["Ending balance"].iloc[-1], fe.weekly(b_l, b_o, "2026-09-11")["Ending balance"].iloc[-1]
check("F03 September 11 run, September UK sales doubled", abs(ea - eb) < 0.005, f"week-13 ending {ea:,.2f} vs {eb:,.2f}: the month not yet closed is not read ({a_d[a_d.driver.str.startswith('Last closed')].value.iloc[0]})")
shutil.rmtree(t)

# F04: the opening balance does not depend on the order of the statement file
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d")
b = pd.read_csv(f"{t}/d/bank_boa_operating_2026.csv"); b.iloc[::-1].to_csv(f"{t}/d/bank_boa_operating_2026.csv", index=False)
l1, _, o1 = fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC)
l2, _, o2 = fe.build(f"{t}/d", "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC)
w1, w2 = fe.weekly(l1, o1, "2026-12-31"), fe.weekly(l2, o2, "2026-12-31")
act1, _ = fe.actual_weekly(D, "2026-09-30"); act2, _ = fe.actual_weekly(f"{t}/d", "2026-09-30")
check("F04 Statement file in reverse order", o1 == o2 and (w1["Ending balance"] == w2["Ending balance"]).all() and act1.equals(act2),
      f"opening {o1:,.2f} vs {o2:,.2f}; forecast and September backtest actuals identical")
b = pd.read_csv(f"{D}/bank_boa_operating_2026.csv"); b.loc[b.index[100], "balance"] += 1; b.to_csv(f"{t}/d/bank_boa_operating_2026.csv", index=False)
try: fe.build(f"{t}/d", "2026-12-31"); check("F04 A running-balance break in the statement", False, "accepted")
except ValueError as e: check("F04 A running-balance break in the statement", True, f"refused: {e}")
shutil.rmtree(t)

# F05: a reconciliation for the wrong quarter is not "no open items"
for asof in ("2026-06-30", "2026-09-30"):
    try: fe.build(D, asof, rec_items=REC); check(f"F05 {asof} run with the Q4 reconciling items", False, "accepted: outstanding checks would be skipped")
    except ValueError as e: check(f"F05 {asof} run with the Q4 reconciling items", True, f"refused: {e}")

# F06: an approved zero is a value, not a missing budget
l0, d0, o0 = fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC, revenue_override={"2027-01": 0.0})
jan_new = l0[(l0.kind == "new_sales") & (l0.month == "2027-01")].amount.sum()
open_ar0, open_ar1 = l0[l0.basis.str.startswith("open AR")].amount.sum(), l1[l1.basis.str.startswith("open AR")].amount.sum()
check("F06 January 2027 revenue overridden to zero", jan_new == 0 and abs(open_ar0 - open_ar1) < 0.005,
      f"new January sales receipts {jan_new:,.2f}; receipts from invoices already issued {open_ar0:,.2f} (unchanged); driver: {d0[d0.driver.str.startswith('Revenue 2027-01')].driver.iloc[0]}")
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("control_tests.txt", "w").write("\n".join(out) + "\n")
