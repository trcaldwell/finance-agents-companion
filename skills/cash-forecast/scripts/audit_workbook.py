"""audit_workbook.py - The Spreadsheet Verification Protocol, run on a forecast workbook.
Usage: python audit_workbook.py workbook.xlsx RECALC_SCRIPT [--engine results.json]
RECALC_SCRIPT recalculates a workbook in place (for example the LibreOffice script recalc.py: python recalc.py file.xlsx 90).
Without a working recalculation, every test that needs one is reported "NOT RUN", never passed; the manual
alternative is to open the workbook in Excel, recalculate (F9), save, and run this script on the saved copy.
1 Formulas: counts formulas vs typed numbers on the calculation sheets (Forecast; Schedule amount/date for driver rows),
  and classifies the cells: inputs (Inputs sheet), imported rows (Schedule 'data': open invoices, checks, items in transit), formulas.
2 Identity: the check row read from the recalculated values (ending = opening + receipts + payments, every week).
3 Move test: switches Inputs Scenario to each non-base scenario (Downside, Late dealers) on a copy, recalculates, and checks
  week-13 ending balance falls.
4 Trace: lists the inputs behind three output cells, to a limited depth. A trace shows where a cell's inputs come from;
  it doesn't prove Schedule complete or every covenant date right.
5 Independent sum: Schedule rows summed by week and category, outside the workbook, against every Forecast cell.
6 Month ends: the covenant-screen balances of all three scenarios against the engine (--engine results.json).
7 Threshold: the warning level set at the lowest month-end balance (status must be WARNING) and one cent below it
  (status must change)."""
import sys, re, json, shutil, subprocess, tempfile, os
from openpyxl import load_workbook
wbp, recalc = sys.argv[1], sys.argv[2]
f = load_workbook(wbp); v = load_workbook(wbp, data_only=True)
rep = {}
def is_formula(c): return isinstance(c.value, str) and c.value.startswith("=")
F, S = f["Forecast"], f["Schedule"]
fc = [c for row in F.iter_rows(min_row=3, min_col=2, max_col=14) for c in row if c.value is not None]
rep["forecast_cells"] = len(fc); rep["forecast_formulas"] = sum(is_formula(c) for c in fc); rep["forecast_typed_numbers"] = sum(isinstance(c.value, (int, float)) for c in fc)
drv = [r for r in range(2, S.max_row + 1) if S.cell(r, 2).value not in ("data",)]
rep["schedule_driver_rows"] = len(drv)
rep["schedule_driver_amounts_typed"] = sum(isinstance(S.cell(r, 9).value, (int, float)) for r in drv)
rep["schedule_dates_typed_where_lag_applies"] = sum(isinstance(S.cell(r, 7).value, (int, float)) or hasattr(S.cell(r, 7).value, "year") for r in drv if S.cell(r, 2).value in ("new_sales", "new_purchases", "new_freight"))
labels = {F.cell(r, 1).value: r for r in range(1, F.max_row + 1)}
VF = v["Forecast"]
ends = [VF.cell(labels["Ending balance"], c).value for c in range(2, 15)]
chk = [VF.cell(labels["Check: ending = opening + net"], c).value for c in range(2, 15)]
rep["identity_checks"] = f"{sum(x == 'OK' for x in chk)}/13 OK" if all(isinstance(x, str) for x in chk) else "NOT RUN: no check row values (formulas pasted or not recalculated)"
rep["cells_inputs"] = sum(1 for r in range(2, f["Inputs"].max_row + 1) if not is_formula(f["Inputs"].cell(r, 2)))
rep["schedule_imported_rows"] = sum(1 for r in range(2, S.max_row + 1) if S.cell(r, 2).value == "data")
rep["schedule_rows"] = S.max_row - 1
ENGINE = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else None
# the engine results must come from a delivered attempt (chapters/ch08/attempt.json next to results.json)
ATT = os.path.join(os.path.dirname(os.path.abspath(ENGINE)), "attempt.json") if ENGINE else None
ATTEMPT = json.load(open(ATT)) if ATT and os.path.exists(ATT) else {}
RECALC_OK = os.path.exists(recalc)
def recalc_copy(edit):
    """A recalculated copy after edit(workbook); None if the recalculation could not run."""
    if not RECALC_OK: return None
    tmp = tempfile.mkdtemp(); cp = os.path.join(tmp, "copy.xlsx"); shutil.copy(wbp, cp)
    m = load_workbook(cp); edit(m); m.save(cp)
    r = subprocess.run([sys.executable, recalc, cp, "90"], capture_output=True, text=True)
    out = load_workbook(cp, data_only=True)
    return out if r.returncode == 0 and out["Forecast"].cell(labels["Ending balance"], 14).value is not None else None
def set_input(name, value):
    def e(m):
        I = m["Inputs"]; I.cell(next(r for r in range(1, I.max_row + 1) if I.cell(r, 1).value == name), 2).value = value
    return e
rep["week13_ending"] = ends[-1]
# move test
moved, scen_books = [], {"Base": v}
for sc in ("Downside", "Late dealers"):
    mv_wb = recalc_copy(set_input("Scenario", sc)); scen_books[sc] = mv_wb
    mv = mv_wb["Forecast"].cell(labels["Ending balance"], 14).value if mv_wb else None
    rep["week13_ending_" + sc.lower().replace(" ", "_")] = mv
    moved.append(mv is not None and ends[-1] is not None and mv < ends[-1])
rep["move_test"] = ("NOT RUN: recalculation unavailable" if not RECALC_OK or None in [scen_books[k] for k in scen_books] or ends[-1] is None
                    else "PASS: output moved in the expected direction in every scenario" if all(moved) else "FAIL: output did not move when the scenario changed")
# 5. independent sum: Schedule by week and category, outside the workbook, against each Forecast cell
VS = v["Schedule"]
if ends[-1] is None: rep["schedule_to_forecast"] = "NOT RUN: values not recalculated"
else:
    agg = {}
    for r in range(2, VS.max_row + 1):
        wk, cat, amt = VS.cell(r, 8).value, VS.cell(r, 3).value, VS.cell(r, 9).value
        if isinstance(wk, (int, float)) and 1 <= wk <= 13: agg[(int(wk), cat)] = agg.get((int(wk), cat), 0) + (amt or 0)
    bad = []
    for r in range(5, labels["Total receipts"]):
        cat = VF.cell(r, 1).value
        for w in range(1, 14):
            if abs((VF.cell(r, w + 1).value or 0) - agg.get((w, cat), 0)) > 0.005: bad.append(f"{cat} week {w}")
    rep["schedule_to_forecast"] = f"PASS: {(labels['Total receipts'] - 5) * 13} cells agree with Schedule summed outside the workbook" if not bad else f"FAIL: {len(bad)} cells differ: {bad[:5]}"
# 6. month ends, three scenarios, against the engine
mrow = next(r for r in range(1, VF.max_row + 1) if str(VF.cell(r, 1).value or "").startswith("Covenant screen"))
if ENGINE and all(scen_books.values()):
    import json as _j; eng = _j.load(open(ENGINE)); key = {"Base": "forward", "Downside": "forward_downside", "Late dealers": "forward_late_dealers"}
    diffs = []
    for sc, bk in scen_books.items():
        Fv = bk["Forecast"]
        for k, e in enumerate(sorted(eng[key[sc]]["month_ends"])):
            wbv = Fv.cell(mrow + 1 + k, 2).value; ev = eng[key[sc]]["month_ends"][e]
            if wbv is None or abs(wbv - ev) > 0.005: diffs.append(f"{sc} {e}: workbook {wbv} vs engine {ev:,.2f}")
    rep["month_ends_vs_engine"] = "PASS: 9 month-end balances (3 scenarios x 3 months) agree with the engine" if not diffs else "FAIL: " + "; ".join(diffs)
    rep["engine_attempt"] = f"{ATTEMPT.get('started', 'unknown')}: {ATTEMPT.get('status', 'no attempt record')}"
    if ATTEMPT.get("status") != "delivered": rep["month_ends_vs_engine"] = "FAIL: the engine results are not from a delivered attempt (" + rep["engine_attempt"] + ")"
else: rep["month_ends_vs_engine"] = "NOT RUN: needs --engine results.json and a working recalculation"
# 7. threshold: warning level at the lowest month-end balance, then one cent below it
if ends[-1] is not None and RECALC_OK:
    vals = [VF.cell(mrow + 1 + k, 2).value for k in range(3)]; lo = min(vals); k_lo = vals.index(lo)
    at = recalc_copy(set_input("Covenant screen: warning level", round(lo, 2))); below = recalc_copy(set_input("Covenant screen: warning level", round(lo - 0.01, 2)))
    s_at = at["Forecast"].cell(mrow + 1 + k_lo, 3).value if at else None; s_below = below["Forecast"].cell(mrow + 1 + k_lo, 3).value if below else None
    rep["threshold_test"] = (f"PASS: warning level {lo:,.2f} -> {s_at}; {lo - 0.01:,.2f} -> {s_below}" if (s_at == "WARNING" and s_below == "Above warning level")
                             else f"FAIL: at {s_at}, one cent below {s_below}")
else: rep["threshold_test"] = "NOT RUN: recalculation unavailable"
# trace
def precedents(ws, coord, depth=0, seen=None):
    seen = seen or set(); c = f[ws][coord]
    if not is_formula(c) or depth > 3: return []
    refs = re.findall(r"(?:(\w+)!)?\$?([A-Z]{1,3})\$?(\d+)", c.value); out = []
    for sh, col, row in refs:
        key = f"{sh or ws}!{col}{row}"
        if key in seen: continue
        seen.add(key); out.append(key)
        if len(out) < 6: out += precedents(sh or ws, f"{col}{row}", depth + 1, seen)
    return out
sch_new = next(r for r in range(2, S.max_row + 1) if S.cell(r, 2).value == "new_sales")
rep["trace"] = {"Forecast!N" + str(labels["Ending balance"]): precedents("Forecast", "N" + str(labels["Ending balance"]))[:8],
                f"Schedule!I{sch_new}": precedents("Schedule", f"I{sch_new}")[:8],
                f"Schedule!G{sch_new}": precedents("Schedule", f"G{sch_new}")[:8]}
for k, x in rep.items(): print(f"{k}: {x}")
json.dump(rep, open(wbp.replace(".xlsx", "_audit.json"), "w"), indent=1, default=str)
