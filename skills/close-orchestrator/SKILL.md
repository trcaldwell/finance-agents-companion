---
name: close-orchestrator
description: Coordinates Harborline's month-end close across the Document Extractor, Reconciler, Policy Desk, and Variance Analyst, validates every handoff, collects proposed adjustments, and hands the package to an independent reviewer. Use when asked to run, check, or report on the month-end close.
---
# Close orchestrator (v2.2)

## Order (close calendar)
T1 AP cut-off and invoice exceptions (Extractor) → T2 Bank reconciliations (Reconciler) → T3 Fixed assets vs capitalization policy (Policy Desk) → T4 Approval matrix (Policy Desk) → T5 Proposed adjustments, applied to a copy of the trial balance → T6 Variance commentary on adjusted results (Variance Analyst) → Review (Reviewer) → Controller.

## Handoff contracts (a task's output is accepted only if)
- T1: every document for the period is in the register or has a disposition (accrual proven by the service period on the document, no accrual, or an exception for a person); every register difference has a finding; a credit-memo correction only when the sign is reversed at the same amount, computed as required minus recorded; what the supplier owes is a separate figure, from the payment traced through both legs of its journal (a leg with another reference = exception). Duplicates: same vendor, currency, document type, amount and invoice digits; the duplicate entry is reversed, but a refund is requested only when both payments are linked on both legs (otherwise an exception). Every document in the extraction must still be on file.
- T2: BoA difference 0.00, bank balance = statement, book balance = trial balance; Barclays: every GBP line matched, closing balance in pounds = statement; items over 30 days listed; FX exceptions listed, one per transaction, from movements up to the month end (from fx_rate_exceptions.csv; zero exceptions = no F6; unreadable = blocked); a missing or invalid rate, or USD not equal to pounds x rate = FX hold, no entry; an exception already corrected by a remeasurement of its line is not proposed again; the GBP opening, if assumed from the statement, is a condition before sign-off.
- T3: every addition to 1500 tested against the policy in force on its purchase date, threshold and date read from the policy file (empty or unreadable = T3 fails); quantity and unit cost as the record states them, both required and equal to the amount; life condition as the policy words it (unsupported wording = T3 fails); short of that = a question (FQ), never the invoice total.
- T4: every December invoice at or above $5,000 that needs a PO after the contract register has a PO on its document or a finding; no record to test = "PO not verified".
- T5: the trial-balance copy is usable (one row per period and account, balances roll forward, the period balances); each line lands on exactly one account; after applying, debits = credits rebuilt from the ledger lines written, entry by entry, and each account's change equals the list; GBP cash in pounds unchanged; each adjustment has support and the status Proposed.
- T6: variances computed in this attempt on the verified adjusted trial balance; disclosure list of every pending item. The commentary is drafted by the Variance Analyst from these files and passes tie_out.py and check_narrative.py.
A failed contract returns the task to its owner. Dependent tasks wait. Each task reports two things: run status and control result.

## Attempts
Every run writes a new folder; an earlier folder of the same name moves to history/, kept and never reused. Only artifacts created in the current attempt count; a child process that fails fails its task. Each attempt is recorded before any input is read; a required input missing ends it BLOCKED, naming the file. Each attempt records in inputs.csv every file it could read, programs included, with fingerprints; period, review day and rejections in attempt.json. Totals kept apart: proposed, excluded, applied pro forma, approved, posted. A rejection needs the controller's reason (--rejected ID --reason "..."); IDs are trimmed and upper-cased, kept as typed, and an ID that is not a proposal of the run blocks it; an empty --rejected or a reason of spaces stops the run before anything is written. The posting comparison is scripts/check_posting.py proposals.csv decisions.csv posting_register.csv: it starts from the frozen proposals; decisions approved / rejected / pending only, with decision maker and valid date for both approvals and rejections, reason, and evidence plus confirmed rate for a conditional approval; pending counts as open; postings checked for journal ID, accounts, amount, period, entity, valid date and person (names compared without case or spaces), entry by entry and in total.

## Limits
- At most 2 maker-reviewer rounds per finding; then escalate to the owner named in the charter.
- Close budget: 300,000 tokens across all agents; at 80%, report and continue only with the controller's agreement.
- Nothing is posted. Nothing is approved. Adjustments and holds are proposals.

## Reviewer (separate agent; references/review_checklist.md)
Re-derives every checklist item from the evidence, independently of the makers, then compares item by item in both directions. Re-performs the samples from the documents and raw lines, never from an answer key. Verdict by precedence: BLOCKED > RETURNED > OPEN REVIEW > READY FOR CONTROLLER, written to the summary, the log and the exit code.
