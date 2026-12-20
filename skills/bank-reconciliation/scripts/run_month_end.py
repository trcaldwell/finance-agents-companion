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
Exit 0 reconciled, 1 preflight failed, 3 difference, 4 a step failed to run. Sends nothing: the outbox holds the
messages for the task to send to Tom (and Marcus for a difference)."""
import argparse, os, sys, subprocess, json, shutil, hashlib, tempfile, datetime as dt
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
a = argparse.ArgumentParser()
for k in ("--month", "--data", "--out", "--log", "--outbox", "--manifest"): a.add_argument(k, required=True)
a.add_argument("--closing-balance", action="append", required=True); a.add_argument("--root", default=os.path.join(HERE, "..", "..", ".."))
x = a.parse_args()
BAL = dict(cb.split("=") for cb in x.closing_balance)
ACCOUNTS = {"1000": "bank_boa_operating_2026.csv", "1020": "bank_barclays_gbp_2026.csv"}
ALIASES = os.path.join(HERE, "..", "references", "aliases.csv")
os.makedirs(x.outbox, exist_ok=True)
line = dict(started=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), month=x.month, stage="", result="started", commands="", reason="")
def log_line(**kw):
    line.update(kw); df = pd.read_csv(x.log) if os.path.exists(x.log) and os.path.getsize(x.log) > 2 else pd.DataFrame(columns=list(line))
    df = df[df.started != line["started"]]; pd.concat([df, pd.DataFrame([line])]).to_csv(x.log, index=False)
def alert(subject, body):
    open(os.path.join(x.outbox, f"{x.month}_{subject.split(':')[0].replace(' ', '_')}.txt"), "w").write(f"Subject: {subject}\n\n{body}\n")
def cmd(args):
    line["commands"] += ("; " if line["commands"] else "") + " ".join(os.path.basename(str(p)) if i < 2 else str(p) for i, p in enumerate(args))
    return subprocess.run(args, capture_output=True, text=True)
log_line()
# 1. the checker is checked first: preflight.py must be the approved version before its result means anything
man = pd.read_csv(x.manifest)
pf = os.path.join(HERE, "preflight.py"); row = man[man.path == "skills/bank-reconciliation/scripts/preflight.py"]
if row.empty or hashlib.sha256(open(pf, "rb").read()).hexdigest() != row.sha256.iloc[0]:
    alert("Reconciliation NOT run: preflight not the approved version", "preflight.py is missing from the manifest or differs from it.")
    log_line(stage="preflight", result="failed", reason="preflight.py not the approved version"); sys.exit(1)
outs = []
for acct, bank in ACCOUNTS.items():
    if acct not in BAL:
        alert("Reconciliation NOT run: preflight failed", f"no independent closing balance for account {acct}")
        log_line(stage="preflight", result="failed", reason=f"closing balance missing for {acct}"); sys.exit(1)
    r = cmd([sys.executable, pf, os.path.join(x.data, bank), os.path.join(x.data, "gl_2026.csv"), x.month, "--account", acct,
             "--closing-balance", BAL[acct], "--require-closing-balance", "--tb", os.path.join(x.data, "trial_balance_monthly.csv"),
             "--inputs", ALIASES, os.path.join(x.data, "fx_rates_2026.json"), os.path.join(x.data, "bank_rec_2025-12_outstanding.csv"),
             "--manifest", x.manifest, "--root", x.root])
    outs.append(f"== account {acct}\n{r.stdout}")
    if r.returncode != 0:
        alert("Reconciliation NOT run: preflight failed", "\n".join(outs))
        log_line(stage="preflight", result="failed", reason=f"account {acct}: " + (r.stdout.strip().splitlines() or ["no output"])[-1]); sys.exit(1)
# 2. reconcile and FX check in a work folder; nothing reaches RECS_DIR unless step 3 passes
work = tempfile.mkdtemp()
r1 = cmd([sys.executable, os.path.join(HERE, "reconcile.py"), x.data, ALIASES, work, "--version", "v2.1", "--months", x.month])
r2 = cmd([sys.executable, os.path.join(HERE, "fx_check.py"), x.data, "--out", work, "--month", x.month])
if r1.returncode or r2.returncode or not os.path.exists(os.path.join(work, "reconciliations_v2.1.csv")):
    alert("Reconciliation NOT completed: a step failed", (r1.stdout + r1.stderr + r2.stdout + r2.stderr)[-2000:])
    log_line(stage="reconciliation", result="failed to run", reason="reconcile.py or fx_check.py"); sys.exit(4)
rec = pd.read_csv(os.path.join(work, "reconciliations_v2.1.csv")).set_index("month").loc[x.month]
fxs = json.load(open(os.path.join(work, "fx_check_status.json")))
if round(rec.difference, 2) != 0 or not fxs["gbp_reconciled"]:
    alert(f"Reconciliation difference: {rec.difference:,.2f}", f"BoA difference {rec.difference:,.2f}; Barclays GBP reconciled: {fxs['gbp_reconciled']}. Never adjust, never plug.")
    log_line(stage="reconciliation", result="difference", reason=f"BoA {rec.difference:,.2f}; GBP reconciled {fxs['gbp_reconciled']}"); sys.exit(3)
os.makedirs(x.out, exist_ok=True)
for f in os.listdir(work): shutil.copy(os.path.join(work, f), x.out)
items = pd.read_csv(os.path.join(work, "reconciling_items_v2.1.csv")); items = items[items.month == x.month]
alert("Reconciliation complete", f"Bank {rec.bank_balance:,.2f}; adjusted bank {rec.adjusted_bank:,.2f}; book {rec.book_balance:,.2f}; difference 0.00.\n"
      + items.groupby("category").amount.agg(["count", "sum"]).to_string() + f"\nFX rate exceptions: {fxs['rate_exceptions']}")
log_line(stage="done", result="reconciled", reason=f"{len(items)} items"); shutil.rmtree(work); sys.exit(0)
