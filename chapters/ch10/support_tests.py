"""support_tests.py - Tests of R9, the Reviewer's check on the support each adjustment cites (Chapter 10).
Each case changes one support file on a copy of the companion and runs the close; R9 must return the package.
Run from /chapters/ch10: python support_tests.py  (writes support_tests.txt). Uses control_tests.py's sandbox."""
import os, sys, shutil, glob
import pandas as pd
sys.argv = [sys.argv[0]]
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(f"{HERE}/control_tests.py").read(); exec(src[:src.index("CASES = []")])   # sandbox(), orchestrate(), edit_csv()
lines = []; ok = True
def say(s): print(s); lines.append(s)
def case(name, change, expect="RETURNED"):
    global ok
    d = sandbox(); change(d); code, s, out = orchestrate(d, "v2"); v = s.get("reviewer_verdict", "no summary")
    r = pd.read_csv(f"{out}/review.csv").set_index("check") if os.path.exists(f"{out}/review.csv") else None
    good = v.startswith(expect) and r is not None and r.loc["R9", "result"].startswith("RETURN"); ok &= good
    say(f"{name:<70} expected {expect:<9} got {v[:40]:<40} {'OK' if good else 'UNEXPECTED'}")
    if r is not None: say(f"    R9: {r.loc['R9', 'result']}: {r.loc['R9', 'basis'][:220]}")
    shutil.rmtree(d)
def empty_email(d):
    p = glob.glob(f"{d}/data/harborline/emails/E09_*")[0]; open(p, "w").close()
def other_doc(d):
    inv = f"{d}/data/harborline/invoices"; shutil.copy(f"{inv}/V1001_001-2611-1281.pdf", f"{inv}/V1007_CM-2291.pdf")
case("Email E09 (cited for F1) emptied", empty_email)
case("V1007_CM-2291.pdf (cited for F2) replaced by a valid invoice for another transaction", other_doc)
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open(f"{HERE}/support_tests.txt", "w").write("\n".join(lines) + "\n"); sys.exit(0 if ok else 1)
