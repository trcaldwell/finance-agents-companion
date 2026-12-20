"""rounding_tests.py - The engine and the workbook must round a cash movement the same way: to the cent, half away from zero.
Run from /chapters/ch08 with the path of a recalculation script (LibreOffice-based), e.g. python rounding_tests.py recalc.py
Writes rounding_tests.txt. Equal ending balances alone could hide two differences that offset; this tests the rule itself."""
import sys, subprocess, tempfile, os
from openpyxl import Workbook, load_workbook
sys.path.insert(0, "../../skills/cash-forecast/scripts"); from forecast_engine import money
cases = [1.005, -1.005, 2.675, -2.675, 0.125, 1234.565, -0.005]
wb = Workbook(); ws = wb.active
for i, x in enumerate(cases, 1): ws.cell(i, 1, x); ws.cell(i, 2, f"=ROUND(A{i},2)")
p = os.path.join(tempfile.mkdtemp(), "r.xlsx"); wb.save(p)
subprocess.run([sys.executable, sys.argv[1], p, "60"], capture_output=True)
v = load_workbook(p, data_only=True).active
lines = []
for i, x in enumerate(cases, 1):
    e, w = money(x), v.cell(i, 2).value
    lines.append(f"{x:+.3f}: engine {e:+.2f}, workbook ROUND {w:+.2f} -> {'OK' if w is not None and abs(e - w) < 1e-9 else 'MISMATCH'}")
lines.append(f"Python's built-in round(1.005, 2) = {round(1.005, 2)}: why the engine doesn't use it")
open("rounding_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
