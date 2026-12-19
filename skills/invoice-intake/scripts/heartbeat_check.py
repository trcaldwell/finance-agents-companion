"""heartbeat_check.py - Was today's canary email processed? Run by the heartbeat-check task at 08:30 on business days
(US Eastern time), after the 07:00 and 08:00 intake runs have had time to finish. The canary is sent at 06:45.
Usage: python heartbeat_check.py --state STATE_DIR [--now 2026-12-14T08:30]
Exit 0 = healthy: the task sends the one-line OK to Priya and Tom, so a missing message means the check itself didn't run.
Exit 1 = alert: the task sends the printed message to Priya and Tom."""
import argparse, os, sys, pandas as pd
a = argparse.ArgumentParser(); a.add_argument("--state"); a.add_argument("--now"); x = a.parse_args()
now = pd.Timestamp(x.now) if x.now else pd.Timestamp.now(); today = now.normalize()
p = os.path.join(x.state, "run_log.csv")
log = pd.read_csv(p, parse_dates=["time"]) if os.path.exists(p) else pd.DataFrame(columns=["time", "canary_seen"])
runs_today = log[(log.time >= today) & (log.time <= now)]
ok_canary = bool(runs_today.canary_seen.astype(str).eq("True").any())
if len(runs_today) and ok_canary: print(f"HEARTBEAT OK {now}: {len(runs_today)} run(s) today, canary processed."); sys.exit(0)
why = "no intake run has happened today" if not len(runs_today) else f"{len(runs_today)} run(s) today, but the canary sent at 06:45 was not seen"
print(f"HEARTBEAT FAILED {now}: {why}. The mailbox connection may be failing without an error. Check the connector and reprocess unread emails."); sys.exit(1)
