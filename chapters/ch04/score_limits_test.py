"""score_limits_test.py - What the golden-set score does not measure (Chapter 4). The August 5100 line keeps its evidence
codes, but its driver text gives a cause that email E05 and the Seaboard amendment contradict. The strict score still
passes it: the scorer checks amounts, driver types and that the required references are present, not the reason.
Run from /chapters/ch04: python score_limits_test.py  (writes score_limits_test.txt)"""
import subprocess, sys, tempfile, os
import pandas as pd
S = "../../evals/variance-commentary/score_commentary.py"; G = "../../evals/variance-commentary/golden_set.csv"
t = pd.read_csv("commentary_2026-08_v2.csv", dtype={"account": str})
t.loc[t.account == "5100", "driver"] = "Seaboard raised its standard rates in August; no routing change. Expect the level to persist."
d = tempfile.mkdtemp(); p = os.path.join(d, "commentary_2026-08_v2.csv"); t.to_csv(p, index=False)
out = subprocess.run([sys.executable, S, G, p, "--strict"], capture_output=True, text=True).stdout.splitlines()
row = [l for l in out if "5100" in l][0]
res = ("5100 driver rewritten with a cause E05 and the C4 amendment contradict; evidence codes unchanged\n"
       f"strict score row: {row.strip()}\n"
       f"result: {'scored as passing (expected): the score checks references, not the reason; the reviewer reads the cause' if row.strip().endswith('True') else 'scored as failing'}\n")
open("score_limits_test.txt", "w").write(res); print(res)
import sys
sys.exit(0 if row.strip().endswith('True') else 1)
