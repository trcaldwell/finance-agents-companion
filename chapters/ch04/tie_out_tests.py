"""tie_out_tests.py - Negative tests for tie_out.py on the August 2026 table (Chapter 4).
Each case starts again from commentary_2026-08_v2.csv and changes one thing; variances_2026-08.csv stays untouched.
Run from /chapters/ch04: python tie_out_tests.py  (writes tie_out_tests.txt)"""
import subprocess, os, sys, tempfile, shutil
import pandas as pd
T = "../../skills/variance-commentary/scripts/tie_out.py"; DATA = "../../data/harborline"
base = pd.read_csv("commentary_2026-08_v2.csv", dtype={"account": str})
def at(df, acct, col, val): df.loc[df.account == acct, col] = val; return df
cases = [("intact table", lambda c: c, 0),
         ("4000 variance -141,075.01 -> -141,074.01", lambda c: at(c, "4000", "variance", -141074.01), 1),
         ("4000 percentage -5.0 -> 999.9", lambda c: at(c, "4000", "variance_pct", 999.9), 1),
         ("4000 variance cell empty", lambda c: at(c, "4000", "variance", None), 1),
         ("4000 budget +999,999", lambda c: at(c, "4000", "budget", c.loc[c.account == "4000", "budget"].astype(float) + 999999), 1),
         ("second OTHER row of zero", lambda c: pd.concat([c, pd.DataFrame([dict(account="OTHER", account_name="Other, net", variance=0.0)])]), 1),
         ("compensating errors: 5100 +500, 6350 -500 (same profit total)", lambda c: at(at(c, "5100", "variance", 47871.10), "6350", "variance", 18695.65), 1),
         ("5100 sign inverted (+47,371.10 -> -47,371.10)", lambda c: at(c, "5100", "variance", -47371.10), 1)]
tmp = tempfile.mkdtemp(); lines = []
for name, fn, expect in cases:
    p = os.path.join(tmp, "t.csv"); fn(base.copy()).to_csv(p, index=False)
    r = subprocess.run([sys.executable, T, "2026-08", p, DATA], capture_output=True, text=True)
    got = r.returncode
    lines.append(f"{name}: expected {'FAIL' if expect else 'PASS'}, got {'FAIL' if got else 'PASS'} -> {'OK' if bool(got) == bool(expect) else 'MISMATCH'}")
    lines += ["    " + m for m in r.stdout.splitlines() if m.startswith("- ")][:3]
shutil.rmtree(tmp)
open("tie_out_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
