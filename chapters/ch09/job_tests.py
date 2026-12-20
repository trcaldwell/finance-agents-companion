"""job_tests.py - Tests of the scheduled job's own records (Chapter 9): attempts, messages and terminal statuses.
Each case runs run_month_end.py on a copy of the data, into the same outbox and log, one after another, as a real
schedule would. Run from /chapters/ch09: python job_tests.py  (writes job_tests.txt). Nothing is sent."""
import os, sys, shutil, subprocess, tempfile
import pandas as pd
R = os.path.abspath("../.."); D = f"{R}/data/harborline"; S = f"{R}/skills/bank-reconciliation/scripts"; MAN = f"{R}/chapters/ch12/manifest.csv"
out = []; ok = True
def say(s): print(s); out.append(s)
t = tempfile.mkdtemp(); box, log, recs = f"{t}/outbox", f"{t}/run_log.csv", f"{t}/reconciliations"
def job(data=D, boa="5291585.32", man=MAN):
    p = subprocess.run([sys.executable, f"{S}/run_month_end.py", "--month", "2026-12", "--data", data, "--out", recs, "--log", log, "--outbox", box,
                        "--closing-balance", f"1000={boa}", "--closing-balance", "1020=785591.29", "--manifest", man, "--root", R], capture_output=True, text=True)
    att = open(f"{box}/latest.txt").read().strip(); msgs = sorted(os.listdir(f"{box}/{att}"))
    lg = pd.read_csv(log); line = lg[lg.attempt == att].iloc[0]
    return p.returncode, att, msgs, line, lg
def check(name, cond, detail):
    global ok; ok &= cond; say(f"{name}: {'OK' if cond else 'UNEXPECTED'} - {detail}")
c1, a1, m1, l1, _ = job()
check("1 December run", c1 == 0 and m1 == ["2026-12_Reconciliation_complete.txt"] and l1.result == "reconciled", f"exit {c1}; attempt {a1}; messages {m1}; log {l1.result}")
c2, a2, m2, l2, lg = job(boa="5291586.32")
check("2 Rerun with the BoA control balance +$1", c2 == 1 and a2 != a1 and m2 == ["2026-12_Reconciliation_NOT_run.txt"] and l2.result == "preflight failed"
      and os.listdir(f"{box}/{a1}") == m1, f"exit {c2}; messages of this attempt {m2}; first attempt's folder unchanged {os.listdir(f'{box}/{a1}')}; log {l2.result}")
c3, a3, m3, l3, lg = job(man=f"{t}/no_manifest.csv")
check("3 Manifest missing", c3 == 1 and l3.result == "preflight failed" and "manifest" in l3.reason and m3 == ["2026-12_Reconciliation_NOT_run.txt"],
      f"exit {c3}; log {l3.stage}/{l3.result}: {l3.reason[:90]}; messages {m3}")
open(f"{t}/bad_manifest.csv", "w").write("item;hash\nx;y\n")
c4, a4, m4, l4, lg = job(man=f"{t}/bad_manifest.csv")
check("4 Manifest unreadable (wrong columns)", c4 == 1 and l4.result == "preflight failed", f"exit {c4}; log {l4.result}: {l4.reason[:90]}")
d = f"{t}/d"; shutil.copytree(D, d, ignore=shutil.ignore_patterns("invoices", "ANSWERS", "emails"))
g = pd.read_csv(f"{d}/gl_2026.csv"); i = g[(g.account == 1020) & (g.date >= "2026-12-01")].index[0]; g.loc[i, "amount_local"] += 10; g.to_csv(f"{d}/gl_2026.csv", index=False)
c5, a5, m5, l5, lg = job(data=d)
subj = open(f"{box}/{a5}/{m5[0]}").readline().strip() if m5 else ""
check("5 A December GBP line +GBP 10 in the ledger", c5 == 3 and "1020" in subj and l5.result == "difference", f"exit {c5}; {subj}; log {l5.result}")
term = {"reconciled", "preflight failed", "difference", "failed to run"}
check("6 Every attempt in the log ends with a terminal status", set(lg.result) <= term and len(lg) == 5, f"{len(lg)} attempts: {sorted(set(lg.result))}")
shutil.rmtree(t)
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("job_tests.txt", "w").write("\n".join(out) + "\n"); sys.exit(0 if ok else 1)
