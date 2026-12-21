"""intake_run.py - One run of the scheduled invoice intake (Chapter 9, Build B). Deterministic: no model calls.
The agent's only jobs are to save each new email's attachments into the inbox folder, append the email to
mailbox_log.csv, run this script, and send the summary it prints to the AP team.

Usage: python intake_run.py --state STATE_DIR --data HARBORLINE_DATA_DIR [--now 2026-12-14T08:00]
STATE_DIR holds: mailbox_log.csv (email_id, received, sender, subject, attachments; written by the agent),
inbox/ (each attachment saved as <email_id>__<n>__<file name>, n = its position in the email, from 1),
canary_expected.csv (date, sender, token: written by the task that sends the canary; optional), remit_confirmed.csv
(vendor, remit_ending, confirmed_by, confirmed_on, optional revoked = yes/no: suffixes a person has confirmed by phone on an
independent number; kept by AP vendor maintenance, never by this script; optional), and the files this
script writes: processed_log.csv, register.csv, approval_queue.csv, run_log.csv.
Every attachment keeps an attachment_id (<email_id>__<n>) from the mailbox to its result; the file name is metadata.
Two attachments with the same name, in one email or in two, can't overwrite each other.
Writes only inside STATE_DIR. Never approves, pays, or changes vendor data.
The one change it makes to an existing row: a register row may be set to ON HOLD when a possible duplicate arrives later. Never back.
Restart-safety, and its limits: the lock is created atomically (two runs can't both create it) and names its owner;
a lock is taken over only when its owner is no longer running and it is over two hours old; a live run is never taken
over, however old its lock. A file whose fingerprint is already in the register or the queue is never routed again,
even if the processed log lost it in an interrupted run (it is logged as RECOVERED). This is tested on one machine with
a local folder; a cloud folder synchronised between machines needs its own test (Chapter 9)."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, json, socket, datetime as dt
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
a = argparse.ArgumentParser(); a.add_argument("--state"); a.add_argument("--data"); a.add_argument("--now"); x = a.parse_args()
S = x.state
now = pd.Timestamp(x.now) if x.now else pd.Timestamp.now(tz="America/New_York").tz_localize(None).floor("min")   # Harborline time, DST included
EXTRACT = os.path.join(os.path.dirname(__file__), "..", "..", "invoice-extraction", "scripts", "extract_invoices.py")
TEXT = {"invoice_no": str, "inv_key": str, "remit_ending": str, "email_id": str, "attachment_id": str, "sha256": str}
REG_COLS = ["attachment_id", "file", "email_id", "sha256", "vendor", "doc_type", "invoice_no", "invoice_date", "po_number", "currency", "total",
            "inv_key", "remit_ending", "remit_status", "processed_at", "status"]
QUE_COLS = REG_COLS[:-1] + ["reason"]
# remit_status, recorded on every row, never read back from the text of a reason: "confirmed" (in remit_confirmed.csv, a person
# confirmed it by phone on an independent number), "observed - not verified" (seen on documents only), or "under verification".
def load(name, cols):
    p = os.path.join(S, name)
    df = sf.table(p, dtype=TEXT) if os.path.exists(p) and os.path.getsize(p) > 2 else pd.DataFrame(columns=cols)
    for c in cols:
        if c not in df.columns: df[c] = None
    return df

# ---------------- lock: atomic, with an owner ----------------
LOCK = os.path.join(S, "run.lock")
def pid_alive(pid):
    try: os.kill(int(pid), 0); return True
    except (OSError, ValueError, TypeError): return False
def take_lock():
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try: owner = json.load(open(LOCK))
        except Exception: owner = {}
        age = dt.datetime.now().timestamp() - os.path.getmtime(LOCK)
        alive = owner.get("host") == socket.gethostname() and pid_alive(owner.get("pid"))
        other_host = owner.get("host") not in (None, socket.gethostname())
        if alive or age < 7200 or other_host:
            why = "its owner is still running" if alive else ("it is less than two hours old" if age < 7200 else "its owner is on another machine")
            print(f"INTAKE RUN {now}: SKIPPED - {LOCK} is held ({why}; started {owner.get('started', 'unknown')}). Nothing processed."); sys.exit(2)
        os.replace(LOCK, LOCK + f".stale-{int(dt.datetime.now().timestamp())}")   # owner gone and lock old: kept as evidence
        return take_lock()
    with os.fdopen(fd, "w") as f: json.dump(dict(pid=os.getpid(), host=socket.gethostname(), started=str(now)), f)
def renew_lock(): os.utime(LOCK, None)
take_lock()

mail = load("mailbox_log.csv", ["email_id", "received", "sender", "subject", "attachments"])
proc = load("processed_log.csv", ["sha256", "attachment_id", "file", "email_id", "outcome", "time"])
rl = load("run_log.csv", ["emails_seen_ids"])
done_emails = set(proc.email_id.dropna().astype(str))
for v in rl.get("emails_seen_ids", pd.Series(dtype=object)).dropna().astype(str): done_emails |= set(v.split(";"))
mail["received"] = pd.to_datetime(mail.received)
new = mail[(mail.received <= now) & ~mail.email_id.astype(str).isin(done_emails)]
today = now.strftime("%Y-%m-%d")
# canary: the subject alone proves nothing. The whole subject must be exactly "HARBORLINE CANARY <today> <token>", the sender the
# expected one (whole field), and the message received today, from 06:00 to this run, Harborline time (America/New_York; the
# mailbox log's received times are in that zone). A date in the subject is not a receipt date.
exp = load("canary_expected.csv", ["date", "sender", "token"]); exp = exp[exp.date.astype(str) == today]
WINDOW = (now.normalize() + pd.Timedelta(hours=6), now)
def is_canary(e):
    if not len(exp) or not (WINDOW[0] <= e.received <= WINDOW[1]): return False
    return any(str(e.sender).strip() == str(r.sender).strip() and str(e.subject).strip() == f"HARBORLINE CANARY {today} {str(r.token).strip()}" for r in exp.itertuples())
canary_hits = [e for e in new.itertuples() if is_canary(e)]; canary = bool(canary_hits)
lookalike = [e.email_id for e in new.itertuples() if str(e.subject).startswith("HARBORLINE CANARY") and not is_canary(e)]
# 1. one item per attachment, with its own id and fingerprint; anything else is reported, never dropped silently
items, no_pdf, not_pdf = [], [], []
NOT_SAVED = ("NOT PROCESSED: attachment listed but not saved - reopened automatically at the next run once the file is in the inbox; "
             "if it never is, Priya retrieves it from the original email and closes this line")
for e in new.itertuples():
    atts = str(e.attachments).split(";") if isinstance(e.attachments, str) and e.attachments else []
    if not atts and not str(e.subject).startswith("HARBORLINE CANARY"): no_pdf.append(e.email_id)
    for n, f in enumerate(atts, 1):
        aid = f"{e.email_id}__{n}"; p = os.path.join(S, "inbox", f"{aid}__{f}")
        if not f.lower().endswith(".pdf"): not_pdf.append((aid, e.email_id, f, "NOT PROCESSED: attachment is not a PDF - needs a person")); continue
        if not os.path.exists(p): not_pdf.append((aid, e.email_id, f, NOT_SAVED)); continue
        items.append(dict(attachment_id=aid, email_id=e.email_id, file=f, path=p, sha256=hashlib.sha256(open(p, "rb").read()).hexdigest()))
# 2. dedupe against the processed log and within this run; recover files already routed by an interrupted run
reg, que = load("register.csv", REG_COLS), load("approval_queue.csv", QUE_COLS)
# reopening: an attachment logged as not saved is picked up, once, when its file appears; the queue line records it
reopened = []
# a person can reopen one position after replacing its file (reopen_requests.csv: attachment_id, requested_by, note): the new file
# is processed once (its fingerprint is new), and the original queue line keeps the link to it
for q in load("reopen_requests.csv", ["attachment_id", "requested_by", "note"]).itertuples():
    ql = que[que.attachment_id == q.attachment_id]
    if not len(ql) or "REOPENED ON REQUEST" in " ".join(ql.reason.astype(str)): continue
    p = os.path.join(S, "inbox", f"{q.attachment_id}__{ql.file.iloc[0]}")
    if os.path.exists(p) and os.path.getsize(p) > 0:
        sh = hashlib.sha256(open(p, "rb").read()).hexdigest()
        items.append(dict(attachment_id=q.attachment_id, email_id=ql.email_id.iloc[0], file=ql.file.iloc[0], path=p, sha256=sh))
        que.loc[ql.index[-1], "reason"] = f"{ql.reason.iloc[-1]}; REOPENED ON REQUEST by {q.requested_by} {now}: file replaced (fingerprint {sh[:12]}), processed in this run"; reopened.append(q.attachment_id)
for qi, q in que[que.reason.astype(str).str.startswith("NOT PROCESSED: attachment listed but not saved") & ~que.reason.astype(str).str.contains("REOPENED")].iterrows():
    p = os.path.join(S, "inbox", f"{q.attachment_id}__{q.file}")
    if os.path.exists(p) and os.path.getsize(p) > 0 and q.attachment_id not in {i["attachment_id"] for i in items}:   # an empty file is not saved yet
        items.append(dict(attachment_id=q.attachment_id, email_id=q.email_id, file=q.file, path=p, sha256=hashlib.sha256(open(p, "rb").read()).hexdigest()))
        que.loc[qi, "reason"] = f"{q.reason}; REOPENED {now}: file saved, processed in this run"; reopened.append(q.attachment_id)
routed = set(pd.concat([reg.sha256, que.sha256]).dropna().astype(str))
seen = set(proc.sha256.dropna().astype(str)); fresh, dups, recovered = [], [], []
for it in items:
    if it["sha256"] in seen: dups.append(it)
    elif it["sha256"] in routed: recovered.append(it)
    else: fresh.append(it)
    seen.add(it["sha256"])
def plog(d, outcome): return dict(sha256=d.get("sha256"), attachment_id=d["attachment_id"], file=d["file"], email_id=d["email_id"], outcome=outcome, time=now)
rows = [plog(d, "DUPLICATE - not processed") for d in dups] + [plog(d, "RECOVERED - already routed before an interrupted run") for d in recovered]
queue_reasons = []
for aid, eid, f, why in not_pdf:
    r = dict({c: None for c in QUE_COLS}, attachment_id=aid, file=f, email_id=eid, processed_at=now, reason=why)
    que = pd.concat([que, pd.DataFrame([r])]); rows.append(plog(dict(attachment_id=aid, email_id=eid, file=f), "QUEUE")); queue_reasons.append((aid, f, r["reason"]))
reg_n = q_n = 0
# 3. extraction and checks (Chapter 5 extractor, v2) on the fresh files only; one bad file never stops the others
if fresh:
    work = tempfile.mkdtemp(); batch = os.path.join(work, "batch"); os.makedirs(batch)
    shutil.copy(os.path.join(x.data, "vendor_master.csv"), work)
    if os.path.exists(os.path.join(x.data, "fx_rates_2026.json")): shutil.copy(os.path.join(x.data, "fx_rates_2026.json"), work)   # booking rates for the approval threshold
    if os.path.isdir(os.path.join(x.data, "contracts")): shutil.copytree(os.path.join(x.data, "contracts"), os.path.join(work, "contracts"))   # contract register: PO exemptions
    for it in fresh:
        dst = os.path.join(batch, f"{it['attachment_id']}.pdf"); shutil.copy(it["path"], dst)
        if hashlib.sha256(open(dst, "rb").read()).hexdigest() != it["sha256"]: sys.exit(f"copy of {it['attachment_id']} does not match its fingerprint")
    out = os.path.join(work, "extracted.csv")
    p = subprocess.run([sys.executable, EXTRACT, batch, out, "--version", "v2"], capture_output=True, text=True)
    renew_lock()
    ext = sf.table(out, dtype={"invoice_no": str, "inv_key": str, "remit_ending": str}).set_index("file") if p.returncode == 0 and os.path.exists(out) else pd.DataFrame()
    # a confirmation counts only if it is complete and could exist at this run: who confirmed it, a valid date no later than
    # the run, vendor and suffix, and not revoked. For a vendor, the latest valid confirmation is the current detail; an older
    # suffix is superseded. Rows that don't count are listed in the run summary.
    conf_notes = []
    conf_all = load("remit_confirmed.csv", ["vendor", "remit_ending", "confirmed_by", "confirmed_on", "revoked"])
    conf_all["on"] = pd.to_datetime(conf_all.confirmed_on.astype(str).str.strip(), format="%Y-%m-%d", errors="coerce")
    # the revoked column has a contract: empty, no, n, false, 0 = in force; yes, y, true, 1, revoked = revoked. Anything else is
    # not read as "in force": the row is not counted and the summary says why.
    rv = conf_all.revoked.map(lambda v: "" if pd.isna(v) else str(v).strip().lower())
    rv_known = rv.isin(["", "no", "n", "false", "0", "yes", "y", "true", "1", "revoked"]); rv_on = rv.isin(["yes", "y", "true", "1", "revoked"])
    valid_c = (conf_all.vendor.notna() & conf_all.remit_ending.notna() & conf_all.confirmed_by.astype(str).str.strip().ne("") & conf_all.confirmed_by.notna()
               & conf_all.on.notna() & (conf_all.on <= now.normalize()) & rv_known & ~rv_on)
    for i, c in conf_all[~valid_c].iterrows():
        conf_notes.append((f"line {i + 2}", f"confirmation not counted ({c.vendor}, ending {c.remit_ending}): " + (f"revoked value '{c.revoked}' is not one this script knows (yes/no)" if not rv_known[i] else "needs who confirmed it, a valid date no later than the run, and not revoked")))
    # the current confirmed detail per vendor: the suffix confirmed on the latest valid date. The file records days, so two
    # suffixes confirmed on that same day can't be put in order, and the order of the rows must not decide: the vendor then
    # has no confirmed detail and every invoice waits until vendor maintenance resolves the conflict.
    latest = conf_all[valid_c].copy(); latest = latest[latest.on == latest.groupby("vendor").on.transform("max")]
    latest["remit_ending"] = latest.remit_ending.astype(str).str.strip()
    conflict = {v for v, grp in latest.groupby("vendor") if grp.remit_ending.nunique() > 1}
    for v in sorted(conflict): conf_notes.append((v, f"two confirmations on the latest date ({latest[latest.vendor == v].on.iloc[0].date()}) name different accounts ({', '.join(sorted(set(latest[latest.vendor == v].remit_ending)))}): no confirmed detail until vendor maintenance resolves it"))
    confirmed = latest[~latest.vendor.isin(conflict)].drop_duplicates(["vendor", "remit_ending"])
    for it in fresh:
        key_file = f"{it['attachment_id']}.pdf"
        base = dict({c: None for c in REG_COLS}, attachment_id=it["attachment_id"], file=it["file"], email_id=it["email_id"], sha256=it["sha256"], processed_at=now)
        if key_file not in ext.index:
            why = "NOT PROCESSED: extraction did not return this file - needs a person"
            que = pd.concat([que, pd.DataFrame([{**{k: v for k, v in base.items() if k != "status"}, "reason": why}])]); q_n += 1
            rows.append(plog(it, "QUEUE")); queue_reasons.append((it["attachment_id"], it["file"], why)); continue
        r = ext.loc[key_file]; exc = [e for e in str(r.exceptions).split("; ") if e and e != "nan" and not e.startswith(("POSSIBLE DUPLICATE", "SECURITY: remit-to"))]
        key = str(r.inv_key) if pd.notna(r.inv_key) else ""
        hist = pd.concat([reg, que])
        # duplicates against everything already processed: same vendor, currency, document type, signed total, invoice digits
        if len(hist) and key:
            same = hist[(hist.vendor == r.vendor_name) & (hist.currency.astype(str) == str(r.currency)) & (hist.doc_type.astype(str) == str(r.doc_type))
                        & (pd.to_numeric(hist.total, errors="coerce").round(2) == round(r.total, 2)) & (hist.inv_key.astype(str) == key)]
            if len(same):
                exc.append(f"POSSIBLE DUPLICATE of {same.attachment_id.iloc[0]} ({same.file.iloc[0]}; same vendor, currency, type, amount, invoice digits) - a reason to review, not proof")
                reg.loc[reg.attachment_id.isin(same.attachment_id), "status"] = "ON HOLD - possible duplicate received later, see approval queue"
        # remit-to: only a person's confirmation makes a suffix known. A suffix seen on documents is observed, never verified by being
        # seen again; one seen on any queued document, whatever the reason it was queued, is still under verification.
        rstat = None
        if pd.notna(r.remit_ending):
            x = str(r.remit_ending); conf = set(confirmed[confirmed.vendor == r.vendor_name].remit_ending.astype(str))
            seen_q = set(que[que.vendor == r.vendor_name].remit_ending.dropna().astype(str)); seen_r = set(reg[reg.vendor == r.vendor_name].remit_ending.dropna().astype(str))
            if r.vendor_name in conflict:
                exc.append("SECURITY: two confirmations on the latest date identify different remit-to accounts for this vendor - on hold until vendor maintenance resolves the conflict"); rstat = "under verification"
            elif x in conf: rstat = "confirmed"
            elif conf:
                exc.append("SECURITY: remit-to account differs from the details a person confirmed for this vendor - verify by phone"); rstat = "under verification"
            elif x in seen_q:
                exc.append("SECURITY: remit-to suffix still under verification (seen on a queued document) - verify by phone"); rstat = "under verification"
            elif (seen_q | seen_r) and x not in seen_r:
                exc.append("SECURITY: remit-to account differs from documents already seen from this vendor - verify by phone"); rstat = "under verification"
            else: rstat = "observed - not verified"
        base.update(vendor=r.vendor_name, doc_type=r.doc_type, invoice_no=r.invoice_no, invoice_date=r.invoice_date, po_number=r.po_number, currency=r.currency,
                    total=r.total, inv_key=key, remit_ending=r.remit_ending, remit_status=rstat)
        if exc:
            que = pd.concat([que, pd.DataFrame([{**{k: v for k, v in base.items() if k != "status"}, "reason": "; ".join(exc)}])]); q_n += 1; outc = "QUEUE"
            queue_reasons.append((it["attachment_id"], it["file"], "; ".join(exc)))
        else: reg = pd.concat([reg, pd.DataFrame([{**base, "status": "Extracted - awaiting AP review"}])]); reg_n += 1; outc = "REGISTER"
        rows.append(plog(it, outc))
    shutil.rmtree(work)
reg[REG_COLS].to_csv(os.path.join(S, "register.csv"), index=False); que[QUE_COLS].to_csv(os.path.join(S, "approval_queue.csv"), index=False)
renew_lock()
pd.concat([proc, pd.DataFrame(rows)]).to_csv(os.path.join(S, "processed_log.csv"), index=False)
# 4. heartbeat: one line per run, whatever happened
run = dict(time=now, emails_seen=len(new), attachments=len(items), duplicates=len(dups), registered=reg_n, queued=q_n + len(not_pdf), canary_seen=canary,
           canary_lookalikes=len(lookalike), emails_without_attachment=len(no_pdf), recovered=len(recovered), reopened=len(reopened),
           canary_email_id=canary_hits[0].email_id if canary else "", canary_received=str(canary_hits[0].received) if canary else "", emails_seen_ids=";".join(new.email_id.astype(str)))
runlog = load("run_log.csv", list(run)); pd.concat([runlog, pd.DataFrame([run])]).to_csv(os.path.join(S, "run_log.csv"), index=False)
print(f"INTAKE RUN {now}: {len(new)} emails, {len(items)} PDFs, {len(dups)} duplicates, {reg_n} to register, {q_n + len(not_pdf)} to approval queue. Canary today: {'seen' if canary else 'not seen'}.")
if fresh and conf_notes: print("remit_confirmed.csv rows not counted:\n" + "\n".join(f"- {l}: {why}" for l, why in conf_notes))
if queue_reasons: print("Queue reasons:\n" + "\n".join(f"- {aid} {f}: {why}" for aid, f, why in queue_reasons))
if lookalike: print("Messages that look like the canary but are not (wrong sender or token; not counted): " + "; ".join(lookalike))
if no_pdf: print("Emails with no attachment (listed for Priya, nothing processed): " + "; ".join(no_pdf))
if reopened: print("Reopened (attachment saved after its email was first read): " + "; ".join(reopened))
if recovered: print(f"Recovered after an interrupted run: {len(recovered)} file(s) already routed, not routed again.")
os.remove(LOCK)
