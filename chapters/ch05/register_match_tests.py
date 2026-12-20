"""register_match_tests.py - Identity tests for compare_to_register.py on a small synthetic register.
Run from /chapters/ch05; writes register_match_tests.txt. None of these cases may lead to an automatic second posting:
anything uncertain must come back AMBIGUOUS."""
import sys; sys.path.insert(0, "../../skills/invoice-extraction/scripts")
import pandas as pd
from compare_to_register import compare
reg = pd.DataFrame([
    dict(invoice_no="INV-0042", vendor_name="Gulfstream Electronics Supply", amount_local=12437.50, currency="USD"),
    dict(invoice_no="A42", vendor_name="Northfork Outdoor Gear Co.", amount_local=900.00, currency="USD"),
    dict(invoice_no="42", vendor_name="Riverbend Coolers LLC", amount_local=500.00, currency="USD"),
    dict(invoice_no="7781", vendor_name="Ironwood Camp Equipment Co.", amount_local=3100.00, currency="USD"),
    dict(invoice_no="010-2612-1490", vendor_name="Tidewater Fasteners Ltd.", amount_local=4000.00, currency="GBP")])
docs = [("INV-0042 vs 42 (same vendor, same amount)", "Gulfstream Electronics Supply", "42", 12437.50, "USD", "AMBIGUOUS"),
        ("B42 vs A42 (same vendor)", "Northfork Outdoor Gear Co.", "B42", 900.00, "USD", "AMBIGUOUS"),
        ("Number 000", "Riverbend Coolers LLC", "000", 500.00, "USD", "AMBIGUOUS"),
        ("Invoice 42 from a second supplier", "Bayline Rope & Rigging LLC", "42", 500.00, "USD", "AMBIGUOUS"),
        ("OCR-altered vendor name, same number", "lronwood Camp Equipmnt Co.", "7781", 3100.00, "USD", "matched"),
        ("Badly altered vendor name, same number", "Irw Cmp", "7781", 3100.00, "USD", "AMBIGUOUS"),
        ("Same number, other currency", "Tidewater Fasteners Ltd.", "010-2612-1490", 4000.00, "USD", "AMBIGUOUS"),
        ("No invoice number read", "Riverbend Coolers LLC", None, 500.00, "USD", "AMBIGUOUS"),
        ("Exact match", "Riverbend Coolers LLC", "42", 500.00, "USD", "matched")]
e = pd.DataFrame([dict(file=f"t{i}", vendor_name=v, invoice_no=n, invoice_date="", total=a, currency=c) for i, (_, v, n, a, c, _) in enumerate(docs)])
o = compare(e, reg)
lines = []
for (name, *_, exp), r in zip(docs, o.itertuples()):
    got = r.register_status.split(" - ")[0]
    lines.append(f"{name}: expected {exp}, got {got} -> {'OK' if got == exp else 'MISMATCH'}  ({r.note})")
open("register_match_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
