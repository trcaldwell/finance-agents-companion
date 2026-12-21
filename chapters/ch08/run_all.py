"""Reproduces the engine's Chapter 8 numbers (backtests, scenarios, forward forecast, tie-out: results.json and the CSV files).
Run from /chapters/ch08: python run_all.py
It reads the data and contracts in /data/harborline and the reconciliation files in /chapters/ch06, and it archives the
earlier outputs in history/, the workbooks and their audits included, so that no workbook of an earlier attempt is left
beside new results. The workbooks are then made again, in three separate steps (see /skills/cash-forecast/SKILL.md):
  python ../../skills/cash-forecast/scripts/build_workbook.py ../../data/harborline 2026-12-31 forecast_13w_2026-12-31.xlsx
  recalculate the workbook (Excel, or LibreOffice through a recalculation script)
  python ../../skills/cash-forecast/scripts/audit_workbook.py forecast_13w_2026-12-31.xlsx <recalc script> --engine results.json"""
import sys, os, glob, json, shutil, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
from datetime import datetime, timezone
sys.path.insert(0, "../../skills/cash-forecast/scripts"); import forecast_engine as fe, backtest as bt, contract_items as ci, tie_out_agings as ta
D = sys.argv[1] if len(sys.argv) > 1 else "../../data/harborline"; R = {}; REC = "../ch06/reconciling_items_v2.csv"   # the Q4 list: used for December 31 only
# every attempt starts clean: the outputs of the previous attempt move to history/, with that attempt's record, so a result
# still on disk always belongs to the run that wrote it
# the workbooks and their audits are built from the same engine, so they belong to an attempt too: they move with it, and are
# built and audited again after a run that delivers (build_workbook.py, audit_workbook.py)
OUTPUTS = ["forecast_lines_*.csv", "backtest_*.csv", "drivers_*.csv", "forecast_weekly_*.csv", "tieout_*.csv", "results.json", "attempt.json",
           "forecast_13w_*.xlsx", "forecast_13w_*_audit.json"]
prev = [f for p in OUTPUTS for f in glob.glob(p)]
if prev:
    stamp = json.load(open("attempt.json"))["started"] if os.path.exists("attempt.json") else datetime.fromtimestamp(os.path.getmtime(prev[0]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h = os.path.join("history", "attempt_" + stamp.replace(":", "").replace("-", "")); os.makedirs(h, exist_ok=True)
    for f in prev: shutil.move(f, os.path.join(h, f))
ATTEMPT = dict(started=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), data=D, status="started")
def record(status, **kw): ATTEMPT.update(status=status, **kw); json.dump(ATTEMPT, open("attempt.json", "w"), indent=1)
record("started")
def _hook(t, v, tb):   # any error ends the attempt with a terminal status, never a record left at "started"
    record("FAILED", reason=f"{t.__name__}: {v}", forward_forecast="not delivered"); sys.__excepthook__(t, v, tb)
sys.excepthook = _hook
# 1. Backtest as of 2026-09-30: first draft, timing fixes, double counting
for v in ["naive_overdue,payday_timing", "payday_timing", "base", "double_count"]:
    l, d, o = fe.build(D, "2026-09-30", variant=v); f = f"forecast_lines_2026-09-30_{v.replace(',', '+')}.csv"; l.to_csv(f, index=False)
    out, m, cats = bt.run(D, "2026-09-30", f, quiet=True); out.to_csv(f"backtest_{v.replace(',', '+')}.csv"); R[f"backtest_{v}"] = m
    if v == "base": d.to_csv("drivers_2026-09-30.csv", index=False); cats.to_csv("backtest_categories_base.csv")
# 1b. A second backtest window that played no part in diagnosing or fixing the engine: as of 2026-06-30
l, d, o = fe.build(D, "2026-06-30"); l.to_csv("forecast_lines_2026-06-30_holdout.csv", index=False)
out, m, cats = bt.run(D, "2026-06-30", "forecast_lines_2026-06-30_holdout.csv", quiet=True); out.to_csv("backtest_holdout_2026-06-30.csv"); cats.to_csv("backtest_categories_holdout_2026-06-30.csv")
R["backtest_holdout_2026-06-30"] = m; R["holdout_inventory_ratio"] = float(d[d.driver.str.startswith("Inventory purchases")].value.iloc[0])
# dollar error measures for the September 30 backtest
bb = sf.table("backtest_base.csv")
R["backtest_base_dollars"] = {k: float(v) for k, v in dict(receipts_mean_abs=(bb.fc_receipts - bb.act_receipts).abs().mean(), receipts_max_abs=(bb.fc_receipts - bb.act_receipts).abs().max(),
    payments_mean_abs=(bb.fc_payments - bb.act_payments).abs().mean(), payments_max_abs=(bb.fc_payments - bb.act_payments).abs().max(),
    receipts_min_actual=bb.act_receipts.min(), payments_min_actual_abs=bb.act_payments.abs().min()).items()}
# 2. Scenarios on the backtest date
for sc in ["base", "downside", "downside_inconsistent"]:
    l, d, o = fe.build(D, "2026-09-30", scenario=sc); w = fe.weekly(l, o, "2026-09-30"); w.to_csv(f"forecast_weekly_2026-09-30_{sc}.csv")
    R[f"scenario_{sc}"] = dict(receipts=w["Total receipts"].sum(), payments=w["Total payments"].sum(), week13=w["Ending balance"].iloc[-1], minimum=w["Ending balance"].min())
# 3. Forward forecast as of 2026-12-31, with contract items
def month_ends(l, o, ends):
    return {e: o + l[l.date <= pd.Timestamp(e)].amount.sum() for e in ends}
ENDS = ["2027-01-31", "2027-02-28", "2027-03-31"]
l, d, o = fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC)
# the opening control: open AR and AP, document by document, against the agings at the same date; nothing is written on a failure
tie, unexplained, tie_rows = ta.tie_out(l, D, "2026-12-31", fe.build.params["net_rate"])
if tie["status"] != "PASS":   # at December 31 the agings exist: NOT TESTED is a stop here, not a pass
    why = unexplained or [tie["status"]]
    record("forward forecast NOT DELIVERED", reason=why, backtests="written (they do not depend on the agings)")
    print("FORECAST NOT DELIVERED: the schedules do not tie to the agings\n- " + "\n- ".join(why)); sys.exit(2)
tie_rows.to_csv("tieout_2026-12-31.csv", index=False)
l.to_csv("forecast_lines_2026-12-31.csv", index=False); d.to_csv("drivers_2026-12-31.csv", index=False)
w = fe.weekly(l, o, "2026-12-31"); w.to_csv("forecast_weekly_2026-12-31.csv")
R["forward"] = dict(opening=o, week13=w["Ending balance"].iloc[-1], minimum=w["Ending balance"].min(), min_week=int(w["Ending balance"].idxmin()),
                    month_ends=month_ends(l, o, ENDS), week3_payments=w.loc[3, "Total payments"])
ld, _, _ = fe.build(D, "2026-12-31", scenario="downside", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC); wd = fe.weekly(ld, o, "2026-12-31")
R["forward_downside"] = dict(week13=wd["Ending balance"].iloc[-1], minimum=wd["Ending balance"].min(), month_ends=month_ends(ld, o, ENDS))
ll, _, _ = fe.build(D, "2026-12-31", scenario="late_dealers", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC); wl = fe.weekly(ll, o, "2026-12-31")
wl.to_csv("forecast_weekly_2026-12-31_late_dealers.csv")
R["forward_late_dealers"] = dict(week13=wl["Ending balance"].iloc[-1], minimum=wl["Ending balance"].min(), min_week=int(wl["Ending balance"].idxmin()), month_ends=month_ends(ll, o, ENDS),
    receipts=wl["Total receipts"].sum(), receipts_base=w["Total receipts"].sum(), lowest_week_gap=float((wl["Ending balance"] - w["Ending balance"]).min()),
    dealer_receipts_past_horizon=float(ll[ll.category == "Receipts: Dealers"].amount.sum() - l[l.category == "Receipts: Dealers"].amount.sum()))
R["forward_month_end_weekdays"] = {e: pd.Timestamp(e).day_name() for e in ENDS}
# 4. Contract misreadings, one at a time
def variant(lines, end_rec):
    l2, _, _ = fe.build(D, "2026-12-31", extra_lines=lines, end_recurring=end_rec, rec_items=REC); w2 = fe.weekly(l2, o, "2026-12-31")
    return dict(week13=w2["Ending balance"].iloc[-1], week3=w2.loc[3, "Ending balance"], week5=w2.loc[5, "Ending balance"], week7=w2.loc[7, "Ending balance"])
base_lines = ci.lines(); R["contract_correct"] = variant(base_lines, ci.END_RECURRING)
nb_monthly = [x for x in base_lines if "Northbeam" not in x["basis"]] + [dict(date=fe.biz(pd.Timestamp(f"2027-{m:02d}-01") + pd.Timedelta(days=30)), category="Payments: operating vendors", amount=-13500.0, basis="Northbeam read as monthly") for m in (1, 2, 3)]
R["misread_northbeam_monthly"] = variant(nb_monthly, ci.END_RECURRING)
R["misread_northbeam_kept_monthly_fee"] = variant(base_lines, None)
R["misread_rebate_missed"] = variant([x for x in base_lines if "Keel" not in x["basis"]], ci.END_RECURRING)
esc = base_lines + [dict(date=fe.biz(pd.Timestamp(f"2027-{m:02d}-01")), category="Payments: operating vendors", amount=-2055.0, basis="escalation applied early") for m in (1, 2, 3)]
R["misread_escalation_early"] = variant(esc, ci.END_RECURRING)
R["no_contract_reading"] = variant([], None)
l_norec, _, _ = fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING)
R["forward_without_rec_items"] = dict(week13=fe.weekly(l_norec, o, "2026-12-31")["Ending balance"].iloc[-1],
    outstanding_checks_derived=l_norec[l_norec.category == "Payments: outstanding checks"].amount.sum(),
    rec_items_total=l[l.basis.str.contains("reconciliation")].amount.sum())
# 5. Tie-out results (run above, before the forward forecast was written). June and September have no aging at their date:
# their open items are the engine's reconstruction from the ledger and the register, not an independent snapshot.
R["tieout"] = tie
R["tieout_backtests"] = {"2026-06-30": "not tested: no aging at this date", "2026-09-30": "not tested: no aging at this date"}
json.dump(R, open("results.json", "w"), indent=1, default=float); record("delivered", tieout=tie["status"], workbook="build and audit it from this attempt: build_workbook.py, then audit_workbook.py")
for k, v in R.items(): print(k, {a: (round(b, 2) if isinstance(b, float) else b) for a, b in v.items()} if isinstance(v, dict) else v)
