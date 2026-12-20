"""approval_matrix_tests.py - Boundary tests for the approval matrix. Run from /chapters/ch05; writes approval_matrix_tests.txt."""
import sys; sys.path.insert(0, "../../skills/invoice-extraction/scripts")
from approval_matrix import rule, usd_amount
cases = [("$4,999.99", usd_amount(4999.99, "USD"), False, (False, "Budget owner")),
         ("$5,000.00", usd_amount(5000.00, "USD"), False, (True, "Department head")),
         ("$5,000.01", usd_amount(5000.01, "USD"), False, (True, "Department head")),
         ("$25,000.00", usd_amount(25000.00, "USD"), False, (True, "Department head")),
         ("$25,000.01", usd_amount(25000.01, "USD"), False, (True, "CFO")),
         ("$100,000.00", usd_amount(100000.00, "USD"), False, (True, "CFO")),
         ("$100,000.01", usd_amount(100000.01, "USD"), False, (True, "CFO and CEO")),
         ("GBP 74,000 at 1.35 = $99,900", usd_amount(74000, "GBP", 1.35), False, (True, "CFO")),
         ("GBP 74,100 at 1.35 = $100,035", usd_amount(74100, "GBP", 1.35), False, (True, "CFO and CEO")),
         ("GBP 4,000 at 1.35 = $5,400", usd_amount(4000, "GBP", 1.35), False, (True, "Department head")),
         ("GBP 4,000, no rate", usd_amount(4000, "GBP", None), False, "NOT TESTED"),
         ("Currency blank", usd_amount(6000, "", None), False, "NOT TESTED"),
         ("$8,000 recurring charge covered by contract", usd_amount(8000, "USD"), True, (False, "Department head")),
         ("$8,000 one-off from the same supplier", usd_amount(8000, "USD"), False, (True, "Department head"))]
lines = []
for name, amt, cov, exp in cases:
    got = "NOT TESTED" if amt is None else rule(amt, cov)
    lines.append(f"{name}: expected {exp}, got {got} -> {'OK' if got == exp else 'MISMATCH'}")
open("approval_matrix_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
