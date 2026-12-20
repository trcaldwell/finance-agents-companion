"""control_tests.py - Tests of the close controls themselves (Chapter 10). Each case changes one thing, on a copy of
the companion, runs the orchestrator, and compares the verdict with the one expected. Then unit tests of the T1 and T5
checks and of the posting comparison. Usage (from /chapters/ch10): python control_tests.py  -> control_tests.txt"""
import os, sys, shutil, subprocess, tempfile, json, glob
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "../.."))
sys.path.insert(0, f"{REPO}/skills/close-orchestrator/scripts")
import close_checks as cc, check_posting as cp
lines = []
def say(s): print(s); lines.append(s)

def sandbox():
    d = tempfile.mkdtemp(prefix="close_")
    for p in ["data", "skills"]: shutil.copytree(f"{REPO}/{p}", f"{d}/{p}")
    os.makedirs(f"{d}/chapters/ch10"); shutil.copytree(f"{REPO}/chapters/ch05", f"{d}/chapters/ch05")
    return d
def orchestrate(d, *args):
    p = subprocess.run([sys.executable, "../../skills/close-orchestrator/scripts/close_orchestrator.py", *args], cwd=f"{d}/chapters/ch10", capture_output=True, text=True)
    out = f"{d}/chapters/ch10/run_" + args[0] + (f"-rejected-{args[args.index('--rejected') + 1].replace(',', '-')}" if "--rejected" in args else "")
    s = json.load(open(f"{out}/summary.json")) if os.path.exists(f"{out}/summary.json") else {}
    return p.returncode, s, out

def edit_csv(path, fn):
    df = pd.read_csv(path); df = fn(df); df.to_csv(path, index=False)

CASES = []
def case(name, expect):
    def deco(fn): CASES.append((name, expect, fn)); return fn
    return deco

@case("Base case, no change", "READY")
def _(d): return orchestrate(d, "v2")
@case("C01 Trial balance copy without the December 2100 row", "BLOCKED")
def _(d):
    edit_csv(f"{d}/data/harborline/trial_balance_monthly.csv", lambda t: t[~((t.period == "2026-12") & (t.account == 2100))]); return orchestrate(d, "v2")
@case("C01 Trial balance copy with the December 2100 row twice", "BLOCKED")
def _(d):
    edit_csv(f"{d}/data/harborline/trial_balance_monthly.csv", lambda t: pd.concat([t, t[(t.period == "2026-12") & (t.account == 2100)]])); return orchestrate(d, "v2")
@case("C02 BoA statement: December closing balance +$1 (difference no longer zero)", "BLOCKED")
def _(d):
    def f(b):
        i = b[b.date <= "2026-12-31"].index[-1]; b.loc[i, "balance"] += 1; return b
    edit_csv(f"{d}/data/harborline/bank_boa_operating_2026.csv", f); return orchestrate(d, "v2")
@case("C02 Extracted total of V1009_009-2612-1474.pdf +$1 (a sampled document)", "RETURNED")
def _(d):
    def f(e): e.loc[e.file == "V1009_009-2612-1474.pdf", "total"] += 1; return e
    edit_csv(f"{d}/chapters/ch05/extracted_v2.csv", f); return orchestrate(d, "v2")
@case("C02 Controller rejects F7 (second pass)", "READY")
def _(d): return orchestrate(d, "v2", "--rejected", "F7", "--reason", "test: laptops kept as assets pending the policy owner")
@case("C03 Tidewater payment booked at the published 1.352 (no FX error left)", "READY")
def _(d):
    def f(g):
        g.loc[g.line_id == 7842, ["fx_rate", "credit"]] = [1.352, 22580.89]
        je = g[g.je_id == "JE-26-04698"]
        loss = je[je.account == 7100].index
        if len(loss): g.loc[loss, "debit"] = 300.64
        return g
    edit_csv(f"{d}/data/harborline/gl_2026.csv", f); return orchestrate(d, "v2")
@case("C04 Barclays statement: last line +GBP 1 in amount and balance", "BLOCKED")
def _(d):
    def f(b): b.loc[b.index[-1], ["amount_gbp", "balance_gbp"]] += 1; return b
    edit_csv(f"{d}/data/harborline/bank_barclays_gbp_2026.csv", f); return orchestrate(d, "v2")
@case("C06 A second capitalization error of the same type (two monitors at $1,200 in September)", "READY")
def _(d):
    def f(g):
        n = g.line_id.max()
        add = [dict(line_id=n + 1, je_id="JE-26-TEST1", date="2026-09-15", entity="HSC-US", account=1500, account_name="Property & Equipment", description="2 x Monitor 32in at 1,200.00 each",
                    party="Amazon Business", doc_ref="TEST-2609-0001", debit=2400.0, credit=0.0, currency="USD", amount_local=2400.0, fx_rate=1.0, source="AP"),
               dict(line_id=n + 2, je_id="JE-26-TEST1", date="2026-09-15", entity="HSC-US", account=2000, account_name="Accounts Payable", description="2 x Monitor 32in at 1,200.00 each",
                    party="Amazon Business", doc_ref="TEST-2609-0001", debit=0.0, credit=2400.0, currency="USD", amount_local=2400.0, fx_rate=1.0, source="AP")]
        return pd.concat([g, pd.DataFrame(add)])
    edit_csv(f"{d}/data/harborline/gl_2026.csv", f); return orchestrate(d, "v2")
@case("C06 An email after the review day citing an unregistered invoice (review day January 8)", "READY")
def _(d):
    open(f"{d}/data/harborline/emails/E13_2027-01-12_late-invoice.md", "w").write("From: Priya Nair\nDate: Tuesday, January 12, 2027\n\nInvoice 003-2701-9001 from Seaboard arrived today.\n")
    return orchestrate(d, "v2")
@case("C06 Same email, review day January 12: no disposition for 003-2701-9001", "RETURNED")
def _(d):
    open(f"{d}/data/harborline/emails/E13_2027-01-12_late-invoice.md", "w").write("From: Priya Nair\nDate: Tuesday, January 12, 2027\n\nInvoice 003-2701-9001 from Seaboard arrived today.\n")
    return orchestrate(d, "v2", "--review-day", "2027-01-12")
@case("Remove the Seaboard accrual from T1 (test mode)", "BLOCKED")
def _(d): return orchestrate(d, "v2-missing-accrual")
@case("Remove the security case from T1 (test mode)", "RETURNED")
def _(d): return orchestrate(d, "v2-missing-security")

def c08():
    """C08: rerun after a change, with the variance step unavailable; then restored."""
    d = sandbox(); res = []
    c1, s1, out = orchestrate(d, "v2"); v1 = pd.read_csv(f"{out}/variances_2026-12.csv").set_index("account").variance
    edit_csv(f"{d}/data/harborline/budget_2026.csv", lambda b: b.assign(budget_usd=b.budget_usd.where(~((b.period == "2026-12") & (b.account == 4000)), b.budget_usd + 1000)))
    vp = f"{d}/skills/variance-commentary/scripts/compute_variances.py"; shutil.move(vp, vp + ".off")
    c2, s2, out = orchestrate(d, "v2")
    hist = glob.glob(f"{d}/chapters/ch10/history/run_v2_*")
    res.append(("C08 Rerun with compute_variances.py unavailable, earlier run folder present", "BLOCKED", s2.get("reviewer_verdict", ""), c2,
                f"earlier attempt kept in history: {len(hist)}; variances file in the new folder: {os.path.exists(out + '/variances_2026-12.csv')}"))
    shutil.rmtree(f"{d}/chapters/ch10/history"); shutil.rmtree(out)
    c3, s3, out = orchestrate(d, "v2")
    res.append(("C08 Same, without an earlier run folder", "BLOCKED", s3.get("reviewer_verdict", ""), c3, f"variances file: {os.path.exists(out + '/variances_2026-12.csv')}"))
    shutil.move(vp + ".off", vp)
    c4, s4, out = orchestrate(d, "v2"); v4 = pd.read_csv(f"{out}/variances_2026-12.csv").set_index("account").variance
    res.append(("C08 Variance step restored", "READY", s4.get("reviewer_verdict", ""), c4, f"account 4000 variance moved by {v4[4000] - v1[4000]:+,.2f} (expected -1,000.00)"))
    shutil.rmtree(d); return res

say("Close control tests: one change per case, on a copy of the companion\n")
say(f"{'Case':<92} {'Expected':<9} {'Observed':<70} Exit")
ok = True
for name, expect, fn in CASES:
    d = sandbox(); code, s, out = fn(d); v = s.get("reviewer_verdict", "no summary")
    good = v.startswith(expect); ok &= good
    say(f"{name:<92} {expect:<9} {v[:70]:<70} {code} {'OK' if good else 'UNEXPECTED'}")
    if name.startswith("C02 Controller rejects F7"):
        say(f"    material lines: {', '.join(s['material_lines'])}; applied pro forma ${s['applied_pro_forma_total']:,.2f}; R10 recomputed from the adjusted trial balance")
    if name.startswith("C03"):
        f6 = pd.read_csv(f"{out}/findings.csv"); say(f"    F6 findings: {int((f6.type == 'F6').sum())}; adjustments: {s['adjustments']}, ${s['proposed_total']:,.2f}")
    if name.startswith("C06 A second"):
        r = pd.read_csv(f"{out}/review.csv").set_index("check"); say(f"    R7: {r.loc['R7', 'result']}: {r.loc['R7', 'basis']}")
    shutil.rmtree(d)
for name, expect, v, code, extra in c08():
    good = v.startswith(expect); ok &= good
    say(f"{name:<92} {expect:<9} {v[:70]:<70} {code} {'OK' if good else 'UNEXPECTED'}"); say(f"    {extra}")

say("\nT5 unit tests (close_checks.py)")
tb = pd.read_csv(f"{REPO}/data/harborline/trial_balance_monthly.csv")
f1 = [dict(id="F1", debit="5100 Freight & Shipping", credit="2100 Accrued Liabilities", amount=23940.0)]
rows = [dict(je_id="ADJ-F1", account=5100, debit=23940.0, credit=0.0), dict(je_id="ADJ-F1", account=2100, debit=0.0, credit=23940.0)]
adj, e = cc.apply_adjustments(tb, f1, "2026-12"); say(f"  applied as listed: errors {cc.verify_application(tb, adj, f1, rows, '2026-12') + e}")
wrong = [dict(f1[0], credit="2000 Accounts Payable")]; adj_w, _ = cc.apply_adjustments(tb, wrong, "2026-12")
rows_w = [rows[0], dict(rows[1], account=2000)]
err = cc.verify_application(tb, adj_w, f1, rows_w, "2026-12"); ok &= bool(err)
say(f"  counter-entry moved to 2000 (balanced, wrong account): {'FAIL as expected' if err else 'PASSED: UNEXPECTED'}: {err[0] if err else ''}")
half = cc.verify_application(tb, adj, f1, rows[:1], "2026-12"); ok &= bool(half)
say(f"  only the debit line written: {'FAIL as expected' if half else 'PASSED: UNEXPECTED'}: {half[0] if half else ''}")

say("\nT1 cut-off unit tests (close_checks.py)")
P = pd.Timestamp("2026-12-31"); T = pd.Timestamp
t1 = [("Dec 29 invoice, services December 1-28", dict(register_status="NOT IN REGISTER", document_total=23940.0, service=(T("2026-12-01"), T("2026-12-28"))), "ACCRUE"),
      ("Dec 30 invoice, services January 4-29", dict(register_status="NOT IN REGISTER", document_total=8000.0, service=(T("2027-01-04"), T("2027-01-29"))), "NO ACCRUAL"),
      ("Jan 5 invoice, services December 14-31", dict(register_status="NOT IN REGISTER", document_total=5200.0, service=(T("2026-12-14"), T("2026-12-31"))), "ACCRUE"),
      ("Services December 15 to January 15", dict(register_status="NOT IN REGISTER", document_total=9000.0, service=(T("2026-12-15"), T("2027-01-15"))), "EXCEPTION"),
      ("Not in the register, no service period", dict(register_status="NOT IN REGISTER", document_total=4000.0, service=None), "EXCEPTION"),
      ("Credit memo posted as an invoice", dict(register_status="AMOUNT DIFFERS", document_total=-4860.0, register_amount=4860.0, doc_type="credit_memo"), "CORRECT SIGN"),
      ("Invoice 10,700.00 vs register 10,000.00 (tax)", dict(register_status="AMOUNT DIFFERS", document_total=10700.0, register_amount=10000.0, doc_type="invoice"), "EXCEPTION")]
for name, doc, exp in t1:
    got, why = cc.cutoff_decision(doc, P); ok &= got == exp
    say(f"  {name:<48} expected {exp:<12} got {got:<12} {'OK' if got == exp else 'UNEXPECTED'}  ({why})")

say("\nPosting comparison (check_posting.py), on the F1-rejected second pass")
adjs = pd.read_csv(f"{HERE}/run_v2-rejected-F1/adjustments.csv")
dec = pd.DataFrame(dict(entry=adjs.id, debit=adjs.debit, credit=adjs.credit, amount=adjs.amount, decision=["rejected" if s.startswith("Rejected") else "approved" for s in adjs.status],
                        decided_by="Marcus Webb", reason=["Services not evidenced in December" if s.startswith("Rejected") else "" for s in adjs.status]))
os.makedirs(f"{HERE}/posting", exist_ok=True); dec.to_csv(f"{HERE}/posting/decisions_sample.csv", index=False)
def register(d, extra=None, drop=None):
    r = []
    for k, x in enumerate(d[d.decision == "approved"].itertuples()):
        if x.entry == drop: continue
        r += [dict(je_id=f"JE-27-9{k:03d}", entry=x.entry, account=cc.acct(x.debit), debit=x.amount, credit=0.0, posted_by="Tom Okafor", posted_on="2027-01-08"),
              dict(je_id=f"JE-27-9{k:03d}", entry=x.entry, account=cc.acct(x.credit), debit=0.0, credit=x.amount, posted_by="Tom Okafor", posted_on="2027-01-08")]
    return pd.DataFrame(r + (extra or []))
good = register(dec); good.to_csv(f"{HERE}/posting/posting_register_sample.csv", index=False)
F5 = dec[dec.entry == "F5"].iloc[0]
pt = [("Every approved entry posted once by Tom", good, True),
      ("F5 not posted", register(dec, drop="F5"), False),
      ("F5 posted twice", register(dec, extra=[dict(je_id="JE-27-9999", entry="F5", account=6900, debit=F5.amount, credit=0.0, posted_by="Tom Okafor", posted_on="2027-01-08"),
                                               dict(je_id="JE-27-9999", entry="F5", account=1000, debit=0.0, credit=F5.amount, posted_by="Tom Okafor", posted_on="2027-01-08")]), False),
      ("Rejected F1 posted", register(dec, extra=[dict(je_id="JE-27-9998", entry="F1", account=5100, debit=23940.0, credit=0.0, posted_by="Tom Okafor", posted_on="2027-01-08"),
                                                  dict(je_id="JE-27-9998", entry="F1", account=2100, debit=0.0, credit=23940.0, posted_by="Tom Okafor", posted_on="2027-01-08")]), False)]
for name, reg, exp_ok in pt:
    out, tot = cp.compare(dec, reg); agrees = out.result.str.startswith("agrees").all(); ok &= agrees == exp_ok
    bad = out[~out.result.str.startswith("agrees")]
    say(f"  {name:<44} {'agrees' if agrees else 'EXCEPTION'} {'OK' if agrees == exp_ok else 'UNEXPECTED'}" + (f": {bad.iloc[0].entry} {bad.iloc[0].result}" if len(bad) else "") +
        (f"  totals {tot}" if name.startswith("Every") else ""))
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open(f"{HERE}/control_tests.txt", "w").write("\n".join(lines) + "\n")
