"""rule_tests.py - Edge cases for the matching rules (reconcile.py, v2.1) on a small synthetic dataset, plus a
permutation test on Harborline's Q4. Run from /chapters/ch06; writes rule_tests.txt."""
import subprocess, sys, os, shutil, tempfile
import pandas as pd
R = "../.."; REC = f"{R}/skills/bank-reconciliation/scripts/reconcile.py"; ALIAS = f"{R}/skills/bank-reconciliation/references/aliases.csv"
GULF, NORTH = "Gulfstream Electronics Supply", "Northfork Outdoor Gear Co."
gl_rows, bank_rows = [], []
def gl(lid, date, desc, party, amt, account=1000, source="AP_PAYMENT"):
    gl_rows.append(dict(line_id=lid, je_id=f"JE-{lid}", date=date, entity="HSC-US", account=account, account_name="Cash", description=desc,
                        party=party, doc_ref=f"T{lid}", debit=max(amt, 0), credit=max(-amt, 0), currency="USD", amount_local=abs(amt), fx_rate=1.0, source=source))
def bank(bid, date, desc, amt):
    bank_rows.append(dict(bank_txn_id=bid, date=date, description=desc, amount=amt, balance=0.0))
gl(0, "2026-01-01", "Opening balances FY2026", "", 0.0, source="OPENING")   # the book balance starts from the ledger's opening line
# A. two release dates with the same total -> held
gl(1, "2026-10-13", "Supplier payment", GULF, -600.00); gl(2, "2026-10-13", "Supplier payment", GULF, -400.00)
gl(3, "2026-10-14", "Supplier payment", GULF, -1000.00)
bank("A1", "2026-10-14", "ACH DEBIT GULFSTREAM ELEC SUP", -1000.00)
# B. two separate debits on one day, each paying one invoice -> each matched one to one
gl(4, "2026-10-20", "Supplier payment", NORTH, -300.00); gl(5, "2026-10-20", "Supplier payment", NORTH, -700.00)
bank("B1", "2026-10-20", "ACH DEBIT NORTHFORK OUTDOOR", -300.00); bank("B2", "2026-10-20", "ACH DEBIT NORTHFORK OUTDOOR", -700.00)
# C. the same amount on the GBP account's ledger line -> never a candidate for the USD account
gl(6, "2026-10-22", "Supplier payment", GULF, -2222.22, account=1020); bank("C1", "2026-10-22", "ACH DEBIT GULFSTREAM ELEC SUP", -2222.22)
# D. a descriptor with no approved alias -> left for review
gl(7, "2026-10-23", "Supplier payment", "Unknown Marine LLC", -555.55); bank("D1", "2026-10-23", "ACH DEBIT UNKNWN MARINE", -555.55)
# E. the same check number on two accounts -> only the operating account's check matches
gl(8, "2026-10-05", "Check #5001", GULF, -800.00); gl(9, "2026-10-05", "Check #5001", GULF, -800.00, account=1020)
bank("E1", "2026-10-26", "CHECK 5001", -800.00)
# F. two lockbox deposits competing for one day's receipts
gl(10, "2026-10-27", "Customer receipt", "Keel & Compass Dealers", 1500.00, source="CASH_RECEIPT")
bank("F1", "2026-10-28", "LOCKBOX DEPOSIT 004417", 1500.00); bank("F2", "2026-10-28", "LOCKBOX DEPOSIT 004417", 1500.00)
def run(gldf, bkdf):
    tmp = tempfile.mkdtemp(); d = os.path.join(tmp, "d"); os.makedirs(d)
    gldf.to_csv(os.path.join(d, "gl_2026.csv"), index=False); bkdf.to_csv(os.path.join(d, "bank_boa_operating_2026.csv"), index=False)
    out = os.path.join(tmp, "o"); subprocess.run([sys.executable, REC, d, ALIAS, out, "--version", "v2.1", "--months", "2026-10"], check=True, capture_output=True)
    bm = pd.read_csv(os.path.join(out, "bank_matched_v2.1.csv")); lm = pd.read_csv(os.path.join(out, "ledger_matched_v2.1.csv"))
    shutil.rmtree(tmp); return bm, lm
bm, lm = run(pd.DataFrame(gl_rows), pd.DataFrame(bank_rows))
def got(bid):
    r = bm[bm.bank_txn_id == bid].iloc[0]
    return sorted(lm[lm.match == r.match].line_id.tolist()) if pd.notna(r.match) else ("held" if str(r.rule).startswith("held") else "open")
cases = [("A two dates, same total", "A1", "held"), ("B two debits, same day (1)", "B1", [4]), ("B two debits, same day (2)", "B2", [5]),
         ("C same amount on the GBP account", "C1", "open"), ("D descriptor without approved alias", "D1", "open"),
         ("E same check number on two accounts", "E1", [8])]
lines = [f"{n}: expected {e}, got {got(b)} -> {'OK' if got(b) == e else 'MISMATCH'}" for n, b, e in cases]
f = [got("F1"), got("F2")]
lines.append(f"F two deposits, one group: one matched to [10], the other open; got {f} -> {'OK' if sorted(map(str, f)) == sorted(['[10]', 'open']) else 'MISMATCH'}")
# permutation: shuffle row order of both inputs; the economic result must not change
base_gl = pd.read_csv(f"{R}/data/harborline/gl_2026.csv"); base_bank = pd.read_csv(f"{R}/data/harborline/bank_boa_operating_2026.csv")
def econ(gldf, bkdf):
    tmp = tempfile.mkdtemp(); d = os.path.join(tmp, "d"); shutil.copytree(f"{R}/data/harborline", d, ignore=shutil.ignore_patterns("invoices", "contracts", "ANSWERS", "emails"))
    gldf.to_csv(os.path.join(d, "gl_2026.csv"), index=False); bkdf.to_csv(os.path.join(d, "bank_boa_operating_2026.csv"), index=False)
    out = os.path.join(tmp, "o"); subprocess.run([sys.executable, REC, d, ALIAS, out, "--version", "v2.1"], check=True, capture_output=True)
    rec = pd.read_csv(os.path.join(out, "reconciliations_v2.1.csv")); bm = pd.read_csv(os.path.join(out, "bank_matched_v2.1.csv"))
    shutil.rmtree(tmp)
    q4 = bm[bm.date >= "2026-10-01"]
    return rec.round(2).to_csv(index=False), int(q4.match.notna().sum())
a = econ(base_gl, base_bank); b = econ(base_gl.sample(frac=1, random_state=7), base_bank.sample(frac=1, random_state=11))
lines.append(f"Permutation of both input files (Harborline Q4): reconciliations identical = {a[0] == b[0]}; bank lines matched {a[1]} vs {b[1]} -> {'OK' if a == b else 'MISMATCH'}")
open("rule_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
