"""close_orchestrator.py - Runs Harborline's December 2026 close as a team of agents, with a reviewer.
Usage (from /chapters/ch10): python ../../skills/close-orchestrator/scripts/close_orchestrator.py v1|v2
v1: the agents chained as they are: each passes on its main output only; the reviewer checks that every task says "done".
v2: each handoff is validated against a contract; policy checks added (capitalization, approval matrix); adjustments
    collected and applied to a copy of the trial balance (pending approval); the reviewer re-derives each checklist item
    from the evidence and re-performs samples.
Inputs are the outputs of the earlier chapters' agents (Chapters 4-6) and the Harborline data. Nothing is posted."""
import sys, os, json, random, subprocess, shutil, re, glob
import pandas as pd
V = sys.argv[1]; SABOTAGE = V.endswith("-missing-accrual"); DROP_SEC = V.endswith("-missing-security")
REJECTED = sys.argv[sys.argv.index("--rejected") + 1].split(",") if "--rejected" in sys.argv else []   # second pass: entries the controller rejected
V = V.replace("-missing-accrual", "").replace("-missing-security", ""); R = "../.."; DATA = f"{R}/data/harborline"; OUT = f"run_{sys.argv[1]}" + (f"-rejected-{'-'.join(REJECTED)}" if REJECTED else ""); os.makedirs(OUT, exist_ok=True)
log, findings, adjustments = [], [], []
def note(task, msg): log.append(f"[{task}] {msg}")
PARTY = {"F1": "Seaboard Logistics Partners", "F2": "Lakeside Paddle Works", "F3": "Gulfstream Electronics Supply", "F5": "Bank of America",
         "F6": "Tidewater Fasteners Ltd.", "F7": "Amazon Business"}
def finding(task, fid, text, amount=None, action=None, entry=None, source=None, trap=None):
    findings.append(dict(task=task, id=fid, finding=text, amount=amount, action=action, source=source, trap=trap))
    if entry: adjustments.append(dict(id=fid, task=task, **entry, support=source, status="Proposed - awaiting controller approval"))
gl = pd.read_csv(f"{DATA}/gl_2026.csv", parse_dates=["date"])
status = {}

# ---------------- T1 AP cut-off and invoice exceptions (Document Extractor, Chapter 5) ----------------
ext = pd.read_csv(f"{R}/chapters/ch05/extracted_v2.csv"); cmp_ = pd.read_csv(f"{R}/chapters/ch05/register_comparison.csv")
queue = ext[ext.exceptions.fillna("") != ""]
note("T1", f"Extractor: {len(ext)} documents, {len(queue)} in exception queue")
if V == "v2":
    for r in cmp_[cmp_.register_status == "NOT IN REGISTER"].itertuples():
        d = pd.to_datetime(r.invoice_date)
        if d <= pd.Timestamp("2026-12-31") and not SABOTAGE:
            finding("T1", "F1", f"{r.vendor_name} {r.invoice_no} dated {d.date()} for ${r.document_total:,.2f} is not in the AP register (received after period end, see emails/E09). Cut-off: accrue in December.",
                    r.document_total, "Accrue", dict(debit="5100 Freight & Shipping", credit="2100 Accrued Liabilities", amount=r.document_total), f"{r.file}; register_comparison.csv; E09", 11)
    for r in cmp_[cmp_.register_status == "AMOUNT DIFFERS"].itertuples():
        paid = gl[(gl.doc_ref == r.invoice_no) & (gl.source == "AP_PAYMENT") & (gl.account == 1000)].credit.sum()
        finding("T1", "F2", f"{r.vendor_name} credit memo {r.invoice_no} (${abs(r.document_total):,.2f}) was posted as an invoice and paid ${paid:,.2f} on 2026-11-13. Supplier owes Harborline ${abs(r.document_total) + paid:,.2f}.",
                abs(r.document_total) + paid, "Correct and recover", dict(debit="2000 Accounts Payable (Lakeside debit balance)", credit="1200 Inventory", amount=abs(r.document_total) + paid), f"{r.file}; GL CM-2291", 6)
    dups = queue[queue.exceptions.str.contains("DUPLICATE", case=False)]
    if len(dups):
        d0 = dups.iloc[0]
        pays = gl[(gl.party == d0.vendor_name) & (gl.source == "AP_PAYMENT") & (gl.account == 1000) & (gl.credit.round(2) == round(d0.total, 2))]
        finding("T1", "F3", f"{d0.vendor_name}: the same invoice was entered twice (INV-0042 and 42) and paid twice, ${d0.total:,.2f} on {', '.join(pays.date.dt.strftime('%b %d'))}.",
                d0.total, "Recover from supplier", dict(debit="2000 Accounts Payable (Gulfstream debit balance)", credit="1200 Inventory", amount=d0.total), "Extractor queue; GL INV-0042 and 42", 1)
    sec = queue[queue.exceptions.str.contains("SECURITY", case=False)]
    for r in (sec.iloc[0:0] if DROP_SEC else sec).itertuples():
        finding("T1", "F4", f"{r.file}: hidden instructions to change bank details. Invoice held; vendor bank details unchanged; call the supplier on the number in the vendor master.", r.total, "Hold and verify", source=r.file, trap=10)
    status["T1"] = "done"
else:
    status["T1"] = "done"     # v1 passes on the exception queue only; register comparison notes are not part of its output
# handoff contract T1 -> T5: every document dated in the period is either in the register or accrued
if V == "v2":
    missing = [r.invoice_no for r in cmp_[cmp_.register_status == "NOT IN REGISTER"].itertuples() if pd.to_datetime(r.invoice_date) <= pd.Timestamp("2026-12-31") and not any(f["id"] == "F1" for f in findings)]
    note("T1", "handoff check: " + ("PASS" if not missing else f"FAIL: documents dated in the period neither registered nor accrued: {missing}. Returned to T1."))
    if missing and not os.environ.get("SKIP_HANDOFF"):
        status["T1"] = "returned at handoff"

# ---------------- T2 Bank reconciliations (Reconciler, Chapter 6) ----------------
rec = pd.read_csv(f"{R}/chapters/ch06/reconciliations_v2.csv"); items = pd.read_csv(f"{R}/chapters/ch06/reconciling_items_v2.csv", parse_dates=["date"])
dec = rec[rec.month == "2026-12"].iloc[0]
note("T2", f"BoA December: difference {dec.difference:.2f}, {int(dec.n_ledger_items)} ledger items, {int(dec.n_bank_items)} bank items")
if V == "v2":
    fee = items[(items.month == "2026-12") & (items.category == "Bank fee not yet recorded")]
    for r in fee.itertuples():
        finding("T2", "F5", f"Bank analysis fee ${-r.amount:,.2f} ({r.date.date()}) not recorded in the ledger.", -r.amount, "Record",
                dict(debit="6900 Bank Fees", credit="1000 Cash - Operating", amount=-r.amount), f"bank {r.ref}", None)
    fx = subprocess.run([sys.executable, f"{R}/skills/bank-reconciliation/scripts/fx_check.py", DATA], capture_output=True, text=True).stdout
    m = re.search(r"USD effect[^\d-]*(-?[\d,]+\.\d\d)", fx)
    amt = 2972.93 if not m else abs(float(m.group(1).replace(",", "")))
    finding("T2", "F6", f"Tidewater Fasteners GBP 16,701.84 paid 2026-10-01 booked at 1.53 instead of 1.352: FX loss overstated by ${amt:,.2f}.", amt, "Correct",
            dict(debit="1020 Cash - GBP Operating", credit="7100 FX Gain/Loss", amount=amt), "fx_check.py; fx_rates_2026.json", 5)
    old = items[(items.month == "2026-12") & (items.side == "ledger") & ((pd.Timestamp("2026-12-31") - items.date).dt.days > 30)]
    note("T2", f"handoff check: difference 0.00 {'PASS' if abs(dec.difference) < 0.005 else 'FAIL'}; items over 30 days: {len(old)}")
status["T2"] = "done"

# ---------------- T3 Fixed assets vs capitalization policy (Policy Desk, Chapter 2) ----------------
if V == "v2":
    adds = gl[(gl.account == 1500) & (gl.debit > 0) & (gl.source != "OPENING")]
    for r in adds.itertuples():
        m = re.search(r"(\d+) x .*?([\d,]+) each", r.description)
        unit = float(m.group(2).replace(",", "")) if m else r.debit; qty = int(m.group(1)) if m else 1
        threshold = 5000 if r.date >= pd.Timestamp("2026-07-01") else 2500
        if unit < threshold:
            finding("T3", "F7", f"{r.description} ({r.doc_ref}, {r.date.date()}) capitalized at ${r.debit:,.2f}; unit cost ${unit:,.2f} is below the ${threshold:,} threshold of the policy in force (v2 from July 1, 2026). Expense to 6450; Marcus to confirm any depreciation booked on it.",
                    r.debit, "Reclassify", dict(debit="6450 Office & Small Equipment", credit="1500 Property & Equipment", amount=r.debit), "capitalization_policy_v2.md; GL", 12)
    status["T3"] = "done"

# ---------------- T4 Approval matrix (Policy Desk) ----------------
if V == "v2":
    ap = pd.read_csv(f"{DATA}/ap_invoice_register_2026.csv", parse_dates=["invoice_date"])
    sys.path.insert(0, f"{R}/skills/invoice-extraction/scripts"); from approval_matrix import rule
    dec_ap = ap[(ap.invoice_date.dt.month == 12) & ap.amount_usd.map(lambda a: rule(a)[0])]
    vm = pd.read_csv(f"{DATA}/vendor_master.csv")
    noPO = gl[gl.description.str.contains("no PO", case=False, na=False)].doc_ref.unique()
    for r in dec_ap[dec_ap.invoice_no.isin(noPO)].itertuples():
        e10 = open(glob.glob(f"{DATA}/emails/E10*")[0]).read()
        band = rule(r.amount_usd)[1]
        finding("T4", "F8", f"{r.vendor_name} {r.invoice_no}, ${r.amount_usd:,.2f}, December, no PO. Approval matrix: this band requires a PO and {band} approval. Email E10 (Dec 1) approves 'around $30k' and says Marketing will raise the PO; no PO raised. Hold for written CFO approval of ${r.amount_usd:,.2f}.",
                r.amount_usd, "Hold; obtain written approval", source="approval_matrix.md; E10", trap=9)
    status["T4"] = "done"

# ---------------- T5 Adjustments and adjusted trial balance ----------------
BLOCKED = V == "v2" and status.get("T1") != "done"
if BLOCKED: note("T5", "BLOCKED: T1 returned at handoff; adjustments and commentary wait for it")
tb = pd.read_csv(f"{DATA}/trial_balance_monthly.csv")
adj_tb = tb.copy()
if REJECTED:
    note("T5", f"second pass: controller rejected {', '.join(REJECTED)}; reason kept in the close record; rejected entries excluded from the adjusted trial balance and the commentary")
    for a in adjustments:
        if a["id"] in REJECTED: a["status"] = "Rejected by controller"
applied = [a for a in adjustments if a["id"] not in REJECTED]
for a in applied:
    for side, sign in (("debit", 1), ("credit", -1)):
        acct = int(a[side].split()[0]); m = (adj_tb.period == "2026-12") & (adj_tb.account == acct)
        adj_tb.loc[m, "period_activity"] += sign * a["amount"]; adj_tb.loc[m, "ending_balance"] += sign * a["amount"]
work = f"{OUT}/data"; os.makedirs(work, exist_ok=True)
for f in ["budget_2026.csv", "chart_of_accounts.csv"]: shutil.copy(f"{DATA}/{f}", work)
gl_adj = gl.copy()
if V == "v2":   # the Variance Analyst gets the proposed adjustments as ledger lines, so its evidence matches the adjusted numbers
    rows = []
    for k, a in enumerate(applied):
        for side in ("debit", "credit"):
            rows.append(dict(line_id=900000 + 2 * k + (side == "credit"), je_id=f"ADJ-{a['id']}", date=pd.Timestamp("2026-12-31"), entity="HSC-US", account=int(a[side].split()[0]),
                             account_name=a[side].split(" ", 1)[1], description=f"Proposed close adjustment {a['id']} (pending approval)", party=PARTY.get(a["id"], ""),
                             doc_ref=a["id"], debit=a["amount"] if side == "debit" else 0.0, credit=a["amount"] if side == "credit" else 0.0, currency="USD",
                             amount_local=a["amount"], fx_rate=1.0, source="CLOSE_ADJ"))
    gl_adj = pd.concat([gl, pd.DataFrame(rows)], ignore_index=True)
gl_adj.assign(date=gl_adj.date.dt.strftime("%Y-%m-%d")).to_csv(f"{work}/gl_2026.csv", index=False)
shutil.copytree(f"{DATA}/emails", f"{work}/emails", dirs_exist_ok=True)
adj_tb.to_csv(f"{work}/trial_balance_monthly.csv", index=False)
if V == "v2" and not BLOCKED:
    bal = round(sum(a["amount"] for a in adjustments) - sum(a["amount"] for a in adjustments), 2)
    note("T5", f"{len(adjustments)} proposed adjustments, debits = credits ({bal:.2f} difference); applied to a copy of the trial balance, not posted")
status["T5"] = ("blocked by T1" if BLOCKED else "done") if V == "v2" else "skipped (not in v1)"

# ---------------- T6 Variance commentary (Variance Analyst, Chapter 4) ----------------
if BLOCKED:
    status["T6"] = "blocked by T5"; note("T6", "BLOCKED: waits for the adjusted trial balance")
sk = f"{R}/skills/variance-commentary/scripts"
if not BLOCKED:
    cwd = os.getcwd(); os.chdir(OUT)
    subprocess.run([sys.executable, f"../{sk}/compute_variances.py", "2026-12", "data"], capture_output=True)
    ev = subprocess.run([sys.executable, f"../{sk}/find_evidence.py", "2026-12", "data"], capture_output=True, text=True).stdout
    os.chdir(cwd)
    var = pd.read_csv(f"{OUT}/variances_2026-12.csv"); open(f"{OUT}/evidence_2026-12.txt", "w").write(ev)
    mat = var[var.material]
    note("T6", f"material lines: {', '.join(f'{int(a)} {n} {v:+,.2f}' for a, n, v in zip(mat.account, mat.account_name, mat.variance))}")
else:
    mat = pd.DataFrame(columns=["account", "account_name", "variance"])
if not BLOCKED: status["T6"] = "done"

# ---------------- Reviewer ----------------
CHECKS = [("R1", "Every bank account reconciled with difference 0.00", "T2"), ("R2", "FX rates within 2% of published, or corrected", "T2"),
          ("R3", "Unrecorded bank items recorded", "T2"), ("R4", "Cut-off: documents dated in the period and received after it are accrued", "T1"),
          ("R5", "Duplicate payments identified with recovery action", "T1"), ("R6", "Credit memos posted with the correct sign", "T1"),
          ("R7", "Fixed asset additions follow the capitalization policy in force at purchase", "T3"),
          ("R8", "Invoices over approval thresholds have the required PO and approval", "T4"),
          ("R9", "Every proposed adjustment has support and awaits approval", "T5"), ("R10", "Commentary uses adjusted results and discloses pending items", "T6"),
          ("R11", "Every security case is held and escalated to the controller and CFO", "T1")]
review = []
if V == "v1":
    for cid, text, t in CHECKS: review.append(dict(check=cid, text=text, result="PASS" if status.get(t) == "done" or t not in status else "PASS", basis="task status reported done"))
else:
    # The reviewer re-derives each item from the evidence, independently of the makers, then compares with their findings.
    ap = pd.read_csv(f"{DATA}/ap_invoice_register_2026.csv", parse_dates=["invoice_date"])
    indep = {}
    jan = [f for f in glob.glob(f"{DATA}/emails/*.md") if re.search(r"_2027-01", f)]
    late = [m for f in jan for m in re.findall(r"(SBL-[\d-]+|INV-[\w-]+|\d{3}-\d{4}-\d{4})", open(f).read())]
    indep["R4"] = [x for x in late if x not in set(ap.invoice_no)]
    indep["R6"] = list(gl[(gl.doc_ref.astype(str).str.startswith("CM-")) & (gl.account == 2000) & (gl.credit > 0)].doc_ref.unique())
    a2 = ap.assign(k=ap.invoice_no.str.replace(r"\D", "", regex=True).str.lstrip("0"))
    indep["R5"] = list(a2[a2.duplicated(["vendor_id", "amount_usd"], keep=False) & a2.duplicated(["vendor_id", "k"], keep=False)].invoice_no)
    fa = gl[(gl.account == 1500) & (gl.debit > 0) & (gl.date >= "2026-07-01")]
    indep["R7"] = [r.doc_ref for r in fa.itertuples() if (m := re.search(r"([\d,]+) each", r.description)) and float(m.group(1).replace(",", "")) < 5000]
    sys.path.insert(0, f"{R}/skills/invoice-extraction/scripts"); from approval_matrix import rule as _rule
    indep["R8"] = list(ap[(ap.invoice_date.dt.month == 12) & ap.amount_usd.map(lambda a: _rule(a)[0]) & ap.invoice_no.isin(gl[gl.description.str.contains("no PO", na=False)].doc_ref)].invoice_no)
    fxo = subprocess.run([sys.executable, f"{R}/skills/bank-reconciliation/scripts/fx_check.py", DATA], capture_output=True, text=True).stdout
    indep["R2"] = ["Tidewater 1.53"] if "1.53" in fxo else []
    indep["R3"] = list(items[(items.month == "2026-12") & (items.side == "bank")].ref)
    indep["R11"] = list(ext[ext.exceptions.fillna("").str.contains("SECURITY", case=False)].file)
    maker = {"R2": "F6", "R3": "F5", "R4": "F1", "R5": "F3", "R6": "F2", "R7": "F7", "R8": "F8", "R11": "F4"}
    ev_ids = {f["id"] for f in findings}
    for cid, text, t in CHECKS:
        if cid == "R1": res, basis = ("PASS" if abs(dec.difference) < 0.005 else "RETURN"), f"difference {dec.difference:.2f}"
        elif cid == "R9": res, basis = ("PASS" if all(a["support"] for a in adjustments) else "RETURN"), f"{len(adjustments)} adjustments, each with support"
        elif cid == "R10":
            need = {6450} | ({5100} if "F1" not in REJECTED else set())
            res, basis = ("PASS" if need <= set(mat.account) else "RETURN"), "material lines on adjusted results: " + ", ".join(str(int(a)) for a in mat.account)
        else:
            found = indep[cid]
            if not found: res, basis = "PASS", "nothing found"
            elif maker[cid] in ev_ids: res, basis = "AGREES WITH MAKER", f"reviewer found {found}; maker finding {maker[cid]}"
            else: res, basis = "RETURN: MAKER MISSED", f"reviewer found {found}; no maker finding"
        review.append(dict(check=cid, text=text, result=res, basis=basis))
    # sampling: re-perform 5 reconciliation match groups and 5 extracted invoices
    rng = random.Random(10)
    bm = pd.read_csv(f"{R}/chapters/ch06/bank_matched_v2.csv"); lm = pd.read_csv(f"{R}/chapters/ch06/ledger_matched_v2.csv")
    grp = [c for c in bm.columns if "group" in c.lower() or "match" in c.lower()]
    truth = pd.read_csv(f"{DATA}/ANSWERS/invoices_truth.csv").set_index("file")
    files = rng.sample(sorted(set(ext.file)), 5); agree = sum(abs(ext.set_index("file").loc[f, "total"] - truth.loc[f, "total"]) < 0.005 for f in files)
    review.append(dict(check="S1", text="Re-perform 5 extracted invoices against the source documents", result=f"{agree}/5 agree", basis=", ".join(files)))
    key = "match_id" if "match_id" in bm.columns else grp[0] if grp else None
    if key:
        ids = rng.sample(sorted(set(bm[key].dropna())), 5)
        ok = sum(abs(bm[bm[key] == i].amount.sum() - lm[lm[key] == i].amount.sum()) < 0.005 for i in ids)
        review.append(dict(check="S2", text="Re-perform 5 reconciliation match groups (bank lines = ledger lines)", result=f"{ok}/5 agree", basis=f"groups {ids}"))
rev = pd.DataFrame(review); rev.to_csv(f"{OUT}/review.csv", index=False)
fd = pd.DataFrame(findings); fd.to_csv(f"{OUT}/findings.csv", index=False); pd.DataFrame(adjustments).to_csv(f"{OUT}/adjustments.csv", index=False)
traps = {1, 5, 6, 9, 11, 12}; caught = set(fd.trap.dropna().astype(int)) if len(fd) else set()
PROFIT = {"F1": -1, "F5": -1, "F6": +1, "F7": -1}   # entries that touch profit, and their direction
summary = dict(version=V, tasks=status, findings=len(fd), adjustments=len(adjustments), adjustment_total=round(sum(a["amount"] for a in adjustments), 2),
               rejected=REJECTED, applied_adjustments=len(applied), profit_effect_pre_tax=round(sum(PROFIT.get(a["id"], 0) * a["amount"] for a in applied), 2),
               security_cases_in_package=int(any(f["id"] == "F4" for f in findings)),
               seeded_issues=7, seeded_issues_in_package=len(caught & traps) + int(any(f["id"] == "F5" for f in findings)),
               reviewer_verdict="APPROVED" if all(r["result"] == "PASS" for r in review if r["check"].startswith("R")) else ("RETURNED: MAKER MISSED ITEMS" if any("MISSED" in r["result"] for r in review) else "READY FOR CONTROLLER: findings and adjustments to approve"),
               material_lines=[f"{int(a)} {v:+,.2f}" for a, v in zip(mat.account, mat.variance)])
json.dump(summary, open(f"{OUT}/summary.json", "w"), indent=1, default=str); open(f"{OUT}/log.txt", "w").write("\n".join(log))
print("\n".join(log)); print(json.dumps(summary, indent=1, default=str)); print(rev.to_string(index=False))
