"""audit11_acceptance.py - The proofs of audit 11, run as the audit describes them, on copies, against the current code.
Written from the audit's own steps, separately from the suites that test the same fixes, so that each finding is closed by
the proof that opened it. Run from the repository root: python tools/audit11_acceptance.py  (writes tools/audit11_acceptance.txt)"""
import os, sys, json, shutil, subprocess, tempfile, zipfile, csv, io
import pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); D = f"{ROOT}/data/harborline"; PY = sys.executable
VC = f"{ROOT}/skills/variance-commentary/scripts"; lines, ok = [], True
def say(ref, what, good, seen):
    global ok
    ok &= good; lines.append(f"{ref} {what}: {'CLOSED' if good else 'STILL OPEN'}\n    {seen}")
def august(change=None, args=()):
    """Copy of the three files; the calculation; a table built from its output (material lines and OTHER); the tie-out."""
    t = tempfile.mkdtemp(); d = f"{t}/d"; os.makedirs(d); os.makedirs(f"{t}/w")
    for f in ("trial_balance_monthly.csv", "budget_2026.csv", "chart_of_accounts.csv"): shutil.copy(f"{D}/{f}", d)
    if change: change(d)
    p = subprocess.run([PY, f"{VC}/compute_variances.py", "2026-08", d, *args], cwd=f"{t}/w", capture_output=True, text=True)
    if p.returncode: shutil.rmtree(t); return "stopped", (p.stdout + p.stderr).strip().splitlines()[-1][:220]
    v = pd.read_csv(f"{t}/w/variances_2026-08.csv"); m = v[v.material == True]; imp = lambda r: r.variance if r["type"] == "Revenue" else -r.variance
    tot = round(sum(imp(r) for _, r in v.iterrows()), 2); lst = round(sum(imp(r) for _, r in m.iterrows()), 2)
    pd.DataFrame([dict(account=str(r.account), budget=r.budget, actual=r.actual, variance=r.variance, variance_pct="" if r.budget == 0 else r.variance_pct) for _, r in m.iterrows()]
                 + [dict(account="OTHER", budget="", actual="", variance=round(tot - lst, 2), variance_pct="")]).to_csv(f"{t}/w/t.csv", index=False)
    q = subprocess.run([PY, f"{VC}/tie_out.py", "2026-08", "t.csv", d], cwd=f"{t}/w", capture_output=True, text=True); shutil.rmtree(t)
    return ("PASS" if q.returncode == 0 else "tie-out failed"), f"total {tot:,.2f}; {q.stdout.strip().splitlines()[-1][:100]}"
def budget_bytes(fn): return lambda d: (lambda p: (lambda b: open(p, "wb").write(fn(b)))(open(p, "rb").read()))(f"{d}/budget_2026.csv")
def dup(first, second, lead=b"", nl=b"\n", bom=b""):
    def fn(b):
        out = []
        for i, l in enumerate(b.decode().splitlines()):
            c = l.split(",")
            out.append(l + ",budget_usd" if i == 0 else ",".join(c[:3] + [first, second]) if c[:2] == ["2026-08", "6100"] else l + "," + c[3])
        return bom + lead + nl.join(x.encode() for x in out) + nl
    return fn
# 01 A
r = august(); say("01 A", "August as published", r[0] == "PASS" and "-104,694.59" in r[1], r[1])
for name, ch in (("budget_usd twice, header on line 1", dup("68500.0", "0.0")), ("blank line, then 68,500 and 0", dup("68500.0", "0.0", b"\n")), ("blank line, then 0 and 68,500", dup("0.0", "68500.0", b"\n")),
                 ("the same, CRLF", dup("0.0", "68500.0", b"\r\n", b"\r\n")), ("the same, BOM", dup("0.0", "68500.0", b"\n", bom=b"\xef\xbb\xbf"))):
    r = august(budget_bytes(ch)); say("01 A", name, r[0] == "stopped", r[1])
# 01 B: the close, a blank line before the header of the confirmations, both orders of the two rates
def close(conf_bytes):
    t = tempfile.mkdtemp(); r = f"{t}/repo"
    for p in ("data", "skills", "chapters/ch05", "chapters/ch06"): shutil.copytree(f"{ROOT}/{p}", f"{r}/{p}", ignore=shutil.ignore_patterns("__pycache__", "history"))
    os.makedirs(f"{r}/chapters/ch10"); open(f"{r}/data/harborline/fx_confirmations.csv", "wb").write(conf_bytes)
    p = subprocess.run([PY, "../../skills/close-orchestrator/scripts/close_orchestrator.py", "v2"], cwd=f"{r}/chapters/ch10", capture_output=True, text=True)
    s = json.load(open(f"{r}/chapters/ch10/run_v2/summary.json")); aj = pd.read_csv(f"{r}/chapters/ch10/run_v2/adjustments.csv"); shutil.rmtree(t)
    f6 = aj[aj.type == "F6"]; return s["reviewer_verdict"], len(aj), s.get("profit_effect_pre_tax"), (f"F6 {f6.amount.iloc[0]:,.2f} {f6.status.iloc[0][:40]}" if len(f6) else "no F6")
H = b"line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,confirmation_id,supersedes,confirmed_rate\n"
for a, b in (("1.53", "1.35"), ("1.35", "1.53")):
    v, n, e, f6 = close(b"\n" + H + f"7842,{a},Bank record,Marcus Webb,2027-01-07,B,,{b}\n".encode())
    say("01 B", f"close v2, blank line, then rates {a} and {b}", not v.startswith("READY") and n == 6, f"{v[:60]}; {n} proposals, effect {e}; {f6}")
v, n, e, f6 = close(H.replace(b",confirmed_rate\n", b"\n") + b"7842,1.35,Bank record,Marcus Webb,2027-01-07,B,\n")
say("01 B", "close v2, one valid rate column (p. 182 control)", v.startswith("READY") and "3,006.34" in f6, f"{v[:40]}; {n} proposals, effect {e}; {f6}")
# 02
r = august(budget_bytes(lambda b: b.replace(b"2026-08,6100,Rent & Occupancy,68500.0", b"2026-08,6100,Rent & Occupancy,68\x00500.0"))); say("02", "NUL inside the August budget of 6100", r[0] == "stopped", r[1])
r = august(budget_bytes(lambda b: b"\n".join(l if i == 0 or not l else b"x," + l for i, l in enumerate(b.split(b"\n"))))); say("02", "an unnamed leading field on every data row", r[0] == "stopped", r[1])
r = august(budget_bytes(lambda b: b.replace(b"\n", b"\r\n"))); say("02", "positive control: CRLF only", r[0] == "PASS" and "-104,694.59" in r[1], r[1])
r = august(budget_bytes(lambda b: b"\xef\xbb\xbf" + b)); say("02", "positive control: BOM only", r[0] == "PASS" and "-104,694.59" in r[1], r[1])
def quoted(b):
    rows = list(csv.reader(io.StringIO(b.decode()))); o = io.StringIO(); csv.writer(o, quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(rows); return o.getvalue().encode()
r = august(budget_bytes(quoted)); say("02", "positive control: every field quoted", r[0] == "PASS" and "-104,694.59" in r[1], r[1])
def reorder(b):
    d = pd.read_csv(io.BytesIO(b), dtype=str, keep_default_na=False); return d[d.columns[::-1]].to_csv(index=False).encode()
r = august(budget_bytes(reorder)); say("02", "positive control: columns reordered", r[0] == "PASS" and "-104,694.59" in r[1], r[1])
# 03
f = pd.read_csv(f"{ROOT}/chapters/ch07/facts.csv", dtype=str).set_index("id")
say("03", "facts F20-F23 in USD m", [f.loc[k, "value"] for k in ("F20", "F21", "F22", "F23")] == ["17720", "18783", "27453", "25883"] and set(f.loc[["F20", "F21", "F22", "F23"], "unit"]) == {"USD m"}, ", ".join(f"{k} {f.loc[k, 'value']} {f.loc[k, 'unit']}" for k in ("F20", "F21", "F22", "F23")))
brief = open(f"{ROOT}/chapters/ch07/brief_NKE_FY2026_v2.md").read()
say("03", "brief: 6.1% and 5.7% from the millions", "rose 6.1% to $27,453 million from $25,883 million" in brief and "fell 5.7% to $17,720 million from $18,783 million" in brief and "6.2%" not in brief and "5.9%" not in brief, "both sentences present, old rates gone")
p = subprocess.run([PY, f"{ROOT}/skills/company-research/scripts/check_citations.py", f"{ROOT}/chapters/ch07/brief_NKE_FY2026_v2.md", f"{ROOT}/chapters/ch07/facts.csv"], capture_output=True, text=True)
say("03", "citation check on the corrected brief", "CITATION CHECK PASSED" in p.stdout, p.stdout.strip().splitlines()[-1])
g = pd.read_csv(f"{ROOT}/evals/research-analyst/golden_questions.csv")
def q8(ans):
    t = tempfile.mkdtemp(); a = f"{t}/a.csv"; src = "NKE 10-K FY2026 (0000320187-26-000088), Item 7, sales by channel table"
    pd.DataFrame([dict(id=r.id, answer=ans if r.id == 8 else r.answer, source=src) for r in g.itertuples()]).to_csv(a, index=False)
    o = subprocess.run([PY, f"{ROOT}/evals/research-analyst/score_answers.py", f"{ROOT}/evals/research-analyst/golden_questions.csv", a], capture_output=True, text=True).stdout; shutil.rmtree(t)
    return next(l for l in o.splitlines() if l.startswith("Q 8"))
for ans, want in (("$17.7bn vs $18.8bn", "PASS"), ("$17,720 million and $18,783 million", "PASS"), ("$17.720 billion and $18.783 billion", "PASS"),
                  ("$17,720 million in FY2025 and $18,783 million in FY2026", "FAIL"), ("$17.7 billion in fiscal 2025 vs $18.8 billion in fiscal 2026", "FAIL")):
    l = q8(ans); say("03", f"Q8 '{ans}'", l.startswith(f"Q 8 {want}"), l[:150])
# 04: the six cases, on copies of the v2 output
def ev(change, frm="2026-10-01", to="2026-12-31"):
    t = tempfile.mkdtemp(); os.makedirs(f"{t}/run")
    b = pd.read_csv(f"{ROOT}/chapters/ch06/bank_matched_v2.csv", dtype=str, keep_default_na=False); l = pd.read_csv(f"{ROOT}/chapters/ch06/ledger_matched_v2.csv", dtype=str, keep_default_na=False)
    b, l = change(b, l); b.to_csv(f"{t}/run/bank_matched_v2.csv", index=False); l.to_csv(f"{t}/run/ledger_matched_v2.csv", index=False)
    p = subprocess.run([PY, f"{ROOT}/evals/reconciler/eval_reconciler.py", "run", "v2", "--from", frm, "--to", to], cwd=t, capture_output=True, text=True); shutil.rmtree(t)
    return p.returncode, (p.stdout + p.stderr)
def bump(b, l):
    b = b.copy(); l = l.copy(); b.loc[b.bank_txn_id == "BOA001329", "amount"] = str(float(b.loc[b.bank_txn_id == "BOA001329", "amount"].iloc[0]) + 100000)
    l.loc[l.line_id == "7851", "amount"] = str(float(l.loc[l.line_id == "7851", "amount"].iloc[0]) + 100000); return b, l
for name, ch, kw, want in (("BOA001656 removed", lambda b, l: (b[b.bank_txn_id != "BOA001656"], l), {}, "not in the output at all"),
                           ("BOA001656 matched to 9999999 with no ledger group", lambda b, l: (b.assign(match=["9999999" if i == "BOA001656" else m for i, m in zip(b.bank_txn_id, b.match)]), l), {}, "matches with no ledger line"),
                           ("BOA001329 duplicated", lambda b, l: (pd.concat([b, b[b.bank_txn_id == "BOA001329"]]), l), {}, "listed more than once"),
                           ("100,000 added to BOA001329 and line 7851, sources untouched", bump, {}, "differ from the bank statement"),
                           ("whole 2026, the three prior-year IDs replaced by -1111111", lambda b, l: (b, l.assign(line_id=["-1111111" if x in ("-1", "-2", "-3") else x for x in l.line_id])), dict(frm="2026-01-01", to="2026-12-31"), "-1111111")):
    rc, out = ev(ch, **kw); say("04", name, rc == 3 and "RUN NOT SCORED" in out and want in out, next((x for x in out.splitlines() if want in x), out.strip()[-160:])[:180])
rc, out = ev(lambda b, l: (b, l.drop(columns="amount"))); say("04", "amount column removed from the ledger output: scored on the ledger's own amounts", rc == 0 and '"correct match": 470' in out and '"amount_rule_violations": 0' in out, "470 correct, 0 violations, amounts from gl_2026.csv")
# 05 and 08: clean folders
p = subprocess.run([PY, f"{ROOT}/tools/clean_folder_checks.py"], capture_output=True, text=True); say("05/08", "every exercise from an empty folder with the files of Appendix B", p.returncode == 0, p.stdout.strip().splitlines()[-1])
# 06 and 07
def fe(cutoff=None, zip_only=False):
    t = tempfile.mkdtemp(); d = f"{t}/d"; os.makedirs(d)
    for f in os.listdir(D):
        if f.endswith(".csv"): shutil.copy(f"{D}/{f}", d)
    if zip_only:
        with zipfile.ZipFile(f"{d}/emails.zip", "w") as z:
            for x in os.listdir(f"{D}/emails"): z.write(f"{D}/emails/{x}", f"emails/{x}")
    else: shutil.copytree(f"{D}/emails", f"{d}/emails")
    subprocess.run([PY, f"{VC}/compute_variances.py", "2026-08", d], cwd=t, capture_output=True)
    p = subprocess.run([PY, f"{VC}/find_evidence.py", "2026-08", d] + ([cutoff] if cutoff else []), cwd=t, capture_output=True, text=True); shutil.rmtree(t)
    return p.returncode, p.stdout + p.stderr
rc, out = fe(zip_only=True); say("06", "emails only in emails.zip", rc != 0 and "extract it" in out, out.strip().splitlines()[0][:180])
rc, out = fe("2026-09-08"); say("07", "cutoff 2026-09-08", rc == 0 and "E06" not in out and "E05" in out, out.strip().splitlines()[0][:150])
rc, out = fe("2026-9-08"); say("07", "cutoff 2026-9-08", rc != 0 and "E08" not in out and "E10" not in out, out.strip().splitlines()[0][:150])
rc, out = fe(); say("07", "replay default", rc == 0 and "2026-09-30" in out.splitlines()[0], out.strip().splitlines()[0][:150])
# 09
def drop_month(fname): return lambda d: (lambda x: x[x.period != "2026-08"].to_csv(f"{d}/{fname}", index=False))(pd.read_csv(f"{d}/{fname}", dtype=str, keep_default_na=False))
for fname, args in (("budget_2026.csv", ()), ("trial_balance_monthly.csv", ()), ("budget_2026.csv", ("--missing-rows-are-zero", "--reason", "test", "--confirmed-by", "A. Person", "--confirmed-on", "2026-09-03", "--reference", "test"))):
    r = august(drop_month(fname), args); say("09", f"August removed from {fname}" + (" with the full zero-row confirmation" if args else ""), r[0] == "stopped" and "no row at all for 2026-08" in r[1] and "AttributeError" not in r[1], r[1][:200])
# 10 is in chapters/ch04/tie_out_tests.txt (needs the normalized file in place); 12: the engine's comment
src = open(f"{ROOT}/skills/cash-forecast/scripts/forecast_engine.py").read()
say("12", "engine comment on bank holidays", "none of the dated items in the Dec 31 window falls on one" not in src and "Some forecast dates fall on bank holidays" in src, "comment replaced")
t10 = open(f"{ROOT}/chapters/ch04/tie_out_tests.txt").read()
say("10", "confirmation altered in the record, one field at a time (chapters/ch04/tie_out_tests.txt)", all(f"{x} -> OK" in t10 for x in ("names 'Another owner': expected tie-out FAIL, got tie-out FAIL", "'not a date': expected tie-out FAIL, got tie-out FAIL", "(valid, different): expected tie-out FAIL, got tie-out FAIL", "reason then changed: expected tie-out FAIL, got tie-out FAIL", "reference then changed: expected tie-out FAIL, got tie-out FAIL")), "five cases recorded OK")
lines.append("\nEvery proof of audit 11 now gives the required answer." if ok else "\nSOME PROOFS STILL OPEN.")
open(os.path.join(ROOT, "tools", "audit11_acceptance.txt"), "w").write("\n".join(lines) + "\n"); print("\n".join(lines)); sys.exit(0 if ok else 1)
