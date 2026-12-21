"""backtest.py - Compares a 13-week forecast with what the bank statement shows.
Usage: python backtest.py DATA_DIR AS_OF forecast_lines.csv
Reports weekly receipts, payments, and ending balance: forecast vs actual, MAPE, bias, and a category comparison."""
import sys, pandas as pd, numpy as np
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import forecast_engine as fe

def bank_category(desc, amt):
    d = desc.upper()
    if amt > 0: return "Receipts: Dealers" if "LOCKBOX" in d else "Receipts: Web" if "SHOPIFY" in d else "Receipts: Amazon" if "AMAZON" in d else "Receipts: other"
    if "ADP" in d: return "Payments: payroll"
    if "LOAN" in d: return "Payments: loan"
    if "ANALYSIS FEE" in d: return "Payments: bank fees"
    if any(k in d for k in ("UPS", "FEDEX", "SEABOARD")): return "Payments: freight"
    if any(k in d for k in ("HARBOR LIGHT", "GULFSTREAM", "BAYLINE", "COASTLINE", "SUMMIT", "RIVERBEND", "NORTHFORK", "GRANITE", "IRONWOOD")): return "Payments: inventory"
    if d.startswith("CHECK"): return "Payments: checks (inventory and services)"
    return "Payments: operating vendors"

def run(data, asof, lines_path, weeks=13, quiet=False):
    A = pd.Timestamp(asof); end = A + pd.Timedelta(days=7 * weeks)
    lines = sf.table(lines_path, parse_dates=["date"])
    b = sf.read(f"{data}/bank_boa_operating_2026.csv")
    opening = fe.statement_balance(b, A)
    b = b[(b.date > A) & (b.date <= end)].copy(); b["week"] = ((b.date - A).dt.days - 1) // 7 + 1
    f = fe.weekly(lines, opening, A, weeks); act, _ = fe.actual_weekly(data, A, weeks)
    out = pd.DataFrame({"week_start": f.week_start,
        "fc_receipts": f["Total receipts"], "act_receipts": act["Total receipts"],
        "fc_payments": f["Total payments"], "act_payments": act["Total payments"],
        "fc_ending": f["Ending balance"], "act_ending": act["Ending balance"]})
    out["ending_error"] = out.fc_ending - out.act_ending
    def mape(fc, ac):   # weeks with an actual of zero are left out (and counted): a percentage of zero means nothing
        keep = ac != 0
        return float((abs(fc[keep] - ac[keep]) / abs(ac[keep])).mean() * 100)
    m = dict(receipts_mape=mape(out.fc_receipts, out.act_receipts), payments_mape=mape(out.fc_payments, out.act_payments),
             weeks_excluded_from_mape=int((out.act_receipts == 0).sum() + (out.act_payments == 0).sum()),
             receipts_bias=float((out.fc_receipts.sum() - out.act_receipts.sum()) / out.act_receipts.sum() * 100),
             payments_bias=float((out.fc_payments.sum() - out.act_payments.sum()) / out.act_payments.sum() * 100),
             week13_ending_fc=float(out.fc_ending.iloc[-1]), week13_ending_act=float(out.act_ending.iloc[-1]),
             week13_error=float(out.ending_error.iloc[-1]), week13_error_pct=float(out.ending_error.iloc[-1] / out.act_ending.iloc[-1] * 100),
             max_abs_ending_error=float(out.ending_error.abs().max()))
    # category totals over 13 weeks (checks shown together because the bank doesn't say who a check paid)
    b["category"] = [bank_category(d, a) for d, a in zip(b.description, b.amount)]
    lines["category2"] = lines.category
    fc_cat = lines.groupby("category2").amount.sum()
    ac_cat = b.groupby("category").amount.sum()
    cats = pd.DataFrame({"forecast": fc_cat, "actual": ac_cat}).fillna(0).round(2)
    if not quiet:
        print(out.round(0).to_string()); print(); print(cats.to_string()); print()
        for k, v in m.items(): print(f"{k}: {v:,.2f}")
    return out, m, cats

if __name__ == "__main__":
    out, m, cats = run(sys.argv[1], sys.argv[2], sys.argv[3])
    tag = sys.argv[3].replace("forecast_lines_", "").replace(".csv", "")
    out.to_csv(f"backtest_{tag}.csv"); cats.to_csv(f"backtest_categories_{tag}.csv")
    pd.Series(m).to_csv(f"backtest_metrics_{tag}.csv")
