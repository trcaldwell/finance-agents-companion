"""clean_folder_checks.py - Each exercise of the book run the way a reader runs it: from an empty folder holding only the
files that the book (Appendix B, B.1) lists for it, with Python isolated from this repository (python -I, run from that
folder). An exercise passes when it gives the published result; a missing file is found here, not by the reader.
Answer keys sit only in the scoring folders, never with the agent's files.
Run from the repository root: python tools/clean_folder_checks.py   (writes tools/clean_folder_checks.txt)"""
import os, sys, shutil, subprocess, tempfile, glob, re
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATA = f"{ROOT}/data/harborline"; lines, ok = [], True
def folder(files):
    """files: (source path relative to the repository, destination relative to the folder); a source folder is copied whole."""
    t = tempfile.mkdtemp(prefix="reader_")
    for src, dst in files:
        s = os.path.join(ROOT, src); d = os.path.join(t, dst); os.makedirs(os.path.dirname(d) or t, exist_ok=True)
        shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__", "ANSWERS")) if os.path.isdir(s) else shutil.copy(s, d)
    return t
def run(t, cmd): p = subprocess.run([sys.executable, "-I", *cmd], cwd=t, capture_output=True, text=True); return p.returncode, p.stdout + p.stderr
def check(name, files, steps, expect=None, fails_with=None):
    """steps: commands run in order. expect(outputs, folder) -> (passed, what was seen) for an exercise that must work;
    fails_with: the message an exercise with a file deliberately missing must stop with (exit not 0, no traceback)."""
    global ok
    t = folder(files); outs = []
    for cmd in steps:
        rc, out = run(t, cmd); outs.append((rc, out))
        if rc: break
    last = outs[-1][1].strip().splitlines()[-1][:230] if outs[-1][1].strip() else ""
    if fails_with: good, seen = outs[-1][0] != 0 and fails_with in outs[-1][1], f"stops as it must (exit {outs[-1][0]}): {last}"
    elif all(rc == 0 for rc, _ in outs): good, seen = expect(outs, t)
    else: good, seen = False, f"exit {outs[-1][0]}: {last}"
    good = good and not any("Traceback" in o for _, o in outs); ok &= good
    lines.append(f"{name}: {'OK' if good else 'NOT AS REQUIRED'}\n    files: {', '.join(d for _, d in files)}\n    {seen}"); shutil.rmtree(t)
SRC_DATA = [(f"data/harborline/{f}", f"data/{f}") for f in ("trial_balance_monthly.csv", "budget_2026.csv", "chart_of_accounts.csv", "gl_2026.csv")] + [("data/harborline/emails", "data/emails")]
# Chapter 4, reference implementation: the whole scripts folder of the skill, the data, the commentary table
check("Chapter 4, variances, evidence and tie-out for August (reference implementation)",
      [("skills/variance-commentary/scripts", "scripts")] + SRC_DATA + [("chapters/ch04/commentary_2026-08_v2.csv", "commentary_2026-08_v2.csv")],
      [["scripts/compute_variances.py", "2026-08", "data"], ["scripts/find_evidence.py", "2026-08", "data", "2026-09-08"], ["scripts/tie_out.py", "2026-08", "commentary_2026-08_v2.csv", "data"]],
      lambda o, t: ("-104,694.59" in o[2][1] and "TIE-OUT PASSED" in o[2][1] and "E05_2026-08-04" in o[1][1] and "E06" not in o[1][1], o[2][1].strip().splitlines()[0][:120] + "; " + o[2][1].strip().splitlines()[-1]))
check("Chapter 4, the four programs copied without their two modules (must fail, so the book says to copy the folder)",
      [(f"skills/variance-commentary/scripts/{f}", f) for f in ("compute_variances.py", "find_evidence.py", "tie_out.py", "check_narrative.py")] + SRC_DATA,
      [["compute_variances.py", "2026-08", "data"]], fails_with="source_files.py not found: copy it next to this script")
# Scoring sessions: the scorer, source_files.py beside it, the key, the inputs listed
check("Chapter 4, scoring the three commentary tables (strict)",
      [("evals/variance-commentary/score_commentary.py", "score_commentary.py"), ("evals/variance-commentary/source_files.py", "source_files.py"), ("evals/variance-commentary/golden_set.csv", "golden_set.csv")]
      + [(f"chapters/ch04/commentary_{m}_v2.csv", f"commentary_{m}_v2.csv") for m in ("2026-08", "2026-09", "2026-12")],
      [["score_commentary.py", "golden_set.csv", "commentary_2026-08_v2.csv", "commentary_2026-09_v2.csv", "commentary_2026-12_v2.csv", "--strict"]],
      lambda o, t: ("PASSED 15 of 15" in o[0][1], next((l for l in o[0][1].splitlines() if "PASSED" in l), o[0][1][-160:])[:160]))
check("Chapter 5, scoring the v2 extraction",
      [("evals/invoice-extraction/score_extraction.py", "score_extraction.py"), ("evals/invoice-extraction/source_files.py", "source_files.py"), ("data/harborline/ANSWERS/invoices_truth.csv", "invoices_truth.csv"), ("chapters/ch05/extracted_v2.csv", "extracted_v2.csv")],
      [["score_extraction.py", "invoices_truth.csv", "extracted_v2.csv"]], lambda o, t: ("60" in o[0][1], o[0][1].strip().splitlines()[0][:160]))
check("Chapter 7, scoring answers to the golden questions",
      [("evals/research-analyst/score_answers.py", "score_answers.py"), ("evals/research-analyst/source_files.py", "source_files.py"), ("evals/research-analyst/golden_questions.csv", "golden_questions.csv"), ("chapters/ch07/sample_answers.csv", "answers.csv")],
      [["score_answers.py", "golden_questions.csv", "answers.csv"]], lambda o, t: ("Automatic checks: 20/20" in o[0][1], [l for l in o[0][1].splitlines() if l.startswith("Automatic")][0]))
check("Chapter 11, scoring the v2 reconciliation, October to December",
      [("evals/reconciler/eval_reconciler.py", "eval_reconciler.py"), ("evals/reconciler/source_files.py", "source_files.py"), ("chapters/ch06/bank_matched_v2.csv", "run/bank_matched_v2.csv"), ("chapters/ch06/ledger_matched_v2.csv", "run/ledger_matched_v2.csv")]
      + [(f"data/harborline/{f}", f"data/{f}") for f in ("gl_2026.csv", "bank_boa_operating_2026.csv", "bank_rec_2025-12_outstanding.csv", "ANSWERS/bank_boa_with_refs.csv")],
      [["eval_reconciler.py", "run", "v2", "--data", "data", "--from", "2026-10-01", "--to", "2026-12-31"]],
      lambda o, t: ('"correct match": 470' in o[0][1] and '"correct exception": 1' in o[0][1], "470 correct matches, 1 correct exception" if '"correct match": 470' in o[0][1] else o[0][1][-200:]))
# Chapter 8: one project root holding chapters/, data/, skills/
check("Chapter 8, the December 31 workbook from a project root (data, the skill folder, the two Chapter 6 files)",
      [("data/harborline", "data/harborline"), ("skills/cash-forecast", "skills/cash-forecast"), ("chapters/ch06/reconciling_items_v2.csv", "chapters/ch06/reconciling_items_v2.csv"), ("chapters/ch06/reconciliations_v2.csv", "chapters/ch06/reconciliations_v2.csv")],
      [["skills/cash-forecast/scripts/build_workbook.py", "data/harborline", "2026-12-31", "forecast.xlsx"],
       ["skills/cash-forecast/scripts/recalc.py", "forecast.xlsx"],
       ["-c", "from openpyxl import load_workbook; print(load_workbook('forecast.xlsx',data_only=True)['Forecast']['N19'].value)"],
       ["-c", "import sys; sys.path.insert(0, 'skills/cash-forecast/scripts'); import forecast_engine as fe, contract_items as ci; l, d, o = fe.build('data/harborline', '2026-12-31', extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items='chapters/ch06/reconciling_items_v2.csv'); print(round(float(fe.weekly(l, o, '2026-12-31')['Ending balance'].iloc[-1]), 2))"]],
      lambda o, t: (o[2][1].strip()==o[3][1].strip()=="4057985.22" and os.path.exists(f"{t}/forecast.xlsx"), f"workbook created and recalculated; N19 and engine {o[2][1].strip()}"))
check("Chapter 8, the same without the summary file (must stop with one message naming both files)",
      [("data/harborline", "data/harborline"), ("skills/cash-forecast", "skills/cash-forecast"), ("chapters/ch06/reconciling_items_v2.csv", "chapters/ch06/reconciling_items_v2.csv")],
      [["skills/cash-forecast/scripts/build_workbook.py", "data/harborline", "2026-12-31", "forecast.xlsx"]], fails_with="missing: reconciliations_v2.csv")
lines.append("\nAll exercises gave the required result." if ok else "\nSOME EXERCISES NOT AS REQUIRED.")
open(os.path.join(ROOT, "tools", "clean_folder_checks.txt"), "w").write("\n".join(lines) + "\n"); print("\n".join(lines)); sys.exit(0 if ok else 1)
