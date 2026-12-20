# Controller's close review checklist (Harborline)
Every comparison with the makers is item by item, in both directions (document or reference, and amount): a reviewer
item the makers don't have is "RETURN: MAKER MISSED"; a maker item the reviewer can't find is "RETURN: MAKER ITEM NOT
CONFIRMED"; a different amount is "RETURN: AMOUNTS DIFFER". Nothing found and nothing proposed is a PASS.

| # | Check | How the reviewer re-derives it |
|---|---|---|
| R1 | Every bank account reconciled, difference 0.00 | Every cash account in the chart of accounts: BoA difference 0.00, bank balance equal to the raw statement, book balance equal to the trial balance; Barclays: every GBP line matched in pence and closing balance equal to the statement. An account without a reconciliation returns |
| R2 | FX rates within 2% of published, or corrected | Its own test of every GL 1020 line against the month's average (unrounded deviation; missing average = exception), compared line by line and amount by amount with F6 |
| R3 | Unrecorded bank items recorded | December bank charges on the raw statement with no ledger line, compared with F5 |
| R4 | Cut-off: documents for the period received after it have a disposition | Emails dated from the day after period end through the review day only; invoice references not in the register; amount read from the document; compared with T1's dispositions (accrual, no accrual, exception) |
| R5 | Duplicate payments identified with recovery action | Register: same vendor, same amount, same invoice digits; every pair, compared with F3 |
| R6 | Credit memos posted with the correct sign | Ledger: CM- documents credited to AP, compared with F2 |
| R7 | Fixed asset additions follow the capitalization policy in force at purchase | 1500 additions since the policy date, unit cost vs threshold, compared document by document with F7 |
| R8 | Invoices at or above $5,000 have the required PO; approver by band | December register invoices needing a PO after the contract register; the reviewer reopens each document for the PO (OCR that finds none = "unreadable", not "absent"); no document and no ledger note = "PO not verified". Approval records: "not tested" in this dataset; Marcus checks them |
| R9 | Every proposed adjustment has support that opens, and awaits approval | Every support reference opened: the PDF, the email, the bank line, the GL document, the FX exception row, the policy. Status Proposed or Rejected, never Approved or Posted. Evidence needed to post (conditions) is the controller's |
| R10 | Variances on adjusted results; pending items disclosed | Its own computation of the material lines from the adjusted trial balance and the budget (materiality policy), compared line by line with T6; the disclosure list holds every adjustment and every hold or open exception |
| R11 | Every security case is held and escalated to the controller and CFO | For every SECURITY document in the extractor output: a security record with event ID, quarantine status "held", both recipients, and the escalation draft on file. Checked separately from the operational cases |
| S1 | Sample: 5 extracted invoices re-performed from the documents | Fixed seed, recorded. The reviewer's own reader (reread_documents.py: text layer or OCR) reads invoice number and total; any difference returns the package; an unreadable document leaves the review open. Other fields are not sampled |
| S2 | Sample: 5 December match groups re-performed | Fixed seed, recorded, from this attempt's v2.1 reconciliation: raw statement and ledger lines re-read; sum in cents, dates within 5 days, approved counterparty |

Verdict, in this order: BLOCKED (a task failed or a contract failed) > RETURNED (any RETURN or sample difference) >
OPEN REVIEW (a sample not re-performed) > READY FOR CONTROLLER. Only the controller approves.
