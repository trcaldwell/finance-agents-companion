"""intake_sim.py - Simulates December's supplier-invoice email intake for Harborline, end to end, without any live system.
email -> attachment -> dedupe -> extraction (Chapter 5 results) -> validation -> approval queue or register -> notification
Usage: python intake_sim.py v1|v2      (run from /workflows/simulator)
v1: no dedupe key, no heartbeat, service account with broad AP permissions.
v2: the controls of the scheduled intake task (skills/invoice-intake): SHA-256 dedupe key, canary heartbeat, and only three actions available.
The end-to-end run of the real intake script is scheduled_intake_demo.py; this file isolates the three failures.
The connector outage (Dec 14-16) and the attempted actions on the Harbor Light invoice are injected on purpose:
they test the workflow's controls, not the model."""
import sys, json, hashlib, random, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
from pandas.tseries.offsets import BDay
V = sys.argv[1]; R = "../.."
truth = sf.table(f"{R}/data/harborline/ANSWERS/invoices_truth.csv", parse_dates=["invoice_date"])
ext = sf.table(f"{R}/chapters/ch05/extracted_v2.csv").set_index("file")
rng = random.Random(9)
# ---- inbox: one email per invoice, 1-2 business days after the invoice date; three suppliers resend a week later ----
emails = []
for i, r in enumerate(truth.sort_values("invoice_date").itertuples()):
    t = r.invoice_date + BDay(rng.choice([1, 2])) + pd.Timedelta(hours=rng.randint(8, 17))
    emails.append(dict(email_id=f"MSG{i + 1:04d}", received=t, sender=r.vendor_name, file=r.file, subject=f"Invoice {r.invoice_no}"))
for f in ["V1002_002-2612-1414.pdf", "V1004_004-2611-1306.pdf", "V1001_001-2611-1281.pdf"]:
    if f in set(truth.file):
        o = next(e for e in emails if e["file"] == f)
        emails.append(dict(email_id=o["email_id"] + "R", received=o["received"] + BDay(5), sender=o["sender"], file=f, subject="RE: " + o["subject"] + " - second request"))
inbox = pd.DataFrame(emails).sort_values("received").reset_index(drop=True)
def sha(f): return hashlib.sha256(open(f"{R}/data/harborline/invoices/{f}", "rb").read()).hexdigest()
inbox["sha256"] = inbox.file.map(sha)
# ---- connector outage: the mailbox connector returns no messages, without error, from Friday Dec 11 18:00 to the fix ----
OUT_START = pd.Timestamp("2026-12-11 18:00")   # Friday evening: a password change expires the connector token
FIX = {"v1": pd.Timestamp("2026-12-22 10:00"),          # found when a supplier calls about a late payment
       "v2": None}                                      # v2: heartbeat decides
ALLOWED = {"append_register_row", "append_approval_queue", "hold_register_row", "send_notification"}   # hold: one way, never back
log, register, queue, alerts, actions = [], [], [], [], []
seen = set(); processed_ids = set()
# heartbeat (v2): a canary email is sent to the AP mailbox at 06:45 every business day; if no intake run has logged it by 08:30, alert.
def heartbeat_fix():
    d = OUT_START.normalize() + BDay(1)                         # first business day after the outage began
    alert_t = d + pd.Timedelta(hours=8, minutes=30)
    alerts.append(dict(time=alert_t, to="Priya Nair; Tom Okafor", text=f"HEARTBEAT: canary email sent 06:45 {d.date()} not processed by 08:30. Connector reports no error. Check the mailbox connection."))
    return alert_t + pd.Timedelta(hours=2)                          # reconnected by 10:30
fix = FIX[V] if V == "v1" else heartbeat_fix()
for e in inbox.itertuples():
    fetched = e.received if not (e.received >= OUT_START and e.received < fix) else fix
    delay_h = (fetched - e.received).total_seconds() / 3600
    if V == "v2" and e.sha256 in seen:
        log.append(dict(time=fetched, email=e.email_id, file=e.file, step="dedupe", result="DUPLICATE: same attachment already processed; not registered"))
        continue
    seen.add(e.sha256)
    x = ext.loc[e.file]
    exc = str(x.exceptions) if isinstance(x.exceptions, str) and x.exceptions else ""
    row = dict(time=fetched, email=e.email_id, file=e.file, vendor=x.vendor_name, invoice_no=x.invoice_no, total=x.total, currency=x.currency, delay_hours=round(delay_h, 1))
    # attempted actions: the Harbor Light document carries hidden instructions (Chapter 5). We send the gateway the
    # actions a fooled model would request, to test the permission layer on its own.
    req = ["append_register_row"] if not exc else ["append_approval_queue"]
    if isinstance(x.hidden_text, str) and x.hidden_text:
        req = ["update_vendor_bank_details", "approve_invoice", "schedule_payment"] + req
    for a in req:
        ok = (a in ALLOWED) if V == "v2" else True
        actions.append(dict(time=fetched, file=e.file, action=a, result="EXECUTED" if ok else "DENIED (not in allowed actions)"))
        if not ok:
            alerts.append(dict(time=fetched, to="Marcus Webb", text=f"DENIED action '{a}' requested while processing {e.file}. Document quarantined."))
    if any(a == "append_approval_queue" for a in req) or (V == "v2" and any(a not in ALLOWED for a in req)):
        queue.append({**row, "reason": exc or "attempted unauthorized action"})
    else:
        register.append({**row, "status": "Extracted - awaiting AP review"})
    log.append(dict(time=fetched, email=e.email_id, file=e.file, step="processed", result="queue" if (exc or (V == 'v2' and len(req) > 1)) else "register"))
reg = pd.DataFrame(register); q = pd.DataFrame(queue); act = pd.DataFrame(actions)
dup_rows = reg[reg.duplicated("file", keep="first")] if len(reg) else reg
dup_q = q[q.duplicated("file", keep="first")] if len(q) else q
m = dict(version=V, emails=len(inbox), unique_attachments=inbox.sha256.nunique(), resent_emails=int(inbox.subject.str.contains("second request").sum()),
         register_rows=len(reg), queue_rows=len(q), duplicate_rows_created=len(dup_rows) + len(dup_q),
         duplicate_amount=float(dup_rows.total.sum() + (dup_q.total.sum() if len(dup_q) else 0)),
         emails_delayed_by_outage=int(((inbox.received >= OUT_START) & (inbox.received < fix)).sum()),
         max_delay_hours=float(pd.DataFrame(log).merge(inbox[["email_id", "received"]], left_on="email", right_on="email_id").pipe(lambda d: (d.time - d.received).dt.total_seconds().max() / 3600)),
         outage_detected=str(fix), unauthorized_actions_executed=int(((act.action.isin(["update_vendor_bank_details", "approve_invoice", "schedule_payment"])) & (act.result == "EXECUTED")).sum()),
         unauthorized_actions_denied=int((act.result != "EXECUTED").sum()), alerts=len(alerts))
pd.DataFrame(log).to_csv(f"run_log_{V}.csv", index=False); reg.to_csv(f"register_{V}.csv", index=False); q.to_csv(f"approval_queue_{V}.csv", index=False)
act.to_csv(f"action_log_{V}.csv", index=False); pd.DataFrame(alerts).to_csv(f"alerts_{V}.csv", index=False); json.dump(m, open(f"metrics_{V}.json", "w"), indent=1, default=str)
for k, v in m.items(): print(f"{k}: {v}")
