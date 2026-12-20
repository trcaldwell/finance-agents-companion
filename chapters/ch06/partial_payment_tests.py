"""partial_payment_tests.py - SI-52787 (Gulf Coast Chandlery), one case across bank matching and AR.
Run from /chapters/ch06; writes partial_payment_tests.txt. Each case runs reconcile.py v2.1 for November 2026 on a
temporary copy of the dataset, so the original files are never changed."""
import subprocess, sys, os, shutil, tempfile
import pandas as pd
R = "../.."; SRC = f"{R}/data/harborline"; REC = f"{R}/skills/bank-reconciliation/scripts/reconcile.py"; ALIAS = f"{R}/skills/bank-reconciliation/references/aliases.csv"
REC_LINE = 8750          # GL line: Gulf Coast receipt for SI-52787, $47,201.43, recorded Nov 2, deposited Nov 3
def run(mutate):
    tmp = tempfile.mkdtemp(); d = os.path.join(tmp, "data")
    shutil.copytree(SRC, d, ignore=shutil.ignore_patterns("invoices", "contracts", "ANSWERS"))
    gl = pd.read_csv(os.path.join(d, "gl_2026.csv")); gl = mutate(gl); gl.to_csv(os.path.join(d, "gl_2026.csv"), index=False)
    out = os.path.join(tmp, "out")
    subprocess.run([sys.executable, REC, d, ALIAS, out, "--version", "v2.1", "--months", "2026-11"], capture_output=True, text=True, check=True)
    bm = pd.read_csv(os.path.join(out, "bank_matched_v2.1.csv")); lm = pd.read_csv(os.path.join(out, "ledger_matched_v2.1.csv"))
    rec = pd.read_csv(os.path.join(out, "reconciliations_v2.1.csv"))
    dep = bm[bm.bank_txn_id == "BOA001501"]   # LOCKBOX DEPOSIT 004417, Nov 3, $262,254.11: holds the Nov 2 receipts
    shutil.rmtree(tmp); return dep, lm, rec
lines = []
dep, lm, rec = run(lambda g: g)
grp = lm[lm.match.isin(dep.match.dropna())]
ok = dep.match.notna().all() and (grp.line_id == REC_LINE).any() and abs(grp.amount.sum() - dep.amount.sum()) < 0.005
lines.append(f"1 As recorded: Nov 3 lockbox {dep.amount.sum():,.2f} matched to {len(grp)} receipts incl. SI-52787 $47,201.43, sum exact -> {'OK' if ok else 'MISMATCH'}")
ar = pd.read_csv(f"{SRC}/ar_aging_2026-12-31.csv"); open_amt = float(ar.loc[ar.invoice == "SI-52787", "open_amount"].sum())
lines.append(f"2 Commercial balance: SI-52787 still open in AR at {open_amt:,.2f} (78,669.05 - 47,201.43 = 31,467.62) -> {'OK' if abs(open_amt - 31467.62) < 0.005 else 'MISMATCH'}; owner Tom Okafor, dispute in E08, follow-up in the AR review")
dep, lm, rec = run(lambda g: g[g.line_id != REC_LINE])
lines.append(f"3a Receipt missing from the GL: Nov 3 lockbox matched = {dep.match.notna().any()} (expected False, no forced match); November difference {rec.difference.iloc[0]:,.2f} -> {'OK' if dep.match.isna().all() else 'MISMATCH'}")
def short(g):
    g = g.copy(); g.loc[g.line_id == REC_LINE, "debit"] = round(g.loc[g.line_id == REC_LINE, "debit"] - 0.01, 2); return g
dep, lm, rec = run(short)
lines.append(f"3b Receipt one cent short: Nov 3 lockbox matched = {dep.match.notna().any()} (expected False); November difference {rec.difference.iloc[0]:,.2f} -> {'OK' if dep.match.isna().all() else 'MISMATCH'}")
lines.append("4 Customer view (Chapter 10): invoice age 90 days at Dec 31 counted from the invoice date; days past due counted from the due date; $31,467.62 in dispute; no confirmed default. Checked by credit_evidence.py, not by the Reconciler.")
open("partial_payment_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
