"""tie_out_tests.py - Negative tests for tie_out.py on the August 2026 table (Chapter 4).
Each case starts again from commentary_2026-08_v2.csv and changes one thing; variances_2026-08.csv stays untouched.
A second group changes the calculation file or the data instead of the table, each on a copy, and runs the
calculation (compute_variances.py) and the check (tie_out.py) in a scratch folder.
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
cases.append(("columns budget, actual and variance_pct removed", lambda c: c.drop(columns=["budget", "actual", "variance_pct"]), 1))
for name, fn, expect in cases[-1:]:
    p = os.path.join(tmp, "t.csv"); fn(base.copy()).to_csv(p, index=False)
    r = subprocess.run([sys.executable, T, "2026-08", p, DATA], capture_output=True, text=True); got = r.returncode
    lines.append(f"{name}: expected FAIL, got {'FAIL' if got else 'PASS'} -> {'OK' if got else 'MISMATCH'}"); lines += ["    " + m for m in r.stdout.splitlines() if m.startswith("- ")][:3]
shutil.rmtree(tmp)

C = "../../skills/variance-commentary/scripts/compute_variances.py"
lines.append("\nCalculation file and data changed, table unchanged unless stated (scratch folder; calculation, then tie-out)")
def scratch(change_data=None, change_calc=None, change_table=None, calc_args=()):
    w = tempfile.mkdtemp(); d = os.path.join(w, "data"); shutil.copytree(DATA, d, ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS"))
    if change_data: change_data(d)
    rc = subprocess.run([sys.executable, os.path.abspath(C), "2026-08", d, *calc_args], cwd=w, capture_output=True, text=True)
    if rc.returncode == 0 and change_calc:
        v = pd.read_csv(f"{w}/variances_2026-08.csv"); change_calc(v).to_csv(f"{w}/variances_2026-08.csv", index=False)
    tbl = base.copy(); tbl = change_table(tbl) if change_table else tbl; tbl.to_csv(f"{w}/t.csv", index=False)
    rt = subprocess.run([sys.executable, os.path.abspath(T), "2026-08", f"{w}/t.csv", d], cwd=w, capture_output=True, text=True) if rc.returncode == 0 else None
    shutil.rmtree(w); return rc, rt
def orphan(d, code=4999):
    t = pd.read_csv(f"{d}/trial_balance_monthly.csv"); row = t[(t.period == "2026-08") & (t.account == 1100)].iloc[0].to_dict()
    t.loc[(t.period == "2026-08") & (t.account == 1100), ["period_activity", "ending_balance"]] += 200000
    t = pd.concat([t, pd.DataFrame([dict(row, account=code, account_name="New revenue", period_activity=-200000.0, ending_balance=-200000.0, )])])
    t.to_csv(f"{d}/trial_balance_monthly.csv", index=False)
def no4000(d):
    b = pd.read_csv(f"{d}/budget_2026.csv"); b[~((b.period == "2026-08") & (b.account == 4000))].to_csv(f"{d}/budget_2026.csv", index=False)
def table_4000_zero_budget(t):
    a = float(t.loc[t.account == "4000", "actual"].iloc[0]); t.loc[t.account == "4000", ["budget", "variance", "variance_pct"]] = [0.0, a, None]
    return t
groups = [("balanced pair: 1100 debit / new account 4999 credit, $200,000", dict(change_data=orphan), "calc FAIL"),
          ("balanced pair: 1100 debit / revenue row with no account code, $200,000", dict(change_data=lambda d: orphan(d, None)), "calc FAIL"),
          ("calculation file: 4000 percentage set to 999.9", dict(change_calc=lambda v: v.assign(variance_pct=v.variance_pct.where(v.account != 4000, 999.9))), "tie-out FAIL"),
          ("calculation file: 4000 budget +999,999", dict(change_calc=lambda v: v.assign(budget=v.budget.where(v.account != 4000, v.budget + 999999))), "tie-out FAIL"),
          ("budget 4000 removed, no flag", dict(change_data=no4000), "calc FAIL"),
          ("budget 4000 removed, --missing-rows-are-zero with reason, table adjusted", dict(change_data=no4000, change_table=table_4000_zero_budget,
               calc_args=("--missing-rows-are-zero", "--reason", "test: export omits zero rows, confirmed by the FP&A owner")), "PASS")]
ok = True
for name, kw, expect in groups:
    rc, rt = scratch(**kw)
    got = "calc FAIL" if rc.returncode else ("tie-out FAIL" if rt.returncode else "PASS"); ok &= got == expect
    msg = [m for m in ((rc.stdout if rc.returncode else rt.stdout).splitlines()) if m.startswith("- ")][:2]
    lines.append(f"{name}: expected {expect}, got {got} -> {'OK' if got == expect else 'MISMATCH'}"); lines += ["    " + m for m in msg]
# the independent check on its own: the published calculation file, data with the unidentified rows
for name, code in (("tie-out alone, new account 4999", 4999), ("tie-out alone, row with no account code", None)):
    w = tempfile.mkdtemp(); d = os.path.join(w, "data"); shutil.copytree(DATA, d, ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); orphan(d, code)
    shutil.copy("variances_2026-08.csv", w); base.to_csv(f"{w}/t.csv", index=False)
    rt = subprocess.run([sys.executable, os.path.abspath(T), "2026-08", f"{w}/t.csv", d], cwd=w, capture_output=True, text=True); shutil.rmtree(w)
    got = "tie-out FAIL" if rt.returncode else "PASS"; ok &= got == "tie-out FAIL"
    lines.append(f"{name}: expected tie-out FAIL, got {got} -> {'OK' if got == 'tie-out FAIL' else 'MISMATCH'}"); lines += ["    " + m for m in rt.stdout.splitlines() if m.startswith("- ")][:1]
lines.append("\nAll results as expected." if ok and not any("MISMATCH" in l for l in lines) else "\nSOME RESULTS UNEXPECTED.")
open("tie_out_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
sys.exit(0 if ok and not any("MISMATCH" in l for l in lines) else 1)
