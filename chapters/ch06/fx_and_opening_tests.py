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
say("\nRemeasurements and bank confirmations for line 7842, read at the review of January 8, 2027 (--evidence-through)")
def remeas(fn, conf=None, evid="2027-01-08", edit=None):
    t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv")
    if edit: edit(g)
    n = g.line_id.max(); g = pd.concat([g, pd.DataFrame(fn(n))]); g.to_csv(f"{d}/gl_2026.csv", index=False)
    if conf is not None: pd.DataFrame(conf).to_csv(f"{d}/fx_confirmations.csv", index=False)
    st, ex = fx(d, extra=("--evidence-through", evid) if evid else ()); shutil.rmtree(t); return st, ex
def f6(n, src="FX_REMEASURE", amt=2972.93, desc="F6 remeasurement of the Tidewater payment; USD remeasurement, pounds unchanged; remeasures line 7842 at rate 1.352",
       je="JE-27-9003", date="2026-12-31", entity="HSC-UK", local=0.0, counter=7100, entity2=None, local2=0.0):
    base = dict(je_id=je, date=date, entity=entity, party="Tidewater Fasteners Ltd.", doc_ref="F6", currency="GBP", fx_rate=float("nan"), source=src, description=desc)
    return [dict(base, line_id=n + 1, account=1020, account_name="Cash - GBP Operating", debit=amt, credit=0.0, amount_local=local),
            dict(base, line_id=n + 2, account=counter, account_name="FX Gain/Loss" if counter == 7100 else "Other", debit=0.0, credit=amt, amount_local=local2, entity=entity2 or entity)]
def C(rate, ev="SIMULATED: Barclays advice FX-7842", by="J. Ortiz", on="2027-01-06", line=7842, **kw): return [dict(dict(line_id=line, confirmed_rate=rate, evidence=ev, confirmed_by=by, confirmed_on=on), **kw)]
two = lambda a1, a2, d2="2026-12-30": (lambda n: f6(n, amt=a1) + [dict(r, line_id=r["line_id"] + 2) for r in f6(n, amt=a2, je="JE-27-9004", date=d2)])
none = lambda n: []
K = dict(evidence="SIMULATED: Barclays advice", confirmed_by="Marcus Webb", line_id=7842)
AB = [dict(K, confirmation_id="A", confirmed_rate=1.53, confirmed_on="2027-01-06", supersedes=""), dict(K, confirmation_id="B", confirmed_rate=1.35, confirmed_on="2027-01-07", supersedes="A")]
DB = [dict(K, confirmation_id="D", confirmed_rate=1.53, confirmed_on="2027-02-01", supersedes=""), dict(K, confirmation_id="B", confirmed_rate=1.35, confirmed_on="2027-01-06", supersedes="")]
ABC = [dict(K, confirmation_id="A", confirmed_rate=1.53, confirmed_on="2027-01-05", supersedes=""), dict(K, confirmation_id="B", confirmed_rate=1.40, confirmed_on="2027-01-06", supersedes="A"),
       dict(K, confirmation_id="C", confirmed_rate=1.35, confirmed_on="2027-01-07", supersedes="B")]
CYC = [dict(K, confirmation_id="A", confirmed_rate=1.53, confirmed_on="2027-01-06", supersedes="B"), dict(K, confirmation_id="B", confirmed_rate=1.35, confirmed_on="2027-01-06", supersedes="A")]
AT = lambda r: f"F6; USD remeasurement, pounds unchanged; remeasures line 7842 at rate {r}"
G = [("One account per line: posted corrections against the correction required", [
        ("F6 posted at 1.352 for the full $2,972.93, no confirmation on file", f6, None, ("resolved", "bank confirmation of the rate is not on file", True), {}, lambda st, e: st["resolved_without_bank_confirmation"] == [7842]),
        ("The same, with the bank's confirmation of 1.352 on file", f6, C(1.352), ("resolved", "", True), {}, lambda st, e: st["resolved_without_bank_confirmation"] == []),
        ("Posted for $2,000.00 only", lambda n: f6(n, amt=2000.0), None, ("open", "under-corrected", False), {}, None),
        ("Two partial journals, $1,500.00 + $1,472.93", two(1500.0, 1472.93), None, ("resolved", "", True), {}, lambda st, e: str(e.journals) == "JE-27-9003;JE-27-9004"),
        ("Posted twice for $2,972.93 (over-correction)", two(2972.93, 2972.93), None, ("open", "over-corrected", False), {}, lambda st, e: "JE-27-9004" in str(e.journals)),
        ("Posted $2,972.93 stating \"at rate 1.53\" (at 1.53 nothing is due)", lambda n: f6(n, desc=AT(1.53)), None, ("open", "required +0.00 at 1.53", False), {}, None),
        ("Posted $3,006.34 at 1.35, no confirmation on file", lambda n: f6(n, amt=3006.34, desc=AT(1.35)), None, ("resolved", "not on file", True), {}, lambda st, e: st["resolved_without_bank_confirmation"] == [7842])]),
     ("A journal counts only whole", [
        ("Counter-line on 6100 instead of 7100", lambda n: f6(n, counter=6100), None, ("open", "", False), {}, None),
        ("Pounds left blank on the cash leg", lambda n: f6(n, local=float("nan")), None, ("open", "", False), {}, None),
        ("7100 leg carries 130 in local currency", lambda n: f6(n, local2=130.0), None, ("open", "moves no pounds on either leg", False), {}, None),
        ("7100 leg in HSC-US, cash leg in HSC-UK", lambda n: f6(n, entity2="HSC-US"), None, ("open", "7100 leg is in HSC-US", False), {}, None),
        ("Both legs posted to HSC-US", lambda n: f6(n, entity="HSC-US"), None, ("open", "", False), {}, None),
        ("Dated 2026-09-30, before the payment date", lambda n: f6(n, date="2026-09-30"), None, ("open", "", False), {}, None),
        ("Dated 2026-10-01, the payment date itself", lambda n: f6(n, date="2026-10-01"), None, ("resolved", "", True), {}, None),
        ("No rate stated in the description", lambda n: f6(n, desc="F6; remeasures line 7842"), None, ("open", "", False), {}, None),
        ("A GBP line with no pounds, no rate and no link", lambda n: f6(n, src="BANK", desc="Adjustment"), None, ("open", "", False), {}, None)]),
     ("A proposal is not a posting", [
        ("F6 proposed by the close (CLOSE_ADJ) for the whole $2,972.93", lambda n: f6(n, "CLOSE_ADJ"), None, ("proposed (pro forma)", "awaiting posting", True), {},
         lambda st, e: (st["open_exceptions"], st["awaiting_posting"], st["unresolved_exceptions"], st["rate_exceptions_resolved"]) == (0, 1, 1, 0) and abs(float(e.residual) - 2972.93) < 0.005),
        ("A pro forma proposal of $100.00 already in the ledger read", lambda n: f6(n, "CLOSE_ADJ", amt=100.0), None, ("open", "can't be established", False), {}, None)]),
     ("Bank confirmations: complete, dated between the payment and the review, and not in conflict", [
        ("Bank confirms 1.3500, nothing posted", none, C(1.35), ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 3006.34) < 0.005),
        ("Bank confirms 1.3500, F6 posted at 1.3500 for $3,006.34", lambda n: f6(n, amt=3006.34, desc=AT(1.35)), C(1.35), ("resolved", "", True), {}, None),
        ("Bank confirms 1.3500, F6 posted at 1.352", f6, C(1.35), ("open", "rate other than the bank", False), {}, None),
        ("Bank confirms 1.55, nothing posted (the other direction)", none, C(1.55), ("open", "", True), {}, lambda st, e: abs(float(e.residual) + 334.03) < 0.005),
        ("Bank confirms the booked 1.53", none, C(1.53), ("resolved", "no correction", True), {}, None),
        ("Confirmation without evidence", none, C(1.35, ev=""), ("open", "incomplete", False), {}, None),
        ("1.53 dated 2027-02-01, after the review day", none, C(1.53, on="2027-02-01"), ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 2972.93) < 0.005 and len(st["confirmations_not_counted"]) == 1),
        ("1.53 dated 2026-09-01, before the payment", none, C(1.53, on="2026-09-01"), ("open", "before the line's date", False), {}, None),
        ("Two confirmations of January 6: 1.3500, then 1.53", none, C(1.35) + C(1.53, ev="SIMULATED: Barclays advice FX-7842b"), ("open", "conflicting confirmations", False), {}, None),
        ("The same two rows in the other order", none, C(1.53, ev="SIMULATED: Barclays advice FX-7842b") + C(1.35), ("open", "conflicting confirmations", False), {}, None),
        ("1.3500 (C1, Jan 5), replaced by 1.53 (C2, Jan 6, supersedes C1)", none, C(1.35, on="2027-01-05", confirmation_id="C1", supersedes="") + C(1.53, confirmation_id="C2", supersedes="C1"), ("resolved", "no correction", True), {}, None),
        ("The same two rows in the other order (supersedes)", none, C(1.53, confirmation_id="C2", supersedes="C1") + C(1.35, on="2027-01-05", confirmation_id="C1", supersedes=""), ("resolved", "no correction", True), {}, None),
        ("A (1.53, Jan 6), B (1.3500, Jan 7, supersedes A): rows A, B", none, AB, ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 3006.34) < 0.005 and e.confirmation_id == "B" and "A (1.53, 2027-01-06) superseded by B" in str(e.confirmations_excluded)),
        ("The same, rows B, A", none, AB[::-1], ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 3006.34) < 0.005 and e.confirmation_id == "B"),
        ("B (1.3500, Jan 6) and D (1.53, Feb 1, after the review): rows D, B", none, DB, ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 3006.34) < 0.005 and e.confirmation_id == "B" and "D dated 2027-02-01" in str(e.confirmations_excluded)),
        ("The same, rows B, D", none, DB[::-1], ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 3006.34) < 0.005 and e.confirmation_id == "B"),
        ("Chain A <- B <- C (1.53, 1.40, 1.3500): rows A, B, C", none, ABC, ("open", "", True), {}, lambda st, e: e.confirmation_id == "C" and abs(float(e.residual) - 3006.34) < 0.005),
        ("The same chain, rows C, A, B", none, [ABC[2], ABC[0], ABC[1]], ("open", "", True), {}, lambda st, e: e.confirmation_id == "C" and abs(float(e.residual) - 3006.34) < 0.005),
        ("A supersedes B and B supersedes A (a cycle)", none, CYC, ("open", "supersedes cycle among confirmations A, B", False), {}, None),
        ("The same cycle, rows B, A", none, CYC[::-1], ("open", "supersedes cycle among confirmations A, B", False), {}, None),
        ("A supersedes itself", none, C(1.35, confirmation_id="A", supersedes="A"), ("open", "confirmation A supersedes itself", False), {}, None),
        ("B supersedes 'Z', an ID not in the file", none, C(1.35, confirmation_id="B", supersedes="Z"), ("open", "supersedes 'Z'", False), {}, None),
        ("A future record (Feb 1) with no name: outside the run, listed, the line not held", none, C(1.53, on="2027-02-01", by=""), ("open", "", True), {}, lambda st, e: abs(float(e.residual) - 2972.93) < 0.005 and len(st["confirmations_not_counted"]) == 1),
        ("Confirmation of January 6 read by the month-end cut (no --evidence-through)", none, C(1.53), ("open", "", True), dict(evid=None), lambda st, e: st["evidence_through"] == "2026-12-31" and len(st["confirmations_not_counted"]) == 1)]),
     ("The 2% screen flags unusual rates; a confirmation is compared even inside it (payment rebooked at 1.352, $22,580.89)", [
        ("Rebooked at 1.352, no confirmation", none, None, ("none", "", True), dict(edit=corrected), None),
        ("Rebooked at 1.352, bank confirms 1.3500", none, C(1.35), ("open", "inside the 2.0% screen", True), dict(edit=corrected), lambda st, e: abs(float(e.residual) - 33.41) < 0.005 and e.kind == "rate"),
        ("Rebooked at 1.352, bank confirms 1.352", none, C(1.352), ("none", "", True), dict(edit=corrected), None)])]
for title, cases in G:
    say(f" {title}")
    for name, rows, conf, exp, kw, extra in cases:
        st, ex = remeas(rows, conf, **kw); m = ex[ex.line_id == 7842]; e = m.iloc[0] if len(m) else None
        status = str(e.status) if e is not None else "none"; txt = f"{e.reason} {e.resolution}" if e is not None else ""
        good = status == exp[0] and exp[1] in txt and st["fx_verified"] == exp[2] and (st["open_from_earlier"] == 0 if exp[0] != "open" else True) and (extra is None or e is None or bool(extra(st, e)))
        ok &= bool(good)
        say(f"  {name:<76} {status:<20} residual {float(e.residual) if e is not None and pd.notna(e.residual) else 0:>9,.2f}; fx verified {st['fx_verified']!s:<5}; to investigate {st['open_exceptions']}, awaiting posting {st['awaiting_posting']}, unresolved {st['unresolved_exceptions']} -> {'OK' if good else 'UNEXPECTED'}")
t, d = copy(); pd.DataFrame(C(1.35)).drop(columns="confirmed_by").to_csv(f"{d}/fx_confirmations.csv", index=False); st, ex = fx(d, extra=("--evidence-through", "2027-01-08")); shutil.rmtree(t)
e = ex[ex.line_id.isna()]; good = len(e) == 1 and "lacks the column(s) confirmed_by" in e.reason.iloc[0] and not st["fx_verified"] and st["confirmations_used"] == 0; ok &= good
say(f"  {'The file without its confirmed_by column':<76} reported as a file that can't be read, nothing in it used, FX not verified -> {'OK' if good else 'UNEXPECTED'}")
t, d = copy(); pd.DataFrame(columns=["line_id", "confirmed_rate", "evidence", "confirmed_by", "confirmed_on"]).to_csv(f"{d}/fx_confirmations.csv", index=False); st, ex = fx(d, extra=("--evidence-through", "2027-01-08")); shutil.rmtree(t)
good = st["fx_verified"] and len(ex) == 1 and ex.status.iloc[0] == "open"; ok &= good
say(f"  {'The file with its header and no confirmation':<76} read as no confirmation: line 7842 as in the base case -> {'OK' if good else 'UNEXPECTED'}")
t, d = copy(); pd.DataFrame(C(1.35, line=999999)).to_csv(f"{d}/fx_confirmations.csv", index=False); st, ex, o = fx(d, extra=("--evidence-through", "2027-01-08"), keep=True)
raw = open(f"{o}/fx_rate_exceptions.csv").read(); shutil.rmtree(t); shutil.rmtree(o); good = "\n7842," in raw and "7842.0" not in raw; ok &= good
say(f"  {'The same file: line IDs in fx_rate_exceptions.csv':<76} written as whole numbers (7842, never 7842.0) -> {'OK' if good else 'UNEXPECTED'}")
e = ex[ex.line_id.isna()]
good = len(e) == 1 and "is not a GBP cash line" in e.reason.iloc[0] and not st["fx_verified"] and ex[ex.line_id == 7842].status.iloc[0] == "open"; ok &= good
say(f"  {'A confirmation naming line 999999 (no such GBP cash line)':<76} reported on its own row, FX not verified; line 7842 unchanged -> {'OK' if good else 'UNEXPECTED'}")
# IDs are text from the bank record to the exceptions file; a row number is a place in this export, not an ID; an export
# that can't be read is not a file with no confirmations
say("\nConfirmation IDs, replacements and the export itself (line 7842, review of January 8, 2027)")
def conf_run(write):   # write(path) creates fx_confirmations.csv; returns status, the 7842 row, the rows with no line, and the ID as written in the file
    t, d = copy(); write(f"{d}/fx_confirmations.csv"); st, ex, o = fx(d, extra=("--evidence-through", "2027-01-08"), keep=True)
    raw = pd.read_csv(f"{o}/fx_rate_exceptions.csv", dtype=str, keep_default_na=False); shutil.rmtree(t); shutil.rmtree(o)
    m = ex[ex.line_id == 7842].iloc[0]; rid = raw[raw.line_id == "7842"].confirmation_id.iloc[0]
    return st, m, ex[ex.line_id.isna()], rid
rows = lambda *r: (lambda path: pd.DataFrame([x for y in r for x in y]).to_csv(path, index=False))
for cid in ("00057", "57", "NA", "BARC/2027-01-0114A"):
    st, m, orphans, rid = conf_run(rows(C(1.35, confirmation_id=cid, supersedes="")))
    good = rid == cid and abs(float(m.residual) - 3006.34) < 0.005 and st["fx_verified"] and st["confirmations_used"] == 1; ok &= good
    say(f"  {'ID ' + repr(cid) + ' in the bank record':<76} written {rid!r} in fx_rate_exceptions.csv, residual {float(m.residual):,.2f} -> {'OK' if good else 'UNEXPECTED'}")
U6 = C(1.53, on="2027-01-06"); B7 = C(1.35, on="2027-01-07", confirmation_id="B", supersedes="row 2")
for name, rr, want in (("No ID (1.53, Jan 6), then B (1.3500, Jan 7, supersedes 'row 2')", (U6, B7), "a row number locates a record in this export, it is not an ID"),
                       ("The same two records: B, then the one with no ID", (B7, U6), "a row number locates a record in this export, it is not an ID"),
                       ("A (1.53, Jan 6), then a record with no ID that supersedes A", (C(1.53, confirmation_id="A", supersedes=""), C(1.35, on="2027-01-07", supersedes="A")), "a record with no confirmation_id supersedes 'A'"),
                       ("The same two records in the other order", (C(1.35, on="2027-01-07", supersedes="A"), C(1.53, confirmation_id="A", supersedes="")), "a record with no confirmation_id supersedes 'A'")):
    st, m, orphans, rid = conf_run(rows(*rr))
    good = want in str(m.reason) and m.kind == "data" and not st["fx_verified"] and st["confirmations_used"] == 0 and rid == ""; ok &= good
    say(f"  {name:<76} held, no rate applied: {str(m.reason)[str(m.reason).find(want[:12]):][:70]} -> {'OK' if good else 'UNEXPECTED'}")
st, m, orphans, rid = conf_run(rows(C(1.35, confirmation_id="row 5", supersedes="")))
good = "has the form of a row label" in str(m.reason) and not st["fx_verified"] and st["confirmations_used"] == 0; ok &= good
say(f"  {'One confirmation whose ID is typed as row 5':<76} held: a row label is not an ID -> {'OK' if good else 'UNEXPECTED'}")
st, m, orphans, rid = conf_run(rows(C(1.35)))
good = rid == "row 2" and abs(float(m.residual) - 3006.34) < 0.005 and st["fx_verified"]; ok &= good
say(f"  {'One confirmation with no ID and no replacement (1.3500)':<76} used, recorded as {rid!r}, residual {float(m.residual):,.2f} -> {'OK' if good else 'UNEXPECTED'}")
def bytes_(b): return lambda path: open(path, "wb").write(b)
HEAD = b"confirmation_id,line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,supersedes\n"
TWO = b"line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,confirmation_id,supersedes,confirmed_rate\n"   # audit 10/03: the same field twice
for name, w, want in (("The export is a file of zero bytes", bytes_(b""), "is empty"), ("The export holds blanks and line ends only", bytes_(b"  \n\n \t\n"), "is empty"),
                      ("The export has a row with more fields than its header", bytes_(HEAD + b"B,7842,1.35,SIMULATED: advice,Marcus Webb,2027-01-06,\nC,7842,1.35,SIMULATED: advice,Marcus Webb,2027-01-06,,extra,extra\n"), "records don't have the 7 fields of the header"),
                      ("The export is not text (a workbook saved with a .csv name)", bytes_(b"PK\x03\x04\x14\x00\x06\x00\x08\x00\x00\x00!\x00\xff\xfe\x9c\x81\x00\x00"), ""),
                      ("Two columns named confirmed_rate: 1.53 in the first, 1.35 in the second", bytes_(TWO + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\n"), "column name used more than once: 'confirmed_rate' in columns 2, 8"),
                      ("The same export with the two values exchanged: 1.35, then 1.53", bytes_(TWO + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\n"), "column name used more than once: 'confirmed_rate' in columns 2, 8"),
                      ("Two columns named line_id (7842 and 10494)", bytes_(b"line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,confirmation_id,supersedes,line_id\n7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,10494\n"), "column name used more than once: 'line_id' in columns 1, 8"),
                      ("A blank line, then two confirmed_rate columns: 1.53, then 1.35", bytes_(b"\n" + TWO + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\n"), "line 1 is blank"),
                      ("A blank line, then two confirmed_rate columns: 1.35, then 1.53", bytes_(b"\n" + TWO + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\n"), "line 1 is blank"),
                      ("The same with Windows line ends and a byte-order mark: 1.53, then 1.35", bytes_(b"\xef\xbb\xbf\r\n" + TWO.replace(b"\n", b"\r\n") + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\r\n"), "line 1 is blank"),
                      ("The same with Windows line ends and a byte-order mark: 1.35, then 1.53", bytes_(b"\xef\xbb\xbf\r\n" + TWO.replace(b"\n", b"\r\n") + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\r\n"), "line 1 is blank"),
                      ("A NUL byte inside the confirmed rate (1.3<NUL>5)", bytes_(TWO.replace(b",confirmed_rate\n", b"\n") + b"7842,1.3\x005,Bank record,Marcus Webb,2027-01-07,B,\n"), "control character"),
                      ("A record with one field more than the header", bytes_(TWO.replace(b",confirmed_rate\n", b"\n") + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\n"), "don't have the 7 fields"),
                      ("Two columns named Confirmed_Rate and confirmed_rate (case apart)", bytes_(TWO.replace(b",confirmed_rate\n", b",Confirmed_Rate\n") + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\n"), "column name used more than once")):
    st, m, orphans, rid = conf_run(w); why = orphans.reason.iloc[0] if len(orphans) else ""
    good = len(orphans) == 1 and want in why and "fx_confirmations.csv" in why and not st["fx_verified"] and st["confirmations_used"] == 0 and abs(float(m.residual) - 2972.93) < 0.005 and m.status == "open"; ok &= good
    say(f"  {name:<76} reported on the file, nothing used, FX not verified; line 7842 conditional -> {'OK' if good else 'UNEXPECTED'}  ({why[:95]})")
for name, rr in (("A record for line 999999 dated Feb 1 (after the review)", C(1.35, line=999999, on="2027-02-01")), ("A record with no line number dated Feb 1 (after the review)", C(1.35, line="", on="2027-02-01"))):
    st, m, orphans, rid = conf_run(rows(rr)); why = orphans.reason.iloc[0] if len(orphans) else ""
    good = len(orphans) == 1 and "is not a GBP cash line" in why and not st["fx_verified"] and st["confirmations_not_counted"] == []; ok &= good
    say(f"  {name:<76} names no GBP movement: reported on its own, review kept open whatever its date -> {'OK' if good else 'UNEXPECTED'}")
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("fx_and_opening_tests.txt", "w").write("\n".join(out) + "\n")
sys.exit(0 if ok else 1)
