"""heartbeat_check.py - Was today's canary email processed? Run by the heartbeat-check task at 08:30 on business days
(US Eastern time, America/New_York, daylight saving included), after the 07:00 and 08:00 intake runs have had time to
finish. The canary is sent at 06:45 by a task that also writes its sender and the day's token to canary_expected.csv;
intake_run.py counts the canary only if the whole sender and the whole subject ("HARBORLINE CANARY <date> <token>") match
and it was received today from 06:00 (a message with the right subject from anyone else, a token inside a longer word, or
yesterday's message with today's date in the subject is listed as a lookalike and not counted). This check then requires
the evidence of today's event in the run log: the canary's email ID and a receipt time dated today.
What an OK proves: the mailbox connection delivered today's message and the intake ran. It doesn't prove that
attachments are saved, read by OCR, written to the register, or that alerts reach anyone: that needs the separate
weekly test with a synthetic invoice sent to a test destination, and the delay and no-start tests (Chapter 9).
Usage: python heartbeat_check.py --state STATE_DIR [--now 2026-12-14T08:30]
Exit 0 = healthy: the task sends the one-line OK to Priya and Tom, so a missing message means the check itself didn't run.
Exit 1 = alert: the task sends the printed message to Priya and Tom."""
import argparse, os, sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
a = argparse.ArgumentParser(); a.add_argument("--state"); a.add_argument("--now"); x = a.parse_args()
now = pd.Timestamp(x.now) if x.now else pd.Timestamp.now(tz="America/New_York").tz_localize(None); today = now.normalize()
p = os.path.join(x.state, "run_log.csv")
log = sf.table(p, parse_dates=["time"]) if os.path.exists(p) else pd.DataFrame(columns=["time", "canary_seen", "canary_received"])
if "canary_received" not in log: log["canary_received"] = None
runs_today = log[(log.time >= today) & (log.time <= now)]
rec = pd.to_datetime(runs_today.canary_received, errors="coerce")
ids = runs_today.canary_email_id if "canary_email_id" in runs_today else pd.Series(None, index=runs_today.index)
# the evidence must be consistent in itself: an email ID, received today from 06:00, and no later than the run that saw it
valid = runs_today.canary_seen.astype(str).eq("True") & ids.astype(str).str.strip().ne("") & ids.notna() & ids.astype(str).ne("nan") \
        & rec.ge(today + pd.Timedelta(hours=6)) & rec.le(runs_today.time) & runs_today.time.le(now)
ok_canary = bool(valid.any())
claimed = bool(runs_today.canary_seen.astype(str).eq("True").any())
if len(runs_today) and ok_canary: print(f"HEARTBEAT OK {now}: {len(runs_today)} run(s) today, canary from the expected sender with today's token processed (connectivity only)."); sys.exit(0)
why = ("no intake run has happened today" if not len(runs_today) else
       f"{len(runs_today)} run(s) today claim the canary, but the log is inconsistent (no email ID, received before 06:00 or after the run that saw it)" if claimed else
       f"{len(runs_today)} run(s) today, but the canary sent at 06:45 was not seen")
print(f"HEARTBEAT FAILED {now}: {why}. The mailbox connection may be failing without an error. Check the connector and reprocess unread emails."); sys.exit(1)
