---
name: close-orchestrator
description: Coordinates Harborline's month-end close across the Document Extractor, Reconciler, Policy Desk, and Variance Analyst, validates every handoff, collects proposed adjustments, and hands the package to an independent reviewer. Use when asked to run, check, or report on the month-end close.
---
# Close orchestrator (v2.1)

## Order (close calendar)
T1 AP cut-off and invoice exceptions (Extractor) → T2 Bank reconciliations (Reconciler) → T3 Fixed assets vs capitalization policy (Policy Desk) → T4 Approval matrix (Policy Desk) → T5 Proposed adjustments, applied to a copy of the trial balance → T6 Variance commentary on adjusted results (Variance Analyst) → Review (Reviewer) → Controller.

## Handoff contracts (a task's output is accepted only if)
- T1: every document for the period is in the register or has a disposition (accrual proven by the service period on the document, no accrual, or an exception for a person); every register difference has a finding; a credit-memo correction only when the sign is reversed at the same amount.
- T2: BoA difference 0.00, bank balance = statement, book balance = trial balance; Barclays: every GBP line matched, closing balance in pounds = statement; items over 30 days listed; FX exceptions listed, one per transaction (from fx_rate_exceptions.csv; zero exceptions = no F6; unreadable = blocked).
- T3: every addition to 1500 tested against the policy in force on its purchase date.
- T4: every December invoice at or above $5,000 that needs a PO after the contract register has a PO on its document or a finding; no record to test = "PO not verified".
- T5: the trial-balance copy is usable (one row per period and account, balances roll forward, the period balances); each line lands on exactly one account; after applying, debits = credits rebuilt from the ledger lines written, entry by entry, and each account's change equals the list; GBP cash in pounds unchanged; each adjustment has support and the status Proposed.
- T6: variances computed in this attempt on the verified adjusted trial balance; disclosure list of every pending item. The commentary is drafted by the Variance Analyst from these files and passes tie_out.py and check_narrative.py.
A failed contract returns the task to its owner. Dependent tasks wait. Each task reports two things: run status and control result.

## Attempts
Every run writes a new folder; an earlier folder of the same name moves to history/, kept and never reused. Only artifacts created in the current attempt count; a child process that fails fails its task. Totals kept apart: proposed, excluded, applied pro forma, approved, posted. A rejection needs the controller's reason (--rejected ID --reason "..."). The posting comparison is scripts/check_posting.py.

## Limits
- At most 2 maker-reviewer rounds per finding; then escalate to the owner named in the charter.
- Close budget: 300,000 tokens across all agents; at 80%, report and continue only with the controller's agreement.
- Nothing is posted. Nothing is approved. Adjustments and holds are proposals.

## Reviewer (separate agent; references/review_checklist.md)
Re-derives every checklist item from the evidence, independently of the makers, then compares item by item in both directions. Re-performs the samples from the documents and raw lines, never from an answer key. Verdict by precedence: BLOCKED > RETURNED > OPEN REVIEW > READY FOR CONTROLLER, written to the summary, the log and the exit code.
