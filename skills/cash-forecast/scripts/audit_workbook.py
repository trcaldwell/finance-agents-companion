"""Check a recalculated Harborline workbook without writing to it.
python audit_workbook.py forecast.xlsx --engine results.json
Exit 0 complete pass, 1 failed, 2 incomplete. Use the supplied recalc.py or an explicit trusted equivalent.
"""
from pathlib import Path
import sys, re, json, subprocess, tempfile, os, argparse
from openpyxl import load_workbook

def audit(wbp, recalc, args, rep):
    f = load_workbook(wbp); v = load_workbook(wbp, data_only=True)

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
    ENGINE = args.engine
    # the engine results must come from a delivered attempt (chapters/ch08/attempt.json next to results.json)
    ATT = os.path.join(os.path.dirname(os.path.abspath(ENGINE)), "attempt.json") if ENGINE else None
    ATTEMPT = json.load(open(ATT)) if ATT and os.path.exists(ATT) else {}
    RECALC_OK = os.path.exists(recalc)
    def recalc_copy(edit):
        """A recalculated copy after edit(workbook); None if the recalculation could not run."""
        if not RECALC_OK: return None
        with tempfile.TemporaryDirectory() as tmp:
            cp = os.path.join(tmp, "copy.xlsx")
            m = load_workbook(wbp); edit(m); m.save(cp)
            r = subprocess.run([sys.executable, recalc, cp, "90"], capture_output=True, text=True, timeout=100)
            if r.returncode:
                rep.setdefault("recalc_errors", []).append((r.stderr or r.stdout)[-240:])
                return None
            out = load_workbook(cp, data_only=True)
            return out if out["Forecast"].cell(labels["Ending balance"], 14).value is not None else None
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
    if ENGINE and all(scen_books.values()) and ends[-1] is not None:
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
    if ends[-1] is not None and RECALC_OK and all(scen_books.values()):
        vals = [VF.cell(mrow + 1 + k, 2).value for k in range(3)]; lo = min(vals); k_lo = vals.index(lo)
        at = recalc_copy(set_input("Covenant screen: warning level", round(lo, 2))); below = recalc_copy(set_input("Covenant screen: warning level", round(lo - 0.01, 2)))
        s_at = at["Forecast"].cell(mrow + 1 + k_lo, 3).value if at else None; s_below = below["Forecast"].cell(mrow + 1 + k_lo, 3).value if below else None
        rep["threshold_test"] = ("NOT RUN: recalculation unavailable" if not at or not below else f"PASS: warning level {lo:,.2f} -> {s_at}; {lo - 0.01:,.2f} -> {s_below}" if (s_at == "WARNING" and s_below == "Above warning level")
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

    errors = []
    if len(fc) != 242 or not all(map(is_formula, fc)): errors.append("Forecast requires all 242 formulas")
    if any(not is_formula(S.cell(r,9)) for r in drv) or rep["schedule_dates_typed_where_lag_applies"]:
        errors.append("Schedule driver formula missing")
    if ends[-1] is not None and rep["identity_checks"] != "13/13 OK": errors.append("weekly identities")
    for field in ("move_test","schedule_to_forecast","month_ends_vs_engine","threshold_test"):
        if rep[field].startswith("FAIL"): errors.append(field)
    if ENGINE and all(scen_books.values()) and ends[-1] is not None:
        for sc, book in scen_books.items():
            ref = eng[key[sc]]
            fv, sv = book["Forecast"], book["Schedule"]
            if book["Inputs"]["B6"].value != sc: errors.append(f"{sc}: scenario selector")
            if len(ref["month_ends"]) != 3: errors.append(f"{sc}: need three month ends")
            for i,day in enumerate(sorted(ref["month_ends"])):
                if str(fv.cell(mrow+i+1,1).value)[:10]!=day: errors.append(f"{sc}: missing month end {day}")
            sums = {}
            cats = [fv.cell(i,1).value for i in range(5,16)]
            if len(set(cats))!=11 or any(not str(c).startswith("Receipts:" if i<3 else "Payments:") for i,c in enumerate(cats)):
                errors.append(f"{sc}: unexpected category layout")
            for row in list(sv.values)[1:]:
                wk,cat,amt = row[7],row[2],row[8]
                if cat not in cats or type(wk) not in (int,float) or int(wk)!=wk or type(amt) not in (float,int):
                    errors.append(f"{sc}: invalid Schedule row {row[0]}")
                    continue
                sums[wk,cat] = sums.get((wk,cat),0)+round(amt*100)
            opening = round(eng["forward"]["opening"]*100)
            for week in range(1,14):
                amounts = [sums.get((week,c),0) for c in cats]
                receipts,payments = sum(amounts[:3]),sum(amounts[3:])
                net = receipts+payments
                end = opening+net
                for row,expected in enumerate([opening,*amounts,receipts,payments,net,end],4):
                    val = fv.cell(row,week+1).value
                    if type(val) not in (float,int) or abs(val*100-expected)>.001:
                        detail = ""
                        if row in (16,17) and type(val) in (float,int):
                            gap = round(val*100)-expected
                            omitted = [c for c,x in zip(cats,amounts) if x and x==-gap]
                            detail = f", difference {gap/100:+,.2f}, possible omission {omitted}"
                        errors.append(f"{sc} week {week} {fv.cell(row,1).value}: got {val}, expected {expected/100:,.2f}{detail}")
                if fv.cell(20,week+1).value!="OK": errors.append(f"{sc} week {week}: identity")
                opening=end
            if abs(ref["week13"]*100-opening)>.001 or abs(fv["N19"].value-ref["week13"])>.005:
                errors.append(f"{sc}: week 13 differs from engine {ref['week13']:,.2f}")
        rep["weekly_reconciliation"] = "FAIL" if errors else "PASS: 39 weekly bridges and 3 final balances"
    else: rep["weekly_reconciliation"]="NOT RUN: missing cached values, scenario or engine"
    rep["errors"]=errors
    if errors: return 1
    if any(str(x).startswith("NOT RUN") for x in rep.values()): return 2
    return 0

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook",type=Path)
    parser.add_argument("recalc",nargs="?",default=str(Path(__file__).with_name("recalc.py")))
    parser.add_argument("--engine")
    args=parser.parse_args()
    src=args.workbook
    dest=src.with_name(src.stem+"_audit.json")
    if src.suffix.lower()!=".xlsx" or not src.is_file(): parser.error("Provide an existing .xlsx workbook")
    if dest.is_symlink() or (dest.exists() and dest.samefile(src)): parser.error("Unsafe report destination")
    rep={}
    try: rc=audit(str(src),args.recalc,args,rep)
    except Exception as e:
        rc=2
        rep["incomplete"]=f"{type(e).__name__}: {e}"
    rep["verdict"]=["PASS","FAIL","INCOMPLETE"][rc]
    for k,x in rep.items(): print(f"{k}: {x}")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out=Path(tmp)/"report.json"
        out.write_text(json.dumps(rep,indent=1,default=str),encoding="utf-8")
        os.replace(out,dest)
    sys.exit(rc)
