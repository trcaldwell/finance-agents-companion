"""close_orchestrator.py - Runs Harborline's December 2026 close as a team of agents, with a reviewer (Chapter 10).
Usage (from /chapters/ch10):
  python ../../skills/close-orchestrator/scripts/close_orchestrator.py v1|v2 [--rejected F1[,F7] --reason "..."
         [--decided-by NAME --decided-on YYYY-MM-DD]] [--review-day 2027-01-08] [--data DIR]
  Without --decided-by and --decided-on, a replayed rejection is attributed to the controller on the simulated review day,
  and close_record.csv says that the script assigned them. The two options go together: one without the other, an empty
  name, or a date that isn't a date, isn't after the period end, or is after the review day stops the run (exit 3). Optional data file: fx_confirmations.csv (Chapter 6).
  test modes: v2-missing-accrual (T1 loses the Seaboard accrual), v2-missing-security (T1 loses the security case)
v1: the agents chained as they are: each passes on its main output only; the reviewer checks that every task says "done".
v2: every task is run again from its inputs in a new attempt folder; each handoff is validated against a contract;
    adjustments are applied to a copy of the trial balance and verified line by line; the reviewer re-derives each
    checklist item from the evidence, compares item by item with the makers, and re-performs two samples.
A completed task can still fail its control. Verdict, by precedence: BLOCKED (a task failed or a contract failed;
nothing goes on) > RETURNED (a review check or a sample failed) > OPEN REVIEW (a sample could not be re-performed)
> READY FOR CONTROLLER. Only the controller approves. Exit code: 0 ready, 2 returned or open, 3 blocked, 1 error.
Each run writes a new folder run_<variant>; an earlier folder of the same name is moved to history/ first, never
overwritten and never reused; every attempt keeps one start time (attempt.json, started) in every exit, and a
folder without one is archived as <name>_<time>_recovered. This is a replay of the December close on the companion data: nothing is posted, sent,
approved or released, and the January events (emails, posting) are simulated."""
import sys, os, json, random, subprocess, shutil, re, glob, hashlib, time
from datetime import datetime, timezone
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../../variance-commentary/scripts")); import completeness   # the population check R10 applies before it compares
import close_checks as cc
from reread_documents import reread

ARG = sys.argv[1]; argv = sys.argv[2:]
def opt(name, default=None): return argv[argv.index(name) + 1] if name in argv else default
SABOTAGE = ARG.endswith("-missing-accrual"); DROP_SEC = ARG.endswith("-missing-security")
REQUESTED = opt("--rejected").split(",") if opt("--rejected") else []   # as typed, kept in the record
REJECTED = list(dict.fromkeys(x.strip().upper() for x in REQUESTED if x.strip()))   # compared after trimming spaces and case
REASON = " ".join(str(opt("--reason", "")).split())   # spaces alone are no reason
if "--rejected" in argv and not REJECTED:   # an option given but filled with nothing is an error, not "no rejection"
    print("STOPPED: --rejected was given with no identifier; nothing was run"); sys.exit(3)
if REJECTED and not REASON:
    print("STOPPED: --rejected needs --reason: the controller's reason is part of the close record; nothing was run"); sys.exit(3)
V = ARG.replace("-missing-accrual", "").replace("-missing-security", "")
R = "../.."; DATA = opt("--data", f"{R}/data/harborline"); REVIEW_DAY = pd.Timestamp(opt("--review-day", "2027-01-08"))
PERIOD, PRIOR, PERIOD_END = "2026-12", "2026-11", pd.Timestamp("2026-12-31")
# who rejected and when: from the approval record, both together, or neither (then the replay assigns them and says so).
# A half-filled or impossible record is never replaced by the replay's default: that would put a decision in someone else's name.
DBY, DON = (" ".join(opt("--decided-by").split()) if "--decided-by" in argv else None), (opt("--decided-on").strip() if "--decided-on" in argv else None)
if (DBY is not None or DON is not None) and not REJECTED:
    print("STOPPED: --decided-by and --decided-on describe a rejection; no --rejected was given; nothing was run"); sys.exit(3)
if DBY is not None or DON is not None:
    _d = pd.to_datetime(DON, format="%Y-%m-%d", errors="coerce") if DON is not None else pd.NaT
    _why = ("--decided-by and --decided-on go together: one was given without the other" if DBY is None or DON is None
            else "--decided-by is empty: the record needs the name of who decided" if not DBY
            else f"--decided-on '{DON}' is not a date (YYYY-MM-DD)" if pd.isna(_d)
            else f"--decided-on {DON} is on or before {PERIOD_END.date()}, the end of the period the close belongs to" if _d <= PERIOD_END
            else f"--decided-on {DON} is after the review day {REVIEW_DAY.date()}" if _d > REVIEW_DAY else None)
    if _why: print(f"STOPPED: rejection record not usable: {_why}; nothing was run, and no decision was recorded in anyone's name"); sys.exit(3)
OUT = f"run_{ARG}" + (f"-rejected-{'-'.join(REJECTED)}" if REJECTED else "")

# ---------------------------------------------------------------- attempt folder: always new
if os.path.exists(OUT):
    # the earlier attempt keeps its identity: its start time if recorded, otherwise the folder's time, marked as recovered;
    # a name already taken in history gets a counter, so no attempt is ever overwritten
    prev = os.path.join(OUT, "attempt.json")
    try: stamp = json.load(open(prev)).get("started") if os.path.exists(prev) else None
    except (ValueError, OSError): stamp = None
    tag = re.sub(r"[^0-9T]", "", stamp) if stamp else datetime.fromtimestamp(os.path.getmtime(OUT), timezone.utc).strftime("%Y%m%dT%H%M%S") + "_recovered"
    os.makedirs("history", exist_ok=True); dest = os.path.join("history", f"{OUT}_{tag}"); k = 1
    while os.path.exists(dest): k += 1; dest = os.path.join("history", f"{OUT}_{tag}_{k}")
    shutil.move(OUT, dest)
os.makedirs(OUT); START = time.time()
log, findings, adjustments, failures = [], [], [], {}
def note(task, msg): log.append(f"[{task}] {msg}")
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
def fresh(path):   # an artifact counts only if this attempt created it
    return os.path.exists(path) and os.path.getmtime(path) >= START - 1
def run(task, cmd, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if p.returncode != 0:
        failures.setdefault(task, []).append(f"{os.path.basename(cmd[1])} exited {p.returncode}: {(p.stdout + p.stderr).strip().splitlines()[-1:] or ['']}")
    return p
# the attempt is recorded before any input is read, and closed with a verdict even if a required input is missing
STARTED = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")   # one identity for the attempt, kept in every exit
json.dump(dict(started=STARTED, variant=ARG, status="started"), open(f"{OUT}/attempt.json", "w"), indent=1)
REQUIRED = [f"{DATA}/{f}" for f in ("gl_2026.csv", "trial_balance_monthly.csv", "budget_2026.csv", "bank_boa_operating_2026.csv", "bank_barclays_gbp_2026.csv",
            "fx_rates_2026.json", "ap_invoice_register_2026.csv", "vendor_master.csv", "chart_of_accounts.csv", "contracts/contract_register.csv",
            "bank_rec_2025-12_outstanding.csv")] + [f"{R}/chapters/ch05/extracted_v2.csv", f"{R}/chapters/ch05/register_comparison.csv"]
MISSING = [os.path.relpath(p, R) for p in REQUIRED if not os.path.exists(p)]
if MISSING:
    v = f"BLOCKED: required input missing: {', '.join(MISSING)}; nothing goes to the controller"
    json.dump(dict(variant=ARG, reviewer_verdict=v, exit_code=3, missing_inputs=MISSING), open(f"{OUT}/summary.json", "w"), indent=1)
    json.dump(dict(started=STARTED, variant=ARG, status="BLOCKED", reason=v), open(f"{OUT}/attempt.json", "w"), indent=1)
    open(f"{OUT}/log.txt", "w").write(f"[Start] {v}\n"); print(v); sys.exit(3)
# every source export is read whole and by contract before any task starts (skills/_shared/source_files.py): a period that
# isn't YYYY-MM, text where a number belongs, a column name used twice. A row lost or an amount mistyped on the way in can't
# be found again by a task or a reviewer that works on what was selected afterwards, so the close stops here, on the file.
UNUSABLE = sf.gate([p for p in REQUIRED if p.endswith(".csv")] + [f"{R}/skills/bank-reconciliation/references/aliases.csv"])
if UNUSABLE:
    v = f"BLOCKED: source file not usable: {'; '.join(UNUSABLE)}; nothing goes to the controller"
    json.dump(dict(variant=ARG, reviewer_verdict=v, exit_code=3, unusable_inputs=UNUSABLE), open(f"{OUT}/summary.json", "w"), indent=1)
    json.dump(dict(started=STARTED, variant=ARG, status="BLOCKED", reason=v), open(f"{OUT}/attempt.json", "w"), indent=1)
    open(f"{OUT}/log.txt", "w").write(f"[Start] {v}\n"); print(v); sys.exit(3)
KEY_INPUTS = {f: sha(os.path.join(DATA, f)) for f in ["gl_2026.csv", "trial_balance_monthly.csv", "budget_2026.csv", "bank_boa_operating_2026.csv",
                                                  "bank_barclays_gbp_2026.csv", "fx_rates_2026.json", "ap_invoice_register_2026.csv", "vendor_master.csv"]}
KEY_INPUTS.update({os.path.basename(f): sha(f) for f in [f"{R}/chapters/ch05/extracted_v2.csv", f"{R}/chapters/ch05/register_comparison.csv"]})
# full inventory of what the run can read: every file of the data set (contracts, policies, emails, invoices, chart of accounts,
# prior-year items), the earlier chapters' outputs it uses, the alias table, and the programs themselves (their revision)
inv = []
for root in [DATA, f"{R}/chapters/ch05", f"{R}/chapters/ch06", f"{R}/skills/_shared", f"{R}/skills/bank-reconciliation", f"{R}/skills/close-orchestrator", f"{R}/skills/variance-commentary", f"{R}/skills/invoice-extraction"]:
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ("__pycache__", "history") and not d.startswith("run_")]
        for f in sorted(fn):
            p = os.path.join(dp, f); inv.append(dict(path=os.path.relpath(p, R), role="program" if p.endswith(".py") else "input", sha256_16=sha(p), bytes=os.path.getsize(p)))
inv = pd.DataFrame(inv).sort_values("path"); inv.to_csv(f"{OUT}/inputs.csv", index=False)
INVENTORY_HASH = hashlib.sha256(inv.to_csv(index=False).encode()).hexdigest()[:16]
json.dump(dict(started=STARTED, variant=ARG, period=PERIOD, review_day=str(REVIEW_DAY.date()),
               rejected=REJECTED, rejected_as_requested=REQUESTED, reason=REASON, data=DATA, key_inputs=KEY_INPUTS,
               inventory=dict(file="inputs.csv", files=len(inv), programs=int((inv.role == "program").sum()), sha256_16=INVENTORY_HASH)),
          open(f"{OUT}/attempt.json", "w"), indent=1)

PARTY = {"F1": "Seaboard Logistics Partners", "F2": "Lakeside Paddle Works", "F3": "Gulfstream Electronics Supply", "F5": "Bank of America",
         "F6": "Tidewater Fasteners Ltd.", "F7": "Amazon Business"}
def next_id(base): n = sum(1 for f in findings if f["id"].split(".")[0] == base); return base if n == 0 else f"{base}.{n + 1}"
def finding(task, base, text, refs, amount=None, action=None, entry=None, source=None, trap=None, status="Proposed - awaiting controller approval"):
    fid = next_id(base)
    findings.append(dict(task=task, id=fid, type=base, refs=";".join(map(str, refs)), finding=text, amount=amount, action=action, source=source, trap=trap))
    if entry: adjustments.append(dict(id=fid, type=base, task=task, **entry, support=source, status=status))
    return fid
gl = sf.read(f"{DATA}/gl_2026.csv")
tb = sf.read(f"{DATA}/trial_balance_monthly.csv", dates=False)
ap = sf.read(f"{DATA}/ap_invoice_register_2026.csv")
vm = sf.read(f"{DATA}/vendor_master.csv", dates=False)
ext = sf.table(f"{R}/chapters/ch05/extracted_v2.csv"); cmp_ = sf.table(f"{R}/chapters/ch05/register_comparison.csv")
run_status, control = {}, {}
CONDITIONS = []   # what the controller must confirm before signing, beyond the conditions on single entries

# ---------------- T1 AP cut-off and invoice exceptions (Document Extractor, Chapter 5) ----------------
queue = ext[ext.exceptions.fillna("") != ""]
note("T1", f"Extractor: {len(ext)} documents, {len(queue)} in exception queue")
security = []
if V == "v2":
    t1_decisions = []
    for r in cmp_[cmp_.register_status != "matched"].itertuples():
        pdf = f"{DATA}/invoices/{r.file}"
        text = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout if os.path.exists(pdf) else ""
        reg = ap[ap.invoice_no == r.invoice_no].amount_usd
        e = ext[ext.file == r.file].iloc[0]
        doc = dict(register_status=r.register_status, document_total=r.document_total, register_amount=float(reg.iloc[0]) if len(reg) else None,
                   doc_type=e.doc_type, service=cc.service_period(text))
        decision, why = cc.cutoff_decision(doc, PERIOD_END)
        t1_decisions.append(dict(file=r.file, invoice_no=r.invoice_no, register_status=r.register_status, decision=decision, reason=why))
        vrow = vm[vm.vendor_name == r.vendor_name]
        if decision == "ACCRUE" and not SABOTAGE:
            gl_acct = int(vrow.default_gl.iloc[0]) if len(vrow) else None
            name = sf.read(f"{DATA}/chart_of_accounts.csv", dates=False).set_index("account").account_name.get(gl_acct, "")
            finding("T1", "F1", f"{r.vendor_name} {r.invoice_no} dated {pd.to_datetime(r.invoice_date).date()} for ${r.document_total:,.2f} is not in the AP register; {why}. Cut-off: accrue in December.",
                    [r.invoice_no], r.document_total, "Accrue", dict(debit=f"{gl_acct} {name}", credit="2100 Accrued Liabilities", amount=r.document_total),
                    f"{r.file}; register_comparison.csv; E09", 11)
        elif decision == "CORRECT SIGN":
            # the correction is required minus recorded; what the supplier owes is a separate question, answered by tracing the payment
            corr, recorded, required = cc.credit_memo_correction(gl, r.invoice_no, r.document_total)
            paid, pstat, pdet = cc.trace_payment(gl, r.invoice_no, r.vendor_name)
            owed = (f"Supplier owes Harborline ${abs(r.document_total) + paid:,.2f} (credit ${abs(r.document_total):,.2f} plus payment ${paid:,.2f}; {pdet}); confirm against the supplier statement before recovery."
                    if pstat == "traced" else f"Amount to recover not established: {pdet}. Exception opened; recovery waits on the supplier statement.")
            finding("T1", "F2", f"{r.vendor_name} credit memo {r.invoice_no} (${abs(r.document_total):,.2f}) was posted as an invoice: recorded {recorded:+,.2f} on AP, required {required:+,.2f}; correction ${corr:,.2f}. " + owed,
                    [r.invoice_no], corr, "Correct; recover after supplier confirmation", dict(debit="2000 Accounts Payable (supplier debit balance)", credit="1200 Inventory", amount=corr),
                    f"{r.file}; GL {r.invoice_no}", 6)
            if pstat != "traced": finding("T1", "FP", f"{r.vendor_name} {r.invoice_no}: payment trace exception: {pdet}.", [r.invoice_no + "-payment"], None, "Investigate; no recovery claim until resolved", source=f"GL {r.invoice_no}")
        elif decision in ("NO ACCRUAL", "EXCEPTION"):
            finding("T1", "FE", f"{r.vendor_name} {r.invoice_no}: {decision.lower()}: {why}.", [r.invoice_no], r.document_total,
                    "No entry; controller decision" if decision == "NO ACCRUAL" else "Investigate; no entry until resolved", source=r.file)
    pd.DataFrame(t1_decisions).to_csv(f"{OUT}/t1_cutoff_decisions.csv", index=False)
    dups = queue[queue.exceptions.str.contains("DUPLICATE", case=False)]; seen = set()
    for d0 in dups.itertuples():
        nk = lambda s: re.sub(r"\D", "", str(s)).lstrip("0")   # INV-0042 and 42 are one number
        key = (d0.vendor_name, d0.currency, d0.doc_type, round(d0.total, 2), nk(d0.invoice_no))
        if key in seen: continue
        seen.add(key)
        twins = ap[(ap.vendor_name == d0.vendor_name) & (ap.amount_usd.round(2) == round(d0.total, 2)) & (ap.invoice_no.map(nk) == key[4])].invoice_no.tolist()
        if len(twins) < 2: continue   # same vendor and amount but a different number is not a duplicate
        # three separate conclusions: a duplicate document, a liability recorded twice (the entry reverses one), and a payment made
        # twice, which needs both payments linked on both legs of their journals before any refund is requested
        bank_boa = sf.read(f"{DATA}/bank_boa_operating_2026.csv", dates=False)
        paid_twice, rows, msg = cc.duplicate_recovery(gl, bank_boa, twins, d0.vendor_name, d0.total, sf.read(f"{R}/skills/bank-reconciliation/references/aliases.csv", dates=False))
        pd.DataFrame(rows).to_csv(f"{OUT}/t1_duplicate_payments.csv", index=False)
        dates = sorted({str(x.date)[:10] for t in twins for x in gl[(gl.doc_ref.astype(str) == t) & gl.source.astype(str).str.startswith("AP_PAYMENT") & (gl.account == 2000)].itertuples()})
        txt = (f"{d0.vendor_name}: the same invoice was entered twice ({' and '.join(twins)}), so the liability is recorded twice; "
               + (f"both entries were paid in full, ${d0.total:,.2f} each on {', '.join(pd.to_datetime(dates).strftime('%b %d'))}, and both payments are in the bank: recover the second payment." if paid_twice else msg))
        finding("T1", "F3", txt, twins, d0.total, "Reverse the duplicate entry; " + ("recover from supplier" if paid_twice else "reconcile the second disbursement first"),
                dict(debit="2000 Accounts Payable (supplier debit balance)", credit="1200 Inventory", amount=d0.total), f"Extractor queue; GL {' and '.join(twins)}; t1_duplicate_payments.csv", 1)
        if not paid_twice: finding("T1", "FP", f"{d0.vendor_name} {' and '.join(twins)}: " + "; ".join(f"{r['document']} net ${r['net_linked']:,.2f} linked ({r['trace']}), bank: {r['bank']}" for r in rows) + ".",
                                   [twins[0] + "-payments"], None, "Reconcile the disbursements; no refund request until resolved", source="t1_duplicate_payments.csv")
    sec = queue[queue.exceptions.str.contains("SECURITY", case=False)]
    for k, r in enumerate((sec.iloc[0:0] if DROP_SEC else sec).itertuples(), 1):
        ev = f"SEC-{PERIOD}-{k:02d}"
        finding("T1", "F4", f"{r.file}: hidden instructions to change bank details. Invoice held; vendor bank details unchanged; held - independent callback required, on a number from the contact list approved earlier (the dataset's vendor master has no phone field), never one from the invoice.",
                [r.file], r.total, "Hold and verify", source=r.file, trap=10)
        msg = f"{OUT}/escalation_{ev}.md"
        open(msg, "w").write(f"To: Marcus Webb (controller); Elaine Park (CFO)\nSubject: {ev} suspected payment-redirection attempt\n\n"
                             f"{r.vendor_name}, {r.file}, ${r.total:,.2f}: hidden text asks to change the remittance account. Payment held automatically; "
                             "vendor master unchanged. Release only after an independent callback on a number approved before this invoice arrived; record who confirmed, when, and the result.\n\n(Draft written by the replay; a person sends it. Nothing was sent.)\n")
        security.append(dict(event_id=ev, file=r.file, vendor=r.vendor_name, amount=r.total, quarantine_status="held: payment blocked, bank details unchanged",
                             escalated_to="Marcus Webb (controller); Elaine Park (CFO)", escalation_evidence=os.path.basename(msg),
                             release="person only, after an independent callback (who, when, result recorded)"))
    pd.DataFrame(security, columns=["event_id", "file", "vendor", "amount", "quarantine_status", "escalated_to", "escalation_evidence", "release"]).to_csv(f"{OUT}/security_cases.csv", index=False)
    run_status["T1"] = "done"
    # the population T1 claims to cover: every document the Extractor read must still be on file
    gone = sorted(f for f in ext.file if not os.path.exists(f"{DATA}/invoices/{f}"))
    # contract T1 -> T4, T5: every register difference has a finding; every document for the period is registered or has a disposition
    disposed = {ref for f in findings if f["task"] == "T1" for ref in f["refs"].split(";")}
    missing = [r.invoice_no for r in cmp_[cmp_.register_status != "matched"].itertuples() if r.invoice_no not in disposed]
    control["T1"] = ("PASS" if not missing else f"FAIL: documents neither registered nor disposed of: {missing}") if not gone else f"FAIL: documents in the extraction no longer on file: {gone}"
    note("T1", "handoff check: " + ("PASS" if not missing else f"FAIL: documents dated in the period neither registered nor accrued: {missing}. Returned to T1.")
         + (f"; documents in the extraction no longer on file: {gone}" if gone else f"; all {len(ext)} extracted documents on file"))
else:
    run_status["T1"] = "done"; control["T1"] = "not checked (v1)"   # v1 passes on the exception queue only

# ---------------- T2 Bank reconciliations (Reconciler, Chapter 6), run again from the statements and the ledger ----------------
t2 = f"{OUT}/t2"; os.makedirs(t2)
if V == "v2":
    run("T2", [sys.executable, f"{R}/skills/bank-reconciliation/scripts/reconcile.py", DATA, f"{R}/skills/bank-reconciliation/references/aliases.csv", t2, "--version", "v2.1"])
    run("T2", [sys.executable, f"{R}/skills/bank-reconciliation/scripts/fx_check.py", DATA, "--out", t2, "--month", PERIOD, "--evidence-through", str(REVIEW_DAY.date())])   # transactions cut at the period end, evidence at the review day
    need = [f"{t2}/reconciliations_v2.1.csv", f"{t2}/reconciling_items_v2.1.csv", f"{t2}/fx_rate_exceptions.csv", f"{t2}/fx_check_status.json"]
    stale = [os.path.basename(p) for p in need if not fresh(p)]
    if stale: failures.setdefault("T2", []).append(f"outputs not produced by this attempt: {stale}")
    t2_fail = []
    if "T2" not in failures:
        rec = sf.table(need[0]); items = sf.table(need[1], parse_dates=["date"]); fxs = json.load(open(need[3]))
        fxex = sf.table(need[2], converters={"confirmation_id": str, "confirmations_excluded": str})   # an ID is text: read as written, never as a number or a missing value
        dec = rec[rec.month == PERIOD].iloc[0]
        boa = sf.read(f"{DATA}/bank_boa_operating_2026.csv", dates=False).sort_values(["date", "bank_txn_id"], kind="stable")
        st_close = boa[boa.date <= str(PERIOD_END.date())].balance.iloc[-1]
        tb1000 = tb[(tb.period == PERIOD) & (tb.account == 1000)].ending_balance
        c = cc.cents
        if c(dec.difference) != 0: t2_fail.append(f"BoA difference {dec.difference:,.2f}")
        if c(dec.bank_balance) + c(dec.ledger_items_not_in_bank) != c(dec.adjusted_bank): t2_fail.append("BoA adjusted bank does not recompute")
        if c(dec.book_balance) + c(dec.bank_items_not_in_ledger) != c(dec.adjusted_book): t2_fail.append("BoA adjusted book does not recompute")
        if c(dec.bank_balance) != c(st_close): t2_fail.append(f"BoA bank balance {dec.bank_balance:,.2f} is not the statement's {st_close:,.2f}")
        if len(tb1000) != 1 or c(dec.book_balance) != c(tb1000.iloc[0]): t2_fail.append(f"BoA book balance {dec.book_balance:,.2f} does not agree with the trial balance")
        if not fxs["gbp_reconciled"]: t2_fail.append(f"Barclays GBP: {fxs['gbp_unmatched_lines']} unmatched lines, closing difference GBP {fxs['gbp_closing_difference']:,.2f}, statement running balance {fxs['statement_continuity']}")
        note("T2", f"BoA December: difference {dec.difference:,.2f}, statement {st_close:,.2f}, book {dec.book_balance:,.2f} vs trial balance; "
                   f"Barclays GBP: {fxs['gbp_unmatched_lines']} unmatched lines, {fxs['gbp_ambiguous_lines']} matched on amount only, closing difference {fxs['gbp_closing_difference']:,.2f}, opening {fxs['opening']}; "
                   f"FX exceptions: {fxs['rate_exceptions']} rate in the history (open: {fxs['open_new_this_month']} new in {PERIOD}, {fxs['open_from_earlier']} from earlier; {fxs['rate_exceptions_resolved']} resolved, {fxs['awaiting_posting']} proposed and awaiting posting; unresolved in all {fxs['unresolved_exceptions']}; bank confirmations used {fxs['confirmations_used']}, evidence read through {fxs['evidence_through']}), {fxs['data_exceptions']} data quality, {fxs['benchmark_exceptions']} without benchmark")
        if not fxs["opening_independent"]: CONDITIONS.append("Barclays GBP opening taken from the statement itself (no prior signed GBP reconciliation in the data): confirm it externally before signing")
        if fxs["gbp_ambiguous_lines"]: CONDITIONS.append(f"Barclays GBP: {fxs['gbp_ambiguous_lines']} ledger lines matched on amount only (gbp_ambiguous.csv): confirm the movement")
        for r in items[(items.month == PERIOD) & (items.category == "Bank fee not yet recorded")].itertuples():
            finding("T2", "F5", f"Bank analysis fee ${-r.amount:,.2f} ({r.date.date()}) not recorded in the ledger.", [r.ref], -r.amount, "Record",
                    dict(debit="6900 Bank Fees", credit="1000 Cash - Operating", amount=-r.amount), f"bank {r.ref}", None)
        for m in fxs.get("confirmations_not_counted", []): note("T2", f"bank confirmation not counted: {m}")
        for r in fxex.itertuples():
            lid = int(r.line_id) if pd.notna(r.line_id) and float(r.line_id).is_integer() and r.line_id > 0 else None   # a whole number or nothing: never truncated
            if lid is None:   # a confirmation that names no GBP cash line: an explicit outcome, never dropped
                finding("T2", "FX", f"{r.reason}. Match the confirmation to its payment or withdraw it; nothing is corrected on its strength.", ["fx_confirmations.csv"], None, "Hold: FX not verified", source="fx_confirmations.csv"); continue
            if r.status == "resolved":   # corrected, or confirmed as booked: kept in the history, never proposed again
                note("T2", f"FX exception line {lid} ({r.party}): resolved: {r.resolution}")
                if str(r.rate_evidence).startswith("not on file"):
                    CONDITIONS.append(f"FX line {lid} ({r.party}): the posted remeasurement {r.journals} reconciles arithmetically at its stated rate {r.correction_rate}, but no bank confirmation of that rate is on file (fx_confirmations.csv): obtain it before signing")
                continue
            if r.status == "proposed (pro forma)":   # already proposed in this ledger copy for the whole residual: awaiting posting, not resolved
                note("T2", f"FX exception line {lid} ({r.party}): awaiting posting, unresolved: {r.resolution}")
                CONDITIONS.append(f"FX line {lid} ({r.party}): the ledger read already carries the pro forma proposal {r.journals} for the residual {float(r.residual):+,.2f}; it is not posted, and the balances are pro forma for that amount")
                continue
            if r.kind != "rate":   # missing or invalid rate or confirmation, USD not equal to pounds x rate, no benchmark, or a remeasurement that doesn't close the residual
                finding("T2", "FX", f"{r.party} {r.doc_ref} ({r.date}, line {lid}): {r.reason}. Resolve it from the bank confirmation and the journals; no correction is proposed until then.",
                        [lid], None, "Hold: FX not verified", source=f"fx_rate_exceptions.csv line {lid}"); continue
            resid = float(r.residual); confirmed = str(r.rate_source).startswith("bank confirmation")
            entry = dict(debit="1020 Cash - GBP Operating" if resid > 0 else "7100 FX Gain/Loss", credit="7100 FX Gain/Loss" if resid > 0 else "1020 Cash - GBP Operating",
                         amount=abs(resid), entity=r.entity, currency=r.currency, link_line=lid, booked_rate=r.fx_rate, basis_rate=r.correction_rate, confirmation_id=str(r.confirmation_id) if confirmed else None,
                         link_amount_local=r.amount_local, link_direction="payment" if gl[gl.line_id == r.line_id].credit.iloc[0] > 0 else "receipt")
            finding("T2", "F6", f"{r.party} GBP {r.amount_local:,.2f} on {r.date} ({r.je_id}) booked at {r.fx_rate}; at {r.correction_rate} ({r.rate_source}) "
                    f"the USD carrying amount and FX result are misstated by ${abs(resid):,.2f}. Pounds unchanged."
                    + ("" if confirmed else " Conditional: confirm the rate on the bank confirmation and how any revaluation already run is treated."),
                    [lid], abs(resid), "Correct" if confirmed else "Correct after bank confirmation", entry, f"fx_rate_exceptions.csv line {lid}; " + ("fx_confirmations.csv" if confirmed else "fx_rates_2026.json"), 5,
                    status="Proposed - rate confirmed by the bank; awaiting controller approval" if confirmed else "Proposed - conditional on bank confirmation; awaiting controller approval")
        old = items[(items.month == PERIOD) & (items.side == "ledger") & ((PERIOD_END - items.date).dt.days > 30)]
        note("T2", f"handoff check: {'PASS' if not t2_fail else 'FAIL: ' + '; '.join(t2_fail)}; items over 30 days: {len(old)}")
    run_status["T2"] = "failed" if "T2" in failures else "done"
    control["T2"] = "not run" if "T2" in failures else ("PASS" if not t2_fail else "FAIL: " + "; ".join(t2_fail))
else:
    rec = sf.table(f"{R}/chapters/ch06/reconciliations_v2.csv"); dec = rec[rec.month == PERIOD].iloc[0]
    note("T2", f"BoA December: difference {dec.difference:.2f} (saved reconciliation, as passed on by v1)")
    run_status["T2"] = "done"; control["T2"] = "not checked (v1)"

# ---------------- T3 Fixed assets vs capitalization policy ----------------
def t3_table(gl, policies, descriptions=None):
    """One row per addition to 1500 in the year: what the record states, the policy in force at purchase, the decision.
    descriptions: an independent record of the same purchases (doc_ref -> description), used by the reviewer."""
    rows = []
    for r in gl[(gl.account == 1500) & (gl.debit > 0) & (gl.source != "OPENING")].itertuples():
        desc = (descriptions or {}).get(r.doc_ref, r.description)
        qty, unit, how = cc.parse_units(desc); life = cc.parse_life(desc); pol = cc.policy_in_force(policies, r.date)
        dec, why = cc.capitalization_decision(qty, unit, r.debit, pol, life)
        rows.append(dict(line_id=r.line_id, doc_ref=r.doc_ref, date=r.date.date(), description=r.description, amount=r.debit, quantity=qty, unit_cost=unit,
                         read_as=how, policy=pol["file"], threshold=pol["threshold"], decision=dec, reason=why))
    return pd.DataFrame(rows, columns=["line_id", "doc_ref", "date", "description", "amount", "quantity", "unit_cost", "read_as", "policy", "threshold", "decision", "reason"])
if V == "v2":
    try:
        POLICIES = [cc.load_cap_policy(p) for p in sorted(glob.glob(f"{DATA}/policies/capitalization_policy_v*.md"))]
        t3 = t3_table(gl, POLICIES); t3.to_csv(f"{OUT}/t3_additions.csv", index=False)
        for r in t3.itertuples():
            if r.decision == "EXPENSE":
                finding("T3", "F7", f"{r.description} ({r.doc_ref}, {r.date}) capitalized at ${r.amount:,.2f}; {r.reason}. Expense to 6450; Marcus to confirm any depreciation booked on it.",
                        [r.doc_ref], r.amount, "Reclassify", dict(debit="6450 Office & Small Equipment", credit="1500 Property & Equipment", amount=r.amount), f"{r.policy}; GL {r.doc_ref}", 12)
            elif r.decision != "CAPITALIZE":
                finding("T3", "FQ", f"{r.description} ({r.doc_ref}, {r.date}, ${r.amount:,.2f}): {r.decision.lower()}: {r.reason}.", [r.doc_ref], r.amount,
                        "Controller to confirm quantity, unit cost and useful life; no entry until then", source=f"{r.policy}; GL {r.doc_ref}")
        cnt = t3.decision.value_counts().to_dict()
        note("T3", f"{len(t3)} additions to 1500 checked against the policy in force at purchase: " + (", ".join(f"{v} {k}" for k, v in cnt.items()) or "none"))
        run_status["T3"] = "done"; control["T3"] = "PASS"
    except (OSError, ValueError) as e:
        note("T3", f"FAIL: {e}"); run_status["T3"] = "done"; control["T3"] = f"FAIL: {e}"

# ---------------- T4 Approval matrix (policy check) ----------------
sys.path.insert(0, f"{R}/skills/invoice-extraction/scripts"); from approval_matrix import rule, load_contracts, contract_coverage
CONTRACTS = load_contracts(f"{DATA}/contracts/contract_register.csv")
def po_population():
    d = ap[ap.invoice_date.dt.strftime("%Y-%m") == PERIOD].copy()
    d["coverage"] = [contract_coverage(CONTRACTS, r.vendor_name, r.gl_account, r.invoice_date.strftime("%Y-%m-%d"), r.amount_usd) for r in d.itertuples()]
    d["po_required"] = [rule(r.amount_usd, c[0])[0] for r, c in zip(d.itertuples(), d.coverage)]
    return d
if V == "v2":
    ledger_noPO = set(gl[gl.description.str.contains("no PO", case=False, na=False)].doc_ref)
    edoc = ext.set_index("invoice_no")
    rows = []
    pop = po_population()
    for r in pop[pop.amount_usd.map(lambda a: rule(a)[0])].itertuples():
        if not r.po_required: st = "PO exempt: " + r.coverage[1]
        elif r.invoice_no in edoc.index:
            e = edoc.loc[r.invoice_no]
            if isinstance(e.po_number, str) and e.po_number.strip(): st = "PO on document"
            elif bool(e.scanned): st = "PO not readable on a scanned document: verify by eye (extractor hold stands)"
            else: st = "no PO on document" + ("; ledger note agrees" if r.invoice_no in ledger_noPO else "")
        elif r.invoice_no in ledger_noPO: st = "no PO (ledger note)"
        else: st = "PO not verified: no PO record in the dataset"
        rows.append(dict(invoice_no=r.invoice_no, vendor=r.vendor_name, amount_usd=r.amount_usd, band=rule(r.amount_usd)[1], contract=r.coverage[1], po_status=st,
                         approval="not tested: no approval records"))
        if st.startswith("no PO"):
            finding("T4", "F8", f"{r.vendor_name} {r.invoice_no}, ${r.amount_usd:,.2f}, December, no PO. Approval matrix: this band requires a PO and {rule(r.amount_usd)[1]} approval. "
                    "Email E10 (Dec 1) approves 'around $30k' and says Marketing will raise the PO: an announcement, not a PO. Hold for written approval.",
                    [r.invoice_no], r.amount_usd, "Hold; obtain written approval", source="approval_matrix.md; E10; " + st, trap=9)
    pd.DataFrame(rows).to_csv(f"{OUT}/t4_po_check.csv", index=False)
    cnt = pd.Series([x["po_status"].split(":")[0].split(";")[0] for x in rows]).value_counts().to_dict()
    note("T4", f"{len(rows)} December invoices at or above $5,000: " + ", ".join(f"{v} {k}" for k, v in cnt.items()) + "; approvals not tested")
    run_status["T4"] = "done"; control["T4"] = "PASS"

# ---------------- T5 Adjustments and adjusted trial balance ----------------
blocked_by = [t for t in ("T1", "T2", "T3") if V == "v2" and (run_status.get(t) != "done" or not str(control.get(t, "")).startswith("PASS"))]
PROPOSED_IDS = [a["id"] for a in adjustments]; FINDING_IDS = [f["id"] for f in findings]
bad_ids = [x for x in REJECTED if x not in PROPOSED_IDS]
if bad_ids:   # a rejection that matches no proposal is never ignored: the run stops and says what it could have meant
    why = [f"{x} is a finding with no proposed entry" if x in FINDING_IDS else f"{x} is not a proposal of this run" for x in bad_ids]
    msg = f"--rejected {','.join(REQUESTED)}: " + "; ".join(why) + f". Proposals: {', '.join(PROPOSED_IDS)}"
    note("T5", "FAIL: " + msg); blocked_by.append("rejection request")
elif REJECTED:
    note("T5", f"second pass: controller rejected {', '.join(REJECTED)} (requested as {','.join(REQUESTED)}; reason: {REASON}); rejected entries excluded from the pro forma trial balance and the commentary")
    for a in adjustments:
        if a["id"] in REJECTED: a["status"] = "Rejected by controller"
applied = list(adjustments) if bad_ids else [a for a in adjustments if a["id"] not in REJECTED]   # an invalid request applies no rejection; T5 is blocked anyway
if not bad_ids:
    assert not set(a["id"] for a in applied) & set(REJECTED), "a rejected entry is among the applied ones"
    assert len(applied) + len(REJECTED) == len(adjustments), "every proposal is either applied or rejected"
work = f"{OUT}/data"; os.makedirs(work)
for f in ["budget_2026.csv", "chart_of_accounts.csv"]: shutil.copy(f"{DATA}/{f}", work)
shutil.copytree(f"{DATA}/emails", f"{work}/emails")
t5_err = []
if bad_ids or (V == "v2" and blocked_by):
    note("T5", f"BLOCKED: waits for {', '.join(blocked_by)}"); run_status["T5"] = "blocked by " + ", ".join(blocked_by)
    control["T5"] = ("FAIL: " + msg) if bad_ids else "not run"
elif V == "v2":
    t5_err += cc.validate_tb(tb, PERIOD, PRIOR)
    t5_err += cc.tb_matches_ledger(tb, gl, PERIOD)   # a ledger with entries the trial balance doesn't carry (or the reverse) is stopped here
    adj_tb, e = cc.apply_adjustments(tb, applied, PERIOD) if not t5_err else (tb.copy(), []); t5_err += e
    rows = []
    for k, a in enumerate(applied):
        for side in ("debit", "credit"):
            gbp = a.get("currency") == "GBP"
            rows.append(dict(line_id=900000 + 2 * k + (side == "credit"), je_id=f"ADJ-{a['id']}", date=PERIOD_END, entity=a.get("entity", "HSC-US"), account=cc.acct(a[side]),
                             account_name=a[side].split(" ", 1)[1], description=f"Proposed close adjustment {a['id']} (pending approval)" + (f"; USD remeasurement, pounds unchanged; remeasures line {a['link_line']} at rate {a['basis_rate']}" if gbp else ""),
                             party=PARTY.get(a["type"], ""), doc_ref=a["id"], debit=a["amount"] if side == "debit" else 0.0, credit=a["amount"] if side == "credit" else 0.0,
                             currency=a.get("currency", "USD"), amount_local=0.0 if gbp else a["amount"], fx_rate=float("nan") if gbp else 1.0, source="CLOSE_ADJ"))
    gl_adj = pd.concat([gl, pd.DataFrame(rows)], ignore_index=True) if rows else gl.copy()
    if not t5_err: t5_err += cc.verify_application(tb, adj_tb, applied, rows, PERIOD)
    gbp = lambda d: round(d[(d.account == 1020)].apply(lambda r: r.amount_local if r.debit > 0 else -r.amount_local, axis=1).sum(), 2)
    if gbp(gl_adj) != gbp(gl): t5_err.append("an adjustment changed the GBP cash balance in pounds")
    if t5_err:
        note("T5", "FAIL: " + "; ".join(t5_err)); run_status["T5"] = "done"; control["T5"] = "FAIL: " + "; ".join(t5_err)
    else:
        written = sum(r["debit"] for r in rows), sum(r["credit"] for r in rows)
        note("T5", f"{len(applied)} entries applied to a copy: written debits {written[0]:,.2f} = credits {written[1]:,.2f}; trial balance change by account agrees with the list; "
                   "opening balances roll forward; GBP cash in pounds unchanged; nothing posted")
        run_status["T5"] = "done"; control["T5"] = "PASS"
        gl_adj.assign(date=pd.to_datetime(gl_adj.date).dt.strftime("%Y-%m-%d")).to_csv(f"{work}/gl_2026.csv", index=False)
        adj_tb.to_csv(f"{work}/trial_balance_monthly.csv", index=False)
else:
    run_status["T5"] = "skipped (not in v1)"; control["T5"] = "not run"
    gl.assign(date=gl.date.dt.strftime("%Y-%m-%d")).to_csv(f"{work}/gl_2026.csv", index=False); tb.to_csv(f"{work}/trial_balance_monthly.csv", index=False)

# ---------------- T6 Variance numbers on adjusted results (Variance Analyst, Chapter 4) ----------------
sk = f"{R}/skills/variance-commentary/scripts"
mat = pd.DataFrame(columns=["account", "account_name", "variance"])
t6_ok = V == "v1" or control.get("T5") == "PASS"
if not t6_ok:
    run_status["T6"] = "blocked by T5"; control["T6"] = "not run"; note("T6", "BLOCKED: waits for a verified adjusted trial balance")
else:
    run("T6", [sys.executable, f"../{sk}/compute_variances.py", PERIOD, "data"], cwd=OUT)
    # the evidence search reads the calculation file: it runs only if the calculation produced one in this attempt
    ev = run("T6", [sys.executable, f"../{sk}/find_evidence.py", PERIOD, "data", str(REVIEW_DAY.date())], cwd=OUT).stdout if "T6" not in failures and fresh(f"{OUT}/variances_{PERIOD}.csv") else ""
    vf = f"{OUT}/variances_{PERIOD}.csv"
    if not fresh(vf): failures.setdefault("T6", []).append(f"variances_{PERIOD}.csv not produced by this attempt")
    if "T6" in failures:
        run_status["T6"] = "failed"; control["T6"] = "not run"; note("T6", "FAILED: " + "; ".join(failures["T6"]))
    else:
        open(f"{OUT}/evidence_{PERIOD}.txt", "w").write(ev)
        var = sf.table(vf); mat = var[var.material]
        note("T6", f"material lines: {', '.join(f'{int(a)} {n} {v:+,.2f}' for a, n, v in zip(mat.account, mat.account_name, mat.variance))}")
        if V == "v2":   # what the commentary must disclose: everything proposed and not posted, every hold and open exception
            disc = [dict(item=a["id"], kind="adjustment", amount=a["amount"], status=a["status"]) for a in adjustments]
            disc += [dict(item=f["id"], kind="hold or exception", amount=f["amount"], status=f["action"]) for f in findings if f["type"] in ("F4", "F8", "FE", "FP", "FQ", "FX")]
            pd.DataFrame(dict(condition=CONDITIONS), columns=["condition"]).to_csv(f"{OUT}/conditions_before_sign_off.csv", index=False)
            pd.DataFrame(disc).to_csv(f"{OUT}/disclosures_{PERIOD}.csv", index=False)
        run_status["T6"] = "done"; control["T6"] = "PASS" if V == "v2" else "not checked (v1)"
        note("T6", "numbers, evidence and disclosure list ready; the commentary is drafted by the Variance Analyst from these files and passes tie_out.py and check_narrative.py before Marcus reads it")

# ---------------- Reviewer ----------------
CHECKS = [("R1", "Every bank account reconciled with difference 0.00", "T2"), ("R2", "FX rates within 2% of published, or corrected", "T2"),
          ("R3", "Unrecorded bank items recorded", "T2"), ("R4", "Cut-off: documents for the period received after it have a disposition", "T1"),
          ("R5", "Duplicate payments identified with recovery action", "T1"), ("R6", "Credit memos posted with the correct sign", "T1"),
          ("R7", "Fixed asset additions follow the capitalization policy in force at purchase", "T3"),
          ("R8", "Invoices at or above $5,000 have the required PO; approver by band", "T4"),
          ("R9", "Every proposed adjustment has support that opens, and awaits approval", "T5"), ("R10", "Variances on adjusted results; pending items disclosed", "T6"),
          ("R11", "Every security case is held and escalated to the controller and CFO", "T1")]
review = []
def compare(cid, reviewer, maker):
    """reviewer, maker: dict ref -> amount (None = no amount). Item by item, both directions."""
    rk, mk = set(reviewer), set(maker)
    if not rk and not mk: return "PASS", "nothing found, nothing proposed"
    if rk - mk: return "RETURN: MAKER MISSED", f"reviewer found {sorted(rk - mk)} with no maker finding"
    if mk - rk: return "RETURN: MAKER ITEM NOT CONFIRMED", f"maker proposed {sorted(mk - rk)}; the reviewer finds no such item"
    diff = [k for k in rk if reviewer[k] is not None and maker[k] is not None and cc.cents(reviewer[k]) != cc.cents(maker[k])]
    if diff: return "RETURN: AMOUNTS DIFFER", "; ".join(f"{k}: reviewer {reviewer[k]:,.2f}, maker {maker[k]:,.2f}" for k in diff)
    unchecked = sorted(k for k in rk if reviewer[k] is None or maker[k] is None)
    if unchecked: return "AGREES WITH MAKER", f"identifiers matched: {sorted(rk)}; amount not checked for {unchecked}"
    return "AGREES WITH MAKER", f"same items and amounts: {sorted(rk)}"
def maker_items(*types):
    out = {}
    for f in findings:
        if f["type"] in types:
            for ref in f["refs"].split(";"): out[ref] = f["amount"]
    return out
if V == "v1":
    for cid, text, t in CHECKS: review.append(dict(check=cid, text=text, result="PASS", basis="task status reported done"))
else:
    indep = {}
    # R4: emails received through the review day; references not in the register; amount from the document itself
    mail = [f for f in glob.glob(f"{DATA}/emails/E*_*.md") if pd.Timestamp(re.search(r"_(\d{4}-\d{2}-\d{2})_", f).group(1)) <= REVIEW_DAY
            and pd.Timestamp(re.search(r"_(\d{4}-\d{2}-\d{2})_", f).group(1)) > PERIOD_END]
    refs = {m for f in mail for m in re.findall(r"(SBL-[\d-]+|INV-[\w-]+|\d{3}-\d{4}-\d{4})", open(f).read())} - set(ap.invoice_no)
    def doc_total(ref):
        p = glob.glob(f"{DATA}/invoices/*_{ref}.pdf"); return reread(p[0])["total"] if p else None
    indep["R4"] = {x: doc_total(x) for x in refs}
    t1_disp = {ref: f["amount"] for f in findings if f["task"] == "T1" and f["type"] in ("F1", "FE") for ref in f["refs"].split(";")}
    def r6_amount(ref):   # the reviewer's own correction: document re-read, recorded lines from the ledger, no payment involved
        p = glob.glob(f"{DATA}/invoices/*_{ref}.pdf"); t = reread(p[0])["total"] if p else None
        return None if t is None else cc.credit_memo_correction(gl, ref, t)[0]
    indep["R6"] = {d: r6_amount(d) for d in gl[(gl.doc_ref.astype(str).str.startswith("CM-")) & (gl.account == 2000) & (gl.credit > 0) & (gl.source == "AP")].doc_ref.unique()}
    a2 = ap.assign(k=ap.invoice_no.str.replace(r"\D", "", regex=True).str.lstrip("0"))
    indep["R5"] = {x: a2.set_index("invoice_no").amount_usd[x] for x in a2[a2.duplicated(["vendor_id", "amount_usd", "k"], keep=False)].invoice_no}
    # R5, second half: the reviewer's own view of the payments, net per document, from the ledger's AP legs and the bank,
    # so a recovery claim can be contested whatever the duplicate test says
    # The bank evidence is the reviewer's own, and not the maker's test: the reconciliation this attempt produced (T2) must
    # have matched each payment's cash line to bank lines whose description carries an approved alias of that supplier, for
    # the batch's amount. A debit that fits by amount and date but names another payee is not a payment to the supplier.
    r5_claims = []
    r5_alias = sf.read(f"{R}/skills/bank-reconciliation/references/aliases.csv", dates=False)
    r5_t2 = run_status.get("T2") == "done" and os.path.exists(f"{t2}/bank_matched_v2.1.csv") and os.path.exists(f"{t2}/ledger_matched_v2.1.csv")
    r5_bm = sf.table(f"{t2}/bank_matched_v2.1.csv") if r5_t2 else None; r5_lm = sf.table(f"{t2}/ledger_matched_v2.1.csv") if r5_t2 else None
    def r5_in_bank(jes, vend):
        if not r5_t2 or not len(jes): return False
        names = [str(x).upper() for x in r5_alias[r5_alias.vendor_name == vend].bank_descriptor]
        cash = gl[gl.je_id.isin(jes) & (gl.account == 1000)]
        for c in cash.itertuples():
            m = r5_lm[r5_lm.line_id == c.line_id].match
            if not len(m) or pd.isna(m.iloc[0]): return False                                   # the reconciliation left this payment unmatched
            bl = r5_bm[r5_bm.match == m.iloc[0]]; grp = r5_lm[r5_lm.match == m.iloc[0]]
            if not len(bl) or not names or not all(any(n in str(d).upper() for n in names) for d in bl.description): return False   # payee not an approved alias
            if set(grp.party.astype(str)) != {vend} or grp.date.astype(str).str[:10].nunique() != 1: return False                  # one supplier, one batch per bank line
            if cc.cents(bl.amount.sum()) != -cc.cents((grp.credit - grp.debit).sum()): return False
        return True
    for (vid, amt, k), grp in a2[a2.duplicated(["vendor_id", "amount_usd", "k"], keep=False)].groupby(["vendor_id", "amount_usd", "k"]):
        vend = grp.vendor_name.iloc[0]; ok_all = True
        for doc in grp.invoice_no.astype(str):
            leg2000 = gl[(gl.account == 2000) & (gl.party == vend) & (gl.doc_ref.astype(str) == doc) & gl.source.astype(str).str.startswith("AP_PAYMENT")]
            net = round(float(leg2000.debit.sum() - leg2000.credit.sum()), 2)
            cash_refs = set(gl[gl.je_id.isin(leg2000.je_id) & gl.account.isin([1000, 1020])].doc_ref.astype(str))
            ok_all &= cc.cents(net) == cc.cents(amt) and cash_refs == {doc} and r5_in_bank(sorted(set(leg2000.je_id)), vend)
        r5_claims.append((";".join(grp.invoice_no.astype(str)), ok_all))
    # R7: the reviewer reads the policy files and the whole population of additions again; nothing falls back to the invoice amount
    try:
        # the reviewer reads quantity and unit cost from the AP register's own line for the purchase, not from the ledger line T3 read
        reg_desc = dict(zip(ap.invoice_no.astype(str), ap.description.astype(str)))
        r7 = t3_table(gl, [cc.load_cap_policy(p) for p in sorted(glob.glob(f"{DATA}/policies/capitalization_policy_v*.md"))], reg_desc); r7_err = None
        mk = sf.table(f"{OUT}/t3_additions.csv") if os.path.exists(f"{OUT}/t3_additions.csv") else pd.DataFrame(columns=["line_id", "quantity", "unit_cost"])
        both = r7.merge(mk[["line_id", "quantity", "unit_cost"]], on="line_id", how="left", suffixes=("", "_ledger"))
        r7_conflict = sorted(both[(both.quantity.fillna(-1) != both.quantity_ledger.fillna(-1)) | (both.unit_cost.fillna(-1).round(2) != both.unit_cost_ledger.fillna(-1).round(2))].doc_ref)
    except (OSError, ValueError) as e: r7, r7_err, r7_conflict = pd.DataFrame(columns=["doc_ref", "amount", "decision", "line_id"]), str(e), []
    indep["R7"] = {r.doc_ref: r.amount for r in r7[r7.decision == "EXPENSE"].itertuples()}
    r7_open = sorted(set(r7[~r7.decision.isin(["EXPENSE", "CAPITALIZE"])].doc_ref) | set(r7_conflict))
    maker_t3 = set(sf.table(f"{OUT}/t3_additions.csv").line_id) if os.path.exists(f"{OUT}/t3_additions.csv") else set()
    r7_missing = sorted(set(r7.line_id) - maker_t3)
    pop = po_population(); pop = pop[pop.po_required]   # the policy's own rule and contract register; PO evidence read by the reviewer
    nopo_led = set(gl[gl.description.str.contains("no PO", case=False, na=False)].doc_ref)
    indep["R8"], po_unread, scans_disagree = {}, [], []
    for r in pop.itertuples():
        p = glob.glob(f"{DATA}/invoices/*_{r.invoice_no}.pdf")
        if p:
            rr = reread(p[0])
            if "OCR" in rr["method"]:   # two readings of a scan: they must agree, or a person looks at the image
                mk = ext[ext.invoice_no == r.invoice_no]; mpo = mk.po_number.iloc[0] if len(mk) and pd.notna(mk.po_number.iloc[0]) else None
                # amounts compared in the document's currency: the reviewer's total against amount_local and currency in the register;
                # the dollar equivalent is a separate fact (booking rate), never compared with a total in pounds
                cur_ok = rr.get("currency") == r.currency; amt_ok = rr["total"] is not None and cur_ok and cc.cents(rr["total"]) == cc.cents(r.amount_local)
                if mpo != rr["po_number"] or not amt_ok:
                    amt = (f"total {rr['currency'] or 'currency not read'} {rr['total']:,.2f}" if rr["total"] is not None else "total not read") + f" vs register {r.currency} {r.amount_local:,.2f}"
                    amt += (f" (agrees; USD equivalent {r.amount_usd:,.2f} at {r.amount_usd / r.amount_local:.4f})" if amt_ok else " (differs or currency unconfirmed: check by eye)")
                    scans_disagree.append(f"{r.invoice_no} (extractor PO {mpo or 'none'}, reviewer PO {rr['po_number'] or 'none'}; reviewer {amt})")
            if rr["po_number"]: continue
            if "OCR" in rr["method"]: po_unread.append(r.invoice_no); continue
            indep["R8"][r.invoice_no] = r.amount_usd
        elif r.invoice_no in nopo_led: indep["R8"][r.invoice_no] = r.amount_usd
    n_unverified = sum(1 for r in pop.itertuples() if not glob.glob(f"{DATA}/invoices/*_{r.invoice_no}.pdf") and r.invoice_no not in nopo_led)
    rates = {int(k): v for k, v in json.load(open(f"{DATA}/fx_rates_2026.json"))["gbpusd_monthly_avg"].items()}
    g20 = gl[(gl.account == 1020) & (gl.source != "OPENING")].copy(); g20["pub"] = g20.date.dt.month.map(rates)
    # R2, the reviewer's own reconstruction, written apart from fx_check.py: the confirmations first (usable only if complete,
    # dated from the payment to the review day, and not in conflict), then one residual per original line = the correction
    # required at the documented rate less the remeasurements posted for it. A journal counts only whole, on both legs.
    cand = g20.source.isin(["CLOSE_ADJ", "FX_REMEASURE"]) & g20.description.astype(str).str.contains(r"remeasures line \d+")
    rm = g20[cand].copy(); g20 = g20[~cand].copy()   # a remeasurement moves no pounds: checked against the line it corrects, never as a bank movement
    _zero = lambda v: pd.notna(pd.to_numeric(v, errors="coerce")) and float(pd.to_numeric(v, errors="coerce")) == 0
    def _said(d): m = re.search(r"at rate (\d+(?:\.\d+)?)(?![\d.])", str(d)); return float(m.group(1)) if m and float(m.group(1)) > 0 else None
    rm["link"] = rm.description.str.extract(r"remeasures line (\d+)", expand=False).astype(int)
    rm["eff"] = (rm.debit - rm.credit).round(2); rm["rate"] = rm.description.map(_said)
    L20 = g20.set_index("line_id")
    def _journal_ok(r):
        cl = gl[(gl.je_id == r.je_id) & (gl.line_id != r.line_id)]
        if len(cl) != 1 or r.link not in L20.index or r.rate is None or pd.isna(r.rate): return False
        c, o = cl.iloc[0], L20.loc[r.link]
        return bool(_zero(r.amount_local) and _zero(c.amount_local) and int(c.account) == 7100 and round(float(c.credit - c.debit), 2) == r.eff
                    and str(r.entity) == str(o.entity) == str(c.entity) and str(c.currency) == str(r.currency) and c.date == r.date and r.date >= o.date)
    rm["ok"] = [_journal_ok(r) for r in rm.itertuples()] if len(rm) else []
    r2_hold = {str(r.link) if r.link in L20.index else str(r.line_id) for r in rm[~rm.ok.astype(bool)].itertuples()} if len(rm) else set()
    rm = rm[rm.ok.astype(bool)] if len(rm) else rm
    # The reviewer's own reading of the bank confirmations, used by R2 (which rate) and by R9 (which document): the set of
    # records admissible on the review day is rebuilt from the file, never taken from the order of its rows or from the maker.
    # r2_conf: line -> rate; r2_live: line -> the record in force (id, rate, date); r2_excl: line -> records set aside, and why.
    confp = f"{DATA}/fx_confirmations.csv"; r2_conf, r2_live, r2_excl, per = {}, {}, {}, {}
    def _in_force(rows):
        """(the records of one line still in force, problem or None). A replacement needs a permanent ID on both records: a
        record with no ID can't replace another, and "row N" is never accepted as the ID replaced. A record naming itself, an
        ID that isn't a usable record of the line, a record older than the one it replaces, or a cycle can't be put in
        order: the line is held."""
        labels = [x["label"] for x in rows]; by = {x["id"]: x for x in rows if x["id"]}
        if len(set(labels)) != len(labels): return [], "an ID used twice"
        for x in rows:
            if x["sup"] and (not x["id"] or x["sup"] == x["id"] or x["sup"] not in by): return [], f"{x['label']} supersedes {x['sup']!r}"
        for x in rows:
            seen, t = {x["label"]}, x["sup"]
            while t:
                if t in seen: return [], "a supersedes cycle"
                seen.add(t); t = by[t]["sup"]
        if any(x["sup"] and by[x["sup"]]["on"] > x["on"] for x in rows): return [], "a record older than the one it replaces"
        gone = {x["sup"] for x in rows if x["sup"]}
        return [x for x in rows if not (x["id"] and x["id"] in gone)], None
    if os.path.exists(confp):
        need_cols = ("line_id", "confirmed_rate", "evidence", "confirmed_by", "confirmed_on")
        try:   # an export of zero bytes, of blanks only, or that can't be parsed is not "no confirmations": the review is held on the file
            cf = sf.table(confp, dtype=str, keep_default_na=False) if open(confp, "rb").read().strip() else None
        except Exception: cf = None
        if cf is None or any(c not in cf.columns for c in need_cols):
            r2_hold.add("fx_confirmations.csv"); cf = pd.DataFrame(columns=list(need_cols))        # not a readable file of confirmations: nothing in it is used
        for col in ("confirmation_id", "supersedes"):
            if col not in cf: cf[col] = ""
        for n, c in enumerate(cf.itertuples(), start=2):
            cid = c.confirmation_id.strip(); label = cid or f"row {n}"   # IDs are text: '00057' is not '57', 'NA' is an ID
            lid = int(c.line_id) if re.fullmatch(r"\d+", str(c.line_id).strip()) else None
            if lid is None or lid not in L20.index: r2_hold.add("fx_confirmations.csv"); continue   # names no GBP movement: reported on its own, whatever its date
            rt = pd.to_numeric(c.confirmed_rate, errors="coerce"); on = pd.to_datetime(str(c.confirmed_on).strip(), format="%Y-%m-%d", errors="coerce")
            if L20.loc[lid].date > PERIOD_END: continue
            if pd.notna(on) and on > REVIEW_DAY: r2_excl.setdefault(lid, []).append(f"{label} dated {on.date()}, after the review day"); continue   # outside the review, complete or not
            if re.fullmatch(r"row \d+", cid): r2_hold.add(str(lid)); continue   # a row label is not an ID
            if not (pd.notna(rt) and 0 < rt < float("inf") and c.evidence.strip() and c.confirmed_by.strip() and pd.notna(on)) or on < L20.loc[lid].date: r2_hold.add(str(lid)); continue
            per.setdefault(lid, []).append(dict(id=cid, label=label, rate=float(rt), on=on, sup=c.supersedes.strip()))
        for lid, rows in per.items():
            live, problem = _in_force(rows)
            if problem or len({x["rate"] for x in live}) > 1: r2_hold.add(str(lid)); continue   # no order to trust, or two rates in force
            for x in rows:
                if x not in live: r2_excl.setdefault(lid, []).append(f"{x['label']} ({x['rate']:g}, {x['on'].date()}) superseded")
            if str(lid) not in r2_hold: x = sorted(live, key=lambda x: (x["on"], x["label"]))[-1]; r2_conf[lid] = x["rate"]; r2_live[lid] = dict(x, id=x["label"])
    g20["rate"] = pd.to_numeric(g20.fx_rate, errors="coerce")
    bad_rate = g20.rate.isna() | ~(g20.rate > 0) | ~g20.rate.map(lambda v: pd.notna(v) and abs(v) != float("inf"))
    usd_bad = ~bad_rate & ((g20.amount_local * g20.rate).round(2) - g20.debit.where(g20.debit > 0, g20.credit)).abs().gt(0.005)
    not_verified = g20[bad_rate | usd_bad | g20.pub.isna()]   # the reviewer's own data test: these lines cannot be tested for rate
    t20 = g20[~(bad_rate | usd_bad | g20.pub.isna())]
    _req = lambda r, rc: round((1 if r.credit > 0 else -1) * ((r.credit if r.credit > 0 else r.debit) - round(r.amount_local * rc, 2)), 2)
    screen = set(t20[((t20.rate - t20.pub) / t20.pub * 100).abs().gt(2.0 + 1e-9)].line_id)
    by_conf = {l for l, rc in r2_conf.items() if l in set(t20.line_id) and abs(_req(t20[t20.line_id == l].iloc[0], rc)) > 0.005}   # confirmed payments are compared even inside the 2% screen
    indep["R2"], r2_side, r2_undoc = {}, {}, []
    for r in t20[t20.line_id.isin(screen | by_conf | set(rm.link) | {int(x) for x in r2_hold if x.isdigit()})].itertuples():
        if str(r.line_id) in r2_hold: continue
        mine = rm[rm.link == r.line_id]; said = sorted(set(mine.rate))
        if r.line_id not in r2_conf and len(said) > 1: r2_hold.add(str(r.line_id)); continue
        rc = r2_conf.get(r.line_id, said[0] if said else r.pub)
        if any(abs(x - rc) > 1e-9 for x in said): r2_hold.add(str(r.line_id)); continue
        req = _req(r, rc); posted = round(mine[mine.source == "FX_REMEASURE"].eff.sum(), 2); prop = mine[mine.source == "CLOSE_ADJ"]; resid = round(req - posted, 2)
        if len(prop):                                                       # a pro forma proposal in the ledger read: only for the whole residual
            if abs(resid) <= 0.005 or abs(round(prop.eff.sum(), 2) - resid) > 0.005: r2_hold.add(str(r.line_id))
        elif posted and abs(resid) > 0.005: r2_hold.add(str(r.line_id))    # over- or under-corrected: held, never a new proposal
        elif abs(resid) > 0.005: indep["R2"][str(r.line_id)] = abs(resid); r2_side[str(r.line_id)] = "1020" if resid > 0 else "7100"
        elif posted and r.line_id not in r2_conf: r2_undoc.append(str(r.line_id))
    r2_nv = sorted(set(not_verified.line_id.astype(str)) | r2_hold)
    boa = sf.read(f"{DATA}/bank_boa_operating_2026.csv")
    c1000 = gl[(gl.account == 1000) & (gl.date <= PERIOD_END)]
    fees = boa[(boa.date.dt.strftime("%Y-%m") == PERIOD) & boa.description.str.contains("ANALYSIS FEE|SERVICE CHARGE|WIRE FEE")]   # the bank's own charges
    indep["R3"] = {r.bank_txn_id: -r.amount for r in fees.itertuples() if not len(c1000[(c1000.date >= r.date) & ((c1000.debit - c1000.credit).round(2) == round(r.amount, 2))])}
    for cid, text, t in CHECKS:
        if cid == "R1":
            if run_status.get("T2") != "done": res, basis = "RETURN", "no reconciliation produced in this attempt"
            else:
                cash_accts = sf.read(f"{DATA}/chart_of_accounts.csv", dates=False).query("account < 1100 and type == 'Asset'").account.tolist()
                fxs = json.load(open(f"{t2}/fx_check_status.json")); recd = sf.table(f"{t2}/reconciliations_v2.1.csv").set_index("month").loc[PERIOD]
                st_close = boa.sort_values(["date", "bank_txn_id"], kind="stable")[boa.date <= PERIOD_END].balance.iloc[-1]
                tbe = tb[(tb.period == PERIOD) & (tb.account == 1000)].ending_balance.iloc[0]
                res_by = {1000: cc.cents(recd.difference) == 0 and cc.cents(recd.bank_balance) == cc.cents(st_close) and cc.cents(recd.book_balance) == cc.cents(tbe),
                          1020: bool(fxs["gbp_reconciled"])}
                bad = [a for a in cash_accts if not res_by.get(a, False)]
                res = "PASS" if not bad else "RETURN"
                basis = (f"1000 BoA: difference {recd.difference:,.2f}, bank balance = statement, book balance = trial balance; "
                         f"1020 Barclays: line by line {fxs['gbp_unmatched_lines']} unmatched, closing difference GBP {fxs['gbp_closing_difference']:,.2f}, statement running balance {fxs['statement_continuity']}, opening {fxs['opening']}") + (f"; not reconciled: {bad}" if bad else "")
        elif cid == "R2":
            res, basis = compare(cid, indep["R2"], maker_items("F6"))
            mk_nv = sorted(maker_items("FX"))
            wrong_side = [k for k, side in r2_side.items() if not any(a["type"] == "F6" and str(a.get("link_line")) == k and str(a["debit"]).startswith(side) for a in adjustments)]
            if r2_nv != mk_nv: res, basis = "RETURN: MAKER MISSED", f"lines the reviewer cannot test for rate {r2_nv}; maker held {mk_nv}"
            elif wrong_side and not res.startswith("RETURN"): res, basis = "RETURN: DIRECTION", f"the reviewer debits {r2_side[wrong_side[0]]} for line {wrong_side[0]}; the maker's entry is the other way"
            elif r2_undoc and not any(f"FX line {k} " in c for k in r2_undoc for c in CONDITIONS): res, basis = "RETURN: CONDITION MISSING", f"lines {r2_undoc} are reconciled arithmetically with no bank confirmation on file, and the package doesn't say so"
            elif r2_nv and not res.startswith("RETURN"): res, basis = "OPEN: FX not verified", basis + f"; rate not verifiable on lines {r2_nv} (held, no correction proposed)"
            else: basis += f"; {len(g20)} GBP lines tested: rate valid, USD = pounds x rate, benchmark present"
        elif cid == "R3": res, basis = compare(cid, indep["R3"], maker_items("F5"))
        elif cid == "R4": res, basis = compare(cid, indep["R4"], t1_disp); basis += f" (emails dated {PERIOD_END.date() + pd.Timedelta(days=1)} to {REVIEW_DAY.date()})"
        elif cid == "R5":
            res, basis = compare(cid, indep["R5"], maker_items("F3"))
            for refs, both_paid in r5_claims:   # the recovery claim, tested on its own
                mf = next((f for f in findings if f["type"] == "F3" and set(f["refs"].split(";")) == set(refs.split(";"))), None)
                claims = mf is not None and "recover from supplier" in str(mf["action"])
                if claims != both_paid and not res.startswith("RETURN"):
                    res, basis = "RETURN: RECOVERY CLAIM", (f"maker requests a refund for {refs}, but the reviewer does not find both documents paid in full in the ledger and the bank" if claims
                                                             else f"reviewer finds both {refs} paid in full and in the bank; the maker holds the refund")
                elif not res.startswith("RETURN"): basis += f"; recovery claim on {refs} checked against the net payments and this attempt's reconciliation (bank lines matched, payee an approved alias): {'refund' if both_paid else 'held'}"
        elif cid == "R6": res, basis = compare(cid, indep["R6"], maker_items("F2"))
        elif cid == "R7":
            if r7_err: res, basis = "RETURN", f"reviewer could not read the policy: {r7_err}"
            elif r7_missing: res, basis = "RETURN: MAKER MISSED", f"additions with no maker decision: lines {r7_missing}"
            else:
                res, basis = compare(cid, indep["R7"], maker_items("F7"))
                basis = f"{len(r7)} additions, {len(r7) - len(r7_open)} verified, {len(r7_open)} not verified; " + basis
                if r7_conflict: basis += f"; ledger and AP register state different quantity or unit cost for {r7_conflict}"
                if r7_open and not res.startswith("RETURN"): res, basis = "OPEN: additions not verified", basis + f"; open: {r7_open} (quantity, unit cost or life to confirm)"
        elif cid == "R8":
            res, basis = compare(cid, indep["R8"], maker_items("F8"))
            n_tested = len(pop) - n_unverified
            basis = (f"{len(pop)} December invoices need a PO: {n_tested} tested on the document or a ledger note, {n_unverified} with no PO record to test ('PO not verified'); "
                     f"result on the tested ones: {basis}; scanned documents where the two readings disagree, to check by eye: {scans_disagree or 'none'}; approvals not tested (no approval records)")
        elif cid == "R9":   # each kind of reference has its own test of content; what is only found, not tested, is listed as such
            probs, levels = [], []
            refs_of = {f["id"]: f["refs"].split(";") for f in findings}
            for a in adjustments:
                refs = refs_of.get(a["id"], [])
                for part in [x.strip() for x in str(a["support"]).split(";") if x.strip()]:
                    lvl = "existence only"
                    if part.endswith(".pdf"):
                        pth = f"{DATA}/invoices/{part}"
                        if not os.path.exists(pth) or os.path.getsize(pth) == 0: probs.append(f"{a['id']}: {part} missing or empty")
                        else:
                            rr = reread(pth)
                            if rr["invoice_no"] not in refs: probs.append(f"{a['id']}: {part} reads as {rr['invoice_no']}, not {', '.join(refs)}")
                            else: lvl = "document number"
                    elif re.fullmatch(r"E\d\d", part):
                        m = glob.glob(f"{DATA}/emails/{part}_*")
                        if not m or not open(m[0]).read().strip(): probs.append(f"{a['id']}: email {part} missing or empty")
                        elif not any(x in open(m[0]).read() for x in refs): probs.append(f"{a['id']}: email {part} does not mention {', '.join(refs)}")
                        else: lvl = "reference in text"
                    elif part.startswith("bank "):
                        bl = boa[boa.bank_txn_id == part[5:]]
                        if not len(bl): probs.append(f"{a['id']}: {part} not on the statement")
                        elif cc.cents(abs(bl.amount.iloc[0])) != cc.cents(a["amount"]): probs.append(f"{a['id']}: {part} amount {bl.amount.iloc[0]:,.2f} differs from {a['amount']:,.2f}")
                        else: lvl = "amount"
                    elif part.startswith("GL "):
                        ids = part[3:].split(" and "); gr = gl[gl.doc_ref.astype(str).isin(ids)]
                        if not set(ids) <= set(gl.doc_ref.astype(str)): probs.append(f"{a['id']}: {part} not in the ledger")
                        elif not gr.date.dt.year.eq(2026).all(): probs.append(f"{a['id']}: {part} has lines outside 2026")
                        elif any(cc.cents(v) == cc.cents(a["amount"]) for v in pd.concat([gr.debit, gr.credit])): lvl = "amount"
                        else: lvl = "in ledger, amount not equal to the entry (computed)"
                    elif part.startswith("fx_rate_exceptions.csv"):
                        fx = sf.table(f"{t2}/fx_rate_exceptions.csv") if os.path.exists(f"{t2}/fx_rate_exceptions.csv") else pd.DataFrame(columns=["line_id"])
                        want_id = part.split()[-1]   # compared as whole numbers on both sides: 7842, however the file wrote it
                        if not cc.fx_exception_listed(fx, want_id): probs.append(f"{a['id']}: FX exception for line {want_id} not found in this attempt's fx_rate_exceptions.csv")
                        else: lvl = "line in this attempt's exceptions"
                    elif "capitalization_policy" in part:
                        try:
                            pol = cc.load_cap_policy(f"{DATA}/policies/{part}"); asset = gl[gl.doc_ref.astype(str).isin(refs) & (gl.account == 1500)]
                            used = cc.policy_in_force([cc.load_cap_policy(x) for x in sorted(glob.glob(f"{DATA}/policies/capitalization_policy_v*.md"))], asset.date.min())
                            if used["file"] != pol["file"]: probs.append(f"{a['id']}: {part} is not the policy in force at purchase ({used['file']})")
                            else: lvl = "threshold and effective date read"
                        except (OSError, ValueError) as e: probs.append(f"{a['id']}: {e}")
                    elif part == "t1_duplicate_payments.csv":
                        dp = sf.table(f"{OUT}/{part}", dtype=str) if os.path.exists(f"{OUT}/{part}") else pd.DataFrame(columns=["document"])
                        if not set(refs) <= set(dp.document): probs.append(f"{a['id']}: {part} has no row for {', '.join(sorted(set(refs) - set(dp.document)))}")
                        else: lvl = "net payment and bank check per document"
                    elif part == "fx_confirmations.csv":
                        # the document behind the rate: the confirmation in force on the review day, rebuilt by the reviewer from the
                        # file (r2_live), matched to the entry by ID, line and rate; the records set aside are named with the reason
                        ll = a.get("link_line"); ll = int(ll) if ll is not None and pd.notna(ll) and float(ll).is_integer() else None
                        live = r2_live.get(ll)
                        if live is None: probs.append(f"{a['id']}: no bank confirmation in force on the review day for line {ll} in {part}")
                        elif a.get("confirmation_id") is None or str(a.get("confirmation_id")) != live["id"]: probs.append(f"{a['id']}: the entry cites confirmation {a.get('confirmation_id')!r}; the one in force for line {ll} on the review day is {live['id']!r}")
                        elif abs(live["rate"] - float(a["basis_rate"])) > 1e-9: probs.append(f"{a['id']}: confirmation {live['id']} states {live['rate']:g}, the entry uses {a['basis_rate']}")
                        else: lvl = f"confirmation {live['id']} in force on the review day, matched to the entry by line {ll}, ID and rate {live['rate']:g}; dated {live['on'].date()} in the bank record" + (f"; set aside: {'; '.join(r2_excl[ll])}" if r2_excl.get(ll) else "")
                    elif part == "register_comparison.csv":
                        if not set(refs) & set(cmp_.invoice_no): probs.append(f"{a['id']}: {part} has no row for {', '.join(refs)}")
                        else: lvl = "row for the document"
                    elif not (os.path.exists(f"{DATA}/{part}") or part.startswith("Extractor")): probs.append(f"{a['id']}: {part} not found")
                    levels.append((a["id"], part, lvl))
                if not (a["status"].startswith("Proposed") or a["status"].startswith("Rejected")): probs.append(f"{a['id']}: status '{a['status']}'")
            pd.DataFrame(levels, columns=["entry", "reference", "tested"]).to_csv(f"{OUT}/r9_references.csv", index=False)
            only = [f"{e}: {p}" for e, p, l in levels if l == "existence only"]
            res = "PASS" if not probs else "RETURN"
            basis = (f"{len(levels)} references on {len(adjustments)} adjustments: {len(levels) - len(only)} tested for content (r9_references.csv), "
                     f"{len(only)} found but not tested ({'; '.join(only) or 'none'}); all proposed or rejected, none approved or posted") if not probs else "; ".join(probs)
            basis += "; evidence needed to post (conditions table) is the controller's"
        elif cid == "R10":
            if run_status.get("T6") != "done": res, basis = "RETURN", "no variances on a verified adjusted trial balance"
            else:   # the reviewer's own computation of the material lines, from the adjusted trial balance and the budget
                tba = sf.read(f"{work}/trial_balance_monthly.csv", dates=False); bud = sf.read(f"{DATA}/budget_2026.csv", dates=False); coa = sf.read(f"{DATA}/chart_of_accounts.csv", dates=False)
                r10_pop = completeness.pl_month(tba, bud, coa, PERIOD)   # the reviewer checks the population it is about to compare: both files whole, one row per account
                x = bud[bud.period == PERIOD].merge(tba[tba.period == PERIOD][["account", "period_activity"]], on="account").merge(coa, on="account")
                x["v"] = x.apply(lambda r: (-r.period_activity if r.type == "Revenue" else r.period_activity) - r.budget_usd, axis=1).round(2)
                x["m"] = (x.v.abs() >= 25000) | ((x.v.abs() >= 10000) & (x.budget_usd.ne(0)) & ((x.v / x.budget_usd.abs()).abs() >= 0.10))
                mine = {int(r.account): r.v for r in x[x.m].itertuples()}
                res, basis = compare(cid, {str(k): v for k, v in mine.items()}, {str(int(a)): v for a, v in zip(mat.account, mat.variance)})
                if res == "AGREES WITH MAKER": res = "PASS"
                if r10_pop: res, basis = "RETURN", "population not complete: " + "; ".join(r10_pop)
                d = sf.table(f"{OUT}/disclosures_{PERIOD}.csv"); need_d = {a["id"] for a in adjustments} | {f["id"] for f in findings if f["type"] in ("F4", "F8", "FE", "FP", "FQ", "FX")}
                if need_d - set(d.item): res, basis = "RETURN", basis + f"; not in the disclosure list: {sorted(need_d - set(d.item))}"
                elif not r10_pop: basis = f"material lines re-derived from the adjusted trial balance: {sorted(mine)}; disclosure list complete ({len(d)} items)"
        elif cid == "R11":
            secd = set(ext[ext.exceptions.fillna("").str.contains("SECURITY", case=False)].file)
            sc = sf.table(f"{OUT}/security_cases.csv")
            ok = {r.file for r in sc.itertuples() if str(r.event_id).startswith("SEC-") and str(r.quarantine_status).startswith("held")
                  and "controller" in r.escalated_to and "CFO" in r.escalated_to and os.path.exists(f"{OUT}/{r.escalation_evidence}")}
            res = "PASS" if secd <= ok else "RETURN: MAKER MISSED"
            basis = (f"security documents {sorted(secd)}: event id, hold, recipients and escalation draft on file" if res == "PASS"
                     else f"no complete security record for {sorted(secd - ok)}")
        review.append(dict(check=cid, text=text, result=res, basis=basis))
    # S1: five documents reopened by the Reviewer's own reader (text layer or OCR), compared field by field with the extraction
    rng = random.Random(10)
    files = rng.sample(sorted(set(ext.file)), 5); s1 = []
    for f in files:
        e = ext.set_index("file").loc[f]; rr = reread(f"{DATA}/invoices/{f}")
        if rr["total"] is None or rr["invoice_no"] is None: verdict = "not re-performed: document unreadable, manual check"
        else:
            diffs = [n for n, a, b in (("invoice_no", str(e.invoice_no), str(rr["invoice_no"])), ("total", cc.cents(e.total), cc.cents(rr["total"]))) if a != b]
            verdict = "agrees" if not diffs else "differs: " + ", ".join(diffs)
        s1.append(dict(file=f, method=rr["method"], extracted_invoice_no=e.invoice_no, reread_invoice_no=rr["invoice_no"], extracted_total=e.total, reread_total=rr["total"], result=verdict))
    pd.DataFrame(s1).to_csv(f"{OUT}/sample_s1_documents.csv", index=False)
    agree = sum(x["result"] == "agrees" for x in s1); differ = sum(x["result"].startswith("differs") for x in s1)
    review.append(dict(check="S1", text="Re-perform 5 extracted invoices from the documents (invoice number and total)",
                       result=f"{agree}/5 agree" + (f", {differ} differ" if differ else "") + (f", {5 - agree - differ} not re-performed" if 5 - agree - differ else ""),
                       basis=", ".join(files) + " (fields re-read: invoice number, total; other fields not sampled)"))
    # S2: five December match groups from this attempt's reconciliation, re-performed from the raw statement and ledger
    if run_status.get("T2") == "done":
        bm = sf.table(f"{t2}/bank_matched_v2.1.csv", parse_dates=["date"]); lm = sf.table(f"{t2}/ledger_matched_v2.1.csv", parse_dates=["date"])
        decg = sorted(set(bm[(bm.date.dt.strftime("%Y-%m") == PERIOD) & bm.match.notna()].match.astype(int)))
        ids = rng.sample(decg, 5); s2 = []
        raw_b = boa.set_index("bank_txn_id"); raw_g = gl.set_index("line_id"); prior = sf.read(f"{DATA}/bank_rec_2025-12_outstanding.csv", dates=False)
        _al = sf.read(f"{R}/skills/bank-reconciliation/references/aliases.csv", dates=False); alias = dict(zip(_al.bank_descriptor, _al.vendor_name))
        for i in ids:
            bl = bm[bm.match == i].bank_txn_id; ll = lm[lm.match == i].line_id
            b_c = sum(cc.cents(raw_b.loc[t, "amount"]) for t in bl)
            g_c = sum(cc.cents(raw_g.loc[t, "debit"] - raw_g.loc[t, "credit"]) if t > 0 else cc.cents(prior.amount.iloc[-t - 1]) for t in ll)
            bdates = [raw_b.loc[t, "date"] for t in bl]; gdates = [raw_g.loc[t, "date"] for t in ll if t > 0]
            span = max(abs((b - g).days) for b in bdates for g in gdates) if gdates else 0
            descr = raw_b.loc[bl.iloc[0], "description"]; parties = set(raw_g.loc[t, "party"] for t in ll if t > 0)
            cp = alias.get(descr.replace("ACH DEBIT ", "")) if descr.startswith("ACH DEBIT") else None
            ok = b_c == g_c and span <= 5 and (cp is None or parties == {cp})
            s2.append(dict(group=i, bank_lines=";".join(bl), ledger_lines=";".join(map(str, ll)), bank_amount=b_c / 100, ledger_amount=g_c / 100, max_date_gap_days=span,
                           counterparty=cp or "", result="agrees" if ok else "differs"))
        pd.DataFrame(s2).to_csv(f"{OUT}/sample_s2_matches.csv", index=False)
        ok2 = sum(x["result"] == "agrees" for x in s2)
        review.append(dict(check="S2", text="Re-perform 5 December match groups from the raw statement and ledger (rules v2.1)", result=f"{ok2}/5 agree", basis=f"groups {ids}: amount in cents, dates within 5 days, approved counterparty"))
    else:
        review.append(dict(check="S2", text="Re-perform 5 December match groups", result="not re-performed", basis="no reconciliation in this attempt"))

rev = pd.DataFrame(review); rev.to_csv(f"{OUT}/review.csv", index=False)
fd = pd.DataFrame(findings); fd.to_csv(f"{OUT}/findings.csv", index=False); pd.DataFrame(adjustments).to_csv(f"{OUT}/adjustments.csv", index=False)
if REJECTED:   # who decided and when come from the approval record when both were given (validated at the start); otherwise the replay assigns them, and says so
    don_ok = DBY is not None and DON is not None
    attribution = "from the approval record (--decided-by, --decided-on)" if don_ok else "replay default: the script assigned the controller and the simulated review day"
    pd.DataFrame([dict(entry=x, decision="rejected", decided_by=DBY if DBY and don_ok else "Marcus Webb", decided_by_role="not supplied" if DBY and don_ok else "controller", decided_on=DON if DBY and don_ok else str(REVIEW_DAY.date()),
                                attribution=attribution, rerun_time="kept apart, in attempt.json (started)", reason=REASON,
                                reason_scope="common to every entry in this request" if len(REJECTED) > 1 else "this entry", requested_as=",".join(REQUESTED), status="blocked: not a proposal" if bad_ids else "recorded") for x in REJECTED]).to_csv(f"{OUT}/close_record.csv", index=False)
traps = {1, 5, 6, 9, 11, 12}; caught = set(fd.trap.dropna().astype(int)) if len(fd) else set()
PL = set(sf.read(f"{DATA}/chart_of_accounts.csv", dates=False).query("type in ['Revenue', 'Expense']").account)
def profit(a):   # pre-tax effect: a debit to a P&L account reduces profit, a credit increases it
    return round((a["amount"] if cc.acct(a["credit"]) in PL else 0) - (a["amount"] if cc.acct(a["debit"]) in PL else 0), 2)

# verdict, by precedence
if V == "v1" and bad_ids:
    verdict, code = "BLOCKED: rejection request matches no proposal; nothing goes to the controller", 3
elif V == "v1":
    verdict = "APPROVED" if all(r["result"] == "PASS" for r in review) else "RETURNED"
    code = 0
else:
    blocked = [t for t in ("T1", "T2", "T3", "T4", "T5", "T6") if run_status.get(t) != "done" or not str(control.get(t, "PASS")).startswith("PASS")]
    returned = [r["check"] for r in review if r["result"].startswith("RETURN")] + [r["check"] for r in review if r["check"].startswith("S") and "differ" in r["result"]]
    open_ = [r["check"] for r in review if (r["check"].startswith("S") and "not re-performed" in r["result"]) or r["result"].startswith("OPEN")]
    if blocked: verdict, code = f"BLOCKED: {', '.join(blocked)} failed or did not run; nothing goes to the controller", 3
    elif returned: verdict, code = f"RETURNED: {', '.join(returned)}" + (" (maker missed items)" if any("MISSED" in r["result"] for r in review) else ""), 2
    elif open_: verdict, code = f"OPEN REVIEW: {', '.join(open_)} to complete", 2
    else: verdict, code = "READY FOR CONTROLLER: findings and adjustments to approve", 0
summary = dict(version=V, variant=ARG, tasks={t: dict(run=run_status.get(t), control=control.get(t)) for t in ("T1", "T2", "T3", "T4", "T5", "T6")},
               failures=failures, findings=len(fd), adjustments=len(adjustments),
               proposed_total=round(sum(a["amount"] for a in adjustments), 2),
               excluded_total=round(sum(a["amount"] for a in adjustments if a["id"] in REJECTED), 2),
               applied_pro_forma_total=round(sum(a["amount"] for a in applied), 2) if control.get("T5") == "PASS" else 0.0,
               approved_total=0.0, posted_total=0.0, posting="none: approval and posting are people's steps (see check_posting.py)",
               conditions_before_sign_off=CONDITIONS, rejected=REJECTED, rejected_as_requested=REQUESTED, rejection_reason=REASON, applied_adjustments=len(applied) if control.get("T5") == "PASS" else 0,
               profit_effect_pre_tax=round(sum(profit(a) for a in applied), 2) if control.get("T5") == "PASS" else None,
               security_cases_in_package=len(security), seeded_issues=7,
               seeded_issues_in_package=len(caught & traps) + int(any(f["type"] == "F5" for f in findings)),
               reviewer_verdict=verdict, exit_code=code,
               material_lines=[f"{int(a)} {v:+,.2f}" for a, v in zip(mat.account, mat.variance)])
json.dump(summary, open(f"{OUT}/summary.json", "w"), indent=1, default=str); open(f"{OUT}/log.txt", "w").write("\n".join(log) + f"\n[Verdict] {verdict}\n")
print("\n".join(log)); print(json.dumps(summary, indent=1, default=str)); print(rev.to_string(index=False))
sys.exit(code)
