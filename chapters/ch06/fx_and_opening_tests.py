"""fx_and_opening_tests.py - Tests of the FX check and of the book balance's starting point (Chapter 6).
Run from /chapters/ch06: python fx_and_opening_tests.py  (writes fx_and_opening_tests.txt)"""
import os, sys, json, shutil, subprocess, tempfile
import pandas as pd
R = os.path.abspath("../.."); D = f"{R}/data/harborline"; S = f"{R}/skills/bank-reconciliation/scripts"
out = []; ok = True
def say(s): print(s); out.append(s)
def fx(data):
    o = tempfile.mkdtemp(); subprocess.run([sys.executable, f"{S}/fx_check.py", data, "--out", o, "--month", "2026-12"], capture_output=True, check=True)
    st = json.load(open(f"{o}/fx_check_status.json")); ex = pd.read_csv(f"{o}/fx_rate_exceptions.csv"); shutil.rmtree(o); return st, ex
def copy(): t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "ANSWERS")); return t, f"{t}/d"
rates = {int(k): v for k, v in json.load(open(f"{D}/fx_rates_2026.json"))["gbpusd_monthly_avg"].items()}
# the January 14 payment (line 281, booked at 1.268 = the January average), rebooked at rates around the 2% line
for label, rate, flagged in (("+2.000%", rates[1] * 1.02, False), ("+2.004%", 1.29341072, True), ("-2.000%", rates[1] * 0.98, False), ("-2.004%", rates[1] * (1 - 0.02004), True)):
    t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv"); g.loc[g.line_id == 281, "fx_rate"] = rate; g.to_csv(f"{d}/gl_2026.csv", index=False)
    st, ex = fx(d); got = 281 in set(ex.line_id); good = got == flagged; ok &= good
    say(f"Rate {rate:.8f} ({label} from {rates[1]}): {'flagged' if got else 'not flagged'}, expected {'flagged' if flagged else 'not flagged'} -> {'OK' if good else 'UNEXPECTED'}")
    shutil.rmtree(t)
t, d = copy(); j = json.load(open(f"{d}/fx_rates_2026.json")); del j["gbpusd_monthly_avg"]["3"]; json.dump(j, open(f"{d}/fx_rates_2026.json", "w"))
st, ex = fx(d); n = int((ex.reason == "no benchmark for the month").sum()); good = n > 0; ok &= good
say(f"March average removed: {n} March lines reported 'no benchmark' -> {'OK' if good else 'UNEXPECTED'}"); shutil.rmtree(t)
# GBP: two offsetting errors in one month pass the net-movement test and fail line by line
t, d = copy(); b = pd.read_csv(f"{d}/bank_barclays_gbp_2026.csv"); dec = b[b.date.str.startswith("2026-11")].index[:2]
b.loc[dec[0], "amount_gbp"] += 100; b.loc[dec[1], "amount_gbp"] -= 100
b.loc[dec[0]:dec[1] - 1, "balance_gbp"] += 100   # balances follow the statement's own arithmetic
b.to_csv(f"{d}/bank_barclays_gbp_2026.csv", index=False); st, ex = fx(d)
good = st["gbp_movement_difference"] == 0 and st["gbp_unmatched_lines"] == 4 and not st["gbp_reconciled"]; ok &= good
say(f"Two November statement lines +GBP 100 and -GBP 100: net movement difference {st['gbp_movement_difference']}, unmatched lines {st['gbp_unmatched_lines']}, reconciled {st['gbp_reconciled']} -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t)
# opening book balance read from the ledger: +$1 on the opening debit to 1000, balanced by +$1 on an opening credit
t, d = copy(); g = pd.read_csv(f"{d}/gl_2026.csv")
g.loc[(g.account == 1000) & (g.source == "OPENING"), "debit"] += 1; g.loc[(g.account == 2100) & (g.source == "OPENING"), "credit"] += 1; g.to_csv(f"{d}/gl_2026.csv", index=False)
o = f"{t}/out"; subprocess.run([sys.executable, f"{S}/reconcile.py", d, f"{R}/skills/bank-reconciliation/references/aliases.csv", o, "--version", "v2.1"], capture_output=True, check=True)
rec = pd.read_csv(f"{o}/reconciliations_v2.1.csv").set_index("month").loc["2026-12"]
good = round(rec.book_balance, 2) == 5142145.90 and round(rec.difference, 2) == -1.00; ok &= good
say(f"Opening debit to 1000 +$1, offset in 2100: book balance {rec.book_balance:,.2f}, difference {rec.difference:,.2f} (expected 5,142,145.90 and -1.00) -> {'OK' if good else 'UNEXPECTED'}")
shutil.rmtree(t)
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("fx_and_opening_tests.txt", "w").write("\n".join(out) + "\n")
