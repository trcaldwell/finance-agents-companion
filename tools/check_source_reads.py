"""check_source_reads.py - No program in this repository reads a CSV on its own.
Every read goes through skills/_shared/source_files.py: read() for a source export (typed by its contract), table() for a
file the repository wrote itself. This check fails if a program calls pandas.read_csv, csv.reader or csv.DictReader
directly, or reads a source export with table() instead of read(). Test programs are exempt for the copies they alter
on purpose (they write malformed files and must see them as written); the programs they test are not.
The two readings allowed to use table() on a source export are listed in ALLOWED, each with its reason.
Run from the repository root: python tools/check_source_reads.py"""
import os, re, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SOURCE = r"(budget_\d{4}|trial_balance_monthly|chart_of_accounts|gl_\d{4}|ap_invoice_register|vendor_master|bank_boa_operating|bank_barclays_gbp|bank_rec_\d{4}|sales_by_region_channel|ar_aging_|ap_aging_|aliases|contract_register)[^\"']*\.csv"
ALLOWED = {   # (file, text on the line): why a source export is read with table() there
    ("skills/cash-forecast/scripts/forecast_engine.py", "sales_by_region_channel"): "the sales history is checked by sales_problems() on the rows up to the last closed month only; later rows must not stop an earlier forecast",
    ("skills/cash-forecast/scripts/forecast_engine.py", "tbp"): "same rule for the trial balance inside sales_problems(): the time cut comes first, then every cell used is converted and checked",
    ("skills/close-orchestrator/scripts/check_posting.py", "--ledger"): "the ledger line named by a proposal is validated field by field, as written, by fx_schema(); an account of 1020.9 must reach that check to be explained",
    ("skills/invoice-extraction/scripts/approval_matrix.py", "to_dict"): "the register is read by contract on the line above; this second reading hands the rules every cell as written",
    ("skills/bank-reconciliation/scripts/fx_check.py", "cf = sf.table(path"): "bank confirmations: every cell as written (an ID is text); the checks that follow judge each record",
    ("skills/close-orchestrator/scripts/close_orchestrator.py", "cf = sf.table(confp"): "the reviewer's own reading of the bank confirmations, every cell as written",
}
TESTS = re.compile(r"(_tests?|control_tests|support_tests)\.py$")
bad = []; n_files = n_reads = 0
for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in (".git", "__pycache__", "history")]
    for f in fn:
        if not f.endswith(".py"): continue
        p = os.path.join(dp, f); rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
        if rel.endswith("/source_files.py") or rel in ("tools/check_source_reads.py", "tools/source_mutation_checks.py", "tools/audit11_acceptance.py", "tools/clean_folder_checks.py") or TESTS.search(rel): continue   # test tools write damaged files as text, on purpose, and read them back the same way
        n_files += 1
        for i, line in enumerate(open(p, encoding="utf-8").read().splitlines(), 1):
            code = line.split("#")[0] if not line.lstrip().startswith(('"', "'")) else line
            if re.search(r"\bread_csv\s*\(|csv\.(reader|DictReader)\s*\(|\bread_table\s*\(|\bread_excel\s*\(", code): bad.append(f"{rel}:{i}: reads a file without source_files")
            n_reads += len(re.findall(r"\bsf\.(read|table)\s*\(", code))
            for m in re.finditer(r"sf\.table\s*\(", code):
                rest = code[m.end():m.end() + 160]
                if re.search(SOURCE, rest) or any(k in code for (fl, k) in ALLOWED if fl == rel and k in ("tbp", "--ledger", "cf = sf.table(path", "cf = sf.table(confp", "to_dict")):
                    if not any(fl == rel and k in code for (fl, k) in ALLOWED): bad.append(f"{rel}:{i}: a source export is read with table(); use read()")
# a skill folder uploaded on its own must still run: each carries a copy of the reader (and the forecast a copy of the
# completeness check), found when skills/_shared is not beside it. The copies must be the master, byte for byte.
import glob, hashlib
h = lambda q: hashlib.sha256(open(q, "rb").read()).hexdigest(); n_copies = 0
for d in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "scripts")) + glob.glob(os.path.join(ROOT, "evals", "*"))):   # skill scripts and scorers: each must run copied on its own
    uses = any(("source_files as sf" in open(q, encoding="utf-8").read() or "from source_files" in open(q, encoding="utf-8").read()) for q in glob.glob(d + "/*.py") if not q.endswith("source_files.py"))
    c = os.path.join(d, "source_files.py"); rel = os.path.relpath(c, ROOT).replace(os.sep, "/")
    if uses and not os.path.exists(c): bad.append(f"{rel}: missing; copy skills/_shared/source_files.py there")
    elif os.path.exists(c):
        n_copies += 1
        if h(c) != h(os.path.join(ROOT, "skills/_shared/source_files.py")): bad.append(f"{rel}: differs from skills/_shared/source_files.py; copy the master again")
cc = os.path.join(ROOT, "skills/cash-forecast/scripts/completeness.py")
if not os.path.exists(cc) or h(cc) != h(os.path.join(ROOT, "skills/variance-commentary/scripts/completeness.py")): bad.append("skills/cash-forecast/scripts/completeness.py: missing or different from the one in variance-commentary")
print(f"{n_copies} skill and scorer folders carry an identical copy of the reader")
print(f"{n_files} programs, {n_reads} file reads through source_files; {len(ALLOWED)} documented readings of a source export as written")
if bad: print("NOT ALLOWED:\n- " + "\n- ".join(bad)); sys.exit(1)
print("Every CSV is read through source_files.")
