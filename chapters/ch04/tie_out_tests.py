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
def scratch(change_data=None, change_calc=None, change_table=None, calc_args=(), calc_raw=None, after_calc=None):
    w = tempfile.mkdtemp(); d = os.path.join(w, "data"); shutil.copytree(DATA, d, ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS"))
    if change_data: change_data(d)
    rc = subprocess.run([sys.executable, os.path.abspath(C), "2026-08", d, *calc_args], cwd=w, capture_output=True, text=True)
    if rc.returncode == 0 and change_calc:
        v = pd.read_csv(f"{w}/variances_2026-08.csv"); change_calc(v).to_csv(f"{w}/variances_2026-08.csv", index=False)
    if rc.returncode == 0 and calc_raw:   # the calculation file edited as text, one cell as written
        v = pd.read_csv(f"{w}/variances_2026-08.csv", dtype=str, keep_default_na=False); calc_raw(v).to_csv(f"{w}/variances_2026-08.csv", index=False)
    if rc.returncode == 0 and after_calc: after_calc(w, d)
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
WAIVER = ("--missing-rows-are-zero", "--reason", "test: the budget export omits zero rows", "--confirmed-by", "Maya Brooks, FP&A", "--confirmed-on", "2026-09-03", "--reference", "test: email filed in Close/2026-08/budget")
groups = [("balanced pair: 1100 debit / new account 4999 credit, $200,000", dict(change_data=orphan), "calc FAIL"),
          ("balanced pair: 1100 debit / revenue row with no account code, $200,000", dict(change_data=lambda d: orphan(d, None)), "calc FAIL"),
          ("calculation file: 4000 percentage set to 999.9", dict(change_calc=lambda v: v.assign(variance_pct=v.variance_pct.where(v.account != 4000, 999.9))), "tie-out FAIL"),
          ("calculation file: 4000 budget +999,999", dict(change_calc=lambda v: v.assign(budget=v.budget.where(v.account != 4000, v.budget + 999999))), "tie-out FAIL"),
          ("budget 4000 removed, no flag", dict(change_data=no4000), "calc FAIL"),
          ("budget 4000 removed, --missing-rows-are-zero with reason, table adjusted", dict(change_data=no4000, change_table=table_4000_zero_budget,
               calc_args=WAIVER), "PASS")]
ok = True
for name, kw, expect in groups:
    rc, rt = scratch(**kw)
    got = "calc FAIL" if rc.returncode else ("tie-out FAIL" if rt.returncode else "PASS"); ok &= got == expect
    msg = [m for m in ((rc.stdout if rc.returncode else rt.stdout).splitlines()) if m.startswith("- ")][:2]
    lines.append(f"{name}: expected {expect}, got {got} -> {'OK' if got == expect else 'MISMATCH'}"); lines += ["    " + m for m in msg]
# ---- Source files read whole and by contract; the zero-row confirmation; every field of the calculation file; the OTHER row
import json, hashlib
lines.append("\nSource files, the zero-row confirmation, the calculation file's fields and the OTHER row (each on a copy)")
def raw(d, f, fn):   # a source file edited as text: every cell exactly as an export would carry it
    x = pd.read_csv(f"{d}/{f}", dtype=str, keep_default_na=False); fn(x).to_csv(f"{d}/{f}", index=False)
def relabel(f, month, acct=None, new=None):
    return lambda d: raw(d, f, lambda x: x.assign(period=[(new or p + " ") if (p == month and (acct is None or a == acct)) else p for p, a in zip(x.period, x.account)]))
def second_row(f, col, period="2026-08 ", acct="6100", amt="99999"):
    def fn(x):
        r = x[(x.period == "2026-08") & (x.account == acct)].iloc[[0]].copy(); r["period"] = period; r[col] = amt; return pd.concat([x, r], ignore_index=True)
    return lambda d: raw(d, f, fn)
def cell(f, month, acct, col, val, ints=False):
    def fn(x):
        if ints: x[col] = [str(int(float(v))) if v and float(v).is_integer() else v for v in x[col]]   # amounts exported without decimals
        x.loc[(x.period == month) & (x.account == acct), col] = val; return x
    return lambda d: raw(d, f, fn)
def drop(f, acct): return lambda d: raw(d, f, lambda x: x[~((x.period == "2026-08") & (x.account == acct))])
def two_columns(d):   # a second column named budget_usd, with other amounts
    t = open(f"{d}/budget_2026.csv").read().splitlines(); open(f"{d}/budget_2026.csv", "w").write("\n".join([t[0] + ",budget_usd"] + [l + ",1" for l in t[1:]]) + "\n")
def table_6100_zero_budget(t):   # what the table would be if 6100 had no budget: the old wrong answer, kept to show it no longer ties
    return pd.concat([t[t.account != "OTHER"], pd.DataFrame([dict(account="6100", account_name="Rent & Occupancy", budget=0.0, actual=68500.0, variance=68500.0)]), t[t.account == "OTHER"]])
def swap_normalized(w, d):   # the normalized budget loses a source row and gains a zero in its place; hashes and the record are made to agree
    n = pd.read_csv(f"{w}/budget_2026-08_normalized.csv"); z = n[n.source != "budget_2026.csv"].iloc[0]
    n = n[n.account != 6100]; n = pd.concat([n, pd.DataFrame([dict(z, account=6100)])]); n.to_csv(f"{w}/budget_2026-08_normalized.csv", index=False)
    m = json.load(open(f"{w}/variances_2026-08.json")); m["budget_sha256"] = hashlib.sha256(open(f"{w}/budget_2026-08_normalized.csv", "rb").read()).hexdigest(); m["zero_rows"] = sorted(m["zero_rows"] + [6100])
    json.dump(m, open(f"{w}/variances_2026-08.json", "w"))
def budget_edited_later(w, d): raw(d, "budget_2026.csv", lambda x: x.assign(budget_usd=["68501.0" if (p == "2026-08" and a == "6100") else b for p, a, b in zip(x.period, x.account, x.budget_usd)]))
def W(**kv):   # the confirmation with one of its fields replaced
    out = list(WAIVER)
    for k, v in kv.items(): out[out.index(k) + 1] = v
    return tuple(out)
on4000 = lambda col, val: (lambda v: v.assign(**{col: [val if a == "4000" else x for a, x in zip(v.account, v[col])]}))
more = [("budget 6100 written '2026-08 ' (trailing space), zero-row confirmation given", dict(change_data=relabel("budget_2026.csv", "2026-08", "6100"), calc_args=WAIVER), "calc FAIL", "write 2026-08 another way"),
        ("budget 6100 written '2026-08 ', no confirmation", dict(change_data=relabel("budget_2026.csv", "2026-08", "6100")), "calc FAIL", "write 2026-08 another way"),
        ("budget 6100 written '2026-8'", dict(change_data=relabel("budget_2026.csv", "2026-08", "6100", "2026-8")), "calc FAIL", "write 2026-08 another way"),
        ("budget: second 6100 row of 99,999 written '2026-08 '", dict(change_data=second_row("budget_2026.csv", "budget_usd")), "calc FAIL", "a duplicate once the label is read"),
        ("trial balance: second 6100 row of 99,999 written '2026-08 '", dict(change_data=second_row("trial_balance_monthly.csv", "period_activity")), "calc FAIL", "a duplicate once the label is read"),
        ("budget: every December row written '2026-12 ' (the month asked for is August)", dict(change_data=relabel("budget_2026.csv", "2026-12")), "calc FAIL", "write 2026-12 another way"),
        ("budget: one row with period '2026-00'", dict(change_data=second_row("budget_2026.csv", "budget_usd", period="2026-00")), "calc FAIL", "no period or an impossible one"),
        ("budget: 6100 of March is the word 'pending', amounts exported without decimals", dict(change_data=cell("budget_2026.csv", "2026-03", "6100", "budget_usd", "pending", ints=True)), "calc FAIL", "column budget_usd holds something other than a number"),
        ("trial balance: 6100 activity of March is the word 'pending'", dict(change_data=cell("trial_balance_monthly.csv", "2026-03", "6100", "period_activity", "pending", ints=True)), "calc FAIL", "column period_activity holds something other than a number"),
        ("budget: amounts exported without decimals, nothing else changed", dict(change_data=cell("budget_2026.csv", "2026-08", "6100", "budget_usd", "68500", ints=True)), "PASS", ""),
        ("budget: two columns named budget_usd", dict(change_data=two_columns), "calc FAIL", "column name used more than once"),
        ("budget 4000 removed, confirmation with a reason of spaces only", dict(change_data=no4000, calc_args=W(**{"--reason": "   "})), "calc FAIL", "needs --reason"),
        ("budget 4000 removed, confirmation without who confirmed", dict(change_data=no4000, calc_args=W(**{"--confirmed-by": " "})), "calc FAIL", "needs --confirmed-by"),
        ("budget 4000 removed, confirmation dated 'last week'", dict(change_data=no4000, calc_args=W(**{"--confirmed-on": "last week"})), "calc FAIL", "--confirmed-on must be a date"),
        ("trial balance 6100 removed, zero-row confirmation given (it covers the budget only)", dict(change_data=drop("trial_balance_monthly.csv", "6100"), calc_args=WAIVER), "calc FAIL", "trial balance: no row for accounts [6100]"),
        ("budget 4000 removed and confirmed; then the normalized file drops 6100 for a zero (hashes made to agree)", dict(change_data=no4000, change_table=table_4000_zero_budget, calc_args=WAIVER, after_calc=swap_normalized), "tie-out FAIL", "replaces a row the source budget has"),
        ("budget 4000 removed and confirmed; then budget_2026.csv is edited before the tie-out", dict(change_data=no4000, change_table=table_4000_zero_budget, calc_args=WAIVER, after_calc=budget_edited_later), "tie-out FAIL", "changed since the calculation"),
        ("calculation file: 4000 favorable False -> True (revenue below budget)", dict(calc_raw=on4000("favorable", "True")), "tie-out FAIL", "account 4000: favorable"),
        ("calculation file: 4000 type Revenue -> Expense", dict(calc_raw=on4000("type", "Expense")), "tie-out FAIL", "account 4000: type"),
        ("calculation file: 4000 named Rent & Occupancy", dict(calc_raw=on4000("account_name", "Rent & Occupancy")), "tie-out FAIL", "account 4000: account_name"),
        ("calculation file: 4000 test_met absolute -> none", dict(calc_raw=on4000("test_met", "none")), "tie-out FAIL", "account 4000: test_met"),
        ("calculation file: 4000 material left empty", dict(calc_raw=on4000("material", "")), "tie-out FAIL", "account 4000: material (must be written True or False"),
        ("calculation file: 6100 listed twice", dict(calc_raw=lambda v: pd.concat([v, v[v.account == "6100"]])), "tie-out FAIL", "accounts listed more than once: ['6100']"),
        ("table: 4000 named Rent & Occupancy", dict(change_table=lambda t: at(t, "4000", "account_name", "Rent & Occupancy")), "tie-out FAIL", "account 4000: table name"),
        ("table: OTHER row with 999,999 in the budget column", dict(change_table=lambda t: at(t, "OTHER", "budget", 999999)), "tie-out FAIL", "row OTHER: budget must be empty"),
        ("table: 4000 percentage is the text 'not a number'", dict(change_table=lambda t: at(t.astype({"variance_pct": object}), "4000", "variance_pct", "not a number")), "tie-out FAIL", "is not a number"),
        ("budget 4000 removed and confirmed, table adjusted, 4000 percentage 'not a number' (budget zero)", dict(change_data=no4000, calc_args=WAIVER, change_table=lambda t: at(table_4000_zero_budget(t).astype({"variance_pct": object}), "4000", "variance_pct", "not a number")), "tie-out FAIL", "is not a number"),
        ("budget 4000 removed and confirmed, table adjusted, 4000 percentage 9.0 (budget zero)", dict(change_data=no4000, calc_args=WAIVER, change_table=lambda t: at(table_4000_zero_budget(t), "4000", "variance_pct", 9.0)), "tie-out FAIL", "percentage given for a zero budget")]
for name, kw, expect, must in more:
    rc, rt = scratch(**kw)
    got = "calc FAIL" if rc.returncode else ("tie-out FAIL" if rt.returncode else "PASS"); text = (rc.stdout + rc.stderr) if rc.returncode else (rt.stdout + rt.stderr)
    good = got == expect and must in text and "Traceback" not in text; ok &= good
    msg = [m for m in text.splitlines() if m.startswith("- ") and (not must or must in m)][:1] or [m for m in text.splitlines() if must and must in m][:1]
    lines.append(f"{name}: expected {expect}, got {got} -> {'OK' if good else 'MISMATCH'}"); lines += ["    " + m[:330] for m in msg]
# the independent check alone must stop too: published calculation file and table, budget with the stray row
for name, ch in (("tie-out alone, budget with a second 6100 row written '2026-08 '", second_row("budget_2026.csv", "budget_usd")), ("tie-out alone, budget 6100 of March 'pending'", cell("budget_2026.csv", "2026-03", "6100", "budget_usd", "pending", ints=True))):
    w = tempfile.mkdtemp(); d = os.path.join(w, "data"); shutil.copytree(DATA, d, ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); ch(d)
    shutil.copy("variances_2026-08.csv", w); base.to_csv(f"{w}/t.csv", index=False)
    rt = subprocess.run([sys.executable, os.path.abspath(T), "2026-08", f"{w}/t.csv", d], cwd=w, capture_output=True, text=True); shutil.rmtree(w)
    good = rt.returncode == 1 and "TIE-OUT FAILED" in rt.stdout and "Traceback" not in rt.stderr; ok &= good
    lines.append(f"{name}: expected tie-out FAIL, got {'tie-out FAIL' if rt.returncode else 'PASS'} -> {'OK' if good else 'MISMATCH'}"); lines += ["    " + m[:330] for m in rt.stdout.splitlines() if m.startswith("- ")][:1]
# ---- Audit 11: the file's structure (one parse for every reader), a month missing from a file, the confirmation re-read.
# The table is built from the calculation's own output, as a reader would build it, so a wrong figure can't hide behind a
# table that disagrees with it: only a stop with its reason is a correct answer to a damaged file.
lines.append("\nFile structure, a missing month and the confirmation on record (table built from the calculation's output)")
def auto_table(w):
    v = pd.read_csv(f"{w}/variances_2026-08.csv"); m = v[v.material == True]; imp = lambda r: r.variance if r["type"] == "Revenue" else -r.variance
    tot = round(sum(imp(r) for _, r in v.iterrows()), 2); lst = round(sum(imp(r) for _, r in m.iterrows()), 2)
    rows = [dict(account=str(r.account), budget=r.budget, actual=r.actual, variance=r.variance, variance_pct="" if r.budget == 0 else r.variance_pct) for _, r in m.iterrows()]
    pd.DataFrame(rows + [dict(account="OTHER", budget="", actual="", variance=round(tot - lst, 2), variance_pct="")]).to_csv(f"{w}/t.csv", index=False); return tot
def bytes_edit(f, fn):
    def go(d): p = f"{d}/{f}"; b = open(p, "rb").read(); open(p, "wb").write(fn(b))
    return go
def dup_budget(first, second, nl=b"\n", lead=b"", bom=b""):
    def fn(b):
        out = []
        for i, l in enumerate(b.decode().splitlines()):
            c = l.split(",")
            if i == 0: out.append(l + ",budget_usd")
            elif c[0] == "2026-08" and c[1] == "6100": out.append(",".join(c[:3] + [first, second]))
            else: out.append(l + "," + c[3])
        return bom + lead + nl.join(x.encode() for x in out) + nl
    return fn
def month_out(f, month="2026-08"): return lambda d: raw(d, f, lambda x: x[x.period != month])
def header_only(f): return lambda d: raw(d, f, lambda x: x.iloc[0:0])
def august_zero(d): raw(d, "budget_2026.csv", lambda x: x.assign(budget_usd=["0.0" if p == "2026-08" else b for p, b in zip(x.period, x.budget_usd)]))
def meta_edit(**kv):
    def go(w, d):
        m = json.load(open(f"{w}/variances_2026-08.json")); m.update(kv); json.dump(m, open(f"{w}/variances_2026-08.json", "w"))
    return go
NUL = bytes_edit("budget_2026.csv", lambda b: b.replace(b"2026-08,6100,Rent & Occupancy,68500.0", b"2026-08,6100,Rent & Occupancy,68\x00500.0"))
cases = [("budget: second budget_usd column, header on line 1", bytes_edit("budget_2026.csv", dup_budget("68500.0", "0.0")), (), None, "calc FAIL", "column name used more than once: 'budget_usd' in columns 4, 5"),
         ("budget: blank line, then the header with two budget_usd (6100: 68,500 then 0)", bytes_edit("budget_2026.csv", dup_budget("68500.0", "0.0", lead=b"\n")), (), None, "calc FAIL", "line 1 is blank"),
         ("budget: blank line, then the header with two budget_usd (6100: 0 then 68,500)", bytes_edit("budget_2026.csv", dup_budget("0.0", "68500.0", lead=b"\n")), (), None, "calc FAIL", "line 1 is blank"),
         ("the same, Windows line ends (CRLF)", bytes_edit("budget_2026.csv", dup_budget("0.0", "68500.0", nl=b"\r\n", lead=b"\r\n")), (), None, "calc FAIL", "line 1 is blank"),
         ("the same, with a byte-order mark before the blank line", bytes_edit("budget_2026.csv", dup_budget("0.0", "68500.0", lead=b"\n", bom=b"\xef\xbb\xbf")), (), None, "calc FAIL", "line 1 is blank"),
         ("budget: blank line above the header, one budget_usd column, nothing else changed", bytes_edit("budget_2026.csv", lambda b: b"\n" + b), (), None, "calc FAIL", "line 1 is blank"),
         ("budget: a title line above the header", bytes_edit("budget_2026.csv", lambda b: b"Budget 2026 export\n" + b), (), None, "calc FAIL", "records don't have the 1 fields of the header"),
         ("budget: a NUL byte inside the August amount of 6100 (68<NUL>500.0)", NUL, (), None, "calc FAIL", "control character '\\x00' at line 142"),
         ("budget: an extra unnamed field at the start of every data row", bytes_edit("budget_2026.csv", lambda b: b"\n".join([l if i == 0 else b"x," + l for i, l in enumerate(b.split(b"\n")) if l]) + b"\n"), (), None, "calc FAIL", "records don't have the 4 fields of the header"),
         ("budget: one row with a field missing", bytes_edit("budget_2026.csv", lambda b: b.replace(b"2026-08,6100,Rent & Occupancy,68500.0", b"2026-08,6100,68500.0")), (), None, "calc FAIL", "line 142 has 3"),
         ("budget: a blank line between two data rows (harmless)", bytes_edit("budget_2026.csv", lambda b: b.replace(b"2026-08,6100,Rent & Occupancy,68500.0\n", b"2026-08,6100,Rent & Occupancy,68500.0\n\n")), (), None, "PASS", "-104,694.59"),
         ("budget: every row of August removed", month_out("budget_2026.csv"), (), None, "calc FAIL", "budget: no row at all for 2026-08"),
         ("budget: every row of August removed, zero-row confirmation given", month_out("budget_2026.csv"), WAIVER, None, "calc FAIL", "covers rows left out of a month, not a month left out of the file"),
         ("trial balance: every row of August removed", month_out("trial_balance_monthly.csv"), (), None, "calc FAIL", "trial balance: no row at all for 2026-08"),
         ("budget: header only", header_only("budget_2026.csv"), (), None, "calc FAIL", "it has its header and no rows"),
         ("trial balance: header only", header_only("trial_balance_monthly.csv"), (), None, "calc FAIL", "it has its header and no rows"),
         ("budget: August complete, every amount zero", august_zero, (), None, "PASS", "TIE-OUT PASSED"),
         ("4000 removed and confirmed; the record then names 'Another owner'", no4000, WAIVER, meta_edit(confirmed_by="Another owner"), "tie-out FAIL", "confirmed_by ('Maya Brooks, FP&A' on the row, 'Another owner'"),
         ("4000 removed and confirmed; the record's date then 'not a date'", no4000, WAIVER, meta_edit(confirmed_on="not a date"), "tie-out FAIL", "confirmed_on 'not a date' is not a date"),
         ("4000 removed and confirmed; the record's date then 2026-09-04 (valid, different)", no4000, WAIVER, meta_edit(confirmed_on="2026-09-04"), "tie-out FAIL", "confirmed_on ('2026-09-03' on the row, '2026-09-04'"),
         ("4000 removed and confirmed; the record's reason then changed", no4000, WAIVER, meta_edit(reason="another reason"), "tie-out FAIL", "confirmation_reason ("),
         ("4000 removed and confirmed; the record's reference then changed", no4000, WAIVER, meta_edit(reference="elsewhere"), "tie-out FAIL", "confirmation_reference ("),
         ("4000 removed and confirmed, nothing altered", no4000, WAIVER, None, "PASS", "TIE-OUT PASSED")]
for name, change, args, after, expect, must in cases:
    w = tempfile.mkdtemp(); d = os.path.join(w, "data"); shutil.copytree(DATA, d, ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); change(d)
    rc = subprocess.run([sys.executable, os.path.abspath(C), "2026-08", d, *args], cwd=w, capture_output=True, text=True); got, text, tot = "calc FAIL", rc.stdout + rc.stderr, None
    if rc.returncode == 0:
        tot = auto_table(w)
        if after: after(w, d)
        rt = subprocess.run([sys.executable, os.path.abspath(T), "2026-08", "t.csv", d], cwd=w, capture_output=True, text=True); text = rt.stdout + rt.stderr
        got = "tie-out FAIL" if rt.returncode else "PASS"
    shutil.rmtree(w)
    good = got == expect and must in text and "Traceback" not in text; ok &= good
    msg = next((m for m in text.splitlines() if must in m), text.strip().splitlines()[-1] if text.strip() else "")
    lines.append(f"{name}: expected {expect}, got {got} -> {'OK' if good else 'MISMATCH'}"); lines.append("    " + msg.strip()[:330])
for name, ch, must in (("tie-out alone, budget with a NUL inside the August amount of 6100", NUL, "control character"), ("tie-out alone, budget with a blank line above a doubled budget_usd header", bytes_edit("budget_2026.csv", dup_budget("0.0", "68500.0", lead=b"\n")), "line 1 is blank")):
    w = tempfile.mkdtemp(); d = os.path.join(w, "data"); shutil.copytree(DATA, d, ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); ch(d)
    shutil.copy("variances_2026-08.csv", w); base.to_csv(f"{w}/t.csv", index=False)
    rt = subprocess.run([sys.executable, os.path.abspath(T), "2026-08", f"{w}/t.csv", d], cwd=w, capture_output=True, text=True); shutil.rmtree(w)
    good = rt.returncode == 1 and "TIE-OUT FAILED" in rt.stdout and must in rt.stdout and "Traceback" not in rt.stderr; ok &= good
    lines.append(f"{name}: expected tie-out FAIL, got {'tie-out FAIL' if rt.returncode else 'PASS'} -> {'OK' if good else 'MISMATCH'}"); lines += ["    " + m[:330] for m in rt.stdout.splitlines() if m.startswith("- ")][:1]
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
