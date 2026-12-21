"""scheduled_intake_demo.py - Runs the model-only intake (skills/invoice-intake) end to end on Harborline's invoice emails.
The mailbox step (the agent saving attachments) is simulated from the 60 PDFs; everything after it is the real script.
Schedule: intake hourly at :00, 07:00-19:00 on business days; canary 06:45 and heartbeat check 08:30 on business days in December.
Injected: the mailbox connector returns nothing, without error, from Friday Dec 11 18:00 until someone reconnects it.
Usage (from /workflows/simulator): python scheduled_intake_demo.py"""
import os, shutil, subprocess, sys, random, json, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
from pandas.tseries.offsets import BDay
R = "../.."; D = f"{R}/data/harborline"; SK = f"{R}/skills/invoice-intake/scripts"; ST = "intake_state"
shutil.rmtree(ST, ignore_errors=True); os.makedirs(f"{ST}/inbox")
truth = sf.table(f"{D}/ANSWERS/invoices_truth.csv", parse_dates=["invoice_date"]); rng = random.Random(9)
em = []; canary_expected = []
for i, r in enumerate(truth.sort_values("invoice_date").itertuples()):
    em.append(dict(email_id=f"MSG{i + 1:04d}", received=r.invoice_date + BDay(rng.choice([1, 2])) + pd.Timedelta(hours=rng.randint(8, 17), minutes=rng.randint(0, 59)), sender=r.vendor_name, subject=f"Invoice {r.invoice_no}", attachments=r.file))
for f in ["V1002_002-2612-1414.pdf", "V1004_004-2611-1306.pdf", "V1001_001-2611-1281.pdf"]:
    o = next(e for e in em if e["attachments"] == f); em.append({**o, "email_id": o["email_id"] + "R", "received": o["received"] + BDay(5), "subject": "RE: " + o["subject"] + " - second request"})
for d in pd.bdate_range("2026-12-01", "2026-12-31"):
    tok = f"{rng.randrange(16**8):08x}"   # the canary task writes its sender and the day's token for the intake to check
    em.append(dict(email_id=f"CANARY-{d.date()}", received=d + pd.Timedelta(hours=6, minutes=45), sender="ap-automation@harborline.com", subject=f"HARBORLINE CANARY {d.date()} {tok}", attachments=""))
    canary_expected.append(dict(date=str(d.date()), sender="ap-automation@harborline.com", token=tok))
em = pd.DataFrame(em).sort_values("received").reset_index(drop=True)
pd.DataFrame(canary_expected).to_csv(f"{ST}/canary_expected.csv", index=False)
OUT_START = pd.Timestamp("2026-12-11 18:00"); fixed_at = None
def schedule():
    for d in pd.bdate_range("2026-09-23", "2026-12-31"):
        for h in range(7, 20): yield ("intake", d + pd.Timedelta(hours=h))
        if d >= pd.Timestamp("2026-12-01"): yield ("heartbeat", d + pd.Timedelta(hours=8, minutes=30))
logged = set(); alerts = []; fetch_time = {}
def outage(t): return t >= OUT_START and (fixed_at is None or t < fixed_at)
for kind, t in sorted(schedule(), key=lambda x: x[1]):
    if kind == "heartbeat":
        r = subprocess.run([sys.executable, f"{SK}/heartbeat_check.py", "--state", ST, "--now", str(t)], capture_output=True, text=True)
        if r.returncode:
            alerts.append(dict(time=t, message=r.stdout.strip()))
            if fixed_at is None and outage(t): fixed_at = t + pd.Timedelta(hours=2)    # Priya reconnects the mailbox by 10:30
        continue
    new = em[(em.received <= t) & ~em.email_id.isin(logged)]
    if outage(t): new = new.iloc[0:0]                      # connector silently returns nothing
    if len(new) == 0 and not (t.hour == 7): continue      # empty runs change nothing except the run log; skipped to save time
    for e in new.itertuples():
        if e.attachments: shutil.copy(f"{D}/invoices/{e.attachments}", f"{ST}/inbox/{e.email_id}__1__{e.attachments}")
        logged.add(e.email_id); fetch_time[e.email_id] = t
    ml = em[em.email_id.isin(logged)]
    ml.to_csv(f"{ST}/mailbox_log.csv", index=False)
    subprocess.run([sys.executable, f"{SK}/intake_run.py", "--state", ST, "--data", D, "--now", str(t)], check=True, capture_output=True)
reg = sf.table(f"{ST}/register.csv"); q = sf.table(f"{ST}/approval_queue.csv"); pl = sf.table(f"{ST}/processed_log.csv")
inv = em[em.attachments != ""].copy(); inv["fetched"] = inv.email_id.map(fetch_time); inv["delay_h"] = (inv.fetched - inv.received).dt.total_seconds() / 3600
normal = inv[~((inv.received >= OUT_START) & (inv.received < (fixed_at or OUT_START)))]
m = dict(emails=len(inv), register_rows=len(reg), queue_rows=len(q), duplicates_logged=int((pl.outcome.str.startswith("DUPLICATE")).sum()),
         duplicate_register_rows=int(reg.file.duplicated().sum() + q.file.duplicated().sum()), outage_detected=str(alerts[0]["time"]) if alerts else None,
         connector_fixed=str(fixed_at), delayed_by_outage=int(((inv.received >= OUT_START) & (inv.received < fixed_at)).sum()) if fixed_at else 0,
         median_delay_hours=round(float(normal.delay_h.median()), 2), max_delay_hours_normal=round(float(normal.delay_h.max()), 1),
         max_delay_hours_all=round(float(inv.delay_h.max()), 1), alerts=len(alerts), runs_logged=len(sf.table(f"{ST}/run_log.csv")))
json.dump(m, open("metrics_scheduled_intake.json", "w"), indent=1); pd.DataFrame(alerts).to_csv("alerts_scheduled_intake.csv", index=False)
for k, v in m.items(): print(f"{k}: {v}")
print(alerts[:2])
