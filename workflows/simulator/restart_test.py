"""restart_test.py - Interrupts the intake between two writes and restarts it. Run from /workflows/simulator.
Case: the run routes three invoices to the register and queue, then stops before it writes the processed log and the run log,
leaving its lock file behind. Two hours later the next run starts. Pass = every document has exactly one operational row,
the processed log accounts for every attachment, and nothing was registered twice."""
import os, shutil, subprocess, sys, time, pandas as pd
R = "../.."; D = f"{R}/data/harborline"; SK = f"{R}/skills/invoice-intake/scripts"; ST = "restart_state"
shutil.rmtree(ST, ignore_errors=True); os.makedirs(f"{ST}/inbox")
files = ["V1002_002-2612-1414.pdf", "V1004_004-2611-1306.pdf", "V1001_001-2611-1281.pdf"]
pd.DataFrame([dict(email_id=f"MSG{i}", received="2026-12-01 09:00", sender="supplier", subject="Invoice", attachments=f) for i, f in enumerate(files)]).to_csv(f"{ST}/mailbox_log.csv", index=False)
for i, f in enumerate(files): shutil.copy(f"{D}/invoices/{f}", f"{ST}/inbox/MSG{i}__1__{f}")
run = lambda t: subprocess.run([sys.executable, f"{SK}/intake_run.py", "--state", ST, "--data", D, "--now", t], capture_output=True, text=True)
print("Run 1:", run("2026-12-01 10:00").stdout.splitlines()[0])
# the interruption: register and queue were written, the processed log and run log were not, the lock was left behind
for f in ("processed_log.csv", "run_log.csv"): os.remove(f"{ST}/{f}")
open(f"{ST}/run.lock", "w").write("interrupted"); old = time.time() - 3 * 3600; os.utime(f"{ST}/run.lock", (old, old))
r2 = run("2026-12-01 12:00"); print("Run 2:", "\n       ".join(r2.stdout.splitlines()))
rd = lambda f: pd.read_csv(f) if os.path.getsize(f) > 2 else pd.DataFrame(columns=["file"])
reg = rd(f"{ST}/register.csv"); q = rd(f"{ST}/approval_queue.csv"); pl = rd(f"{ST}/processed_log.csv")
rows = pd.concat([reg[["file"]], q[["file"]]]); per_doc = rows.file.value_counts()
ok = (per_doc == 1).all() and len(per_doc) == len(files) and set(pl.file) == set(files)
print(f"Register rows {len(reg)}, queue rows {len(q)}, rows per document {per_doc.to_dict()}; processed log: {pl.outcome.tolist()}")
open(f"{ST}/run.lock", "w").write("running"); r3 = run("2026-12-01 13:00")   # a run still in progress: fresh lock
print("Run 3 (another run holds a fresh lock):", r3.stdout.strip(), f"exit {r3.returncode}")
ok = ok and r3.returncode == 2
print("RESTART TEST", "PASSED" if ok else "FAILED")
shutil.rmtree(ST)
