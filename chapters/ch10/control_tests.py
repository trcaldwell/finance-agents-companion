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
    rej = list(dict.fromkeys(x.strip().upper() for x in args[args.index("--rejected") + 1].split(",") if x.strip())) if "--rejected" in args else []
    out = f"{d}/chapters/ch10/run_" + args[0] + (f"-rejected-{'-'.join(rej)}" if rej else "")
    s = json.load(open(f"{out}/summary.json")) if os.path.exists(f"{out}/summary.json") else {}
    if not s and p.stdout.startswith("STOPPED"): s = {"reviewer_verdict": p.stdout.strip().splitlines()[0]}   # stopped before any folder was written
    return p.returncode, s, out

def edit_csv(path, fn):
    df = pd.read_csv(path); df = fn(df); df.to_csv(path, index=False)
def gl_activity(g):
    g = g[g.source != "OPENING"]; return g.assign(period=g.date.astype(str).str[:7]).groupby(["period", "account"]).apply(lambda x: round(float(x.debit.sum() - x.credit.sum()), 2))
def edit_gl(d, fn, tb=True):
    """Change the ledger and, unless tb=False, carry the same change into the trial balance (period activity and every
    later ending balance of the account), as a real posting would. tb=False leaves the trial balance stale on purpose."""
    gp, tp = f"{d}/data/harborline/gl_2026.csv", f"{d}/data/harborline/trial_balance_monthly.csv"
    g0 = pd.read_csv(gp); g1 = fn(g0.copy()); g1.to_csv(gp, index=False)
    if not tb: return
    delta = pd.concat([gl_activity(g1).rename("new"), gl_activity(g0).rename("old")], axis=1).fillna(0.0)
    delta = (delta.new - delta.old).round(2); delta = delta[delta.abs() > 0.004]
    t = pd.read_csv(tp)
    for (per, acc), v in delta.items():
        t.loc[(t.period == per) & (t.account == acc), "period_activity"] = (t.loc[(t.period == per) & (t.account == acc), "period_activity"] + v).round(2)
        t.loc[(t.period >= per) & (t.account == acc), "ending_balance"] = (t.loc[(t.period >= per) & (t.account == acc), "ending_balance"] + v).round(2)
    t.to_csv(tp, index=False)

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
    edit_gl(d, f); return orchestrate(d, "v2")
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
    edit_gl(d, f); return orchestrate(d, "v2")
@case("C06 An email after the review day citing an unregistered invoice (review day January 8)", "READY")
def _(d):
    open(f"{d}/data/harborline/emails/E13_2027-01-12_late-invoice.md", "w").write("From: Priya Nair\nDate: Tuesday, January 12, 2027\n\nInvoice 003-2701-9001 from Seaboard arrived today.\n")
    return orchestrate(d, "v2")
@case("C06 Same email, review day January 12: no disposition for 003-2701-9001", "RETURNED")
def _(d):
    open(f"{d}/data/harborline/emails/E13_2027-01-12_late-invoice.md", "w").write("From: Priya Nair\nDate: Tuesday, January 12, 2027\n\nInvoice 003-2701-9001 from Seaboard arrived today.\n")
    return orchestrate(d, "v2", "--review-day", "2027-01-12")
@case("C12 Controller rejects F1", "READY")
def _(d): return orchestrate(d, "v2", "--rejected", "F1", "--reason", "Services not evidenced in December")
@case("C12 Controller rejects f1 (lower case)", "READY")
def _(d): return orchestrate(d, "v2", "--rejected", "f1", "--reason", "Services not evidenced in December")
@case("C12 Controller rejects ' F1' (leading space)", "READY")
def _(d): return orchestrate(d, "v2", "--rejected", " F1", "--reason", "Services not evidenced in December")
@case("C12 Controller rejects F99 (no such proposal)", "BLOCKED")
def _(d): return orchestrate(d, "v2", "--rejected", "F99", "--reason", "test")
@case("C12 Controller rejects F4 (a finding with no entry)", "BLOCKED")
def _(d): return orchestrate(d, "v2", "--rejected", "F4", "--reason", "test")
@case("C12 Controller rejects F1,F99 (one valid, one not)", "BLOCKED")
def _(d): return orchestrate(d, "v2", "--rejected", "F1,F99", "--reason", "test")
@case("C12 Controller rejects '  ' (an explicit empty list)", "STOPPED")
def _(d): return orchestrate(d, "v2", "--rejected", "  ", "--reason", "test")
@case("C12 Controller rejects F1 with a reason of spaces only", "STOPPED")
def _(d): return orchestrate(d, "v2", "--rejected", "F1", "--reason", "   ")
RJ = ("v2", "--rejected", "F1", "--reason", "test")
@case("C12 Rejection recorded for Elaine Park on 2026-01-08 (before the December close)", "STOPPED")
def _(d): return orchestrate(d, *RJ, "--decided-by", "Elaine Park", "--decided-on", "2026-01-08")
@case("C12 Rejection decided on 2026-12-31, the period end itself", "STOPPED")
def _(d): return orchestrate(d, *RJ, "--decided-by", "Elaine Park", "--decided-on", "2026-12-31")
@case("C12 Rejection with --decided-by of spaces only", "STOPPED")
def _(d): return orchestrate(d, *RJ, "--decided-by", "   ", "--decided-on", "2027-01-07")
@case("C12 Rejection with --decided-on 'not dated'", "STOPPED")
def _(d): return orchestrate(d, *RJ, "--decided-by", "Elaine Park", "--decided-on", "not dated")
@case("C12 Rejection with --decided-by only", "STOPPED")
def _(d): return orchestrate(d, *RJ, "--decided-by", "Elaine Park")
@case("C12 Rejection decided on 2027-01-09, after the review day", "STOPPED")
def _(d): return orchestrate(d, *RJ, "--decided-by", "Elaine Park", "--decided-on", "2027-01-09")
@case("C12 Rejection recorded for Elaine Park on 2027-01-07", "READY")
def _(d): return orchestrate(d, *RJ, "--decided-by", " Elaine  Park ", "--decided-on", "2027-01-07")
@case("C08 Trial balance: +$100,000 on the ending balance of 1020 and -$100,000 on 2000, in all twelve months", "BLOCKED")
def _(d):
    def f(t): t.loc[t.account == 1020, "ending_balance"] += 100000; t.loc[t.account == 2000, "ending_balance"] -= 100000; return t
    edit_csv(f"{d}/data/harborline/trial_balance_monthly.csv", f); return orchestrate(d, "v2")
@case("C08 Trial balance: the same shift in December only", "BLOCKED")
def _(d):
    def f(t): t.loc[(t.account == 1020) & (t.period == "2026-12"), "ending_balance"] += 100000; t.loc[(t.account == 2000) & (t.period == "2026-12"), "ending_balance"] -= 100000; return t
    edit_csv(f"{d}/data/harborline/trial_balance_monthly.csv", f); return orchestrate(d, "v2")
@case("C15 Bank line BOA001715 described 'ACH DEBIT GULFSTREAM OFFICE SUPPLIES' (not an approved alias), amount and date unchanged", "READY")
def _(d): edit_csv(f"{d}/data/harborline/bank_boa_operating_2026.csv", lambda b: b.assign(description=b.description.where(b.bank_txn_id != "BOA001715", "ACH DEBIT GULFSTREAM OFFICE SUPPLIES"))); return orchestrate(d, "v2")
def gl_desc(d, line, text):
    edit_gl(d, lambda g: g.assign(description=g.description.where(g.line_id != line, text)))
@case("C13 Laptops described as 'quantity 6, unit cost USD 3180.00'", "READY")
def _(d): gl_desc(d, 6526, "Dell Latitude laptops, quantity 6, unit cost USD 3180.00"); return orchestrate(d, "v2")
@case("C13 Laptops described as 'quantity 6' (no unit cost): the reviewer reads the AP register", "RETURNED")
def _(d): gl_desc(d, 6526, "Dell Latitude laptops, quantity 6"); return orchestrate(d, "v2")
@case("C13 Laptops described as 'unit cost USD 6000.00, useful life 5 years' (no quantity)", "RETURNED")
def _(d): gl_desc(d, 6526, "Dell Latitude laptops, unit cost USD 6000.00, useful life 5 years"); return orchestrate(d, "v2")
def add_asset(d, date, desc, amount, ref):
    def f(g):
        n = g.line_id.max(); base = dict(je_id="JE-26-TEST2", date=date, entity="HSC-US", party="Amazon Business", doc_ref=ref, currency="USD", amount_local=amount, fx_rate=1.0, source="AP", description=desc)
        return pd.concat([g, pd.DataFrame([dict(base, line_id=n + 1, account=1500, account_name="Property & Equipment", debit=amount, credit=0.0),
                                           dict(base, line_id=n + 2, account=2000, account_name="Accounts Payable", debit=0.0, credit=amount)])])
    edit_gl(d, f)
@case("C13 A scanner at exactly $5,000, useful life 5 years (capitalized, no entry)", "READY")
def _(d): add_asset(d, "2026-10-05", "1 x Pallet scanner 5,000.00 each, useful life 5 years", 5000.0, "TEST-2610-0001"); return orchestrate(d, "v2")
@case("C13 A $6,000 item with a useful life of 6 months (expensed)", "READY")
def _(d): add_asset(d, "2026-10-05", "1 x Trade show booth 6,000.00 each, useful life 6 months", 6000.0, "TEST-2610-0002"); return orchestrate(d, "v2")
@case("C13 Capitalization policy v2 emptied", "BLOCKED")
def _(d): open(f"{d}/data/harborline/policies/capitalization_policy_v2.md", "w").close(); return orchestrate(d, "v2")
@case("C14 Cash leg of the CM-2291 payment with a different reference", "READY")
def _(d): edit_gl(d, lambda g: g.assign(doc_ref=g.doc_ref.where(g.line_id != 9176, "CHK-10635"))); return orchestrate(d, "v2")
@case("C15 Two more Gulfstream invoices of $12,437.50 with different numbers", "READY")
def _(d):
    def f(a):
        r = a[a.invoice_no == "INV-0042"].iloc[0].to_dict()
        return pd.concat([a, pd.DataFrame([dict(r, invoice_no="INV-0077", invoice_date="2026-06-10"), dict(r, invoice_no="78", invoice_date="2026-06-24")])])
    edit_csv(f"{d}/data/harborline/ap_invoice_register_2026.csv", f); return orchestrate(d, "v2")
@case("C15 Second Gulfstream payment (lines 10069-10070) with another reference", "READY")
def _(d): edit_gl(d, lambda g: g.assign(doc_ref=g.doc_ref.where(~g.line_id.isin([10069, 10070]), "CHK-OTHER"))); return orchestrate(d, "v2")
@case("C15 Gulfstream Dec 14 references swapped between JE-26-05013 and JE-26-05014", "READY")
def _(d):
    def f(g):
        a, b = g.je_id == "JE-26-05013", g.je_id == "JE-26-05014"; ra, rb = g.loc[a, "doc_ref"].iloc[0], g.loc[b, "doc_ref"].iloc[0]
        g.loc[a, "doc_ref"] = rb; g.loc[b, "doc_ref"] = ra; return g
    edit_gl(d, f); return orchestrate(d, "v2")
@case("C15 Second Gulfstream payment split in two instalments the same day ($6,000.00 + $6,437.50)", "READY")
def _(d):
    def f(g):
        x = g[g.je_id == "JE-26-05014"].copy(); n = g.line_id.max(); y = x.copy()
        x[["debit", "credit"]] = x[["debit", "credit"]].where(x[["debit", "credit"]] == 0, 6000.0)
        y[["debit", "credit"]] = y[["debit", "credit"]].where(y[["debit", "credit"]] == 0, 6437.5); y["je_id"] = "JE-26-05014B"; y["line_id"] = [n + 1, n + 2]
        return pd.concat([g[g.je_id != "JE-26-05014"], x, y])
    edit_gl(d, f); return orchestrate(d, "v2")
@case("C15 Second Gulfstream payment reversed on Dec 20 (no money back in the bank)", "READY")
def _(d):
    def f(g):
        x = g[g.je_id == "JE-26-05014"].copy(); n = g.line_id.max()
        x["debit"], x["credit"] = x.credit.values, x.debit.values; x["je_id"] = "JE-26-05014R"; x["date"] = "2026-12-20"; x["line_id"] = [n + 1, n + 2]
        x["description"] = "Reversal of JE-26-05014"; return pd.concat([g, x])
    edit_gl(d, f); return orchestrate(d, "v2")
@case("C15 Three register lines of one vendor sharing amount only, or digits only", "READY")
def _(d):
    def f(a):
        r = a[a.invoice_no == "INV-0042"].iloc[0].to_dict()
        return pd.concat([a, pd.DataFrame([dict(r, invoice_no=n, amount_usd=v, amount_local=v, invoice_date="2026-05-10") for n, v in (("IN-0099876", 500.0), ("B-999111", 500.0), ("99876", 800.0))])])
    edit_csv(f"{d}/data/harborline/ap_invoice_register_2026.csv", f); return orchestrate(d, "v2")
@case("C13b Budget file missing (a required input)", "BLOCKED")
def _(d): os.remove(f"{d}/data/harborline/budget_2026.csv"); return orchestrate(d, "v2")
@case("C13b A November invoice PDF removed (V1001_001-2611-1281.pdf)", "BLOCKED")
def _(d): os.remove(f"{d}/data/harborline/invoices/V1001_001-2611-1281.pdf"); return orchestrate(d, "v2")
@case("C17 GBP statement: BAR00002 balance +GBP 50,000, closing balance unchanged", "BLOCKED")
def _(d): edit_csv(f"{d}/data/harborline/bank_barclays_gbp_2026.csv", lambda b: b.assign(balance_gbp=b.balance_gbp.where(b.bank_txn_id != "BAR00002", b.balance_gbp + 50000))); return orchestrate(d, "v2")
def f6_posted(amt=2972.93, rate=1.352, times=1, leg2=None, reverse=False, **over):   # reverse: credit cash, debit 7100
    def f(g):
        n = g.line_id.max(); rows = []
        for k in range(times):
            base = dict(je_id=f"JE-27-900{3 + k}", date="2026-12-31", entity="HSC-UK", party="Tidewater Fasteners Ltd.", doc_ref="F6", currency="GBP", amount_local=0.0,
                        fx_rate=float("nan"), source="FX_REMEASURE", description=f"F6 remeasurement; USD remeasurement, pounds unchanged; remeasures line 7842 at rate {rate}")
            base.update(over)
            d_, c_ = (0.0, amt) if reverse else (amt, 0.0)
            rows += [dict(base, line_id=n + 1 + 2 * k, account=1020, account_name="Cash - GBP Operating", debit=d_, credit=c_),
                     dict(dict(base, line_id=n + 2 + 2 * k, account=7100, account_name="FX Gain/Loss", debit=c_, credit=d_, amount_local=0.0), **(leg2 or {}))]
        return pd.concat([g, pd.DataFrame(rows)])
    return f
def confirm(d, *rates, on="2027-01-06"):   # one row per rate, in the order given
    pd.DataFrame([dict(line_id=7842, confirmed_rate=r_, evidence=f"SIMULATED: Barclays confirmation {k + 1} of the October 1, 2026 payment (line 7842)", confirmed_by="Marcus Webb", confirmed_on=on)
                  for k, r_ in enumerate(rates)]).to_csv(f"{d}/data/harborline/fx_confirmations.csv", index=False)
def confirm_rows(d, *rows):   # rows: (id, rate, date, supersedes[, line[, who]]) in the order given
    pd.DataFrame([dict(confirmation_id=r[0], line_id=r[4] if len(r) > 4 else 7842, confirmed_rate=r[1], evidence=f"SIMULATED: Barclays confirmation {r[0]}", confirmed_by=r[5] if len(r) > 5 else "Marcus Webb",
                       confirmed_on=r[2], supersedes=r[3]) for r in rows]).to_csv(f"{d}/data/harborline/fx_confirmations.csv", index=False)
cA, cB7, cB6, cD = ("A", 1.53, "2027-01-06", ""), ("B", 1.35, "2027-01-07", "A"), ("B", 1.35, "2027-01-06", ""), ("D", 1.53, "2027-02-01", "")
def rebooked(g):   # the Tidewater payment as if booked at the month's average: $22,580.89 from cash, $300.64 to FX loss
    g.loc[g.line_id == 7842, ["fx_rate", "credit"]] = [1.352, 22580.89]; g.loc[(g.je_id == "JE-26-04698") & (g.account == 7100), "debit"] = 300.64; return g
@case("C17 F6 already posted (FX_REMEASURE), ledger and trial balance both updated", "READY")
def _(d): edit_gl(d, f6_posted()); return orchestrate(d, "v2")
@case("C17 F6 posted in the ledger only, trial balance left stale", "BLOCKED")
def _(d): edit_gl(d, f6_posted(), tb=False); return orchestrate(d, "v2")
@case("C17 F6 posted twice for $2,972.93 (JE-27-9003 and JE-27-9004), balances updated", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(times=2)); return orchestrate(d, "v2")
@case("C17 F6 posted with pounds left blank", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(amount_local=float("nan"))); return orchestrate(d, "v2")
@case("C17 F6 posted on 2026-09-30, before the payment of October 1", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(date="2026-09-30")); return orchestrate(d, "v2")
@case("C17 F6 only proposed in the ledger (CLOSE_ADJ), not posted", "READY")
def _(d): edit_gl(d, f6_posted(source="CLOSE_ADJ")); return orchestrate(d, "v2")
@case("C18 Bank confirms 1.3500, nothing posted: F6 at $3,006.34", "READY")
def _(d): confirm(d, 1.35); return orchestrate(d, "v2")
@case("C18 Bank confirms 1.3500, F6 posted at 1.3500 for $3,006.34, balances updated", "READY")
def _(d): confirm(d, 1.35); edit_gl(d, f6_posted(amt=3006.34, rate=1.35)); return orchestrate(d, "v2")
@case("C18 Bank confirms 1.53 (the booked rate): no correction", "READY")
def _(d): confirm(d, 1.53); return orchestrate(d, "v2")
@case("C17 F6 posted for $2,972.93 stating \"at rate 1.53\" (nothing is due at 1.53), balances updated", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(rate=1.53)); return orchestrate(d, "v2")
@case("C17 F6 posted with its 7100 leg in HSC-US and its cash leg in HSC-UK", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(leg2=dict(entity="HSC-US"))); return orchestrate(d, "v2")
@case("C17 F6 posted with 130 in local currency on its 7100 leg", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(leg2=dict(amount_local=130.0))); return orchestrate(d, "v2")
@case("C17 A pro forma proposal of $100.00 for line 7842 already in the ledger read, balances updated", "OPEN REVIEW")
def _(d): edit_gl(d, f6_posted(amt=100.0, source="CLOSE_ADJ")); return orchestrate(d, "v2")
@case("C18 Bank confirms 1.55: F6 the other way, $334.03", "READY")
def _(d): confirm(d, 1.55); return orchestrate(d, "v2")
@case("C18 Bank confirms 1.55, F6 posted the other way at 1.55 for $334.03, balances updated", "READY")
def _(d): confirm(d, 1.55); edit_gl(d, f6_posted(amt=334.03, rate=1.55, reverse=True)); return orchestrate(d, "v2")
@case("C18 Bank confirms 1.55, F6 posted at 1.55 for $334.03 but as a debit to cash", "OPEN REVIEW")
def _(d): confirm(d, 1.55); edit_gl(d, f6_posted(amt=334.03, rate=1.55)); return orchestrate(d, "v2")
@case("C18 Confirmation of 1.53 dated 2027-02-01, after the review day: not counted, F6 stays conditional", "READY")
def _(d): confirm(d, 1.53, on="2027-02-01"); return orchestrate(d, "v2")
@case("C18 Confirmation of 1.53 dated 2026-09-01, before the payment", "OPEN REVIEW")
def _(d): confirm(d, 1.53, on="2026-09-01"); return orchestrate(d, "v2")
@case("C18 Two confirmations of January 6: 1.3500, then 1.53", "OPEN REVIEW")
def _(d): confirm(d, 1.35, 1.53); return orchestrate(d, "v2")
@case("C18 The same two confirmations in the other order", "OPEN REVIEW")
def _(d): confirm(d, 1.53, 1.35); return orchestrate(d, "v2")
@case("C18 Payment rebooked at 1.352 (inside the 2% screen), bank confirms 1.3500: F6 $33.41", "READY")
def _(d): edit_gl(d, rebooked); confirm(d, 1.35); return orchestrate(d, "v2")
@case("C18 Payment rebooked at 1.352, no confirmation: nothing to correct", "READY")
def _(d): edit_gl(d, rebooked); return orchestrate(d, "v2")
@case("C19 A (1.53, Jan 6) replaced by B (1.3500, Jan 7, supersedes A): rows A, B", "READY")
def _(d): confirm_rows(d, cA, cB7); return orchestrate(d, "v2")
@case("C19 The same two records: rows B, A", "READY")
def _(d): confirm_rows(d, cB7, cA); return orchestrate(d, "v2")
@case("C19 B (1.3500, Jan 6) and D (1.53, Feb 1, after the review): rows D, B", "READY")
def _(d): confirm_rows(d, cD, cB6); return orchestrate(d, "v2")
@case("C19 The same two records: rows B, D", "READY")
def _(d): confirm_rows(d, cB6, cD); return orchestrate(d, "v2")
@case("C19 Chain A <- B <- C (1.53, 1.40, 1.3500): rows C, A, B", "READY")
def _(d): confirm_rows(d, ("C", 1.35, "2027-01-07", "B"), ("A", 1.53, "2027-01-05", ""), ("B", 1.40, "2027-01-06", "A")); return orchestrate(d, "v2")
@case("C19 A supersedes B and B supersedes A (a cycle), 1.53 and 1.3500", "OPEN REVIEW")
def _(d): confirm_rows(d, ("A", 1.53, "2027-01-06", "B"), ("B", 1.35, "2027-01-06", "A")); return orchestrate(d, "v2")
@case("C19 A supersedes itself", "OPEN REVIEW")
def _(d): confirm_rows(d, ("A", 1.35, "2027-01-06", "A")); return orchestrate(d, "v2")
@case("C19 Confirmation file without its confirmed_by column", "OPEN REVIEW")
def _(d): confirm_rows(d, cB6); edit_csv(f"{d}/data/harborline/fx_confirmations.csv", lambda c: c.drop(columns="confirmed_by")); return orchestrate(d, "v2")
@case("C19 One complete confirmation for line 999999, which is not in the ledger", "OPEN REVIEW")
def _(d): confirm_rows(d, ("X", 1.35, "2027-01-06", "", 999999)); return orchestrate(d, "v2")
@case("C19 A record of Feb 1 with no name (outside the review, incomplete): excluded, not a hold", "READY")
def _(d): confirm_rows(d, ("D", 1.53, "2027-02-01", "", 7842, "")); return orchestrate(d, "v2")
@case("C19 Two movements confirmed at 1.35: line 7842 and line 10494", "READY")
def _(d): confirm_rows(d, ("P", 1.35, "2027-01-06", ""), ("Q", 1.35, "2027-01-06", "", 10494)); return orchestrate(d, "v2")
# IDs are text from the bank record to R9 (C20), a row number is not an ID (C21), and an export that can't be read is a
# controlled outcome on the file (C22)
def conf_id(cid): return ("READY", lambda d: (confirm_rows(d, (cid, 1.35, "2027-01-06", "")), orchestrate(d, "v2"))[1])
for cid in ("00057", "57", "NA", "BARC/2027-01-0114A"):
    CASES.append((f"C20 Bank confirms 1.3500 with confirmation_id {cid!r}", *conf_id(cid)))
@case("C20 Two movements: line 7842 confirmed by '00057', line 10494 by 'Q-7'", "READY")
def _(d): confirm_rows(d, ("00057", 1.35, "2027-01-06", ""), ("Q-7", 1.35, "2027-01-06", "", 10494)); return orchestrate(d, "v2")
@case("C20 The bank record is '00057'; the maker's file cites '57' (fx_check.py altered in the copy)", "RETURNED")
def _(d):
    confirm_rows(d, ("00057", 1.35, "2027-01-06", ""))
    with open(f"{d}/skills/bank-reconciliation/scripts/fx_check.py", "a") as f:   # the copy's T2 now loses the zeros, as a careless import would
        f.write('\n_p = os.path.join(OUT, "fx_rate_exceptions.csv"); _t = open(_p).read().replace(",00057,", ",57,"); open(_p, "w").write(_t)\n')
    return orchestrate(d, "v2")
cU6, cBrow = ("", 1.53, "2027-01-06", ""), ("B", 1.35, "2027-01-07", "row 2")
@case("C21 No ID (1.53, Jan 6) and B (1.3500, Jan 7, supersedes 'row 2'): rows no ID, B", "OPEN REVIEW")
def _(d): confirm_rows(d, cU6, cBrow); return orchestrate(d, "v2")
@case("C21 The same two records: rows B, no ID", "OPEN REVIEW")
def _(d): confirm_rows(d, cBrow, cU6); return orchestrate(d, "v2")
@case("C21 A (1.53, Jan 6) and a record with no ID that supersedes A (1.3500, Jan 7)", "OPEN REVIEW")
def _(d): confirm_rows(d, cA, ("", 1.35, "2027-01-07", "A")); return orchestrate(d, "v2")
@case("C21 One confirmation whose ID is typed as 'row 5' (1.3500)", "OPEN REVIEW")
def _(d): confirm_rows(d, ("row 5", 1.35, "2027-01-06", "")); return orchestrate(d, "v2")
@case("C21 One confirmation with no ID and no replacement (1.3500)", "READY")
def _(d): confirm_rows(d, ("", 1.35, "2027-01-06", "")); return orchestrate(d, "v2")
def conf_bytes(d, b): open(f"{d}/data/harborline/fx_confirmations.csv", "wb").write(b)
CONF_HEAD = b"confirmation_id,line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,supersedes\n"
@case("C22 fx_confirmations.csv is a file of zero bytes", "OPEN REVIEW")
def _(d): conf_bytes(d, b""); return orchestrate(d, "v2")
@case("C22 fx_confirmations.csv holds blanks and line ends only", "OPEN REVIEW")
def _(d): conf_bytes(d, b"  \n\n \t\n"); return orchestrate(d, "v2")
@case("C22 fx_confirmations.csv has a row with more fields than its header", "OPEN REVIEW")
def _(d): conf_bytes(d, CONF_HEAD + b"B,7842,1.35,SIMULATED: advice,Marcus Webb,2027-01-06,\nC,7842,1.35,SIMULATED: advice,Marcus Webb,2027-01-06,,extra,extra\n"); return orchestrate(d, "v2")
@case("C22 fx_confirmations.csv is not text (a workbook saved with a .csv name)", "OPEN REVIEW")
def _(d): conf_bytes(d, b"PK\x03\x04\x14\x00\x06\x00\x08\x00\x00\x00!\x00\xff\xfe\x9c\x81\x00\x00"); return orchestrate(d, "v2")
CONF_TWO = b"line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,confirmation_id,supersedes,confirmed_rate\n"
@case("C22 Two columns named confirmed_rate: 1.53 in the first, 1.35 in the second", "OPEN REVIEW")
def _(d): conf_bytes(d, CONF_TWO + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\n"); return orchestrate(d, "v2")
@case("C22 Two columns named confirmed_rate: 1.35 in the first, 1.53 in the second", "OPEN REVIEW")
def _(d): conf_bytes(d, CONF_TWO + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\n"); return orchestrate(d, "v2")
for _nm, _b in (("C22 A blank line, then two confirmed_rate columns: 1.53, then 1.35", b"\n" + CONF_TWO + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\n"),
                ("C22 A blank line, then two confirmed_rate columns: 1.35, then 1.53", b"\n" + CONF_TWO + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\n"),
                ("C22 CRLF and a byte-order mark, a blank line, two confirmed_rate: 1.53, then 1.35", b"\xef\xbb\xbf\r\n" + CONF_TWO.replace(b"\n", b"\r\n") + b"7842,1.53,Bank record,Marcus Webb,2027-01-07,B,,1.35\r\n"),
                ("C22 CRLF and a byte-order mark, a blank line, two confirmed_rate: 1.35, then 1.53", b"\xef\xbb\xbf\r\n" + CONF_TWO.replace(b"\n", b"\r\n") + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,,1.53\r\n"),
                ("C22 A NUL byte inside the confirmed rate (1.3<NUL>5)", CONF_TWO.replace(b",confirmed_rate\n", b"\n") + b"7842,1.3\x005,Bank record,Marcus Webb,2027-01-07,B,\n")):
    CASES.append((_nm, "OPEN REVIEW", (lambda b: (lambda d: (conf_bytes(d, b), orchestrate(d, "v2"))[1]))(_b)))
@case("C22 The same record with one confirmed_rate column (1.3500)", "READY")
def _(d): conf_bytes(d, CONF_TWO.replace(b",confirmed_rate\n", b"\n") + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,\n"); return orchestrate(d, "v2")
@case("C22 A complete record for line 999999 dated Feb 1, after the review: no movement named", "OPEN REVIEW")
def _(d): confirm_rows(d, ("X", 1.35, "2027-02-01", "", 999999)); return orchestrate(d, "v2")
@case("C22 A complete record with no line number dated Feb 1, after the review", "OPEN REVIEW")
def _(d): confirm_rows(d, ("X", 1.35, "2027-02-01", "", "")); return orchestrate(d, "v2")
# C23 (audit 10): every source export is read whole and by contract before any task starts. A row that could belong to
# December but is written another way, a word in a column of amounts, a column name used twice: the close stops on the file.
def src_raw(d, f, fn):   # a source file edited as text: every cell exactly as an export would carry it
    p = f"{d}/data/harborline/{f}"; x = pd.read_csv(p, dtype=str, keep_default_na=False); fn(x).to_csv(p, index=False)
def dec_row(col, period, amt="99999", acct="6100", **kw):
    def fn(x):
        r = x[(x.period == "2026-12") & (x.account == "6100")].iloc[[0]].copy(); r["period"] = period; r["account"] = acct; r[col] = amt
        for k, v in kw.items(): r[k] = v
        return pd.concat([x, r], ignore_index=True)
    return fn
def set_cell(period, acct, col, val): return lambda x: x.assign(**{col: [val if (p == period and a == acct) else v for p, a, v in zip(x.period, x.account, x[col])]})
def two_budget_columns(d):
    p = f"{d}/data/harborline/budget_2026.csv"; t = open(p).read().splitlines(); open(p, "w").write("\n".join([t[0] + ",budget_usd"] + [l + ",1" for l in t[1:]]) + "\n")
SRC = "BLOCKED: source file not usable"; C23_MUST = {}
for nm, exp, prep, must in [
    ("C23 Budget: second 6100 row of 99,999 with period '2026-12 '", SRC, lambda d: src_raw(d, "budget_2026.csv", dec_row("budget_usd", "2026-12 ")), "budget_2026.csv can't be used as it is: 1 rows write 2026-12 another way"),
    ("C23 Trial balance: second 6100 row of 99,999 with period '2026-12 '", SRC, lambda d: src_raw(d, "trial_balance_monthly.csv", dec_row("period_activity", "2026-12 ")), "trial_balance_monthly.csv can't be used as it is: 1 rows write 2026-12 another way"),
    ("C23 Budget: a row for a new account 4999 of 200,000 with period '2026-12 '", SRC, lambda d: src_raw(d, "budget_2026.csv", dec_row("budget_usd", "2026-12 ", "200000", "4999", account_name="New revenue")), "budget_2026.csv can't be used as it is: 1 rows write 2026-12 another way"),
    ("C23 Budget: every December row written '2026-12 '", SRC, lambda d: src_raw(d, "budget_2026.csv", lambda x: x.assign(period=[p + " " if p == "2026-12" else p for p in x.period])), "19 rows write 2026-12 another way"),
    ("C23 Budget: second 6100 row for December, period written correctly", "BLOCKED: T6", lambda d: src_raw(d, "budget_2026.csv", dec_row("budget_usd", "2026-12")), "T6"),
    ("C23 Budget: the March amount of 6100 is the word 'pending'", SRC, lambda d: src_raw(d, "budget_2026.csv", set_cell("2026-03", "6100", "budget_usd", "pending")), "column budget_usd holds something other than a number"),
    ("C23 Trial balance: the March activity of 6100 is the word 'pending'", SRC, lambda d: src_raw(d, "trial_balance_monthly.csv", set_cell("2026-03", "6100", "period_activity", "pending")), "column period_activity holds something other than a number"),
    ("C23 Budget: two columns named budget_usd", SRC, two_budget_columns, "column name used more than once: 'budget_usd' in columns 4, 5"),
    ("C23 Ledger: the debit of line 7842 is the text 'n/a'", SRC, lambda d: src_raw(d, "gl_2026.csv", lambda x: x.assign(debit=[("n/a" if l == "7842" else v) for l, v in zip(x.line_id, x.debit)], period="", account=x.account).drop(columns="period")), "gl_2026.csv can't be used as it is: column debit holds something other than a number"),
    ("C23 Bank statement: one date written 31/12/2026", SRC, lambda d: src_raw(d, "bank_boa_operating_2026.csv", lambda x: x.assign(date=[("31/12/2026" if i == len(x) - 1 else v) for i, v in enumerate(x.date)], period="", account="").drop(columns=["period", "account"])), "column date holds something other than a date written YYYY-MM-DD")]:
    C23_MUST[nm] = must
    CASES.append((nm, exp, (lambda prep: (lambda d: (prep(d), orchestrate(d, "v2"))[1]))(prep)))
@case("C18 Confirmation file without who confirmed it", "OPEN REVIEW")
def _(d): confirm(d, 1.35); edit_csv(f"{d}/data/harborline/fx_confirmations.csv", lambda c: c.assign(confirmed_by="")); return orchestrate(d, "v2")
@case("C16 Booked rate of line 7842 (Tidewater) left empty", "OPEN REVIEW")
def _(d): edit_gl(d, lambda g: g.assign(fx_rate=g.fx_rate.where(g.line_id != 7842))); return orchestrate(d, "v2")
@case("C16 Line 7842 rate changed to 1.352, USD cash credit unchanged", "OPEN REVIEW")
def _(d): edit_gl(d, lambda g: g.assign(fx_rate=g.fx_rate.where(g.line_id != 7842, 1.352))); return orchestrate(d, "v2")
@case("Remove the Seaboard accrual from T1 (test mode)", "BLOCKED")
def _(d): return orchestrate(d, "v2-missing-accrual")
@case("Remove the security case from T1 (test mode)", "RETURNED")
def _(d): return orchestrate(d, "v2-missing-security")

def c10():
    """Two blocked attempts in a row, the input restored, a new run; then an earlier folder whose attempt.json has no start time."""
    d = sandbox(); res = []; b = f"{d}/data/harborline/budget_2026.csv"; shutil.move(b, b + ".off")
    c1, s1, _ = orchestrate(d, "v2"); c2, s2, _ = orchestrate(d, "v2")
    res.append(("C10 Budget missing, two attempts in a row", "BLOCKED", s2.get("reviewer_verdict", "") if s1.get("reviewer_verdict", "").startswith("BLOCKED") else "first not blocked", c2, f"exit codes {c1}, {c2}"))
    shutil.move(b + ".off", b); c3, s3, out = orchestrate(d, "v2")
    hist = sorted(glob.glob(f"{d}/chapters/ch10/history/run_v2_*")); reasons = [json.load(open(f"{h}/attempt.json")).get("reason", "") for h in hist]
    distinct = len(hist) == 2 and all("budget_2026.csv" in r for r in reasons) and len(set(hist)) == 2
    res.append(("C10 Budget restored, third attempt", "READY" if distinct else "history wrong", s3.get("reviewer_verdict", ""), c3,
                f"history: {[os.path.basename(h) for h in hist]}, reasons name the budget file: {all('budget_2026.csv' in r for r in reasons)}"))
    json.dump(dict(variant="v2", status="BLOCKED", reason="legacy attempt without a start time"), open(f"{out}/attempt.json", "w"))
    c4, s4, out = orchestrate(d, "v2"); hist = sorted(glob.glob(f"{d}/chapters/ch10/history/run_v2_*"))
    rec = [h for h in hist if h.endswith("_recovered")]
    res.append(("C10 Earlier folder whose attempt.json has no 'started'", "READY" if len(hist) == 3 and len(rec) == 1 else "history wrong", s4.get("reviewer_verdict", ""), c4,
                f"history: {[os.path.basename(h) for h in hist]}"))
    shutil.rmtree(d); return res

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

UNITS_ONLY = os.environ.get("CLOSE_TESTS_UNITS_ONLY") == "1"   # quick run of the unit tests while developing; never for the published results
if UNITS_ONLY: CASES = []
ONLY = os.environ.get("CLOSE_TESTS_ONLY")   # development filter on case names (never for the published results)
if ONLY: CASES = [c for c in CASES if any(o in c[0] for o in ONLY.split("|"))]
say("Close control tests: one change per case, on a copy of the companion\n")
say(f"{'Case':<92} {'Expected':<9} {'Observed':<70} Exit")
ok = True
C17 = []
for name, expect, fn in CASES:
    d = sandbox(); code, s, out = fn(d); v = s.get("reviewer_verdict", "no summary")
    good = v.startswith(expect); ok &= good
    say(f"{name:<92} {expect:<9} {v[:70]:<70} {code} {'OK' if good else 'UNEXPECTED'}")
    if name.startswith("C02 Controller rejects F7"):
        say(f"    material lines: {', '.join(s['material_lines'])}; applied pro forma ${s['applied_pro_forma_total']:,.2f}; R10 recomputed from the adjusted trial balance")
    if name.startswith("C23"):   # the verdict names the file and the reason; a summary is written; no task ran on the file
        g23 = C23_MUST[name] in v and code == 3 and os.path.exists(f"{out}/summary.json") and ("source file" not in v or not os.path.exists(f"{out}/findings.csv")); ok &= g23
        say(f"    {v[v.find(':') + 2:][:230]} -> {'OK' if g23 else 'UNEXPECTED'}")
    if name.startswith("C03"):
        f6 = pd.read_csv(f"{out}/findings.csv"); say(f"    F6 findings: {int((f6.type == 'F6').sum())}; adjustments: {s['adjustments']}, ${s['proposed_total']:,.2f}")
    if name.startswith(("C16", "C17", "C18", "C19", "C20", "C21", "C22")) and "tasks" in s and os.path.exists(f"{out}/review.csv") and os.path.exists(f"{out}/variances_2026-12.csv"):
        fd = pd.read_csv(f"{out}/findings.csv"); r = pd.read_csv(f"{out}/review.csv").set_index("check"); va = pd.read_csv(f"{out}/variances_2026-12.csv").set_index("account")
        f6a = fd[fd.type == "F6"].amount.sum()
        say(f"    F6 {int((fd.type == 'F6').sum())}" + (f" (${f6a:,.2f})" if f6a else "") + f", FX holds {int((fd.type == 'FX').sum())}; adjustments {s['adjustments']}, effect of the proposals {s['profit_effect_pre_tax']:+,.2f}; "
            f"7100 variance after T6 {va.variance.get(7100, 0):+,.2f}; R2: {r.loc['R2', 'result']}")
        C17.append((name, s['adjustments'], s['profit_effect_pre_tax'], round(float(va.variance.get(7100, 0)), 2), int((fd.type == 'F6').sum())))
        aj = pd.read_csv(f"{out}/adjustments.csv", converters={"confirmation_id": str}) if os.path.exists(f"{out}/adjustments.csv") else pd.DataFrame(columns=["type", "debit", "amount"])   # the ID as written, never retyped
        f6r = aj[aj.type == "F6"]; cond = " | ".join(s.get("conditions_before_sign_off", []))
        want = {"C17 F6 already posted (FX_REMEASURE), ledger and trial": lambda: "no bank confirmation of that rate is on file" in cond and len(f6r) == 0,
                "C17 F6 only proposed in the ledger": lambda: "pro forma proposal" in cond and len(f6r) == 0,
                "C18 Bank confirms 1.55, F6 posted the other way": lambda: len(f6r) == 0 and int((fd.type == "FX").sum()) == 0,
                "C18 Bank confirms 1.55: F6": lambda: len(f6r) == 1 and str(f6r.debit.iloc[0]).startswith("7100") and abs(f6r.amount.iloc[0] - 334.03) < 0.005,
                "C18 Confirmation of 1.53 dated 2027-02-01": lambda: len(f6r) == 1 and abs(f6r.amount.iloc[0] - 2972.93) < 0.005 and "conditional" in str(f6r.status.iloc[0]),
                "C18 Payment rebooked at 1.352 (inside": lambda: len(f6r) == 1 and str(f6r.debit.iloc[0]).startswith("1020") and abs(f6r.amount.iloc[0] - 33.41) < 0.005,
                "C18 Payment rebooked at 1.352, no confirmation": lambda: len(f6r) == 0 and int((fd.type == "FX").sum()) == 0,
                "C18 Bank confirms 1.53 (the booked rate)": lambda: len(f6r) == 0,
                "C19 A (1.53, Jan 6) replaced": lambda: B_ok(), "C19 The same two records: rows B, A": lambda: B_ok(), "C19 B (1.3500, Jan 6) and D": lambda: B_ok(), "C19 The same two records: rows B, D": lambda: B_ok(),
                "C19 Chain": lambda: len(f6r) == 1 and abs(f6r.amount.iloc[0] - 3006.34) < 0.005 and str(f6r.confirmation_id.iloc[0]) == "C" and r.loc["R9", "result"] == "PASS",
                "C19 A supersedes B": lambda: len(f6r) == 0 and int((fd.type == "FX").sum()) == 1 and "cycle" in " ".join(fd[fd.type == "FX"].finding),
                "C19 A supersedes itself": lambda: len(f6r) == 0 and "supersedes itself" in " ".join(fd[fd.type == "FX"].finding),
                "C19 Confirmation file without its confirmed_by": lambda: "lacks the column(s) confirmed_by" in " ".join(fd[fd.type == "FX"].finding) and r.loc["R9", "result"] == "PASS",
                "C19 One complete confirmation for line 999999": lambda: len(f6r) == 1 and abs(f6r.amount.iloc[0] - 2972.93) < 0.005 and r.loc["R9", "result"] == "PASS" and "999999" in " ".join(fd[fd.type == "FX"].finding),
                "C19 A record of Feb 1 with no name": lambda: len(f6r) == 1 and abs(f6r.amount.iloc[0] - 2972.93) < 0.005 and int((fd.type == "FX").sum()) == 0,
                "C19 Two movements": lambda: len(f6r) == 2 and sorted(round(x, 2) for x in f6r.amount) == [51.69, 3006.34] and s["adjustments"] == 7 and abs(s["profit_effect_pre_tax"] + 40519.98) < 0.005
                                              and str(f6r[f6r.amount.round(2) == 51.69].debit.iloc[0]).startswith("7100") and r.loc["R9", "result"] == "PASS"}
        def id_ok(cid, line=7842, amt=3006.34):   # one ID, the same text in the bank record, in T2's file, in the proposal and in R9's evidence
            src = pd.read_csv(f"{d}/data/harborline/fx_confirmations.csv", dtype=str, keep_default_na=False); t2f = pd.read_csv(f"{out}/t2/fx_rate_exceptions.csv", dtype=str, keep_default_na=False)
            r9l_ = pd.read_csv(f"{out}/r9_references.csv"); pr = f6r[f6r.link_line.astype(float) == line]
            return (cid in set(src[src.line_id == str(line)].confirmation_id) or cid.startswith("row ")) and t2f[t2f.line_id == str(line)].confirmation_id.iloc[0] == cid and len(pr) == 1 \
                and pr.confirmation_id.iloc[0] == cid and abs(pr.amount.iloc[0] - amt) < 0.005 and r.loc["R9", "result"] == "PASS" and any(f"confirmation {cid} in force" in str(x) for x in r9l_.tested)
        fxf = " ".join(fd[fd.type == "FX"].finding.astype(str)); held = lambda *words: len(f6r[f6r.status.astype(str).str.contains("confirmed by the bank")]) == 0 and all(w in fxf for w in words)
        want.update({f"C20 Bank confirms 1.3500 with confirmation_id {c!r}": (lambda c=c: id_ok(c) and abs(s["profit_effect_pre_tax"] + 40468.29) < 0.005) for c in ("00057", "57", "NA", "BARC/2027-01-0114A")})
        want.update({"C20 Two movements": lambda: id_ok("00057") and id_ok("Q-7", 10494, 51.69) and s["adjustments"] == 7 and abs(s["profit_effect_pre_tax"] + 40519.98) < 0.005,
                     "C20 The bank record is '00057'": lambda: r.loc["R9", "result"] != "PASS" and "'57'" in str(r.loc["R9", "basis"]) and "'00057'" in str(r.loc["R9", "basis"]),
                     "C21 No ID (1.53, Jan 6) and B": lambda: held("a row number locates a record"), "C21 The same two records: rows B, no ID": lambda: held("a row number locates a record"),
                     "C21 A (1.53, Jan 6) and a record with no ID": lambda: held("a record with no confirmation_id supersedes 'A'"),
                     "C21 One confirmation whose ID is typed as 'row 5'": lambda: held("has the form of a row label"),
                     "C21 One confirmation with no ID": lambda: id_ok("row 2") and abs(s["profit_effect_pre_tax"] + 40468.29) < 0.005,
                     "C22 fx_confirmations.csv is a file of zero bytes": lambda: held("fx_confirmations.csv is empty", "not evidence that there are no confirmations"),
                     "C22 fx_confirmations.csv holds blanks": lambda: held("fx_confirmations.csv is empty"),
                     "C22 fx_confirmations.csv has a row with more fields": lambda: held("records don't have the 7 fields of the header"),
                     "C22 fx_confirmations.csv is not text": lambda: held("fx_confirmations.csv can't be read"),
                     "C22 Two columns named confirmed_rate: 1.53": lambda: held("column name used more than once: 'confirmed_rate' in columns 2, 8") and len(aj) == 6 and abs(s["profit_effect_pre_tax"] + 40501.70) < 0.005,
                     "C22 Two columns named confirmed_rate: 1.35": lambda: held("column name used more than once: 'confirmed_rate' in columns 2, 8") and len(aj) == 6 and abs(s["profit_effect_pre_tax"] + 40501.70) < 0.005,
                     "C22 A blank line, then two": lambda: held("line 1 is blank") and len(aj) == 6 and abs(s["profit_effect_pre_tax"] + 40501.70) < 0.005,
                     "C22 CRLF and a byte-order mark": lambda: held("line 1 is blank") and len(aj) == 6 and abs(s["profit_effect_pre_tax"] + 40501.70) < 0.005,
                     "C22 A NUL byte inside the confirmed rate": lambda: held("control character") and len(aj) == 6 and abs(s["profit_effect_pre_tax"] + 40501.70) < 0.005,
                     "C22 The same record with one confirmed_rate column": lambda: id_ok("B") and abs(s["profit_effect_pre_tax"] + 40468.29) < 0.005,
                     "C22 A complete record for line 999999 dated Feb 1": lambda: held("999999", "is not a GBP cash line"),
                     "C22 A complete record with no line number": lambda: held("is not a GBP cash line")})
        B_ok = lambda: len(f6r) == 1 and abs(f6r.amount.iloc[0] - 3006.34) < 0.005 and str(f6r.confirmation_id.iloc[0]) == "B" and r.loc["R9", "result"] == "PASS" and abs(s["profit_effect_pre_tax"] + 40468.29) < 0.005
        for k, fn in want.items():
            if name.startswith(k):
                g_ = bool(fn()); ok &= g_; say(f"    expected detail ({'sign-off condition recorded, no new F6' if k.startswith('C17') else 'F6 entry, side and amount, or none'}): {'OK' if g_ else 'UNEXPECTED'}")
                if k.startswith(("C19", "C20", "C21", "C22")):
                    r9l = pd.read_csv(f"{out}/r9_references.csv"); cf_ = r9l[r9l.reference == "fx_confirmations.csv"].tested
                    say(f"    R9: {r.loc['R9', 'result']}" + (f"; {cf_.iloc[0]}" if len(cf_) else "") + "; FX holds: " + (" | ".join(x[:150] for x in fd[fd.type == 'FX'].finding) or "none"))
    if name.startswith(("C12", "C13", "C14", "C15")) and "tasks" in s:
        fd = pd.read_csv(f"{out}/findings.csv"); r = pd.read_csv(f"{out}/review.csv").set_index("check") if os.path.exists(f"{out}/review.csv") else None
        extra = {"C12": lambda: f"applied {s['applied_adjustments']}, ${s['applied_pro_forma_total']:,.2f}, pre-tax {s['profit_effect_pre_tax']}; rejected {s['rejected']} (as typed {s['rejected_as_requested']}); T5: {s['tasks']['T5']['control']}",
                 "C13": lambda: f"T3: {s['tasks']['T3']['control']}; F7 {int((fd.type == 'F7').sum())}, FQ {int((fd.type == 'FQ').sum())}; pre-tax {s['profit_effect_pre_tax']}" + (f"; R7: {r.loc['R7', 'result']}" if r is not None else ""),
                 "C14": lambda: "; ".join(f"{x.id} {x.amount}: {x.finding[:150]}" for x in fd[fd.type.isin(['F2', 'FP'])].itertuples()),
                 "C15": lambda: (f"refund: {'yes' if 'recover from supplier' in ' '.join(fd[fd.type == 'F3'].action.astype(str)) else 'held'}; ") + "F3 refs " + "; ".join(fd[fd.type == 'F3'].refs) + (f"; R5: {r.loc['R5', 'result']}" if r is not None else "") + "; " + "; ".join(f"{x.id}: {x.finding[:160]}" for x in fd[fd.type.isin(['F3', 'FP'])].itertuples())}[name[:3]]
        say(f"    {extra()}")
        if name.startswith("C12") and os.path.exists(f"{out}/close_record.csv"):
            cr = pd.read_csv(f"{out}/close_record.csv").iloc[0]
            say(f"    close record: decided by {cr.decided_by} on {cr.decided_on}; attribution: {cr.attribution}")
            if name.startswith("C12 Rejection recorded for Elaine Park on 2027-01-07"):
                g_ = cr.decided_by == "Elaine Park" and cr.decided_on == "2027-01-07" and "approval record" in cr.attribution; ok &= g_; say(f"    identity and date preserved: {'OK' if g_ else 'UNEXPECTED'}")
            if name == "C12 Controller rejects F1":
                g_ = "replay default" in cr.attribution; ok &= g_; say(f"    replay default declared: {'OK' if g_ else 'UNEXPECTED'}")
        want = {"C15 Bank line BOA001715": "held", "C15 Gulfstream Dec 14": "held", "C15 Second Gulfstream payment split": "yes", "C15 Second Gulfstream payment reversed": "held", "C15 Second Gulfstream payment (lines": "held"}
        for k, w in want.items():
            if name.startswith(k):
                got = "yes" if "recover from supplier" in " ".join(fd[fd.type == "F3"].action.astype(str)) else "held"; ok &= got == w
                say(f"    refund expected {w}, got {got}: {'OK' if got == w else 'UNEXPECTED'}")
    if name.startswith("C06 A second"):
        r = pd.read_csv(f"{out}/review.csv").set_index("check"); say(f"    R7: {r.loc['R7', 'result']}: {r.loc['R7', 'basis']}")
    shutil.rmtree(d)
for name, expect, v, code, extra in ([] if UNITS_ONLY else ([] if ONLY and "C10" not in ONLY else c10()) + ([] if ONLY else c08())):
    good = v.startswith(expect); ok &= good
    say(f"{name:<92} {expect:<9} {v[:70]:<70} {code} {'OK' if good else 'UNEXPECTED'}"); say(f"    {extra}")
if C17 and not ONLY:   # the two correct paths must end on the same books: F6 proposed once (base), or F6 already posted with the trial balance updated
    P = {n[:60]: x for n, *x in C17}
    def get(prefix): return next(v for k, v in P.items() if k.startswith(prefix[:60]))
    posted, prop135, posted135 = get("C17 F6 already posted"), get("C18 Bank confirms 1.3500, nothing"), get("C18 Bank confirms 1.3500, F6 posted")
    chk = [("F6 posted once: 5 proposals left, no new F6", posted[0] == 5 and posted[3] == 0),
           ("F6 posted once: effect of the remaining proposals -43,474.63 (+2,972.93 already posted = -40,501.70, the base case)", abs(posted[1] + 43474.63) < 0.005 and abs(posted[1] + 2972.93 + 40501.70) < 0.005),
           ("F6 posted once: 7100 variance after T6 equal to the base case (-3,561.74)", abs(posted[2] + 3561.74) < 0.005),
           ("Bank at 1.3500: proposed and posted paths end on the same 7100 variance", abs(prop135[2] - posted135[2]) < 0.005 and prop135[3] == 1 and posted135[3] == 0)]
    say("\nThe two correct paths compared")
    for n, g in chk: ok &= bool(g); say(f"  {n:<120} {'OK' if g else 'UNEXPECTED'}")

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

say("\nT1 credit memo: correction and recovery kept apart (close_checks.py)")
G = pd.read_csv(f"{REPO}/data/harborline/gl_2026.csv"); base = G[G.doc_ref.astype(str) == "CM-2291"]
def pay(rows, amt=4860.0, ap_ref="CM-2291", cash_ref="CM-2291", je="JE-T-1"):
    return rows + [dict(je_id=je, account=2000, debit=amt, credit=0.0, doc_ref=ap_ref, party="Lakeside Paddle Works", source="AP_PAYMENT"),
                   dict(je_id=je, account=1000, debit=0.0, credit=amt, doc_ref=cash_ref, party="Lakeside Paddle Works", source="AP_PAYMENT")]
memo = base[base.source == "AP"][["je_id", "account", "debit", "credit", "doc_ref", "party", "source"]].to_dict("records")
cm = [("Paid in full", pay(memo), 9720.0, "traced", 4860.0),
      ("Not paid", memo, 9720.0, "traced", 0.0),
      ("Paid in part ($2,000)", pay(memo, 2000.0), 9720.0, "traced", 2000.0),
      ("Paid, then offset by a supplier refund", pay(pay(memo), -4860.0, je="JE-T-2"), 9720.0, "traced", 0.0),
      ("Legs carry different references", pay(memo, cash_ref="CHK-10635"), 9720.0, "EXCEPTION", None)]
for name, rows, exp_corr, exp_stat, exp_paid in cm:
    g = pd.DataFrame(rows); corr = cc.credit_memo_correction(g, "CM-2291", -4860.0)[0]; paid, st, det = cc.trace_payment(g, "CM-2291", "Lakeside Paddle Works")
    good = cc.cents(corr) == cc.cents(exp_corr) and st == exp_stat and (exp_paid is None or cc.cents(paid) == cc.cents(exp_paid)); ok &= good
    say(f"  {name:<44} correction {corr:,.2f}  payment {st:<9} paid {paid:,.2f}  {'OK' if good else 'UNEXPECTED'}  ({det})")

say("\nT3 capitalization decisions (close_checks.py), policy v2")
pv2 = cc.load_cap_policy(f"{REPO}/data/harborline/policies/capitalization_policy_v2.md")
t3u = [("6 x laptop (Dell Latitude) 3,180 each", 19080.0, "EXPENSE"), ("Dell Latitude laptops, quantity 6, unit cost USD 3180.00", 19080.0, "EXPENSE"),
       ("Dell Latitude laptops, quantity 6", 19080.0, "NOT VERIFIED"), ("Laptops", 19080.0, "NOT VERIFIED"),
       ("1 x Pallet scanner 5,000.00 each", 5000.0, "CAPITALIZE IF LIFE > 12 MONTHS"), ("1 x Pallet scanner 5,000.00 each, useful life 5 years", 5000.0, "CAPITALIZE"),
       ("1 x Booth 6,000.00 each, useful life 6 months", 6000.0, "EXPENSE"), ("6 x laptop 3,180 each", 18000.0, "NOT VERIFIED"),
       ("Dell Latitude laptops, unit cost USD 6000.00, useful life 5 years", 19080.0, "NOT VERIFIED")]
for desc, amt, exp in t3u:
    q, u, how = cc.parse_units(desc); got, why = cc.capitalization_decision(q, u, amt, pv2, cc.parse_life(desc)); ok &= got == exp
    say(f"  {desc:<58} expected {exp:<27} got {got:<27} {'OK' if got == exp else 'UNEXPECTED'}")
import tempfile as _tf
_pd = _tf.mkdtemp(); _p3 = f"{_pd}/capitalization_policy_v3.md"
open(_p3, "w").write(open(f"{REPO}/data/harborline/policies/capitalization_policy_v2.md").read().replace("useful life over one year", "useful life over three years"))
pv3 = cc.load_cap_policy(_p3); q, u, _ = cc.parse_units("3 x Forklift attachment 6,360.00 each, useful life 2 years"); got3, why3 = cc.capitalization_decision(q, u, 19080.0, pv3, cc.parse_life("useful life 2 years"))
ok &= got3 == "EXPENSE"; say(f"  {'Policy changed to life over three years; 3 x 6,360, life 2 years':<58} expected {'EXPENSE':<27} got {got3:<27} {'OK' if got3 == 'EXPENSE' else 'UNEXPECTED'}")
open(_p3, "w").write(open(f"{REPO}/data/harborline/policies/capitalization_policy_v2.md").read().replace("useful life over one year", "a reasonable useful life"))
try: cc.load_cap_policy(_p3); got4 = "loaded"
except ValueError: got4 = "refused"
ok &= got4 == "refused"; say(f"  {'Policy with an unsupported life condition':<58} expected {'refused':<27} got {got4:<27} {'OK' if got4 == 'refused' else 'UNEXPECTED'}")
try: cc.load_cap_policy(os.devnull); got = "loaded"
except ValueError: got = "refused"
ok &= got == "refused"; say(f"  {'Empty policy file':<58} expected {'refused':<27} got {got:<27} {'OK' if got == 'refused' else 'UNEXPECTED'}")

say("\nPosting comparison (check_posting.py), on the F1-rejected second pass")
adjs = pd.read_csv(f"{HERE}/run_v2-rejected-F1/adjustments.csv")
dec = pd.DataFrame(dict(entry=adjs.id, decision=["rejected" if s.startswith("Rejected") else "approved" for s in adjs.status],
                        decided_by="Marcus Webb", decided_on="2027-01-07",
                        reason=["Services not evidenced in December" if s.startswith("Rejected") else "" for s in adjs.status],
                        evidence=["SIMULATED: Barclays confirmation of the October 1, 2026 GBP payment to Tidewater (ledger line 7842); reviewed by Marcus Webb 2027-01-07" if x == "F6" else "" for x in adjs.id],
                        confirmed_rate=[1.352 if x == "F6" else None for x in adjs.id]))
os.makedirs(f"{HERE}/posting", exist_ok=True); dec.to_csv(f"{HERE}/posting/decisions_sample.csv", index=False)
ent = {r.id: ("HSC-US" if pd.isna(r.entity) or not str(r.entity).strip() else r.entity) for r in adjs.itertuples()}
def leg(je, e, a, dr, cr, by="Tom Okafor", on="2027-01-08", period="2026-12", entity=None):
    return dict(je_id=je, entry=e, account=a, debit=dr, credit=cr, posted_by=by, posted_on=on, period=period, entity=entity or ent.get(e, "HSC-US"))
def register(d, extra=None, drop=None, amt=None, adj=None, **kw):
    r = []; A = (adjs if adj is None else adj).set_index("id")
    for k, x in enumerate(d[d.decision == "approved"].itertuples()):
        if x.entry == drop: continue
        p = A.loc[x.entry]; je = f"JE-27-9{k:03d}"; a = (amt or {}).get(x.entry, p.amount)
        r += [leg(je, x.entry, cc.acct(p.debit), a, 0.0, **kw), leg(je, x.entry, cc.acct(p.credit), 0.0, a, **kw)]
    return pd.DataFrame(r + (extra or []))
def setrow(reg, entry, first=False, **kv):
    idx = reg[reg.entry == entry].index[:1 if first else None]
    for k, v in kv.items(): reg[k] = reg[k].astype(object); reg.loc[idx, k] = v
    return reg
def padj(**kv):   # the proposals with F6 changed
    a = adjs.copy()
    for k, v in kv.items(): a[k] = a[k].astype(object); a.loc[a.id == "F6", k] = v
    return a
def mod(entry, **kv):
    d = dec.copy()
    for k, v in kv.items(): d.loc[d.entry == entry, k] = v
    return d
good = register(dec); good.to_csv(f"{HERE}/posting/posting_register_sample.csv", index=False)
F5 = adjs[adjs.id == "F5"].iloc[0]; noF6 = dec[dec.entry != "F6"]
GL0 = pd.read_csv(f"{HERE}/../../data/harborline/gl_2026.csv")
def gl7842(**kv):
    g = GL0.copy()
    for k, v in kv.items(): g[k] = g[k].astype(object); g.loc[g.line_id == 7842, k] = v   # the cell as an export would carry it
    return g
def more_lines(negative=False, acct9999=False, split=False):
    """F6's journal with more than its two lines: a duplicate pair and a pair that undoes it, or the debit split in two."""
    reg = register(dec); f6 = reg[reg.entry == "F6"]
    if split:   # the debit line posted as two lines of half the amount each (one cent apart if the amount is odd): totals by account unchanged
        i = f6[f6.debit > 0].index[0]; half = round(reg.loc[i, "debit"] / 2, 2); second = reg.loc[[i]].assign(debit=round(reg.loc[i, "debit"] - half, 2)); reg.loc[i, "debit"] = half
        return pd.concat([reg, second], ignore_index=True)
    if acct9999 and negative:   # the audit's variant: the duplicate pair and its negative copy, all four on account 9999
        extra = pd.concat([f6, f6.assign(debit=-f6.debit, credit=-f6.credit)]).assign(account=9999); return pd.concat([reg, extra], ignore_index=True)
    if acct9999:   # four lines on another account that offset each other: totals by account unchanged
        a = f6.iloc[[0, 0]].assign(account=9999); a2 = a.copy(); a2["debit"], a2["credit"] = a.credit.values, a.debit.values
        b = f6.iloc[[1, 1]].assign(account=9999); b2 = b.copy(); b2["debit"], b2["credit"] = b.credit.values, b.debit.values
        extra = pd.concat([a.iloc[[0]], a2.iloc[[0]], b.iloc[[0]], b2.iloc[[0]]])
    elif negative: extra = pd.concat([f6, f6.assign(debit=-f6.debit, credit=-f6.credit)])
    else: rev = f6.copy(); rev["debit"], rev["credit"] = f6.credit.values, f6.debit.values; extra = pd.concat([f6, rev])
    return pd.concat([reg, extra], ignore_index=True)
INV = padj(debit="7100 FX Gain/Loss", credit="1020 Cash - GBP Operating")
P155 = padj(debit="7100 FX Gain/Loss", credit="1020 Cash - GBP Operating", amount=334.03, basis_rate=1.55)
pt = [("Every approved entry posted once by Tom", dec, good, "agrees"),
      ("F5 not posted", dec, register(dec, drop="F5"), "EXCEPTION"),
      ("F5 posted twice", dec, register(dec, extra=[leg("JE-27-9999", "F5", 6900, F5.amount, 0.0), leg("JE-27-9999", "F5", 1000, 0.0, F5.amount)]), "EXCEPTION"),
      ("Rejected F1 posted", dec, register(dec, extra=[leg("JE-27-9998", "F1", 5100, 23940.0, 0.0), leg("JE-27-9998", "F1", 2100, 0.0, 23940.0)]), "EXCEPTION"),
      ("F6 decision 'pending', F6 posted", mod("F6", decision="pending"), good, "EXCEPTION"),
      ("F6 decision blank", mod("F6", decision=""), good, "INVALID"),
      ("F6 decision 'ok' (not an allowed value)", mod("F6", decision="ok"), good, "INVALID"),
      ("F6 approved with no approver", mod("F6", decided_by=""), good, "EXCEPTION"),
      ("F6 approved with no bank confirmation, already posted", mod("F6", evidence=""), good, "EXCEPTION"),
      ("F6 approved with no bank confirmation, not posted", mod("F6", evidence=""), register(dec, drop="F6"), "OPEN"),
      ("F1 rejected with no reason", mod("F1", reason=""), good, "OPEN"),
      ("F6 removed from decisions and register", noF6, register(noF6), "OPEN"),
      ("F6 decided twice", pd.concat([dec, dec[dec.entry == "F6"]]), good, "INVALID"),
      ("Posted to period 2025-12", dec, register(dec, period="2025-12"), "EXCEPTION"),
      ("Posted on 2025-01-08, before the decision", dec, register(dec, on="2025-01-08"), "EXCEPTION"),
      ("F6 posted to HSC-US", dec, register(dec).assign(entity="HSC-US"), "EXCEPTION"),
      ("Posted by the approver", dec, register(dec, by="Marcus Webb"), "EXCEPTION"),
      ("Posting with no proposal (F9)", dec, register(dec, extra=[leg("JE-27-9997", "F9", 6900, 100.0, 0.0), leg("JE-27-9997", "F9", 1000, 0.0, 100.0)]), "EXCEPTION"),
      ("F6 posted with no person (posted_by empty)", dec, setrow(register(dec), "F6", posted_by=""), "INVALID"),
      ("F6 posted with no date (posted_on empty)", dec, setrow(register(dec), "F6", posted_on=""), "INVALID"),
      ("F6 posted by 'MARCUS WEBB ' (the approver, written differently)", dec, setrow(register(dec), "F6", posted_by="MARCUS WEBB "), "EXCEPTION"),
      ("F6 decision dated 2027-01-00", mod("F6", decided_on="2027-01-00"), good, "INVALID"),
      ("A journal line with no journal ID", dec, setrow(register(dec), "F5", je_id="", first=True), "INVALID"),
      ("The two lines of F5 posted by different people", dec, setrow(register(dec), "F5", posted_by="Priya Nair", first=True), "INVALID"),
      ("F6 pending and not posted", mod("F6", decision="pending"), register(dec, drop="F6"), "OPEN"),
      ("F1 rejected with no decision maker or date", mod("F1", decided_by="", decided_on=""), good, "EXCEPTION"),
      ("F6 approved, confirmation states 1.53 (the booked rate)", mod("F6", confirmed_rate=1.53), good, "EXCEPTION"),
      ("F6 approved, confirmation with no rate, posted", mod("F6", confirmed_rate=None), good, "EXCEPTION"),
      ("F6 approved, confirmation with no rate, not posted", mod("F6", confirmed_rate=None), register(dec, drop="F6"), "OPEN"),
      ("F6 confirmation rate 'inf'", mod("F6", confirmed_rate=float("inf")), good, "EXCEPTION"),
      ("F6 proposal basis_rate blank, confirmed 1.53", mod("F6", confirmed_rate=1.53), good, "EXCEPTION", padj(basis_rate=None)),
      ("F6 proposal without a basis_rate column, confirmed 1.53", mod("F6", confirmed_rate=1.53), good, "EXCEPTION", adjs.drop(columns="basis_rate")),
      ("F6 proposal basis_rate blank, confirmation rate blank", mod("F6", confirmed_rate=None), good, "EXCEPTION", padj(basis_rate=None)),
      ("F6 proposal without its pounds (link_amount_local)", dec, good, "EXCEPTION", padj(link_amount_local=None)),
      ("F6 status word changed to 'Proposed' only", mod("F6", evidence=""), good, "EXCEPTION", padj(status="Proposed - awaiting controller approval")),
      ("F6 rates 1.352 both, amount not recomputed ($3,006.34)", dec, register(dec, amt={"F6": 3006.34}), "EXCEPTION", padj(amount=3006.34)),
      ("Bank confirms 1.53, F6 rejected (no correction due)", mod("F6", decision="rejected", reason="Bank confirms the booked rate 1.53: no correction", evidence="SIMULATED: Barclays confirmation 1.53", confirmed_rate=1.53),
       register(dec, drop="F6"), "agrees"),
      ("Bank confirms 1.3500, F6 recomputed to $3,006.34 and posted", mod("F6", confirmed_rate=1.35), register(dec, amt={"F6": 3006.34}), "agrees", padj(amount=3006.34, basis_rate=1.35)),
      ("Bank confirms 1.3500, F6 still at 1.352 ($2,972.93)", mod("F6", confirmed_rate=1.35), good, "EXCEPTION"),
      ("F6 debit account written 1020.9", dec, setrow(register(dec), "F6", first=True, account=1020.9), "INVALID"),
      ("F5 posted in F6's journal JE-27-9003 (other entity)", dec, setrow(register(dec), "F5", je_id="JE-27-9003"), "INVALID"),
      ("F6 decided on 2026-01-08, before the period end", mod("F6", decided_on="2026-01-08"), good, "EXCEPTION"),
      ("F6 debit and credit swapped in the proposal, and the register repeats it", dec, register(dec, adj=INV), "EXCEPTION", INV),
      ("Bank confirms 1.55: F6 the other way, debit 7100, credit 1020, $334.03, posted", mod("F6", confirmed_rate=1.55), register(dec, adj=P155), "agrees", P155),
      ("Bank confirms 1.55, F6 still a debit to 1020 for $2,972.93", mod("F6", confirmed_rate=1.55), good, "EXCEPTION"),
      ("Bank confirms 1.55, proposal $334.03 but still debit 1020", mod("F6", confirmed_rate=1.55), register(dec, adj=padj(amount=334.03, basis_rate=1.55)), "EXCEPTION", padj(amount=334.03, basis_rate=1.55)),
      ("F6 link_line 0", dec, good, "EXCEPTION", padj(link_line=0)),
      ("F6 link_line -3", dec, good, "EXCEPTION", padj(link_line=-3)),
      ("F6 link_line infinite", dec, good, "EXCEPTION", padj(link_line=float("inf"))),
      ("F6 link_line 7842.5", dec, good, "EXCEPTION", padj(link_line=7842.5)),
      ("F6 link_line 1 (an HSC-US opening line), ledger supplied", dec, good, "EXCEPTION", padj(link_line=1)),
      ("F6 link_line 1, no ledger supplied (identity not checked here, and said so)", dec, good, "agrees", padj(link_line=1), None),
      ("F6 link_direction 'receipt' for a payment", dec, good, "EXCEPTION", padj(link_direction="receipt")),
      ("Ledger line 7842 with currency USD instead of GBP", dec, good, "EXCEPTION", None, gl7842(currency="USD")),
      ("Ledger line 7842 with a credit of $20,000.00 (pounds x rate is $25,553.82)", dec, good, "EXCEPTION", None, gl7842(credit=20000.00)),
      ("Ledger line 7842 with a credit of $0.01", dec, good, "EXCEPTION", None, gl7842(credit=0.01)),
      ("Ledger line 7842 with $25,553.82 on both sides", dec, good, "EXCEPTION", None, gl7842(debit=25553.82)),
      ("Ledger line 7842 with source OPENING", dec, good, "EXCEPTION", None, gl7842(source="OPENING")),
      ("Bank confirms 1.35200001: the same entry to the cent (compared through the amount)", mod("F6", confirmed_rate=1.35200001), good, "agrees"),
      ("F6 decided by 'Marcus Webb (controller)', posted by 'Marcus Webb'", mod("F6", decided_by="Marcus Webb (controller)"), setrow(register(dec), "F6", posted_by="Marcus Webb"), "EXCEPTION"),
      ("F6 decided by 'Marcus Webb', posted by 'Tom Okafor (staff accountant)'", dec, setrow(register(dec), "F6", posted_by="Tom Okafor (staff accountant)"), "agrees"),
      ("Ledger line 7842 with account 1020.9", dec, good, "EXCEPTION", None, gl7842(account=1020.9)),
      ("Ledger line 7842 with no account", dec, good, "EXCEPTION", None, gl7842(account=float("nan"))),
      ("F6 proposal currency EUR, ledger line GBP", dec, good, "EXCEPTION", padj(currency="EUR")),
      ("Ledger line 7842 dated 2027-01-12, after the period being closed", dec, good, "EXCEPTION", None, gl7842(date="2027-01-12")),
      ("F5 (bank fee) posted on January 8 for period 2026-12, as in the sample", dec, good, "agrees"),
      ("F6 posted twice in JE-27-9003 with a copy of opposite sign (negative amounts)", dec, more_lines(negative=True), "INVALID"),
      ("F6 posted twice in JE-27-9003 and reversed once (three pairs of lines)", dec, more_lines(), "EXCEPTION"),
      ("Four more lines in JE-27-9003 for F6 on account 9999: a pair and its negative copy", dec, more_lines(acct9999=True, negative=True), "INVALID"),
      ("Four more lines in JE-27-9003 for F6 on account 9999, offsetting each other", dec, more_lines(acct9999=True), "EXCEPTION"),
      ("F6's debit posted as two lines of half the amount (totals by account agree)", dec, more_lines(split=True), "EXCEPTION"),
      ("F6 debit amount left empty", dec, setrow(register(dec), "F6", first=True, debit=float("nan")), "INVALID")]
def fxl(ids): return cc.fx_exception_listed(pd.DataFrame(dict(line_id=ids)), "7842")
for name, ids, exp in [("fx_rate_exceptions.csv lists 7842", [7842], True), ("lists 7842.0 beside a row with no line", [7842.0, float("nan")], True),
                       ("lists 7842.5", [7842.5], False), ("lists only another line", [10494], False), ("lists nothing", [], False)]:
    g_ = fxl(ids) == exp; ok &= g_
    if name.startswith("fx_rate"): say("\nR9, the FX exception behind an entry (close_checks.fx_exception_listed)")
    say(f"  {name:<52} {'found' if fxl(ids) else 'not found: the package is returned'} {'OK' if g_ else 'UNEXPECTED'}")
for name, d, reg, exp, *pp in pt:
    out, tot, errs = cp.compare(pp[0] if pp and pp[0] is not None else adjs, d, reg, gl=pp[1] if len(pp) > 1 else GL0)
    if errs: got, why = "INVALID", errs[0]
    else:
        bad = out[~out.result.str.startswith("agrees")]
        got = "agrees" if not len(bad) else ("OPEN" if all(r.startswith("OPEN") for r in bad.result) else "EXCEPTION")
        why = f"{bad.iloc[0].entry} {bad.iloc[0].result}" if len(bad) else (out[out.entry == "F6"].result.iloc[0] if len(pp) > 1 else f"totals {tot}")
    ok &= got == exp
    say(f"  {name:<44} expected {exp:<9} got {got:<9} {'OK' if got == exp else 'UNEXPECTED'}  ({why})")
say("\nBank evidence for the Gulfstream refund (close_checks.bank_tie), on the data as published and with one bank line changed")
AL = pd.read_csv(f"{HERE}/../../skills/bank-reconciliation/references/aliases.csv"); BK = pd.read_csv(f"{HERE}/../../data/harborline/bank_boa_operating_2026.csv")
for name, bank_, al_, exp in [("As published: BOA001715 'ACH DEBIT GULFSTREAM ELEC SUP', an approved alias", BK, AL, True),
                              ("Described 'ACH DEBIT GULFSTREAM OFFICE SUPPLIES'", BK.assign(description=BK.description.where(BK.bank_txn_id != "BOA001715", "ACH DEBIT GULFSTREAM OFFICE SUPPLIES")), AL, False),
                              ("A second bank line identical to BOA001715 (two that fit)", pd.concat([BK, BK[BK.bank_txn_id == "BOA001715"].assign(bank_txn_id="BOA009999")]), AL, False),
                              ("The alias GULFSTREAM ELEC SUP removed from the approved list", BK, AL[AL.bank_descriptor != "GULFSTREAM ELEC SUP"], False)]:
    refund, rows_, msg = cc.duplicate_recovery(GL0, bank_, ["INV-0042", "42"], "Gulfstream Electronics Supply", 12437.50, al_); ok &= refund == exp
    say(f"  {name:<82} refund {'requested' if refund else 'held'} {'OK' if refund == exp else 'UNEXPECTED'}" + ("" if refund else f"  ({msg[:120]})"))
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open(f"{HERE}/control_tests.txt", "w").write("\n".join(lines) + "\n")
sys.exit(0 if ok else 1)
