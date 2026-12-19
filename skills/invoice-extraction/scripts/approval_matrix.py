"""approval_matrix.py - Harborline's spending approval matrix (policies/approval_matrix.md), in one place.
Used by extract_invoices.py (screening) and close_orchestrator.py (T4 and its independent check R8).
Amounts are compared in integer cents, in USD."""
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
