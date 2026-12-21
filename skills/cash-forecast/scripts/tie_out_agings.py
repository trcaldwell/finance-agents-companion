"""tie_out_agings.py - The control that opens every forecast (Chapter 8): the engine's open AR and open AP lines,
document by document and in total, against the agings at the same date. Run it before the forecast goes anywhere.
Usage: python tie_out_agings.py DATA_DIR AS_OF forecast_lines.csv NET_RATE
Document key: counterparty and document number (customer|invoice for AR, vendor|invoice_no for AP), so one number used
by two suppliers is two documents. The agings carry USD amounts only, so currency is not part of the key here; the GBP
supplier is identified by name. A key that appears twice in an aging is an error, not two documents: the aging has no
instalment field. Explained differences, each shown on its own line: UK documents (entity HSC-UK, outside the
operating-account forecast), GBP supplier invoices (paid from the GBP account), AR over 90 days (listed, not forecast),
and the Amazon fee the model withholds (gross aging x net settlement rate, computed the same way as the engine).
Everything is compared to the cent with no tolerance, per document and in total; after the explained differences the
residual on each side must be zero. Anything else stops the forecast.
The agings exist only at December 31, 2026: for June and September there is no independent snapshot (status NOT TESTED),
and the engine's open items there are an internal reconstruction. When an aging is required (the forward forecast),
NOT TESTED is a stop, like a FAIL."""
import sys, os
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

def cents(x): return int(round(float(x) * 100))

def tie_out(lines, data, asof, net_rate):
    A = pd.Timestamp(asof)
    pa, pp = os.path.join(data, f"ar_aging_{A.date()}.csv"), os.path.join(data, f"ap_aging_{A.date()}.csv")
    have = [os.path.exists(pa), os.path.exists(pp)]
    if not any(have):
        return dict(status="NOT TESTED: no aging at this date (internal reconstruction only)"), [], None
    if not all(have):
        miss = [os.path.basename(p) for p, h in zip((pa, pp), have) if not h]
        return dict(status=f"FAIL: {', '.join(miss)} missing; the other aging exists at this date"), [f"{m} missing: the tie-out needs both agings" for m in miss], None
    try: ar, ap = sf.read(pa, kind="ar_aging", dates=False), sf.read(pp, kind="ap_aging", dates=False)   # whole and by contract: invoice numbers as text, amounts as numbers
    except sf.SourceError as e: return dict(status=f"FAIL: {e}"), [str(e)], None
    ar["key"] = ar.customer + "|" + ar.invoice; ap["key"] = ap.vendor + "|" + ap.invoice_no
    def eng(prefix, sign):
        x = lines[lines.basis.str.startswith(prefix)]
        k = x.key if "key" in x and x.key.notna().all() else x.basis.str.split().str[2]
        return (sign * x.assign(k=k).groupby("k").amount.sum())
    eng_ar, eng_ap = eng("open AR", 1), eng("open AP", -1)
    unexplained = []
    for side, d in (("AR", ar), ("AP", ap)):
        for k in sorted(set(d[d.key.duplicated()].key)): unexplained.append(f"{side} {k}: appears {int((d.key == k).sum())} times in the aging")
    rows = []; exp_ar = exp_ap = 0   # totals in cents, each document rounded once: the only rounding there is
    for r in ar.drop_duplicates("key").itertuples():
        if "UK" in r.customer: why, exp = "UK entity: outside the forecast", 0.0
        elif r.days_outstanding > 90: why, exp = "over 90 days: listed, not forecast", 0.0
        elif "Amazon" in r.customer: why, exp = "Amazon: forecast net of the modelled fee", r.open_amount * net_rate
        else: why, exp = "", r.open_amount
        got = float(eng_ar.get(r.key, 0.0)); exp_ar += cents(exp)
        rows.append(dict(side="AR", doc=r.key, aging=r.open_amount, expected=round(exp, 2), engine=round(got, 2), explained=why))
        if cents(got) != cents(exp): unexplained.append(f"AR {r.key}: aging {r.open_amount:,.2f}, expected {exp:,.2f}, engine {got:,.2f}")
    for d in sorted(set(eng_ar.index) - set(ar.key)): unexplained.append(f"AR {d}: in the engine, not in the aging ({eng_ar[d]:,.2f})")
    for r in ap.drop_duplicates("key").itertuples():
        why, exp = ("GBP supplier: paid from the GBP account", 0.0) if "Tidewater" in r.vendor else ("", r.open_amount_usd)
        got = float(eng_ap.get(r.key, 0.0)); exp_ap += cents(exp)
        rows.append(dict(side="AP", doc=r.key, aging=r.open_amount_usd, expected=round(exp, 2), engine=round(got, 2), explained=why))
        if cents(got) != cents(exp): unexplained.append(f"AP {r.key}: aging {r.open_amount_usd:,.2f}, engine {got:,.2f}")
    for d in sorted(set(eng_ap.index) - set(ap.key)): unexplained.append(f"AP {d}: in the engine, not in the aging ({eng_ap[d]:,.2f})")
    t = pd.DataFrame(rows)
    amz = ar[ar.customer.str.contains("Amazon")]
    summary = dict(rounding="each document rounded to the cent once; totals are sums of rounded documents", ar_documents=len(ar), ap_documents=len(ap), engine_ar_documents=len(eng_ar), engine_ap_documents=len(eng_ap),
                   ar_aging=round(ar.open_amount.sum(), 2), ar_uk=round(ar[ar.customer.str.contains("UK")].open_amount.sum(), 2),
                   ar_over_90=round(ar[(ar.days_outstanding > 90) & ~ar.customer.str.contains("UK")].open_amount.sum(), 2),
                   ar_us_gross=round(ar[~ar.customer.str.contains("UK")].open_amount.sum(), 2),
                   amazon_gross=round(amz.open_amount.sum(), 2), amazon_net=round(float(eng_ar[eng_ar.index.isin(amz.key)].sum()), 2),
                   dealers_web=round(float(eng_ar[~eng_ar.index.isin(amz.key)].sum()), 2), engine_ar_net=round(float(eng_ar.sum()), 2),
                   ap_aging=round(ap.open_amount_usd.sum(), 2), ap_gbp_vendor=round(ap[ap.vendor.str.contains("Tidewater")].open_amount_usd.sum(), 2),
                   engine_ap=round(float(eng_ap.sum()), 2))
    summary["amazon_fee_modelled"] = round(summary["amazon_net"] - summary["amazon_gross"], 2)
    eng_c = lambda e: sum(cents(v) for v in e.values)
    summary["ar_expected"] = exp_ar / 100; summary["ar_unexplained"] = (eng_c(eng_ar) - exp_ar) / 100
    summary["ap_expected"] = exp_ap / 100; summary["ap_unexplained"] = (eng_c(eng_ap) - exp_ap) / 100
    summary["ap_expected_from_totals"] = round(summary["ap_aging"] - summary["ap_gbp_vendor"], 2)
    for side in ("ar", "ap"):   # the residual after the explained differences is itself a test, not a figure to read
        if cents(summary[f"{side}_unexplained"]) != 0: unexplained.append(f"{side.upper()} total: residual {summary[f'{side}_unexplained']:+,.2f} after the explained differences")
    summary = {k: (float(v) if not isinstance(v, str) else v) for k, v in summary.items()}
    summary["status"] = "PASS" if not unexplained else f"FAIL: {len(unexplained)} unexplained differences"
    return summary, unexplained, t

if __name__ == "__main__":
    data, asof, lp, nr = sys.argv[1:5]
    s, u, *t = tie_out(sf.table(lp), data, asof, float(nr))
    for k, v in s.items(): print(f"{k}: {v}")
    for x in u: print("- " + x)
    sys.exit(0 if s["status"] == "PASS" or s["status"].startswith("NOT TESTED") else 2)
