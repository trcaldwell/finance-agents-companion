"""run_all_checks.py - Every test suite and structural check of the repository, one after the other, with one verdict.
LibreOffice on PATH is required for workbook checks. Run it after any change to a script, a skill or a data file, before anything is published:
    python tools/run_all_checks.py --recalc /path/to/recalc.py           every suite except the long close ones
    python tools/run_all_checks.py --full --recalc /path/to/recalc.py    the long close suite and the close mutations too
On two cores the first takes about an hour (most of it the mutation checks), --full about three hours more: give it the
time, or run chapters/ch10/control_tests.py on its own; a run cut short by a time limit is not a pass.
--recalc names the script that recalculates a workbook (bundled at skills/cash-forecast/scripts/recalc.py; any
script that takes a workbook path and recalculates it in place will do); without it the rounding test is skipped and the
verdict says so. The count of suites is printed with the verdict, so a run with a suite skipped can't read as complete.
A suite passes when it exits with code 0: each one exits with an error if any of its cases differs from what it expects.
The suites rewrite their own .txt result files. Exit code 1 if any suite fails."""
import os, sys, subprocess, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RECALC = os.path.abspath(sys.argv[sys.argv.index("--recalc") + 1]) if "--recalc" in sys.argv else None
SUITES = [("tools", "check_source_reads.py", []), ("tools", "check_run_inventories.py", []),
          ("chapters/ch04", "tie_out_tests.py", []), ("chapters/ch04", "narrative_tests.py", []), ("chapters/ch04", "rate_rule_tests.py", []), ("chapters/ch04", "score_limits_test.py", []), ("chapters/ch04", "evidence_tests.py", []),
          ("chapters/ch05", "approval_matrix_tests.py", []), ("chapters/ch05", "extraction_check_tests.py", []), ("chapters/ch05", "register_match_tests.py", []),
          ("chapters/ch06", "rule_tests.py", []), ("chapters/ch06", "partial_payment_tests.py", []), ("chapters/ch06", "fx_and_opening_tests.py", []),
          ("chapters/ch07", "check_limits_tests.py", []), ("chapters/ch07", "score_answers_tests.py", []),
          ("chapters/ch08", "control_tests.py", []), ("chapters/ch09", "preflight_tests.py", []), ("chapters/ch09", "job_tests.py", []),
          ("chapters/ch10", "support_tests.py", []), ("chapters/ch11", "eval_reconciler_tests.py", []), ("workflows/simulator", "intake_control_tests.py", []), ("workflows/simulator", "restart_test.py", []),
          ("tools", "source_mutation_checks.py", []), ("tools", "clean_folder_checks.py", []), ("tools", "audit11_acceptance.py", []), ("tools", "audit12_tests.py", [])]
if RECALC: SUITES.append(("chapters/ch08", "rounding_tests.py", [RECALC]))
if "--full" in sys.argv: SUITES += [("tools", "source_mutation_checks.py", ["--close"]), ("chapters/ch10", "control_tests.py", [])]
failed = []
for folder, script, args in SUITES:
    t = time.time(); cwd = ROOT if folder == "tools" else os.path.join(ROOT, folder)
    p = subprocess.run([sys.executable, os.path.join(ROOT, folder, script) if folder == "tools" else script, *args], cwd=cwd, capture_output=True, text=True)
    last = (p.stdout.strip().splitlines() or [""])[-1][:90]
    print(f"{'PASS' if p.returncode == 0 else 'FAIL'}  {folder}/{script} {' '.join(args)}".ljust(64) + f"{time.time() - t:6.0f}s  {last}", flush=True)
    if p.returncode: failed.append(f"{folder}/{script}"); print("      " + " | ".join((p.stdout + p.stderr).strip().splitlines()[-3:])[:400], flush=True)
skipped = ([] if RECALC else ["chapters/ch08/rounding_tests.py (no --recalc)"]) + ([] if "--full" in sys.argv else ["tools/source_mutation_checks.py --close", "chapters/ch10/control_tests.py (no --full)"])
print(f"\n{len(SUITES) - len(failed)} of {len(SUITES)} suites passed." + ("" if not failed else " FAILED: " + ", ".join(failed)) + (f" Not run: {', '.join(skipped)}." if skipped else " Nothing skipped."))
sys.exit(1 if failed else 0)
