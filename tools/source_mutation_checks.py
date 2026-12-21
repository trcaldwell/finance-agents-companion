"""source_mutation_checks.py - Every source file, every column, damaged one way at a time; every program that turns the
file into a figure is run on the copy. One rule for all of them:

    a damaged file either stops the program, with a reason and no traceback, or leaves its result exactly as it was.
    It never changes a figure and still ends well.

Three families of change. Structural ones (a blank or title line above the header, a column name used twice even with
identical values, alone and combined with a blank line, a NUL or other control character in a cell, a record with a field
more or less, an unclosed quote) must stop the program, always: a file that can be read two ways has no single meaning.
The other two: Harmless ones (amounts exported without decimals, rows or columns in another order, a byte-order
mark, Windows line ends, every cell quoted) must leave the result identical. Damaging ones (a word in an amount, an empty
cell, a thousands separator, a period or a date written another way, a column name used twice) must stop the program or,
where the damaged cell is outside what the program uses and a documented rule says so, leave the result identical.
The damage is applied to the first data row, to the last, and to every row of the column (so that the rows a program
uses are certainly among those damaged); the column-name case concerns the whole file.

Programs: the variance calculation and its tie-out (Chapter 4), the bank reconciliation and the FX check (Chapter 6),
the forward forecast (Chapter 8). The close (Chapter 10) reads the same files through the same gate; its own cases are
C23 in chapters/ch10/control_tests.txt, and a sample of harmless changes is run on the full close here with --close.
Run from the repository root: python tools/source_mutation_checks.py [--close]   (writes tools/source_mutation_checks.txt)"""
import os, sys, json, shutil, subprocess, tempfile, hashlib, csv, io
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); D = f"{ROOT}/data/harborline"
sys.path.insert(0, f"{ROOT}/skills/_shared"); import source_files as sf
PY = sys.executable; AL = f"{ROOT}/skills/bank-reconciliation/references/aliases.csv"
FORECAST = ("import sys, json; sys.path.insert(0, sys.argv[1] + '/skills/cash-forecast/scripts'); import forecast_engine as fe, contract_items as ci, pandas as pd\n"
            "try:\n l, dr, o = fe.build(sys.argv[2], '2026-12-31', extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=sys.argv[1] + '/chapters/ch06/reconciling_items_v2.csv')\n"
            "except ValueError as e: print('FORECAST NOT BUILT:', str(e)[:300]); sys.exit(2)\n"
            "w = fe.weekly(l, o, '2026-12-31'); print(json.dumps(dict(week13=round(float(w['Ending balance'].iloc[-1]), 2), opening=round(float(o), 2), lines=len(l), drivers=pd.DataFrame(dr)[['driver', 'value']].astype(str).values.tolist())))")
def run(cmd, cwd): p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True); return p.returncode, p.stdout, p.stderr
def digest(*paths): return hashlib.sha256(b"".join(open(p, "rb").read() if os.path.exists(p) else b"<absent>" for p in paths)).hexdigest()[:16]
def variances(d, w):
    c, o, e = run([PY, f"{ROOT}/skills/variance-commentary/scripts/compute_variances.py", "2026-08", d], w)
    if c: return c, o + e, None
    shutil.copy(f"{ROOT}/chapters/ch04/commentary_2026-08_v2.csv", f"{w}/t.csv")
    c2, o2, e2 = run([PY, f"{ROOT}/skills/variance-commentary/scripts/tie_out.py", "2026-08", "t.csv", d], w)
    return c2, o2 + e2, digest(f"{w}/variances_2026-08.csv") + " " + o2.strip().splitlines()[-1] if not c2 else None
def reconcile(d, w):
    c, o, e = run([PY, f"{ROOT}/skills/bank-reconciliation/scripts/reconcile.py", d, AL, f"{w}/out", "--version", "v2.1"], w)
    return c, o + e, digest(f"{w}/out/reconciliations_v2.1.csv", f"{w}/out/reconciling_items_v2.1.csv") if not c else None
def fx(d, w):
    c, o, e = run([PY, f"{ROOT}/skills/bank-reconciliation/scripts/fx_check.py", d, "--out", f"{w}/fx", "--month", "2026-12"], w)
    return c, o + e, digest(f"{w}/fx/fx_rate_exceptions.csv") + " " + json.dumps({k: v for k, v in json.load(open(f"{w}/fx/fx_check_status.json")).items() if "time" not in k}, sort_keys=True)[:400] if not c else None
def forecast(d, w):
    c, o, e = run([PY, "-c", FORECAST, ROOT, d], f"{ROOT}/chapters/ch08"); return c, o + e, o.strip() if not c else None
def close(d, w):
    r = f"{w}/repo"; os.makedirs(f"{r}/chapters/ch10"); shutil.copytree(f"{ROOT}/skills", f"{r}/skills", ignore=shutil.ignore_patterns("__pycache__")); os.makedirs(f"{r}/data"); os.symlink(d, f"{r}/data/harborline")
    shutil.copytree(f"{ROOT}/chapters/ch05", f"{r}/chapters/ch05"); shutil.copytree(f"{ROOT}/chapters/ch06", f"{r}/chapters/ch06")
    c, o, e = run([PY, "../../skills/close-orchestrator/scripts/close_orchestrator.py", "v2"], f"{r}/chapters/ch10"); sp = f"{r}/chapters/ch10/run_v2/summary.json"
    s = json.load(open(sp)) if os.path.exists(sp) else {}
    if not str(s.get("reviewer_verdict", "")).startswith("READY"): return c or 9, s.get("reviewer_verdict", o + e), None
    return 0, "", json.dumps({k: s[k] for k in ("reviewer_verdict", "findings", "adjustments", "proposed_total", "profit_effect_pre_tax", "material_lines")}, sort_keys=True) + " " + digest(f"{r}/chapters/ch10/run_v2/adjustments.csv")
PROGRAMS = [("variances and tie-out, August", variances, ["trial_balance_monthly.csv", "budget_2026.csv", "chart_of_accounts.csv"]),
            ("bank reconciliation v2.1", reconcile, ["gl_2026.csv", "bank_boa_operating_2026.csv", "bank_rec_2025-12_outstanding.csv"]),
            ("FX check, December", fx, ["gl_2026.csv", "bank_barclays_gbp_2026.csv"]),
            ("forward forecast at December 31", forecast, ["gl_2026.csv", "ap_invoice_register_2026.csv", "bank_boa_operating_2026.csv", "budget_2026.csv", "sales_by_region_channel_2026.csv", "chart_of_accounts.csv", "trial_balance_monthly.csv"])]
ONLY = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None   # development: one program by a word of its name; the published file comes from a full run
if ONLY: PROGRAMS = [p for p in PROGRAMS if ONLY in p[0]]
if "--close" in sys.argv: PROGRAMS = [("close v2 (harmless and structural changes)", close, ["budget_2026.csv", "trial_balance_monthly.csv", "gl_2026.csv", "bank_boa_operating_2026.csv", "fx_confirmations.csv"])]
def rows(p): t = open(p, newline="", encoding="utf-8").read(); r = list(csv.reader(io.StringIO(t))); return r[0], r[1:]
def write(p, head, body, quoting=csv.QUOTE_MINIMAL, nl="\n", bom=False):
    b = io.StringIO(); w = csv.writer(b, quoting=quoting, lineterminator=nl); w.writerow(head); w.writerows(body); open(p, "w", newline="", encoding="utf-8-sig" if bom else "utf-8").write(b.getvalue())
def harmless(f, schema):
    num = [c for c, k in schema.items() if k.rstrip("?") == "num"]
    def ints(h, b): return h, [[(str(int(float(v))) if h[i] in num and v and float(v).is_integer() else v) for i, v in enumerate(r)] for r in b]
    yield "amounts exported without decimals", lambda p: write(p, *ints(*rows(p)))
    yield "rows in reverse order", lambda p: (lambda h, b: write(p, h, b[::-1]))(*rows(p))
    yield "columns in reverse order", lambda p: (lambda h, b: write(p, h[::-1], [r[::-1] for r in b]))(*rows(p))
    yield "byte-order mark at the start", lambda p: write(p, *rows(p), bom=True)
    yield "Windows line ends", lambda p: write(p, *rows(p), nl="\r\n")
    yield "every cell quoted", lambda p: write(p, *rows(p), quoting=csv.QUOTE_ALL)
    yield "a blank line between two data rows", lambda p: (lambda t: open(p, "wb").write(t.replace(b"\n", b"\n\n", 2).replace(b"\n\n", b"\n", 1)))(open(p, "rb").read())
    yield "two blank lines at the end", lambda p: (lambda t: open(p, "wb").write(t + b"\n\n"))(open(p, "rb").read())
def structural(f, schema):
    """Changes to the file's structure, alone and combined. Every one must stop the program: a file whose records can be
    read in two ways has no single meaning, even when the first reading happens to give the reference total."""
    def bts(fn): return lambda p: (lambda t: open(p, "wb").write(fn(t)))(open(p, "rb").read())
    first_num = next((c for c, k in schema.items() if k.rstrip("?") in ("num", "int")), None)
    def dup_same(p):   # a second column with the same name and identical values: the first reading is right by coincidence
        h, b = rows(p); c = first_num or h[0]; i = h.index(c); write(p, h + [c], [r + [r[i]] for r in b])
    yield "a blank line above the header", bts(lambda t: b"\n" + t)
    yield "a blank line above the header, Windows line ends, byte-order mark", bts(lambda t: b"\xef\xbb\xbf\r\n" + t.replace(b"\n", b"\r\n"))
    yield "a title line above the header", bts(lambda t: b"Export of " + f.encode() + b"\n" + t)
    yield "a second column with the same name and identical values", dup_same
    yield "a blank line above the header and a second column with the same name and identical values", lambda p: (dup_same(p), bts(lambda t: b"\n" + t)(p))
    yield "a NUL byte inside a cell of the first data row", bts(lambda t: (lambda i: t[:i + 2] + b"\x00" + t[i + 2:])(t.index(b"\n") + 1))
    yield "a NUL byte inside a cell of the last data row", bts(lambda t: (lambda i: t[:i + 2] + b"\x00" + t[i + 2:])(t.rstrip(b"\n").rindex(b"\n") + 1))
    yield "a vertical-tab control character in a cell", bts(lambda t: (lambda i: t[:i + 1] + b"\x0b" + t[i + 1:])(t.index(b"\n") + 1))
    yield "an extra unnamed field at the start of every data row", lambda p: (lambda h, b: write(p, h, [["x"] + r for r in b]))(*rows(p))
    yield "one field more in the last data row", lambda p: (lambda h, b: write(p, h, b[:-1] + [b[-1] + ["x"]]))(*rows(p))
    yield "one field fewer in the first data row", lambda p: (lambda h, b: write(p, h, [b[0][:-1]] + b[1:]))(*rows(p))
    yield "an unclosed quote in the first data row", bts(lambda t: (lambda i: t[:i] + b'"' + t[i:])(t.index(b"\n") + 1))
def damaging(f, schema):
    def cell(col, where, fn):
        def go(p):
            h, b = rows(p); i = h.index(col)
            for j in (range(len(b)) if where == "every" else [0 if where == "first" else len(b) - 1]): b[j][i] = fn(b[j][i])
            write(p, h, b)
        return go
    for col, k in schema.items():
        kind = k.rstrip("?")
        for where in ("first", "last", "every"):   # "every": the whole column, so the rows a program uses are certainly among them
            if kind in ("num", "int"):
                yield f"{col}, {where} row: the word 'pending'", cell(col, where, lambda v: "pending")
                yield f"{col}, {where} row: empty", cell(col, where, lambda v: "")
                yield f"{col}, {where} row: a space after the value", cell(col, where, lambda v: v + " ")
            if kind == "num": yield f"{col}, {where} row: thousands separator", cell(col, where, lambda v: "1,234,567.00")
            if kind == "int": yield f"{col}, {where} row: a decimal part (.9)", cell(col, where, lambda v: v + ".9")
            if kind == "period":
                yield f"{col}, {where} row: a space after the month", cell(col, where, lambda v: v + " ")
                yield f"{col}, {where} row: month without its zero", cell(col, where, lambda v: v[:5] + str(int(v[5:7])) if v[5] == "0" else v.replace("-", "/"))
                yield f"{col}, {where} row: empty", cell(col, where, lambda v: "")
            if kind == "date":
                yield f"{col}, {where} row: written DD/MM/YYYY", cell(col, where, lambda v: f"{v[8:10]}/{v[5:7]}/{v[:4]}")
                yield f"{col}, {where} row: a space after the date", cell(col, where, lambda v: v + " ")
                yield f"{col}, {where} row: empty", cell(col, where, lambda v: "")
        if kind in ("num", "int", "period", "date"):
            def twice(p, col=col):
                h, b = rows(p); i = h.index(col); write(p, h + [col], [r + [("999" if kind in ("num", "int") else r[i])] for r in b])
            yield f"{col}: a second column with the same name", twice
def seed(d):   # the close is also run with one valid bank confirmation (line 7842 at 1.35), so that its file can be damaged too
    if "--close" in sys.argv: open(f"{d}/fx_confirmations.csv", "w").write("line_id,confirmed_rate,evidence,confirmed_by,confirmed_on,confirmation_id,supersedes\n7842,1.35,SIMULATED: Barclays confirmation,Marcus Webb,2027-01-07,B,\n")
out, bad = [], 0
def say(s): print(s, flush=True); out.append(s)
for pname, prog, files in PROGRAMS:
    w0 = tempfile.mkdtemp(); d0 = f"{w0}/d"; shutil.copytree(D, d0); seed(d0); os.makedirs(f"{w0}/w"); c0, t0, base = prog(d0, f"{w0}/w"); shutil.rmtree(w0)
    say(f"\n{pname}: baseline exit {c0}" + ("" if base else f" NO BASELINE: {t0[-300:]}"))
    for f in files:
        schema = sf.SCHEMAS[sf.kind_of(f)]; n = {"same": 0, "stopped": 0}; notes = []
        muts = [("harmless", *m) for m in harmless(f, schema)] + [("structural", *m) for m in structural(f, schema)] + ([] if "--close" in sys.argv else [("damaging", *m) for m in damaging(f, schema)])
        for fam, mname, change in muts:
            t = tempfile.mkdtemp(); d = f"{t}/d"; shutil.copytree(D, d, ignore=None if "--close" in sys.argv else shutil.ignore_patterns("invoices", "emails", "ANSWERS", "commentary")); os.makedirs(f"{t}/w")   # the close reads the documents too
            seed(d)
            try: change(f"{d}/{f}")
            except Exception as e: notes.append(f"    (change not applicable: {mname}: {type(e).__name__})"); shutil.rmtree(t); continue
            c, text, res = prog(d, f"{t}/w"); shutil.rmtree(t)
            trace = "Traceback" in text
            if res is not None and res == base: n["same"] += 1; verdict = "result identical"
            elif res is None and c != 0 and not trace: n["stopped"] += 1; verdict = "stopped"
            else: verdict = "WRONG: " + ("ended with a traceback" if trace else "ended well with a different result" if res is not None else f"exit {c}")
            ok = verdict == "result identical" if fam == "harmless" else verdict == "stopped" if fam == "structural" else verdict in ("stopped", "result identical")
            if not ok: bad += 1
            if not ok or (fam == "harmless" and verdict != "result identical"): notes.append(f"    NOT AS REQUIRED  {fam}: {mname} -> {verdict}: {' '.join(text.strip().split())[-260:]}")
            elif fam == "damaging" and verdict == "result identical": notes.append(f"    left the result identical ({'column' if 'every row' in mname else 'cell'} outside what this program uses): {mname}")
        say(f"  {f}: {len(muts)} changes; {n['stopped']} stopped with a reason, {n['same']} left the result identical" + ("" if not any("NOT AS" in x for x in notes) else "; SEE BELOW"))
        for x in notes: say(x)
say(f"\n{'Every change either stopped the program or left its result identical.' if not bad else f'{bad} CHANGES NOT AS REQUIRED.'}")
open(os.path.join(ROOT, "tools", "source_mutation_checks" + ("_close" if "--close" in sys.argv else "") + ".txt") if not ONLY else os.path.join(tempfile.gettempdir(), "source_mutation_checks_partial.txt"), "w").write("\n".join(out) + "\n")
sys.exit(1 if bad else 0)
