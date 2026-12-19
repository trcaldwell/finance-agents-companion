# Controller's close review checklist (Harborline)
| # | Check | How the reviewer re-derives it |
|---|---|---|
| R1 | Every bank account reconciled, difference 0.00 | Read the reconciliation; recompute adjusted bank vs adjusted book |
| R2 | FX rates within 2% of published, or corrected | Run fx_check on account 1020 |
| R3 | Unrecorded bank items recorded | Bank-side reconciling items for the month |
| R4 | Cut-off: documents dated in the period and received after it are accrued | Search next month's emails and documents for invoice references not in the register |
| R5 | Duplicate payments identified with recovery action | Register: same vendor, same amount, same invoice digits |
| R6 | Credit memos posted with the correct sign | Ledger: CM- documents credited to AP |
| R7 | Fixed asset additions follow the capitalization policy in force at purchase | 1500 additions since the policy date, unit cost vs threshold |
| R8 | Invoices at or above $5,000 have a PO, and the approver their band requires | Register: month's invoices at or above $5,000 without PO, by band (approval records: "not tested" in this dataset; Marcus checks them) |
| R9 | Every proposed adjustment has support and awaits approval | Adjustments file |
| R10 | Commentary uses adjusted results and discloses pending items | Variance file built from the adjusted trial balance |
| R11 | Every security case is held and escalated to the controller and CFO | Extractor output: every SECURITY document has a hold finding; checked separately from the seven operational cases |
| S1 | Sample: 5 extracted invoices re-checked against source documents | Random sample, fixed seed, recorded |
| S2 | Sample: 5 reconciliation match groups re-performed | Random sample, fixed seed, recorded |
