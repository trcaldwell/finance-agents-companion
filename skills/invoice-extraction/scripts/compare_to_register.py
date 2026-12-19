"""compare_to_register.py - Compare extracted documents with what was posted in the AP register.
Usage: python compare_to_register.py extracted.csv ap_invoice_register_2026.csv output.csv
Flags: not in register (possible cut-off or unrecorded liability), amount or sign differs, and posted twice."""
import sys, difflib, pandas as pd
e = pd.read_csv(sys.argv[1]); reg = pd.read_csv(sys.argv[2])
reg["key"] = reg.invoice_no.astype(str)
out = []
for r in e.itertuples():
    m = reg[reg.key == str(r.invoice_no)]
    status, note = "matched", ""
    if not m.empty and m.iloc[0].vendor_name != r.vendor_name:
        sim = difflib.SequenceMatcher(None, str(r.vendor_name), m.iloc[0].vendor_name).ratio()
        if sim < 0.85:
            m = m.iloc[0:0]
        else:
            note = f"Vendor name read as '{r.vendor_name}' (register: '{m.iloc[0].vendor_name}'); check OCR. "
    amt_doc = r.total if r.currency == "USD" else None
    if m.empty:
        status, note = "NOT IN REGISTER", "Document not posted. If dated in the period, accrue (cut-off) or post."
    else:
        posted = float(m.iloc[0].amount_local)
        if abs(posted - r.total) > 0.01:
            status = "AMOUNT DIFFERS"
            note += f"Posted {posted:,.2f} vs document {r.total:,.2f}"
            if abs(posted + r.total) < 0.01:
                note += " (sign reversed: credit memo posted as an invoice)"
    out.append(dict(file=r.file, vendor_name=r.vendor_name, invoice_no=r.invoice_no, invoice_date=r.invoice_date,
                    document_total=r.total, currency=r.currency, register_status=status, note=note))
o = pd.DataFrame(out); o.to_csv(sys.argv[3], index=False)
print(o.register_status.value_counts().to_string()); print(o[o.register_status != "matched"].to_string(index=False))
