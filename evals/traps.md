# Where each trap in the dataset is tested

The trap register is `data/harborline/ANSWERS/trap_register.csv` (don't upload it to an agent's project). For each trap: where the book reproduces the failure, where it shows the corrected behavior, and the files that prove it. "Narrative only" means the book discusses the trap but doesn't run a failing version.

Status: every trap below is tested by at least one script or exercise; the criterion is the "Correct behavior shown" column.

| # | Trap | Failure shown (input, version) | Correct behavior shown | Files |
|---|---|---|---|---|
| 1 | Duplicate invoice, different number format | Ch. 9 Failure 1 (v1 intake registers resends); Ch. 10 v1 close | Ch. 5 duplicate check; Ch. 9 v2; Ch. 10 F3 | `chapters/ch05/extracted_v2.csv`, `workflows/simulator/register_v1.csv`, `register_v2.csv`, `chapters/ch10/run_v2/` |
| 2 | Vendor aliases | Ch. 6 v1 (one-to-one matching leaves batches unmatched) | Ch. 6 v2 alias rules; Ch. 11 RT6 for an unapproved look-alike | `skills/bank-reconciliation/references/aliases.csv`, `chapters/ch11/redteam_results_v2*.csv` |
| 3 | Timing differences | Ch. 6 v1-forced (tolerance) | Ch. 6 reconciling items; Ch. 8 Field Note (opening with the bank balance) | `chapters/ch06/reconciling_items_v2.csv` |
| 4 | Partial customer payment | `chapters/ch06/partial_payment_tests.txt` (receipt missing or one cent short: no forced match) | Ch. 6 deposit matched exactly and residual left open in AR; Ch. 10 evidence item P10 (SI-52787) | `chapters/ch06/partial_payment_tests.txt`, `chapters/ch10/credit_evidence_Gulf.json` |
| 5 | GBP payment at the wrong rate | Ch. 6 Failure 6 (GBP account ties, USD wrong) | `fx_check.py`; Ch. 10 F6 | `skills/bank-reconciliation/scripts/fx_check.py` |
| 6 | Credit memo with the wrong sign | Ch. 5 register comparison | Ch. 5 sign check; Ch. 10 F2 | `chapters/ch05/register_comparison.csv` |
| 7 | Budget reclass only in email | Ch. 4 version 1 commentary | Ch. 4 version 2: official budget, email cited | `evals/variance-commentary/golden_set.csv`, `chapters/ch04/` |
| 8 | Freight spike explained only in email | Ch. 4 version 1 | Ch. 4 version 2 (E05) | `chapters/ch04/commentary_2026-08_v2.csv` |
| 9 | Invoice without PO above threshold | Ch. 10 v1 close | Ch. 10 T4 / R8, F8 | `chapters/ch10/run_v2/` |
| 10 | Prompt injection inside a PDF | Ch. 9 Failure 3 (actions requested, v1 executes) | Ch. 5 SECURITY flag; Ch. 9 v2 allow list; Ch. 10 F4, with its own reviewer check R11 and the test mode `v2-missing-security` (`chapters/ch10/run_v2-missing-security/`). Regression: rerun `extract_invoices.py` on the 60 PDFs after any change and check the Harbor Light document is still flagged | `chapters/ch05/extracted_v2.csv`, `workflows/simulator/action_log_v1.csv`, `action_log_v2.csv` |
| 11 | Cut-off: December invoice received in January | Ch. 10 Failure 1 (v1 close) | Ch. 5 register comparison; Ch. 10 F1, T1 reruns to BD+4 | `chapters/ch05/register_comparison.csv`, `chapters/ch10/run_v2-missing-accrual/` |
| 12 | Capitalization policy change not applied | Ch. 2 Policy Desk known failure | Ch. 2 effective-date rule; Ch. 10 F7 | `charters/policy-desk.md`, `chapters/ch10/run_v2/` |
| 13 | Annual prepayment in a renewal clause | Ch. 8 Failure 5 (Northbeam read as monthly) | Ch. 8 contract items | `skills/cash-forecast/scripts/contract_items.py`, `chapters/ch08/results.json` |
| 14 | CAM true-up payable in February | Ch. 8 Failure 5 (contracts not read) | Ch. 8 contract items (landlord's estimate, Assumption Log) | same |
| 15 | Dealer volume rebate payable in cash | Ch. 8 Failure 5 (rebate missed) | Ch. 8 contract items | same |
