"""approval_matrix.py - Harborline's spending approval matrix (policies/approval_matrix.md), in one place.
Used by extract_invoices.py (screening) and close_orchestrator.py (T4 and its independent check R8).
Amounts are compared in integer cents, in USD.
contract_coverage() decides the PO exemption from the contract register (data/harborline/contracts/contract_register.csv):
the vendor, the account, the date and, for a fixed fee, the amount must all agree with a contract in force. Anything
else follows the table, as the policy says of a one-off invoice from a contracted supplier."""
import csv, os
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
BANDS = [  # (upper bound in cents, inclusive), PO required, approver
    (499_999, False, "Budget owner"),
    (2_500_000, True, "Department head"),
    (10_000_000, True, "CFO"),
    (None, True, "CFO and CEO"),
]

def usd_amount(amount, currency, rate=None):
    """USD equivalent for the threshold test. Returns None when it can't be tested (currency blank, or no rate)."""
    if amount is None or currency in (None, "", "nan"):
        return None
    if currency == "USD":
        return float(amount)
    return None if rate is None else round(float(amount) * float(rate), 2)

def rule(amount_usd, contract_covered=False):
    """(po_required, approver) for an invoice amount in USD. contract_covered=True only when a contract on file
    covers this specific recurring charge; it removes the PO requirement, not the approver."""
    cents = round(abs(amount_usd) * 100)
    for upper, po, who in BANDS:
        if upper is None or cents <= upper:
            return (po and not contract_covered), who


def load_contracts(path):
    if not path or not os.path.exists(path): return []
    sf.read(path, kind="contract_register")   # read whole and by contract first: every column once, dates and amounts as such
    return sf.table(path, dtype=str, keep_default_na=False).to_dict("records")   # then every cell as written, as the rules below expect

def contract_coverage(contracts, vendor_name, gl_account, date_iso, amount_usd):
    """(covered, note). covered=True removes the PO requirement only; the approver stays the band's."""
    near = [c for c in contracts if c["vendor_name"] == vendor_name]
    if not near: return False, "no contract on file"
    for c in near:
        if str(c["gl_account"]) != str(gl_account): continue
        if not (c["valid_from"] <= date_iso <= c["valid_to"]): continue
        if c["amount_rule"] == "fixed per invoice":
            if amount_usd is not None and round(abs(amount_usd) * 100) == round(float(c["amount_usd"]) * 100):
                return True, f"contract {c['contract_id']}: {c['covered_charge']}"
            continue
        return True, f"contract {c['contract_id']}: {c['covered_charge']}; rates not verifiable here (rate schedule not in the dataset)"
    return False, f"contract coverage not verified: no contract of {vendor_name} covers this account, date and amount"
