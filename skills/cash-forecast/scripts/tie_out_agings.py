"""tie_out_agings.py - The control that opens every forecast (Chapter 8): the engine's open AR and open AP lines,
document by document and in total, against the agings at the same date. Run it before the forecast goes anywhere.
Usage: python tie_out_agings.py DATA_DIR AS_OF forecast_lines.csv NET_RATE
Explained differences, each shown on its own line: UK documents (entity HSC-UK, outside the operating-account forecast),
GBP supplier invoices (paid from the GBP account), AR over 90 days (listed, not forecast), and the Amazon fee the
model withholds (gross aging x (1 - net settlement rate)). Anything else is unexplained and stops the forecast.
The agings exist only at December 31, 2026: for June and September there is no independent snapshot, and the engine's
open items there are an internal reconstruction from the ledger and the register at that date."""
import sys, os
import pandas as pd

def cents(x): return int(round(float(x) * 100))

def tie_out(lines, data, asof, net_rate):
    A = pd.Timestamp(asof)
    pa, pp = os.path.join(data, f"ar_aging_{A.date()}.csv"), os.path.join(data, f"ap_aging_{A.date()}.csv")
    if not (os.path.exists(pa) and os.path.exists(pp)):
        return dict(status="NOT TESTED: no aging at this date (internal reconstruction only)"), [], None
    ar, ap = pd.read_csv(pa), pd.read_csv(pp)
    eng_ar = lines[lines.basis.str.startswith("open AR")].assign(doc=lambda d: d.basis.str.split().str[2]).groupby("doc").amount.sum()
    eng_ap = (-lines[lines.basis.str.startswith("open AP")].assign(doc=lambda d: d.basis.str.split().str[2]).groupby("doc").amount.sum())
    rows, unexplained = [], []
    for r in ar.itertuples():
        e = eng_ar.get(r.invoice)
        if "UK" in r.customer: why, exp = "UK entity: outside the forecast", 0.0
        elif r.days_outstanding > 90: why, exp = "over 90 days: listed, not forecast", 0.0
        elif "Amazon" in r.customer: why, exp = "Amazon: forecast net of the modelled fee", round(r.open_amount * net_rate, 2)
        else: why, exp = "", r.open_amount
        got = 0.0 if e is None else e
        rows.append(dict(side="AR", doc=r.invoice, party=r.customer, aging=r.open_amount, engine=got, explained=why))
        if abs(cents(got) - cents(exp)) > 1: unexplained.append(f"AR {r.invoice} {r.customer}: aging {r.open_amount:,.2f}, engine {got:,.2f}")
    for d in set(eng_ar.index) - set(ar.invoice): unexplained.append(f"AR {d}: in the engine, not in the aging ({eng_ar[d]:,.2f})")
    for r in ap.itertuples():
        e = eng_ap.get(r.invoice_no)
        why, exp = ("GBP supplier: paid from the GBP account", 0.0) if "Tidewater" in r.vendor else ("", r.open_amount_usd)
        got = 0.0 if e is None else e
        rows.append(dict(side="AP", doc=r.invoice_no, party=r.vendor, aging=r.open_amount_usd, engine=got, explained=why))
        if abs(cents(got) - cents(exp)) > 0: unexplained.append(f"AP {r.invoice_no} {r.vendor}: aging {r.open_amount_usd:,.2f}, engine {got:,.2f}")
    for d in set(eng_ap.index) - set(ap.invoice_no): unexplained.append(f"AP {d}: in the engine, not in the aging ({eng_ap[d]:,.2f})")
    t = pd.DataFrame(rows)
    amz = ar[ar.customer.str.contains("Amazon")]
    summary = dict(ar_aging=round(ar.open_amount.sum(), 2), ar_uk=round(ar[ar.customer.str.contains("UK")].open_amount.sum(), 2),
                   ar_over_90=round(ar[(ar.days_outstanding > 90) & ~ar.customer.str.contains("UK")].open_amount.sum(), 2),
                   ar_us_gross=round(ar[~ar.customer.str.contains("UK")].open_amount.sum(), 2),
                   amazon_gross=round(amz.open_amount.sum(), 2), amazon_net=round(float(eng_ar[eng_ar.index.isin(amz.invoice)].sum()), 2),
                   dealers_web=round(float(eng_ar[~eng_ar.index.isin(amz.invoice)].sum()), 2), engine_ar_net=round(float(eng_ar.sum()), 2),
                   ap_aging=round(ap.open_amount_usd.sum(), 2), ap_gbp_vendor=round(ap[ap.vendor.str.contains("Tidewater")].open_amount_usd.sum(), 2),
                   engine_ap=round(float(eng_ap.sum()), 2))
    summary["amazon_fee_modelled"] = round(summary["amazon_net"] - summary["amazon_gross"], 2)
    summary["ap_expected"] = round(summary["ap_aging"] - summary["ap_gbp_vendor"], 2)
    summary["ap_unexplained"] = round(summary["engine_ap"] - summary["ap_expected"], 2)
    summary = {k: (float(v) if not isinstance(v, str) else v) for k, v in summary.items()}
    summary["status"] = "PASS" if not unexplained else f"FAIL: {len(unexplained)} unexplained differences"
    return summary, unexplained, t

if __name__ == "__main__":
    data, asof, lp, nr = sys.argv[1:5]
    s, u, *t = tie_out(pd.read_csv(lp), data, asof, float(nr))
    for k, v in s.items(): print(f"{k}: {v}")
    for x in u: print("- " + x)
    sys.exit(0 if s["status"] in ("PASS",) or s["status"].startswith("NOT TESTED") else 2)
