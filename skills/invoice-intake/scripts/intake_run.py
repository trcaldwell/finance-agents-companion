"""intake_run.py - One run of the scheduled invoice intake (Chapter 9, Build B). Deterministic: no model calls.
The agent's only jobs are to save each new email's PDF attachments into the inbox folder, append the email to
mailbox_log.csv, run this script, and send the summary it prints to the AP team.

Usage: python intake_run.py --state STATE_DIR --data HARBORLINE_DATA_DIR [--now 2026-12-14T08:00]
STATE_DIR holds: mailbox_log.csv (email_id, received, sender, subject, attachments; written by the agent),
inbox/ (attachments saved as <email_id>__<file name>.pdf), and the files this script writes:
processed_log.csv, register.csv, approval_queue.csv, run_log.csv.
Writes only inside STATE_DIR. Never approves, pays, or changes vendor data.
The one change it makes to an existing row: a register row may be set to ON HOLD when a possible duplicate arrives later. Never back.
Restart-safe: a lock file stops two runs at once; a file whose fingerprint is already in the register or the queue
is never routed again, even if the processed log lost it in an interrupted run (it is logged as RECOVERED)."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, datetime as dt
import pandas as pd
a = argparse.ArgumentParser(); a.add_argument("--state"); a.add_argument("--data"); a.add_argument("--now"); x = a.parse_args()
S = x.state; now = pd.Timestamp(x.now) if x.now else pd.Timestamp.now().floor("min")
EXTRACT = os.path.join(os.path.dirname(__file__), "..", "..", "invoice-extraction", "scripts", "extract_invoices.py")
def load(name, cols):
    p = os.path.join(S, name)
    return pd.read_csv(p) if os.path.exists(p) and os.path.getsize(p) > 2 else pd.DataFrame(columns=cols)
LOCK = os.path.join(S, "run.lock")
if os.path.exists(LOCK) and (dt.datetime.now().timestamp() - os.path.getmtime(LOCK)) < 7200:
    print(f"INTAKE RUN {now}: SKIPPED - another run holds {LOCK} (started {dt.datetime.fromtimestamp(os.path.getmtime(LOCK)):%H:%M}). Nothing processed."); sys.exit(2)
open(LOCK, "w").write(str(now))
mail = load("mailbox_log.csv", ["email_id", "received", "sender", "subject", "attachments"])
proc = load("processed_log.csv", ["sha256", "file", "email_id", "outcome", "time"])
rl = load("run_log.csv", ["emails_seen_ids"])
done_emails = set(proc.email_id.astype(str))
for v in rl.get("emails_seen_ids", pd.Series(dtype=object)).dropna().astype(str): done_emails |= set(v.split(";"))
mail["received"] = pd.to_datetime(mail.received)
new = mail[(mail.received <= now) & ~mail.email_id.astype(str).isin(done_emails)]
today = now.strftime("%Y-%m-%d"); canary = bool((new.subject == f"HARBORLINE CANARY {today}").any())
# 1. one item per PDF attachment, fingerprinted; anything else is reported, never dropped silently
items, no_pdf, not_pdf = [], [], []
for e in new.itertuples():
    atts = str(e.attachments).split(";") if isinstance(e.attachments, str) and e.attachments else []
    if not atts and not str(e.subject).startswith("HARBORLINE CANARY"): no_pdf.append(e.email_id)
    for f in atts:
        p = os.path.join(S, "inbox", f"{e.email_id}__{f}")
        if not f.lower().endswith(".pdf") or not os.path.exists(p): not_pdf.append((e.email_id, f)); continue
        items.append(dict(email_id=e.email_id, file=f, path=p, sha256=hashlib.sha256(open(p, "rb").read()).hexdigest()))
# 2. dedupe against the processed log and within this run; recover files already routed by an interrupted run
routed = set(pd.concat([load("register.csv", ["sha256"]), load("approval_queue.csv", ["sha256"])]).get("sha256", pd.Series(dtype=str)).dropna().astype(str))
seen = set(proc.sha256.astype(str)); fresh, dups, recovered = [], [], []
for it in items:
    if it["sha256"] in seen: dups.append(it)
    elif it["sha256"] in routed: recovered.append(it)
    else: fresh.append(it)
    seen.add(it["sha256"])
rows = [dict(sha256=d["sha256"], file=d["file"], email_id=d["email_id"], outcome="DUPLICATE - not processed", time=now) for d in dups]
rows += [dict(sha256=d["sha256"], file=d["file"], email_id=d["email_id"], outcome="RECOVERED - already routed before an interrupted run", time=now) for d in recovered]
if not_pdf:
    que0 = load("approval_queue.csv", [])
    extra = pd.DataFrame([dict(file=f, email_id=e, reason="NOT PROCESSED: attachment is not a readable PDF - needs a person", processed_at=now) for e, f in not_pdf])
    pd.concat([que0, extra]).to_csv(os.path.join(S, "approval_queue.csv"), index=False)
reg_n = q_n = 0
# 3. extraction and checks (Chapter 5 extractor, v2) on the fresh files only
if fresh:
    work = tempfile.mkdtemp(); batch = os.path.join(work, "batch"); os.makedirs(batch)
    shutil.copy(os.path.join(x.data, "vendor_master.csv"), work)
    if os.path.exists(os.path.join(x.data, "fx_rates_2026.json")): shutil.copy(os.path.join(x.data, "fx_rates_2026.json"), work)   # booking rates for the approval threshold on invoices in pounds
    for it in fresh: shutil.copy(it["path"], os.path.join(batch, it["file"]))
    out = os.path.join(work, "extracted.csv")
    subprocess.run([sys.executable, EXTRACT, batch, out, "--version", "v2"], check=True, capture_output=True)
    ext = pd.read_csv(out).set_index("file")
    reg, que = load("register.csv", []), load("approval_queue.csv", [])
    hist = pd.concat([reg, que])
    for it in fresh:
        r = ext.loc[it["file"]]; exc = [e for e in str(r.exceptions).split("; ") if e and e != "nan" and not e.startswith(("POSSIBLE DUPLICATE", "SECURITY: remit-to"))]
        key = str(r.inv_key) if pd.notna(r.inv_key) else ""
        # history checks: the extractor compares documents within one batch; the intake compares against everything already processed
        if len(hist):
            same = hist[(hist.vendor == r.vendor_name) & (hist.total == r.total) & (hist.inv_key.astype(str) == key)] if key else hist.iloc[0:0]
            if len(same):
                exc.append(f"POSSIBLE DUPLICATE of {same.file.iloc[0]} (same vendor, amount, and invoice number digits)")
                reg.loc[reg.file.isin(same.file), "status"] = "ON HOLD - possible duplicate received later, see approval queue"
            prior = hist[(hist.vendor == r.vendor_name) & hist.remit_ending.notna()].remit_ending.astype(str)
            if pd.notna(r.remit_ending) and len(prior) and str(r.remit_ending) not in set(prior):
                exc.append("SECURITY: remit-to account differs from earlier documents from this vendor - verify by phone")
        base = dict(file=it["file"], email_id=it["email_id"], sha256=it["sha256"], vendor=r.vendor_name, invoice_no=r.invoice_no, invoice_date=r.invoice_date,
                    po_number=r.po_number, currency=r.currency, total=r.total, inv_key=key, remit_ending=r.remit_ending, processed_at=now)
        if exc: row = pd.DataFrame([{**base, "reason": "; ".join(exc)}]); que = pd.concat([que, row]); q_n += 1; outc = "QUEUE"
        else: row = pd.DataFrame([{**base, "status": "Extracted - awaiting AP review"}]); reg = pd.concat([reg, row]); reg_n += 1; outc = "REGISTER"
        hist = pd.concat([hist, row])
        rows.append(dict(sha256=it["sha256"], file=it["file"], email_id=it["email_id"], outcome=outc, time=now))
    reg.to_csv(os.path.join(S, "register.csv"), index=False); que.to_csv(os.path.join(S, "approval_queue.csv"), index=False)
    shutil.rmtree(work)
pd.concat([proc, pd.DataFrame(rows)]).to_csv(os.path.join(S, "processed_log.csv"), index=False)
# 4. heartbeat: one line per run, whatever happened
run = dict(time=now, emails_seen=len(new), attachments=len(items), duplicates=len(dups), registered=reg_n, queued=q_n + len(not_pdf), canary_seen=canary,
           emails_without_attachment=len(no_pdf), recovered=len(recovered),
           emails_seen_ids=";".join(new.email_id.astype(str)))
runlog = load("run_log.csv", list(run)); pd.concat([runlog, pd.DataFrame([run])]).to_csv(os.path.join(S, "run_log.csv"), index=False)
print(f"INTAKE RUN {now}: {len(new)} emails, {len(items)} PDFs, {len(dups)} duplicates, {reg_n} to register, {q_n} to approval queue. Canary today: {'seen' if canary else 'not seen'}.")
if q_n: print("Queue reasons:\n" + "\n".join(f"- {r['file']}: {r['outcome']}" for r in rows if r['outcome'] == 'QUEUE'))
if not_pdf: print("Not processed, queued for a person: " + "; ".join(f"{e} {f}" for e, f in not_pdf))
if no_pdf: print("Emails with no attachment (listed for Priya, nothing processed): " + "; ".join(no_pdf))
if recovered: print(f"Recovered after an interrupted run: {len(recovered)} file(s) already routed, not routed again.")
os.remove(LOCK)
