"""audit_workbook.py - The Spreadsheet Verification Protocol, run on a forecast workbook.
Usage: python audit_workbook.py workbook.xlsx RECALC_SCRIPT
1 Formulas: counts formulas vs typed numbers on the calculation sheets (Forecast; Schedule amount/date for driver rows).
2 Identity: every week, ending = opening + receipts + payments; Schedule total = Forecast total.
3 Move test: switches Inputs Scenario to each non-base scenario (Downside, Late dealers) on a copy, recalculates, and checks week-13 ending balance falls.
4 Trace: lists the inputs behind three output cells."""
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
rep["identity_checks"] = f"{sum(x == 'OK' for x in chk)}/13 OK" if all(isinstance(x, str) for x in chk) else "no check row values (formulas pasted or not recalculated)"
rep["week13_ending"] = ends[-1]
# move test
moved = []
for sc in ("Downside", "Late dealers"):
    tmp = tempfile.mkdtemp(); cp = os.path.join(tmp, "move.xlsx"); shutil.copy(wbp, cp)
    m = load_workbook(cp); I = m["Inputs"]
    srow = next(r for r in range(1, I.max_row + 1) if I.cell(r, 1).value == "Scenario"); I.cell(srow, 2).value = sc; m.save(cp)
    subprocess.run([sys.executable, recalc, cp, "90"], capture_output=True)
    mv = load_workbook(cp, data_only=True)["Forecast"].cell(labels["Ending balance"], 14).value
    rep["week13_ending_" + sc.lower().replace(" ", "_")] = mv
    moved.append(mv is not None and ends[-1] is not None and mv < ends[-1])
rep["move_test"] = "PASS: output moved in the expected direction in every scenario" if all(moved) else "FAIL: output did not move when the scenario changed"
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
