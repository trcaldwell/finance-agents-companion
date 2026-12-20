"""fx_and_opening_tests.py - Tests of the FX check and of the book balance's starting point (Chapter 6).
Run from /chapters/ch06: python fx_and_opening_tests.py  (writes fx_and_opening_tests.txt)"""
import os, sys, json, shutil, subprocess, tempfile
import pandas as pd
R = os.path.abspath("../.."); D = f"{R}/data/harborline"; S = f"{R}/skills/bank-reconciliation/scripts"
out = []; ok = True
def say(s): print(s); out.append(s)
def fx(data, month="2026-12", extra=(), keep=False):
    o = tempfile.mkdtemp(); subprocess.run([sys.executable, f"{S}/fx_check.py", data, "--out", o, "--month", month, *extra], capture_output=True, check=True)
    st = json.load(open(f"{o}/fx_check_status.json")); ex = pd.read_csv(f"{o}/fx_rate_exceptions.csv")
    if keep: return st, ex, o
    shutil.rmtree(o); return st, ex
def copy(): t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "ANSWERS")); return t, f"{t}/d"
rates = {int(k): v for k, v in json.load(open(f"{D}/fx_rates_2026.json"))["gbpusd_monthly_avg"].items()}
# the January 14 payment (line 281, booked at 1.268 = the January average), rebooked at rates around the 2% line
for label, rate, flagged in (("+2.000%", rates[1] * 1.02, False), ("+2.004%", 1.29341072, True), ("-2.000%", rates[1] * 0.98, False), ("-2.004%", rates[1] * (1 - 0.02004), True)):
    t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv"); g.loc[g.line_id == 281, "fx_rate"] = rate
    g.loc[g.line_id == 281, "credit"] = round(g.loc[g.line_id == 281, "amount_local"].iloc[0] * rate, 2); g.to_csv(f"{d}/gl_2026.csv", index=False)   # USD follows the rate
    st, ex = fx(d); got = 281 in set(ex.line_id); good = got == flagged; ok &= good
    say(f"Rate {rate:.8f} ({label} from {rates[1]}): {'flagged' if got else 'not flagged'}, expected {'flagged' if flagged else 'not flagged'} -> {'OK' if good else 'UNEXPECTED'}")
    shutil.rmtree(t)
t, d = copy(); j = json.load(open(f"{d}/fx_rates_2026.json")); del j["gbpusd_monthly_avg"]["3"]; json.dump(j, open(f"{d}/fx_rates_2026.json", "w"))
st, ex = fx(d); n = int((ex.reason == "no benchmark for the month").sum()); good = n > 0; ok &= good
say(f"March average removed: {n} March lines reported 'no benchmark' -> {'OK' if good else 'UNEXPECTED'}"); shutil.rmtree(t)
# GBP: two offsetting errors in one month pass the net-movement test and fail line by line
t, d = copy(); b = pd.read_csv(f"{d}/bank_barclays_gbp_2026.csv"); dec = b[b.date.str.startswith("2026-11")].index[:2]
b.loc[dec[0], "amount_gbp"] += 100; b.loc[dec[1], "amount_gbp"] -= 100
b.loc[dec[0]:dec[1] - 1, "balance_gbp"] += 100   # balances follow the statement's own arithmetic
b.to_csv(f"{d}/bank_barclays_gbp_2026.csv", index=False); st, ex = fx(d)
good = st["gbp_movement_difference"] == 0 and st["gbp_unmatched_lines"] == 4 and not st["gbp_reconciled"]; ok &= good
say(f"Two November statement lines +GBP 100 and -GBP 100: net movement difference {st['gbp_movement_difference']}, unmatched lines {st['gbp_unmatched_lines']}, reconciled {st['gbp_reconciled']} -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t)
# opening book balance read from the ledger: +$1 on the opening debit to 1000, balanced by +$1 on an opening credit
t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv")
g.loc[(g.account == 1000) & (g.source == "OPENING"), "debit"] += 1; g.loc[(g.account == 2100) & (g.source == "OPENING"), "credit"] += 1; g.to_csv(f"{d}/gl_2026.csv", index=False)
o = f"{t}/out"; subprocess.run([sys.executable, f"{S}/reconcile.py", d, f"{R}/skills/bank-reconciliation/references/aliases.csv", o, "--version", "v2.1"], capture_output=True, check=True)
rec = pd.read_csv(f"{o}/reconciliations_v2.1.csv").set_index("month").loc["2026-12"]
good = round(rec.book_balance, 2) == 5142145.90 and round(rec.difference, 2) == -1.00; ok &= good
say(f"Opening debit to 1000 +$1, offset in 2100: book balance {rec.book_balance:,.2f}, difference {rec.difference:,.2f} (expected 5,142,145.90 and -1.00) -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t)
# the booked rate on the Tidewater payment (line 7842): every way it can be wrong, and the one way it is right
say("\nLine 7842 (Tidewater, GBP 16,701.84, booked at 1.53): what the check reports")
def g7842(fn):
    t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv"); fn(g); g.to_csv(f"{d}/gl_2026.csv", index=False); st, ex = fx(d); shutil.rmtree(t)
    e = ex[ex.line_id == 7842]; return st, (e.kind.iloc[0] if len(e) else "none"), (e.reason.iloc[0] if len(e) else "")
def corrected(g):
    g.loc[g.line_id == 7842, ["fx_rate", "credit"]] = [1.352, 22580.89]; je = g[g.je_id == "JE-26-04698"]; loss = je[je.account == 7100].index
    if len(loss): g.loc[loss, "debit"] = 300.64
for name, fn, exp in [("as booked (1.53)", lambda g: None, "rate"),
                      ("rate empty", lambda g: g.__setitem__("fx_rate", g.fx_rate.where(g.line_id != 7842)), "data"),
                      ("rate 0", lambda g: g.__setitem__("fx_rate", g.fx_rate.where(g.line_id != 7842, 0.0)), "data"),
                      ("rate -1.53", lambda g: g.__setitem__("fx_rate", g.fx_rate.where(g.line_id != 7842, -1.53)), "data"),
                      ("rate 1.352, USD cash credit unchanged", lambda g: g.__setitem__("fx_rate", g.fx_rate.where(g.line_id != 7842, 1.352)), "data"),
                      ("entry fully corrected at 1.352", corrected, "none")]:
    st, kind, why = g7842(fn); good = kind == exp; ok &= good
    say(f"  {name:<40} expected {exp:<5} got {kind:<5} fx verified {st['fx_verified']!s:<5} {'OK' if good else 'UNEXPECTED'}  {why}")
t, d = copy(); j = json.load(open(f"{d}/fx_rates_2026.json")); del j["gbpusd_monthly_avg"]["10"]; json.dump(j, open(f"{d}/fx_rates_2026.json", "w"))
st, ex = fx(d); k = ex[ex.line_id == 7842].kind.iloc[0]; good = k == "benchmark" and not st["fx_verified"]; ok &= good
say(f"  {'October average removed':<40} expected benchmark got {k} fx verified {st['fx_verified']} {'OK' if good else 'UNEXPECTED'}"); shutil.rmtree(t)

# the cut-off: what happens after the month end can never change the month's output
say("\nCut-off: September run, with October to December changed")
t, d = copy(); st0, ex0, o0 = fx(d, "2026-09", keep=True)
g = pd.read_csv(f"{d}/gl_2026.csv"); g[g.date < "2026-10-01"].to_csv(f"{d}/gl_2026.csv", index=False)
b = pd.read_csv(f"{d}/bank_barclays_gbp_2026.csv"); b[b.date < "2026-10-01"].to_csv(f"{d}/bank_barclays_gbp_2026.csv", index=False)
st1, ex1, o1 = fx(d, "2026-09", keep=True)
same = all(open(f"{o0}/{f}").read() == open(f"{o1}/{f}").read() for f in ("fx_rate_exceptions.csv", "gbp_monthly.csv", "gbp_unmatched.csv", "gbp_ambiguous.csv"))
good = same and 7842 not in set(ex0.line_id); ok &= good
say(f"  October-December lines removed: September outputs identical {same}; Tidewater (October 1) in September's exceptions: {7842 in set(ex0.line_id)} -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(o0); shutil.rmtree(o1); shutil.rmtree(t)
st, ex = fx(D, "2026-12"); e = ex[ex.line_id == 7842]
good = len(e) == 1 and e.scope.iloc[0] == "from an earlier month" and e.status.iloc[0] == "open" and e.origin_date.iloc[0] == "2026-10-01" and st["open_from_earlier"] == 1; ok &= good
say(f"  December run: Tidewater listed {len(e)} time(s), scope '{e.scope.iloc[0]}', status {e.status.iloc[0]}, origin {e.origin_date.iloc[0]}, open from earlier {st['open_from_earlier']} -> {'OK' if good else 'UNEXPECTED'}")

# the GBP opening: from the statement it is assumed; only an independent opening catches a shift of every balance
say("\nGBP opening")
t, d = copy(); b = pd.read_csv(f"{d}/bank_barclays_gbp_2026.csv"); b["balance_gbp"] += 10000; b.to_csv(f"{d}/bank_barclays_gbp_2026.csv", index=False)
st_a, _ = fx(d); st_b, _ = fx(d, extra=("--opening-gbp", "186420.00"))
good = st_a["gbp_reconciled"] and not st_a["opening_independent"] and not st_b["gbp_reconciled"] and st_b["gbp_closing_difference"] == -10000.0; ok &= good
say(f"  Every statement balance +GBP 10,000, no opening supplied: reconciled {st_a['gbp_reconciled']}, opening '{st_a['opening']}'")
say(f"  Same, with --opening-gbp 186,420.00 (prior signed reconciliation): reconciled {st_b['gbp_reconciled']}, closing difference {st_b['gbp_closing_difference']:,.2f} -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t)
def two_alike(with_refs):
    t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv"); b = pd.read_csv(f"{d}/bank_barclays_gbp_2026.csv"); n = g.line_id.max()
    base = g[(g.account == 1020) & (g.debit > 0)].iloc[0].to_dict()
    for k, (dt, ref) in enumerate([("2026-11-10", "UK-REF-A"), ("2026-11-11", "UK-REF-B")], 1):
        g = pd.concat([g, pd.DataFrame([dict(base, line_id=n + k, je_id=f"JE-T-{k}", date=dt, doc_ref=ref, debit=round(5000 * 1.3, 2), credit=0.0, amount_local=5000.0, fx_rate=1.3, source="CASH_RECEIPT")])])
        b = pd.concat([b, pd.DataFrame([dict(bank_txn_id=f"BART{k}", date=dt, description=f"BACS RECEIPT {ref if with_refs else 'UK DEALER'}", amount_gbp=5000.0, balance_gbp=0.0)])])
    g.to_csv(f"{d}/gl_2026.csv", index=False); b.to_csv(f"{d}/bank_barclays_gbp_2026.csv", index=False); st, _ = fx(d); shutil.rmtree(t); return st
sa, sb = two_alike(False), two_alike(True)
good = sa["gbp_ambiguous_lines"] >= 1 and sb["gbp_ambiguous_lines"] == 0; ok &= good
say(f"  Two GBP 5,000 receipts a day apart, statement without references: {sa['gbp_ambiguous_lines']} matched on amount only (held for review); with references: {sb['gbp_ambiguous_lines']} -> {'OK' if good else 'UNEXPECTED'}")
# the statement's own arithmetic: a middle balance changed, closing balance intact
t, d = copy(); b = pd.read_csv(f"{d}/bank_barclays_gbp_2026.csv"); b.loc[b.bank_txn_id == "BAR00002", "balance_gbp"] += 50000; b.to_csv(f"{d}/bank_barclays_gbp_2026.csv", index=False)
st, _ = fx(d); good = st["statement_continuity"] == "broken at BAR00002" and not st["gbp_reconciled"]; ok &= good
say(f"  BAR00002 balance +GBP 50,000 (206,431.19 -> 256,431.19), closing balance unchanged: running balance {st['statement_continuity']}, reconciled {st['gbp_reconciled']} -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t)

# a remeasurement corrects the dollar carrying amount of a line and moves no pounds: it never looks for a bank line.
# Corrections are summed per original line against the correction required at the documented rate; a journal counts only whole.
say("\nRemeasurements (entries with no pounds), summed per original line")
def remeas(fn, conf=None):
    t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv"); n = g.line_id.max(); g = pd.concat([g, pd.DataFrame(fn(n))]); g.to_csv(f"{d}/gl_2026.csv", index=False)
    if conf is not None: pd.DataFrame(conf).to_csv(f"{d}/fx_confirmations.csv", index=False)
    st, ex = fx(d); shutil.rmtree(t); return st, ex
def f6(n, src="FX_REMEASURE", amt=2972.93, desc="F6 remeasurement of the Tidewater payment; USD remeasurement, pounds unchanged; remeasures line 7842 at rate 1.352",
       je="JE-27-9003", date="2026-12-31", entity="HSC-UK", local=0.0, counter=7100):
    base = dict(je_id=je, date=date, entity=entity, party="Tidewater Fasteners Ltd.", doc_ref="F6", currency="GBP", fx_rate=float("nan"), source=src, description=desc)
    return [dict(base, line_id=n + 1, account=1020, account_name="Cash - GBP Operating", debit=amt, credit=0.0, amount_local=local),
            dict(base, line_id=n + 2, account=counter, account_name="FX Gain/Loss" if counter == 7100 else "Other", debit=0.0, credit=amt, amount_local=0.0)]
C = lambda rate, ev="BoA advice FX-7842", by="J. Ortiz", on="2027-01-06": [dict(line_id=7842, confirmed_rate=rate, evidence=ev, confirmed_by=by, confirmed_on=on)]
two = lambda a1, a2, d2="2026-12-30": (lambda n: f6(n, amt=a1) + [dict(r, line_id=r["line_id"] + 2) for r in f6(n, amt=a2, je="JE-27-9004", date=d2)])
for name, rows, conf, exp in [
        ("F6 posted at 1.352 for the full $2,972.93", f6, None, ("resolved", "", True)),
        ("F6 proposed by the close (CLOSE_ADJ)", lambda n: f6(n, "CLOSE_ADJ"), None, ("proposed (pro forma)", "", True)),
        ("Posted for $2,000.00 only", lambda n: f6(n, amt=2000.0), None, ("open", "under-corrected", False)),
        ("Two partial journals, $1,500.00 + $1,472.93", two(1500.0, 1472.93), None, ("resolved", "", True)),
        ("Posted twice for $2,972.93 (over-correction)", two(2972.93, 2972.93), None, ("open", "over-corrected", False)),
        ("Counter-line on 6100 instead of 7100", lambda n: f6(n, counter=6100), None, ("open", "", False)),
        ("Pounds left blank instead of an explicit 0", lambda n: f6(n, local=float("nan")), None, ("open", "", False)),
        ("Dated 2026-09-30, before the original line", lambda n: f6(n, date="2026-09-30"), None, ("open", "", False)),
        ("Posted to entity HSC-US", lambda n: f6(n, entity="HSC-US"), None, ("open", "", False)),
        ("No rate stated in the description", lambda n: f6(n, desc="F6; remeasures line 7842"), None, ("open", "", False)),
        ("A GBP line with no pounds, no rate and no link", lambda n: f6(n, src="BANK", desc="Adjustment"), None, ("open", "", False)),
        ("Bank confirms 1.3500, nothing posted", lambda n: [], C(1.35), ("open", "", True)),
        ("Bank confirms 1.3500, F6 posted at 1.3500 for $3,006.34", lambda n: f6(n, amt=3006.34, desc="F6; remeasures line 7842 at rate 1.35"), C(1.35), ("resolved", "", True)),
        ("Bank confirms 1.3500, F6 posted at 1.352", f6, C(1.35), ("open", "rate other than the bank", False)),
        ("Bank confirms the booked 1.53", lambda n: [], C(1.53), ("resolved", "no correction", True)),
        ("Confirmation without evidence", lambda n: [], C(1.35, ev=""), ("open", "", False))]:
    st, ex = remeas(rows, conf); e = ex[(ex.line_id == 7842) & ex.status.notna()].iloc[0] if len(ex[ex.line_id == 7842]) else None
    status = str(e.status) if e is not None else "none"; txt = f"{e.reason} {e.resolution}" if e is not None else ""
    good = status == exp[0] and exp[1] in txt and st["fx_verified"] == exp[2] and (st["open_from_earlier"] == 0 if exp[0] != "open" else True)
    if name.startswith("Bank confirms 1.3500, nothing"): good &= abs(float(e.residual) - 3006.34) < 0.005
    if name.startswith("Two partial"): good &= "JE-27-9003;JE-27-9004" == str(e.journals)
    ok &= bool(good)
    say(f"  {name:<56} {status:<20} residual {float(e.residual) if e is not None and pd.notna(e.residual) else 0:>9,.2f}; fx verified {st['fx_verified']}; open exceptions {st['open_exceptions']} -> {'OK' if good else 'UNEXPECTED'}")
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("fx_and_opening_tests.txt", "w").write("\n".join(out) + "\n")
sys.exit(0 if ok else 1)
