"""preflight.py - Checks that the inputs for a scheduled month-end reconciliation are complete before it runs.
Usage: python preflight.py BANK_CSV GL_CSV YYYY-MM [--closing-balance AMOUNT] [--inputs FILE ...]
Exit code 0 = all checks passed; 1 = stop and notify (the reconciliation must not run on incomplete data).

--closing-balance is the month-end closing balance from a source independent of the export: the bank's
statement or prior-day balance report. With it, completeness is decided by the balance, not by dates:
a complete file whose last business day had no transactions passes, and a file missing that day's lines fails.
Without it, the script falls back to "the export has a line on the last business day", which can stop a valid
file (a quiet day) and says so.
--inputs lists the other files the reconciliation needs (prior reconciling items, alias table, FX rates):
each must exist and be non-empty; its size and modification time are printed so the run log can record them.
--manifest is the approved manifest (Chapter 12), kept where the agent can't write. Every file the run needs (the
skill's instructions, the scripts, the alias table, the scheduled instruction, the FX policy: REQUIRED_RUN below) must be in
it as a run file and have exactly the approved SHA-256 fingerprint, or the run stops; archive files (eval results) are not
checked at each run. preflight.py can't vouch for itself: run_month_end.py checks its fingerprint before running it, and
the scheduler should run the job from a copy the agent can't write. --root is the
repository root the manifest's paths are relative to (default: three levels above this script).
--account is the GL cash account (1000 operating USD, default; 1020 Barclays GBP, whose export has amount_gbp/balance_gbp).
--tb is the trial balance: the GL export's movement on the account for the month must equal the trial balance's period
activity, a control total from outside the export, so a GL export cut short fails even when it isn't empty.
--require-closing-balance makes the independent closing balance mandatory: without it the run stops. The scheduled
task uses it for every account.
Two kinds of check, reported separately: version integrity (--manifest) and the data checks."""
import hashlib
import sys, os, argparse, datetime as dt, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
from pandas.tseries.offsets import BMonthEnd
a = argparse.ArgumentParser(); a.add_argument("bank"); a.add_argument("gl"); a.add_argument("month")
a.add_argument("--closing-balance", type=float); a.add_argument("--inputs", nargs="*", default=[])
a.add_argument("--account", type=int, default=1000); a.add_argument("--tb"); a.add_argument("--require-closing-balance", action="store_true")
a.add_argument("--manifest"); a.add_argument("--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")); x = a.parse_args()
p = pd.Period(x.month); last_bd = BMonthEnd().rollback(p.end_time.normalize())
try:   # the files are read whole and by contract (source_files): a column that isn't what it should be stops the run here
    b = sf.read(x.bank, kind="bank_gbp" if "amount_gbp" in sf.header(x.bank) else "bank_usd"); g = sf.read(x.gl, kind="gl")
    tb = sf.read(x.tb, kind="trial_balance", dates=False) if x.tb else None
except sf.SourceError as e:
    print(f"-- data checks\nFAIL  Source files readable  ({e})\nPREFLIGHT FAILED: do not reconcile; notify the owner"); sys.exit(1)
b = b.rename(columns={"amount_gbp": "amount", "balance_gbp": "balance"})
bm = b[b.date.dt.to_period("M") == p]; prev = b[b.date < p.start_time]
checks = []
if x.closing_balance is None and x.require_closing_balance:
    checks.append(("Independent closing balance supplied", False, "required for this run and not given: get it from the statement or the balance report"))
elif x.closing_balance is not None:
    last_bal = bm.balance.iloc[-1] if len(bm) else (prev.balance.iloc[-1] if len(prev) else None)
    ok = last_bal is not None and abs(last_bal - x.closing_balance) < 0.005
    checks.append(("Export ends at the bank's independent month-end closing balance", ok,
                   f"export ends at {last_bal}, bank closing balance {x.closing_balance}; last bank date {bm.date.max().date() if len(bm) else None}"))
else:
    checks.append(("Bank statement covers the last business day (no independent closing balance given)", bool(len(bm)) and bm.date.max() >= last_bd,
                   f"last bank date {bm.date.max().date() if len(bm) else None}, last business day {last_bd.date()}; a day with no transactions also fails this check"))
checks.append(("No duplicate bank transaction IDs", not b.bank_txn_id.duplicated().any(), f"{int(b.bank_txn_id.duplicated().sum())} duplicates"))
run = (prev.balance.iloc[-1] if len(prev) else None)
first = bm.iloc[0] if len(bm) else None
cont = first is not None and run is not None and abs(run + first.amount - first.balance) < 0.005
checks.append(("Opening balance continues from prior month", cont, f"prior close {run}, first line {None if first is None else (first.amount, first.balance)}"))
bad = [r.bank_txn_id for (_, r), pb in zip(bm.iloc[1:].iterrows(), bm.balance.iloc[:-1]) if abs(pb + r.amount - r.balance) >= 0.005]
checks.append(("Running balance is consistent line by line", len(bm) > 0 and not bad,
               f"each balance = previous balance + amount; breaks at {bad[:3]}" if bad else "each balance = previous balance + amount"))
gm = g[(g.date.dt.to_period("M") == p) & (g.account == x.account)]
checks.append(("Ledger has cash entries through month end", len(gm) > 0 and gm.date.max() >= last_bd - pd.Timedelta(days=3), f"last GL cash date {gm.date.max().date() if len(gm) else None}"))
if x.tb:
    t = tb[(tb.period == x.month) & (tb.account == x.account)].period_activity.sum()
    gmov = round(float((gm[gm.source != "OPENING"].debit - gm[gm.source != "OPENING"].credit).sum()), 2)
    checks.append(("Ledger export's movement equals the trial balance", abs(gmov - round(float(t), 2)) < 0.005, f"GL export {gmov:,.2f} vs trial balance {float(t):,.2f} for account {x.account}"))
for f in x.inputs:
    ok = os.path.exists(f) and os.path.getsize(f) > 0
    checks.append((f"Input present: {os.path.basename(f)}", ok,
                   f"{os.path.getsize(f)} bytes, modified {dt.datetime.fromtimestamp(os.path.getmtime(f)):%Y-%m-%d %H:%M}" if ok else "missing or empty"))
# files the run needs unchanged: the list is here, not only in the manifest, so a manifest that lost a row still fails
REQUIRED_RUN = ["skills/bank-reconciliation/SKILL.md", "skills/bank-reconciliation/scripts/reconcile.py", "skills/bank-reconciliation/scripts/fx_check.py",
                "skills/bank-reconciliation/scripts/preflight.py", "skills/_shared/source_files.py", "skills/bank-reconciliation/scripts/run_month_end.py",
                "skills/bank-reconciliation/references/aliases.csv", "workflows/scheduled/month-end-reconciliation.md", "data/harborline/policies/fx_policy.md"]
if x.manifest:
    man = sf.table(x.manifest)
    run_rows = man[man.role == "run"] if "role" in man.columns else man.iloc[0:0]
    for rp in REQUIRED_RUN:
        if rp not in set(run_rows.path): checks.append((f"Approved version: {rp}", False, "required for the run and not in the approved manifest as a run file"))
    for r in run_rows.itertuples():
        p = os.path.join(x.root, r.path); h = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
        checks.append((f"Approved version: {r.path}", h == r.sha256, "fingerprint matches the approved manifest" if h == r.sha256 else f"fingerprint {str(h)[:12]}... differs from approved {r.sha256[:12]}...: run the regression suite and get a new release approved"))
print("-- data checks" + ("; then version integrity" if x.manifest else ""))
for name, ok, detail in checks: print(f"{'PASS' if ok else 'FAIL'}  {name}  ({detail})")
ok = all(c[1] for c in checks); print("PREFLIGHT PASSED" if ok else "PREFLIGHT FAILED: do not reconcile; notify the owner")
sys.exit(0 if ok else 1)
