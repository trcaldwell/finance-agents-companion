"""narrative_tests.py - Negative tests for check_narrative.py on the August 2026 commentary.
The calculation file stays untouched in every case, so tie_out.py still passes; the narrative check must stop the hand-off.
Run from /chapters/ch04: python narrative_tests.py  (writes narrative_tests.txt)"""
import subprocess, shutil, os, tempfile, sys
import pandas as pd
CHK = "../../skills/variance-commentary/scripts/check_narrative.py"; DATA = "../../data/harborline"
def run(table, narr, cited):
    r = subprocess.run([sys.executable, CHK, "2026-08", table, narr, cited, DATA], capture_output=True, text=True)
    return r.returncode, r.stdout.strip().splitlines()
tmp = tempfile.mkdtemp(); out = []
base_narr = open("narrative_2026-08.md").read()
cases = []
# 0. baseline
cases.append(("0 baseline: draft as produced", "commentary_2026-08_v2.csv", base_narr, "cited_figures_2026-08.csv", 0))
# 1. prose amount changed, table untouched
cases.append(("1 prose: freight $47,000 -> $74,000", "commentary_2026-08_v2.csv", base_narr.replace("$47,000", "$74,000"), "cited_figures_2026-08.csv", 1))
# 2. contract rate changed in the driver text
t2 = os.path.join(tmp, "c2.csv"); c = pd.read_csv("commentary_2026-08_v2.csv"); c["driver"] = c.driver.astype(str).str.replace("$1,850", "$1,580", regex=False); c.to_csv(t2, index=False)
cases.append(("2 driver: surcharge $1,850 -> $1,580", t2, base_narr, "cited_figures_2026-08.csv", 1))
# 3. same, and the cited-figures list edited to match
t3 = os.path.join(tmp, "f3.csv"); f = pd.read_csv("cited_figures_2026-08.csv"); f.loc[f.figure == 1850, "figure"] = 1580; f.to_csv(t3, index=False)
cases.append(("3 driver and cited list both say $1,580", t2, base_narr, t3, 1))
# 4. a reviewer's touch-up after the check: marine shortfall rounded to $140,000
cases.append(("4 reviewer edit: marine 'about $141,000' -> 'about $140,000'", "commentary_2026-08_v2.csv", base_narr.replace("about $141,000", "about $140,000"), "cited_figures_2026-08.csv", 1))
# 5. two true amounts swapped between accounts (each figure still traces)
swap = base_narr.replace("about $141,000", "about $TMP").replace("about $47,000", "about $141,000").replace("about $TMP", "about $47,000")
cases.append(("5 swap: marine $141,000 <-> freight $47,000", "commentary_2026-08_v2.csv", swap, "cited_figures_2026-08.csv", 1))
# 6. direction reversed: freight 'under' budget
cases.append(("6 direction: freight 'over budget' -> 'under budget'", "commentary_2026-08_v2.csv", base_narr.replace("$47,000 over budget", "$47,000 under budget"), "cited_figures_2026-08.csv", 1))
lines = []
for name, table, narr, cited, expect in cases:
    p = os.path.join(tmp, "n.md"); open(p, "w").write(narr)
    code, msg = run(table, p, cited)
    ok = (code == expect)
    lines.append(f"{name}: expected {'FAIL' if expect else 'PASS'}, got {'FAIL' if code else 'PASS'} -> {'OK' if ok else 'MISMATCH'}")
    lines += ["    " + m for m in msg if m.startswith("- ") or m.startswith("Single")]
shutil.rmtree(tmp)
open("narrative_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
