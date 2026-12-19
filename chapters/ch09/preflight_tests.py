"""preflight_tests.py - The preflight on five December inputs. Run from /chapters/ch09: python preflight_tests.py > preflight_tests.txt
1 complete export, no independent balance            2 complete export, bank closing balance $5,291,585.32
3 09:00 export (Dec 31 missing), bank closing balance $5,291,585.32
4 export with one intermediate day (Dec 15) removed   5 a complete export for a month whose last business day had no
  transactions: simulated by the same file as 3, with the bank's closing balance equal to its last balance ($5,226,962.47),
  run with and without that balance."""
import subprocess, sys, pandas as pd
D = "../../data/harborline"; P = "../../skills/bank-reconciliation/scripts/preflight.py"
b = pd.read_csv(f"{D}/bank_boa_operating_2026.csv"); b[b.date != "2026-12-15"].to_csv("/tmp/bank_missing_dec15.csv", index=False)
cases = [("1 Complete export, no independent balance", [f"{D}/bank_boa_operating_2026.csv"], []),
         ("2 Complete export, bank closing balance, other inputs", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--inputs", "../ch06/reconciling_items_v2.csv", "../../skills/bank-reconciliation/references/aliases.csv", f"{D}/fx_rates_2026.json"]),
         ("3 09:00 export (Dec 31 missing), bank closing balance", ["partial_data/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32"]),
         ("4 Intermediate day (Dec 15) missing", ["/tmp/bank_missing_dec15.csv"], ["--closing-balance", "5291585.32"]),
         ("5a Quiet last day, bank closing balance confirms the file", ["partial_data/bank_boa_operating_2026.csv"], ["--closing-balance", "5226962.47"]),
         ("5b Quiet last day, no independent balance", ["partial_data/bank_boa_operating_2026.csv"], []),
         ("6a Approved version: scripts match the manifest", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "../ch12/manifest.csv"]),
         ("6b Approved version: a changed alias table", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "/tmp/manifest_tampered.csv"])]
m = pd.read_csv("../ch12/manifest.csv"); m.loc[m.path.str.contains("aliases"), "sha256"] = "0" * 64; m.to_csv("/tmp/manifest_tampered.csv", index=False)
for name, bank, extra in cases:
    r = subprocess.run([sys.executable, P, bank[0], f"{D}/gl_2026.csv", "2026-12"] + extra, capture_output=True, text=True)
    print(f"== {name}: exit {r.returncode}\n{r.stdout}")
