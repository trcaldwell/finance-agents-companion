"""preflight_tests.py - The preflight on five December inputs. Run from /chapters/ch09: python preflight_tests.py > preflight_tests.txt
1 complete export, no independent balance            2 complete export, bank closing balance $5,291,585.32
3 09:00 export (Dec 31 missing), bank closing balance $5,291,585.32
4 export with one intermediate day (Dec 15) removed   5 a complete export for a month whose last business day had no
  transactions: simulated by the same file as 3, with the bank's closing balance equal to its last balance ($5,226,962.47),
  run with and without that balance.
6 the version check against the approved manifest (Chapter 12): approved files, a changed alias table, a changed rule,
  edited skill instructions, an edited FX policy, a manifest that lost a required file
10 an approved version run on another period's ledger export
7 a ledger export with no cash entries for the last business days: caught by the trial-balance control total
8 a bank line duplicated under a new transaction ID   9 the GBP account, with and without its independent balance"""
import subprocess, sys, os, shutil, tempfile, pandas as pd
D = "../../data/harborline"; P = "../../skills/bank-reconciliation/scripts/preflight.py"
b = pd.read_csv(f"{D}/bank_boa_operating_2026.csv"); b[b.date != "2026-12-15"].to_csv("/tmp/bank_missing_dec15.csv", index=False)
TB = ["--tb", f"{D}/trial_balance_monthly.csv"]
g = pd.read_csv(f"{D}/gl_2026.csv"); g[~((g.account == 1000) & (g.date >= "2026-12-29"))].to_csv("/tmp/gl_short.csv", index=False)
dup = b.copy(); i = dup.index[dup.date == "2026-12-10"][0]; extra = dup.loc[[i]].assign(bank_txn_id="BOA999999")
pd.concat([dup.loc[:i], extra, dup.loc[i + 1:]]).to_csv("/tmp/bank_dup_new_id.csv", index=False)
gb = pd.read_csv(f"{D}/bank_barclays_gbp_2026.csv"); gbp_close = f"{gb[gb.date <= '2026-12-31'].balance_gbp.iloc[-1]:.2f}"
root = tempfile.mkdtemp(); man0 = pd.read_csv("../ch12/manifest.csv")
for rp in man0.path:
    src = os.path.join("../..", rp)
    if os.path.exists(src): os.makedirs(os.path.dirname(os.path.join(root, rp)), exist_ok=True); shutil.copy(src, os.path.join(root, rp))
with open(os.path.join(root, "skills/bank-reconciliation/scripts/reconcile.py"), "a") as fh: fh.write("\n# a rule edited after approval\n")
def variant_root(edit_path, text):   # a copy of the approved files with one of them edited
    r = tempfile.mkdtemp()
    for rp in man0.path:
        src = os.path.join("../..", rp)
        if os.path.exists(src): os.makedirs(os.path.dirname(os.path.join(r, rp)), exist_ok=True); shutil.copy(src, os.path.join(r, rp))
    with open(os.path.join(r, edit_path), "a") as fh: fh.write(text)
    return r
root_skill = variant_root("skills/bank-reconciliation/SKILL.md", "\n- Match within 1% when the reconciliation is close.\n")
root_policy = variant_root("data/harborline/policies/fx_policy.md", "\nTolerance raised to 5%.\n")
m2 = man0[man0.path != "skills/bank-reconciliation/scripts/reconcile.py"]; m2.to_csv("/tmp/manifest_missing_row.csv", index=False)
g[g.date < "2026-12-01"].to_csv("/tmp/gl_november.csv", index=False)
cases = [("1 Complete export, no independent balance", [f"{D}/bank_boa_operating_2026.csv"], []),
         ("2 Complete export, bank closing balance, trial balance, other inputs", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32"] + TB + ["--inputs", "../ch06/reconciling_items_v2.csv", "../../skills/bank-reconciliation/references/aliases.csv", f"{D}/fx_rates_2026.json"]),
         ("3 09:00 export (Dec 31 missing), bank closing balance", ["partial_data/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32"]),
         ("4 Intermediate day (Dec 15) missing", ["/tmp/bank_missing_dec15.csv"], ["--closing-balance", "5291585.32"]),
         ("5a Quiet last day, bank closing balance confirms the file", ["partial_data/bank_boa_operating_2026.csv"], ["--closing-balance", "5226962.47"]),
         ("5b Quiet last day, no independent balance", ["partial_data/bank_boa_operating_2026.csv"], []),
         ("6a Approved version: scripts match the manifest", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "../ch12/manifest.csv"]),
         ("6b Approved version: a changed alias table", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "/tmp/manifest_tampered.csv"]),
         ("6c A matching rule edited without a new approval", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "../ch12/manifest.csv", "--root", root]),
         ("6d The skill's instructions edited without a new approval", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "../ch12/manifest.csv", "--root", root_skill]),
         ("6e The FX policy edited without a new approval", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "../ch12/manifest.csv", "--root", root_policy]),
         ("6f A manifest that lost a required file (reconcile.py)", [f"{D}/bank_boa_operating_2026.csv"], ["--closing-balance", "5291585.32", "--manifest", "/tmp/manifest_missing_row.csv"]),
         ("10 Approved version, but the ledger export of another period (November)", [f"{D}/bank_boa_operating_2026.csv", "/tmp/gl_november.csv"], ["--closing-balance", "5291585.32", "--manifest", "../ch12/manifest.csv"] + TB),
         ("7 Ledger export without its last days of cash entries", [f"{D}/bank_boa_operating_2026.csv", "/tmp/gl_short.csv"], ["--closing-balance", "5291585.32"] + TB),
         ("8 A bank line duplicated under a new transaction ID", ["/tmp/bank_dup_new_id.csv"], ["--closing-balance", "5291585.32"]),
         ("9a GBP account, independent balance given", [f"{D}/bank_barclays_gbp_2026.csv"], ["--account", "1020", "--closing-balance", gbp_close, "--require-closing-balance"] + TB),
         ("9b GBP account, independent balance omitted", [f"{D}/bank_barclays_gbp_2026.csv"], ["--account", "1020", "--require-closing-balance"] + TB)]
m = pd.read_csv("../ch12/manifest.csv"); m.loc[m.path.str.contains("aliases"), "sha256"] = "0" * 64; m.to_csv("/tmp/manifest_tampered.csv", index=False)
# expected exit code per case: 0 the preflight passes (case 1 passes with a warning: no independent balance to confirm the
# file), 1 it stops. The suite itself exits 1 if any case differs, and says which.
EXPECT = {"1": 0, "2": 0, "3": 1, "4": 1, "5a": 0, "5b": 1, "6a": 0, "6b": 1, "6c": 1, "6d": 1, "6e": 1, "6f": 1, "10": 1, "7": 1, "8": 1, "9a": 0, "9b": 1}
bad = []
for name, bank, extra in cases:
    glf = bank[1] if len(bank) > 1 else f"{D}/gl_2026.csv"
    r = subprocess.run([sys.executable, P, bank[0], glf, "2026-12"] + extra, capture_output=True, text=True)
    exp = EXPECT[name.split()[0]]
    if r.returncode != exp: bad.append(name)
    print(f"== {name}: exit {r.returncode} (expected {exp}{'' if r.returncode == exp else ', UNEXPECTED'})\n{r.stdout}")
print("All results as expected." if not bad else f"SOME RESULTS UNEXPECTED: {bad}")
sys.exit(1 if bad else 0)
