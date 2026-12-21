"""build_workbook.py - Writes the 13-week forecast as an Excel model with live formulas.
Usage (from chapters/ch08): python ../../skills/cash-forecast/scripts/build_workbook.py ../../data/harborline 2026-12-31 out.xlsx [--rec-dir DIR] [--paste-values-from recalculated.xlsx]
For the December 31 replay the forecast carries in the Chapter 6 reconciliation, two files from the same run:
reconciling_items_v2.csv (the detail) and reconciliations_v2.csv (the summary). They are read from --rec-dir, by default
chapters/ch06 under the project root that holds chapters/, data/ and skills/. If either is missing the workbook is not
built (exit 2), and the message names both. June and September backtests don't use them.
Sheets: README, Inputs (blue = input, yellow = needs approval), Contracts, Schedule (one row per cash movement), Forecast, Assumption Log.
--paste-values writes the same workbook with every formula replaced by its value: the Break It version."""
import sys, os, argparse, pandas as pd
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); import forecast_engine as fe, contract_items as ci, source_files as sf
ROOT = HERE.parents[2]                       # skills/cash-forecast/scripts -> the project root (chapters/, data/, skills/)
REC_DIR = ROOT / "chapters" / "ch06"
REC = str(REC_DIR / "reconciling_items_v2.csv")
def rec_pair(rec_dir=None):
    """The detail and the summary of the same Chapter 6 reconciliation, or ValueError naming what is missing."""
    d = Path(rec_dir) if rec_dir else REC_DIR; detail, summary = d / "reconciling_items_v2.csv", d / "reconciliations_v2.csv"
    missing = [p.name for p in (detail, summary) if not p.is_file()]
    if missing: raise ValueError(f"the December 31 forecast needs both files of the same Chapter 6 run in {d}: reconciling_items_v2.csv (detail) and reconciliations_v2.csv (summary); missing: {', '.join(missing)}. Copy both, or pass --rec-dir")
    return str(detail)

BLUE = Font(name="Arial", color="0000FF"); BLACK = Font(name="Arial"); BOLD = Font(name="Arial", bold=True); GREEN = Font(name="Arial", color="008000")
YELLOW = PatternFill("solid", fgColor="FFFF00"); HEAD = PatternFill("solid", fgColor="D9D9D9")
MONEY = '#,##0.00;(#,##0.00);-'; DATE = "yyyy-mm-dd"

def main(data, asof, out, paste=False, rec_dir=None):
    A = pd.Timestamp(asof)
    lines, drivers, opening = fe.build(data, asof, extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=rec_pair(rec_dir) if asof == '2026-12-31' else None)
    P = fe.build.params
    wb = Workbook(); ws = wb.active; ws.title = "README"
    for r, t in enumerate([
        "Harborline Supply Co. - 13-week cash forecast (Bank of America operating account)",
        f"As of {A.date()}. Built by the Cash Forecaster agent from data files listed in Inputs, column C.",
        "Blue text = input. Yellow fill = assumption that needs approval (see Assumption Log). Black = formula. Green = link to another sheet.",
        "Change the scenario in Inputs!B5: Base, Downside (receipts from new sales, new inventory purchases and the freight tied to those sales 15% lower) or Late dealers (every dealer receipt 10 days later).",
        "Every amount computed in Schedule is rounded to the cent, as in the engine, so the workbook and the engine give the same totals.",
        "Schedule holds one row per expected cash movement. Rows marked 'data' are open invoices and checks from the ledger, with their document reference.",
        "Forecast sums Schedule by week and category. Ending balance = opening + receipts + payments, every week.",
        "Limits: lines that a changed lag would move INTO the 13 weeks are not in Schedule; rebuild the workbook after changing lags."], 1):
        ws.cell(r, 1, t).font = BOLD if r == 1 else BLACK
    ws.column_dimensions["A"].width = 120

    # ---------------- Inputs ----------------
    I = wb.create_sheet("Inputs"); ref = {}
    I.append(["Input", "Value", "Source / note"]); [setattr(c, "font", BOLD) for c in I[1]]
    def inp(name, value, src, fmt=None, approve=False, formula=False):
        I.append([name, value, src]); r = I.max_row; c = I.cell(r, 2)
        c.font = BLACK if formula else BLUE
        if fmt: c.number_format = fmt
        if approve: c.fill = YELLOW
        ref[name] = f"Inputs!$B${r}"; return ref[name]
    inp("As-of date", A.to_pydatetime(), "Forecast starts the next day", DATE)
    inp("Opening bank balance", float(opening), "Bank of America statement balance at as-of date", MONEY)
    inp("Covenant: minimum month-end cash", 1500000.0, "C2 term loan s.6.2", MONEY)
    inp("Covenant screen: warning level", 2000000.0, "Charter escalation: tell the CFO at or below this month-end balance", MONEY)
    inp("Scenario", "Base", "Choose Base, Downside or Late dealers", approve=True)
    dv = DataValidation(type="list", formula1='"Base,Downside,Late dealers"'); I.add_data_validation(dv); dv.add(ref["Scenario"].split("!")[1].replace("$", ""))
    inp("Downside revenue factor", 0.85, "Downside = revenue 15% below base; reduces receipts from new sales, new inventory purchases and the freight tied to those sales; existing invoices, payroll, rent, debt service and fixed contract payments unchanged", "0.00", approve=True)
    inp("Scenario factor (used)", f'=IF({ref["Scenario"]}="Downside",{ref["Downside revenue factor"]},1)', "Formula", "0.00", formula=True)
    inp("Late dealers: extra collection days", float(fe.LATE_DEALER_DAYS), "Late dealers = every dealer receipt, open invoices and new sales, this many days later", "0", approve=True)
    inp("Dealer delay (used)", f'=IF({ref["Scenario"]}="Late dealers",{ref["Late dealers: extra collection days"]},0)', "Formula", "0", formula=True)
    inp("HSC-US share of consolidated revenue", P["us_share"], "sales_by_region_channel_2026.csv, YTD", "0.0000")
    for ch, v in P["mix"].items(): inp(f"Mix (HSC-US): {ch}", v, "sales_by_region_channel_2026.csv, HSC-US regions including Canada, YTD", "0.0000")
    inp("Amazon net settlement rate", P["net_rate"], "GL Amazon receipts / invoices, YTD", "0.0000")
    for ch, v in P["chan_lag"].items(): inp(f"Collection days: {ch}", v, "GL invoice to receipt, median (dealers: average of customer medians)", "0.0", approve=(ch == "Dealer"))
    inp("Check clearing days", P["clear"], "GL check date to bank clearing, median", "0")
    inp("Inventory purchases / HSC-US revenue", P["inv_ratio"], "AP register, last 3 months. Seasonal: see Assumption Log", "0.0000", approve=True)
    inp("Freight invoices / HSC-US revenue", P["fr_ratio"], "AP register, last 3 months", "0.0000")
    for m, tot in P["rev_total"].items():
        inp(f"Revenue {m} (consolidated)", tot, P["rev_source"][m][1], MONEY, approve=True)   # the source the engine actually used for this month, not one inferred from the year
        st = pd.Period(m).start_time; en = pd.Period(m).end_time.normalize()
        inp(f"Business days {m}", f"=NETWORKDAYS(DATE({st.year},{st.month},{st.day}),DATE({en.year},{en.month},{en.day}))", "Formula", "0", formula=True)
    for v, sh in P["inv_share"].items(): inp(f"Inventory share: {v}", sh, "AP register, last 3 months", "0.0000")
    for v, sh in P["fr_share"].items(): inp(f"Freight share: {v}", sh, "AP register, last 3 months", "0.0000")
    for v, t in P["terms"].items(): inp(f"Terms days: {v}", t, "AP register: due date - invoice date, median", "0")
    rec = lines[lines.kind == "recurring"].groupby("key").amount.first()
    for v, a in rec.items(): inp(f"Recurring monthly: {v}", -a, "AP register, average of last 3 months", MONEY)
    inp("Payroll per run", -P["payroll"], "Bank, ADP WAGE PAY, average of last 6; debited 1 business day before payday", MONEY)
    inp("ADP fee per run", -P["adp_fee"], "Bank, average of last 6", MONEY)
    inp("Term loan payment", 72000.0, "C2 s.2.4", MONEY)
    inp("Expense reimbursements per month", -P["reimb"], "Bank, average of last 3", MONEY)
    inp("Bank analysis fee per month", -P["bank_fee"], "Bank, average of last 3", MONEY)
    I.column_dimensions["A"].width = 52; I.column_dimensions["B"].width = 18; I.column_dimensions["C"].width = 90

    # ---------------- Contracts ----------------
    C = wb.create_sheet("Contracts"); C.append(["Item", "Amount", "Due date", "Pay date (last business day on or before due)", "Clause"])
    [setattr(c, "font", BOLD) for c in C[1]]; cref = {}
    for it in ci.ITEMS:
        C.append([it["item"], it["amount"], it["due"].to_pydatetime(), None, it["clause"]]); r = C.max_row
        C.cell(r, 4, f"=WORKDAY(C{r}+1,-1)").number_format = DATE; C.cell(r, 3).number_format = DATE; C.cell(r, 2).number_format = MONEY
        C.cell(r, 2).font = BLUE; C.cell(r, 3).font = BLUE; cref[it["item"]] = r
    C.append([]); C.append(["Checked, no cash in the 13 weeks:"])
    for n in ci.NOT_IN_WINDOW: C.append([n])
    C.column_dimensions["A"].width = 38; C.column_dimensions["E"].width = 110; C.column_dimensions["C"].width = 14; C.column_dimensions["D"].width = 22

    # ---------------- Schedule ----------------
    S = wb.create_sheet("Schedule")
    S.append(["Line", "Kind", "Category", "Description", "Base date", "Lag days", "Payment date", "Week", "Amount"]); [setattr(c, "font", BOLD) for c in S[1]]
    asof, scen, late = ref["As-of date"], ref["Scenario factor (used)"], ref["Dealer delay (used)"]
    for i, r in enumerate(lines.itertuples(), start=2):
        kind = r.kind; S.cell(i, 1, i - 1); S.cell(i, 2, kind); S.cell(i, 3, r.category); S.cell(i, 4, r.basis)
        base = pd.Timestamp(r.base_date) if kind in ("new_sales", "new_purchases", "new_freight") else r.date
        S.cell(i, 5, base.to_pydatetime()).number_format = DATE
        dealer_open = kind == "data" and r.category == "Receipts: Dealers" and str(r.basis).startswith("open AR")
        if kind == "new_sales":
            S.cell(i, 6, f'={ref["Collection days: " + r.key]}' + (f"+{late}" if r.key == "Dealer" else ""))
            amt = f'={ref["Revenue " + r.month + " (consolidated)"]}*{ref["HSC-US share of consolidated revenue"]}*{ref["Mix (HSC-US): " + r.key]}/{ref["Business days " + r.month]}' \
                  + (f'*{ref["Amazon net settlement rate"]}' if r.key == "Marketplace" else "") + f"*{scen}"
        elif kind in ("new_purchases", "new_freight"):
            chk = f'+{ref["Check clearing days"]}' if r.key in fe.CHECK_VENDORS else ""
            S.cell(i, 6, f'={ref["Terms days: " + r.key]}{chk}')
            ratio = ref["Inventory purchases / HSC-US revenue"] if kind == "new_purchases" else ref["Freight invoices / HSC-US revenue"]
            share = ref[("Inventory share: " if kind == "new_purchases" else "Freight share: ") + r.key]
            amt = f'=-{ref["Revenue " + r.month + " (consolidated)"]}*{ref["HSC-US share of consolidated revenue"]}*{ratio}*{share}/{ref["Business days " + r.month]}*{scen}'
        elif kind == "recurring": amt = f'=-{ref["Recurring monthly: " + r.key]}'
        elif kind == "payroll": amt = f'=-{ref["Payroll per run"]}'
        elif kind == "adp_fee": amt = f'=-{ref["ADP fee per run"]}'
        elif kind == "loan": amt = f'=-{ref["Term loan payment"]}'
        elif kind == "reimb": amt = f'=-{ref["Expense reimbursements per month"]}'
        elif kind == "bank_fee": amt = f'=-{ref["Bank analysis fee per month"]}'
        elif kind == "contract":
            row = next(v for k, v in cref.items() if k in r.basis); amt = f"=Contracts!B{row}"
        else: amt = float(r.amount)                                   # data: open invoice or check, with its reference
        if isinstance(amt, str) and kind != "contract": amt = f"=ROUND({amt[1:]},2)"      # same rounding as the engine: each line to the cent
        if dealer_open: S.cell(i, 6, f"={late}")
        if kind == "contract": S.cell(i, 7, f"=Contracts!D{row}")
        elif kind in ("new_sales", "new_purchases", "new_freight") or dealer_open: S.cell(i, 7, f"=WORKDAY(E{i}+F{i}-1,1)")
        else: S.cell(i, 7, f"=E{i}")
        S.cell(i, 7).number_format = DATE
        S.cell(i, 8, f"=IF(AND(G{i}>{asof},G{i}<={asof}+91),INT((G{i}-{asof}-1)/7)+1,0)")
        c = S.cell(i, 9, amt); c.number_format = MONEY; c.font = BLUE if kind == "data" else BLACK
    last = S.max_row
    for col, w in zip("ABCDEFGHI", (6, 14, 30, 48, 12, 9, 13, 6, 16)): S.column_dimensions[col].width = w

    # ---------------- Forecast ----------------
    F = wb.create_sheet("Forecast")
    cats = sorted(lines.category.unique(), key=lambda c: (not c.startswith("Receipts"), c))
    F.cell(1, 1, "13-week cash forecast, USD").font = BOLD
    F.cell(2, 1, "Week"); F.cell(3, 1, "Week starting")
    for w in range(1, 14):
        col = w + 1; F.cell(2, col, w).font = BOLD
        F.cell(3, col, f"={asof}+{7 * (w - 1) + 1}").number_format = DATE
    F.cell(4, 1, "Opening balance").font = BOLD
    row = 5; crow = {}
    for c in cats:
        F.cell(row, 1, c); crow[c] = row
        for w in range(1, 14):
            col = get_column_letter(w + 1)
            F.cell(row, w + 1, f'=SUMIFS(Schedule!$I$2:$I${last},Schedule!$H$2:$H${last},{col}$2,Schedule!$C$2:$C${last},$A{row})').number_format = MONEY
        row += 1
    rr = [crow[c] for c in cats if c.startswith("Receipts")]; pr = [crow[c] for c in cats if c.startswith("Payments")]
    tr, tp, net, endb, chk = row, row + 1, row + 2, row + 3, row + 4
    for lab, r_ in (("Total receipts", tr), ("Total payments", tp), ("Net cash flow", net), ("Ending balance", endb), ("Check: ending = opening + net", chk)):
        F.cell(r_, 1, lab).font = BOLD
    for w in range(1, 14):
        col = get_column_letter(w + 1)
        F.cell(4, w + 1, f"={ref['Opening bank balance']}" if w == 1 else f"={get_column_letter(w)}{endb}").number_format = MONEY
        F.cell(tr, w + 1, f"=SUM({col}{min(rr)}:{col}{max(rr)})").number_format = MONEY
        F.cell(tp, w + 1, f"=SUM({col}{min(pr)}:{col}{max(pr)})").number_format = MONEY
        F.cell(net, w + 1, f"={col}{tr}+{col}{tp}").number_format = MONEY
        F.cell(endb, w + 1, f"={col}4+{col}{net}").number_format = MONEY
        F.cell(chk, w + 1, f'=IF(ABS({col}{endb}-{col}4-{col}{tr}-{col}{tp})<0.005,"OK","ERROR")')
    F.cell(chk + 2, 1, "Lines in Schedule outside the 13 weeks (0 in Base; Late dealers pushes some past week 13)").font = BOLD
    F.cell(chk + 2, 2, f'=COUNTIF(Schedule!$H$2:$H${last},0)')
    F.cell(chk + 3, 1, "Schedule total = Forecast total").font = BOLD
    F.cell(chk + 3, 2, f'=IF(ABS(SUM(Schedule!$I$2:$I${last})-SUM(B{net}:N{net}))<0.01,"OK","ERROR")')
    r0 = chk + 5; F.cell(r0, 1, "Covenant screen, operating account only (C2 s.6.2): month-end balance. Covenant figure from all accounts: controller").font = BOLD
    for k, me in enumerate(pd.date_range(A + pd.Timedelta(days=1), A + pd.Timedelta(days=91), freq="ME")):
        r_ = r0 + 1 + k; F.cell(r_, 1, me.to_pydatetime()).number_format = DATE
        F.cell(r_, 2, f'={ref["Opening bank balance"]}+SUMIFS(Schedule!$I$2:$I${last},Schedule!$G$2:$G${last},"<="&A{r_},Schedule!$H$2:$H${last},">0")').number_format = MONEY
        F.cell(r_, 3, f'=IF(B{r_}<{ref["Covenant: minimum month-end cash"]},"SHORTFALL",IF(B{r_}<={ref["Covenant screen: warning level"]},"WARNING","Above warning level"))')
    F.column_dimensions["A"].width = 44
    for w in range(2, 15): F.column_dimensions[get_column_letter(w)].width = 14
    F.freeze_panes = "B4"

    # ---------------- Assumption Log ----------------
    L = wb.create_sheet("Assumption Log")
    L.append(["#", "Assumption", "Why it matters", "Owner", "Approved by", "Date"]); [setattr(c, "font", BOLD) for c in L[1]]
    # the first assumption is written from the months actually estimated, and from the first week each flow moves in this run
    src = P["rev_source"]; by = lambda kind: [m for m in src if src[m][0] == kind]
    parts = ([f"{', '.join(by('prior year'))}: revenue = actual sales of the same month a year earlier (no budget rows for those months)"] if by("prior year") else []) \
          + ([f"{', '.join(by('budget'))}: approved revenue budget, accounts 4000 and 4010"] if by("budget") else []) \
          + ([f"{', '.join(by('override'))}: scenario override"] if by("override") else [])
    # the first week in which money moves: the first row whose amount is not zero to the cent. A month at zero still has
    # its rows in Schedule, dated and worth nothing; they are not a cash flow, and are not counted as one here.
    wk = lambda kind: (lambda x: int(x.week.min()) if len(x) else None)(lines[(lines.kind == kind) & (lines.amount.round(2) != 0)])
    first = [f"{label} first in week {wk(kind)}" if wk(kind) else f"no {label} within the {int(lines.week.max())} weeks"
             for kind, label in (("new_sales", "receipts from new sales"), ("new_freight", "freight payments"), ("new_purchases", "inventory payments"))]
    for k, (a, why, own) in enumerate([
        ("; ".join(parts), "Drives " + ", ".join(first) + " (first non-zero cash flow of each kind, in this run)", "Maya Brooks"),
        ("Inventory purchases = 3-month trailing ratio to revenue", "Purchases are seasonal; backtest shows the ratio rose from 0.50 (Jul-Sep) to 0.61 (Oct-Dec)", "Maya Brooks"),
        ("Dealer collection days = average of customer medians", "Largest receipts driver; slow payers move weeks", "Tom Okafor"),
        ("Downside = revenue -15%: receipts from new sales, new inventory purchases and the freight tied to those sales fall in step; open invoices, payroll, rent, debt service and fixed contract payments unchanged", "Defines the downside the CFO reviews", "Elaine Park"),
        ("Late dealers = every dealer receipt 10 days later; nothing else changes", "Tests the largest receipts driver without changing sales", "Elaine Park"),
        ("Bayview CAM shortfall = landlord's estimate ($18,420.00); replace with the statement due January 29, 2027", "An estimate until the statement arrives", "Marcus Webb"),
        ("Contract items per Contracts sheet; Northbeam monthly fee ends Dec 2026", "Three items worth $242,675.25 in weeks 3-7", "Marcus Webb"),
        ("Open AR older than 90 days excluded and listed for review", "Prevents counting cash that may not come", "Tom Okafor")], 1):
        L.append([k, a, why, own, "", ""])
    for col, w in zip("ABCDEF", (4, 60, 80, 14, 14, 12)): L.column_dimensions[col].width = w
    for sh in wb.worksheets:
        for rowc in sh.iter_rows():
            for c in rowc:
                if c.font is None or c.font.name != "Arial": c.font = Font(name="Arial", bold=c.font.bold if c.font else False, color=c.font.color if c.font else None)
    wb.save(out)
    return out

def paste_values(src_recalculated, out):
    """Break It version: every formula replaced by the value it last showed."""
    from openpyxl import load_workbook
    vals = load_workbook(src_recalculated, data_only=True); wb = load_workbook(src_recalculated)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="): c.value = vals[ws.title][c.coordinate].value
    wb.save(out)

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("data"); a.add_argument("asof"); a.add_argument("out"); a.add_argument("--paste-values-from"); a.add_argument("--rec-dir")
    x = a.parse_args()
    try:
        if x.paste_values_from: paste_values(x.paste_values_from, x.out)
        else: main(x.data, x.asof, x.out, rec_dir=x.rec_dir)
    except (ValueError, sf.SourceError) as e: print(f"WORKBOOK NOT BUILT: {e}"); sys.exit(2)
    print("written", x.out)
