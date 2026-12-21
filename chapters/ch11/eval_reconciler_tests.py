"""eval_reconciler_tests.py - Tests of the Reconciler's scorer itself (Chapter 11). Run from /chapters/ch11:
python eval_reconciler_tests.py   (writes eval_reconciler_tests.txt; each case runs on copies of the output files)
The published scores must come out unchanged; an output that can't be scored as it is must not get a score at all."""
import os, sys, json, shutil, subprocess, tempfile
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(os.path.join(HERE, "../.."))
E = f"{R}/evals/reconciler/eval_reconciler.py"; CH6 = f"{R}/chapters/ch06"; DATA = f"{R}/data/harborline"
lines, ok = [], True
def run(change=None, v="v2", frm="2026-10-01", to="2026-12-31", src=CH6, extra=()):
    t = tempfile.mkdtemp(); run_dir = f"{t}/run"; os.makedirs(run_dir)
    for f in (f"bank_matched_{v}.csv", f"ledger_matched_{v}.csv"): shutil.copy(f"{src}/{f}", run_dir)
    if change:
        b = pd.read_csv(f"{run_dir}/bank_matched_{v}.csv", dtype=str, keep_default_na=False); l = pd.read_csv(f"{run_dir}/ledger_matched_{v}.csv", dtype=str, keep_default_na=False)
        b, l = change(b, l); b.to_csv(f"{run_dir}/bank_matched_{v}.csv", index=False); l.to_csv(f"{run_dir}/ledger_matched_{v}.csv", index=False)
    p = subprocess.run([sys.executable, E, run_dir, v, "--from", frm, "--to", to, "--data", DATA, *extra], cwd=t, capture_output=True, text=True)
    j = json.load(open(f"{t}/eval_{v}_{frm[:7]}_{to[:7]}.json")) if p.returncode == 0 else None; shutil.rmtree(t)
    return p.returncode, p.stdout + p.stderr, j
def short(j): return f"{j['correct match']} correct, {j['wrong match']} wrong, {j['missed']} missed, {j['correct exception']} exception, {j['amount_rule_violations']} amount violations, joint {j['id_and_amount_accuracy_pct']}%"
def case(name, want, **kw):
    global ok
    rc, out, j = run(**kw)
    if isinstance(want, dict): good = rc == 0 and all(j[k] == v for k, v in want.items()); got = short(j) if j else out.strip().splitlines()[-1][:200]
    else: good = rc == 3 and want in out and "Traceback" not in out; got = next((l for l in out.splitlines() if want in l), out.strip().splitlines()[-1] if out.strip() else "")[:260]
    ok &= good; lines.append(f"{name}: {'OK' if good else 'UNEXPECTED'}\n    {got}")
lines.append("Published scores, recomputed (amounts from the statement and the ledger)")
case("v2, October to December", {"correct match": 470, "correct exception": 1, "amount_rule_violations": 0, "bank_lines": 471})
case("v1-forced, October to December", {"correct match": 325, "wrong match": 9, "missed": 136, "correct exception": 1, "amount_rule_violations": 15, "id_and_amount_accuracy_pct": 67.9}, v="v1-forced")
case("v1, October to December", {"correct match": 323, "missed": 147, "correct exception": 1}, v="v1")
case("v2, January to September", {"correct match": 1328, "bank_lines": 1328}, frm="2026-01-01", to="2026-09-30")
case("v1, January to September", {"correct match": 945, "missed": 383}, v="v1", frm="2026-01-01", to="2026-09-30")
case("v2.1, January to September", {"correct match": 1328}, v="v2.1", frm="2026-01-01", to="2026-09-30", src=f"{R}/chapters/ch11/run_v2.1")
lines.append("\nOutputs that can't be scored as they are (audit 11/04): no score, a reason")
case("The December fee BOA001656 (-454.63) left out of the bank output", "not in the output at all", change=lambda b, l: (b[b.bank_txn_id != "BOA001656"], l))
case("BOA001656 given a match 9999999 with no ledger group", "matches with no ledger line: ['9999999']", change=lambda b, l: (b.assign(match=["9999999" if i == "BOA001656" else m for i, m in zip(b.bank_txn_id, b.match)]), l))
case("BOA001329 listed twice", "bank lines listed more than once: ['BOA001329']", change=lambda b, l: (pd.concat([b, b[b.bank_txn_id == "BOA001329"]]), l))
def plus100k(b, l):
    b = b.copy(); l = l.copy(); b.loc[b.bank_txn_id == "BOA001329", "amount"] = (b.loc[b.bank_txn_id == "BOA001329", "amount"].astype(float) + 100000).astype(str)
    l.loc[l.line_id == "7851", "amount"] = (l.loc[l.line_id == "7851", "amount"].astype(float) + 100000).astype(str); return b, l
case("100,000 added to BOA001329 and to ledger line 7851 (group 933) in the two outputs, sources untouched", "amounts that differ from the bank statement for ['BOA001329']", change=plus100k)
case("A ledger line listed twice", "ledger lines listed more than once", change=lambda b, l: (b, pd.concat([l, l.iloc[[0]]])))
case("A ledger line ID that isn't in the ledger (123456789)", "neither a cash-account line of the ledger", change=lambda b, l: (b, pd.concat([l, l.iloc[[0]].assign(line_id="123456789")])))
lines.append("\nAmounts taken from the sources: an output without its amount column is scored on the ledger's amounts")
case("v2 without the amount column in the ledger output", {"correct match": 470, "amount_rule_violations": 0}, change=lambda b, l: (b, l.drop(columns="amount")))
case("v1-forced without the amount column in either output (its 15 breaches must still show)", {"wrong match": 9, "amount_rule_violations": 15}, v="v1-forced", change=lambda b, l: (b.drop(columns="amount"), l.drop(columns="amount")))
lines.append("\nPrior-year outstanding checks matched to their own item (whole of 2026)")
case("v2, whole year", {"correct match": 1798, "correct exception": 1}, frm="2026-01-01", to="2026-12-31")
case("The three prior-year items -1, -2, -3 replaced by one ID -1111111", "neither a cash-account line of the ledger nor a prior-year outstanding item: ['-1111111']", frm="2026-01-01", to="2026-12-31",
     change=lambda b, l: (b, l.assign(line_id=["-1111111" if x in ("-1", "-2", "-3") else x for x in l.line_id])))
def swap12(b, l): return b, l.assign(line_id=[{"-1": "-2", "-2": "-1"}.get(x, x) for x in l.line_id]).drop(columns="amount")   # IDs exchanged, no amount column to contradict them
case("Check 10447 matched to the item of check 10448, and the reverse", {"wrong match": 2, "correct match": 1796, "amount_rule_violations": 2}, frm="2026-01-01", to="2026-12-31", change=swap12)
lines.append("\nInvocation")
case("Dates written another way (--from 2026-10-1)", "must be dates written YYYY-MM-DD", frm="2026-10-1")
lines.append("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open(os.path.join(HERE, "eval_reconciler_tests.txt"), "w").write("\n".join(lines) + "\n"); print("\n".join(lines)); sys.exit(0 if ok else 1)
