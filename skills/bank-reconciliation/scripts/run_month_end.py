"""run_month_end.py - The scheduled month-end reconciliation as one deterministic job (Chapter 9). The scheduled task's
prompt runs this script; the order and the stops are code, not instructions a model could skip.
Usage: python run_month_end.py --month 2026-12 --data DATA_DIR --out RECS_DIR --log run_log.csv --outbox OUTBOX_DIR
       --closing-balance 1000=5291585.32 --closing-balance 1020=785591.29 --manifest MANIFEST [--root REPO_ROOT]
Steps: 0 open a run_log line; 1 check preflight.py's own fingerprint against the manifest, then run preflight for every
account with the job's mandatory options (--account, --closing-balance, --require-closing-balance, --tb, --inputs,
--manifest); on any failure: stop, never call the reconciler, write the alert to the outbox, close the log line;
2 reconcile.py --version v2.1 for the month and fx_check.py for the GBP account, in a work folder;
3 a difference other than 0.00 stops the job with an alert; 4 otherwise copy the results to RECS_DIR and write the summary
to the outbox; 5 close the log line. Every command the job runs is recorded in the log line.
Exit 0 reconciled, 1 preflight failed (or the manifest is missing, unreadable or incomplete), 3 difference, 4 a step
failed to run. Sends nothing: the outbox holds the messages for the task to send to Tom (and Marcus for a difference).
Every run is an attempt with its own ID (month and start time). The log line, the result files and the messages carry
it; the messages of the attempt are written to OUTBOX/<attempt>/ and only those are to be sent; outbox/latest.txt names
the attempt to send. Earlier attempts stay in their folders, never overwritten. Every attempt ends with a terminal status
in the log (reconciled, preflight failed, difference, failed to run), whatever the error.
First run: the opening check needs the previous month's statement and a verified prior close. On the first month of a
data set there is none, so preflight stops: run the first month only after the prior close has been verified by hand
(that prerequisite is separate from the retrospective replay of the year, which is not this job)."""
import argparse, os, sys, subprocess, json, shutil, hashlib, tempfile, datetime as dt
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
HERE = os.path.dirname(os.path.abspath(__file__))
a = argparse.ArgumentParser()
for k in ("--month", "--data", "--out", "--log", "--outbox", "--manifest"): a.add_argument(k, required=True)
a.add_argument("--closing-balance", action="append", required=True); a.add_argument("--root", default=os.path.join(HERE, "..", "..", ".."))
x = a.parse_args()
BAL = dict(cb.split("=") for cb in x.closing_balance)
ACCOUNTS = {"1000": "bank_boa_operating_2026.csv", "1020": "bank_barclays_gbp_2026.csv"}
ALIASES = os.path.join(HERE, "..", "references", "aliases.csv")
NOW = dt.datetime.now(); ATTEMPT = f"{x.month}_{NOW.strftime('%Y%m%dT%H%M%S%f')}"
BOX = os.path.join(x.outbox, ATTEMPT); os.makedirs(BOX, exist_ok=True)
line = dict(attempt=ATTEMPT, started=NOW.strftime("%Y-%m-%d %H:%M:%S"), month=x.month, stage="", result="started", commands="", reason="")
def log_line(**kw):
    line.update(kw); df = sf.table(x.log) if os.path.exists(x.log) and os.path.getsize(x.log) > 2 else pd.DataFrame(columns=list(line))
    if "attempt" not in df.columns: df["attempt"] = ""
    df = df[df.attempt != ATTEMPT]; pd.concat([df, pd.DataFrame([line])]).to_csv(x.log, index=False)
def alert(subject, body):
    open(os.path.join(BOX, f"{x.month}_{subject.split(':')[0].replace(' ', '_')}.txt"), "w").write(f"Subject: {subject}\nAttempt: {ATTEMPT}\n\n{body}\n")
    open(os.path.join(x.outbox, "latest.txt"), "w").write(ATTEMPT + "\n")
def stop(code, subject, body, **kw):
    alert(subject, body); log_line(**kw); sys.exit(code)
def _hook(t, v, tb):   # any error not foreseen still ends the attempt with a terminal status and a message
    alert("Reconciliation NOT completed: job error", f"{t.__name__}: {v}"); log_line(result="failed to run", reason=f"{t.__name__}: {v}"); sys.__excepthook__(t, v, tb)
sys.excepthook = _hook
def cmd(args):
    line["commands"] += ("; " if line["commands"] else "") + " ".join(os.path.basename(str(p)) if i < 2 else str(p) for i, p in enumerate(args))
    return subprocess.run(args, capture_output=True, text=True)
log_line()
# 1. the checker is checked first: preflight.py must be the approved version before its result means anything
try:
    man = sf.table(x.manifest)
    if not {"path", "sha256"} <= set(man.columns) or man.empty: raise ValueError("no path and sha256 columns, or no rows")
except Exception as e:
    stop(1, "Reconciliation NOT run: manifest missing or unreadable", f"{x.manifest}: {e}", stage="preflight", result="preflight failed", reason=f"manifest: {e}")
pf = os.path.join(HERE, "preflight.py"); row = man[man.path == "skills/bank-reconciliation/scripts/preflight.py"]
if row.empty or hashlib.sha256(open(pf, "rb").read()).hexdigest() != row.sha256.iloc[0]:
    stop(1, "Reconciliation NOT run: preflight not the approved version", "preflight.py is missing from the manifest or differs from it.",
         stage="preflight", result="preflight failed", reason="preflight.py not the approved version")
outs = []
for acct, bank in ACCOUNTS.items():
    if acct not in BAL:
        stop(1, "Reconciliation NOT run: preflight failed", f"no independent closing balance for account {acct}", stage="preflight", result="preflight failed", reason=f"closing balance missing for {acct}")
    r = cmd([sys.executable, pf, os.path.join(x.data, bank), os.path.join(x.data, "gl_2026.csv"), x.month, "--account", acct,
             "--closing-balance", BAL[acct], "--require-closing-balance", "--tb", os.path.join(x.data, "trial_balance_monthly.csv"),
             "--inputs", ALIASES, os.path.join(x.data, "fx_rates_2026.json"), os.path.join(x.data, "bank_rec_2025-12_outstanding.csv"),
             "--manifest", x.manifest, "--root", x.root])
    outs.append(f"== account {acct}\n{r.stdout}")
    if r.returncode != 0:
        stop(1, "Reconciliation NOT run: preflight failed", "\n".join(outs), stage="preflight", result="preflight failed",
             reason=f"account {acct}: " + (r.stdout.strip().splitlines() or ["no output"])[-1])
# 2. reconcile and FX check in a work folder; nothing reaches RECS_DIR unless step 3 passes
work = tempfile.mkdtemp()
r1 = cmd([sys.executable, os.path.join(HERE, "reconcile.py"), x.data, ALIASES, work, "--version", "v2.1", "--months", x.month])
r2 = cmd([sys.executable, os.path.join(HERE, "fx_check.py"), x.data, "--out", work, "--month", x.month, "--evidence-through", NOW.strftime("%Y-%m-%d")])   # the month cuts the transactions; evidence about them counts up to the day of the run
try:
    if r1.returncode or r2.returncode or not os.path.exists(os.path.join(work, "reconciliations_v2.1.csv")): raise RuntimeError("reconcile.py or fx_check.py did not complete")
    rec = sf.table(os.path.join(work, "reconciliations_v2.1.csv")).set_index("month").loc[x.month]
    fxs = json.load(open(os.path.join(work, "fx_check_status.json")))
except Exception as e:
    stop(4, "Reconciliation NOT completed: a step failed", f"{e}\n" + (r1.stdout + r1.stderr + r2.stdout + r2.stderr)[-2000:], stage="reconciliation", result="failed to run", reason=str(e))
bad = ([f"1000 BoA difference {rec.difference:,.2f}"] if round(rec.difference, 2) != 0 else []) + \
      ([f"1020 Barclays GBP not reconciled: {fxs['gbp_unmatched_lines']} unmatched lines, closing difference GBP {fxs['gbp_closing_difference']:,.2f}"] if not fxs["gbp_reconciled"] else [])
if bad:
    stop(3, "Reconciliation difference: " + "; ".join(b.split(":")[0] if "GBP" in b else b for b in bad), "; ".join(bad) + ". Never adjust, never plug.",
         stage="reconciliation", result="difference", reason="; ".join(bad))
out = os.path.join(x.out, ATTEMPT); os.makedirs(out, exist_ok=True)
for f in os.listdir(work): shutil.copy(os.path.join(work, f), out)
for f in os.listdir(work): shutil.copy(os.path.join(work, f), x.out)   # the latest reconciled attempt, where the next steps read it
open(os.path.join(x.out, "attempt.txt"), "w").write(ATTEMPT + "\n")
items = sf.table(os.path.join(work, "reconciling_items_v2.1.csv")); items = items[items.month == x.month]
fx_line = (f"\nFX exceptions: {fxs['rate_exceptions']} rate in the history; open: {fxs.get('open_new_this_month', 0)} new this month, {fxs.get('open_from_earlier', 0)} from earlier; "
           f"{fxs.get('rate_exceptions_resolved', 0)} resolved, {fxs.get('awaiting_posting', 0)} proposed and awaiting posting; unresolved in all (open + awaiting posting) {fxs.get('unresolved_exceptions', 0)}; "
           f"bank confirmations used {fxs.get('confirmations_used', 0)}, not counted {len(fxs.get('confirmations_not_counted', []))} (evidence read through {fxs.get('evidence_through', 'n/a')}); "
           f"{fxs.get('data_exceptions', 0)} data quality, {fxs.get('benchmark_exceptions', 0)} without benchmark; GBP opening {fxs.get('opening', 'n/a')}")
alert("Reconciliation complete", f"Bank {rec.bank_balance:,.2f}; adjusted bank {rec.adjusted_bank:,.2f}; book {rec.book_balance:,.2f}; difference 0.00.\n"
      + items.groupby("category").amount.agg(["count", "sum"]).to_string() + fx_line)
log_line(stage="done", result="reconciled", reason=f"{len(items)} items"); shutil.rmtree(work); sys.exit(0)
