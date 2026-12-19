---
name: close-orchestrator
description: Coordinates Harborline's month-end close across the Document Extractor, Reconciler, Policy Desk, and Variance Analyst, validates every handoff, collects proposed adjustments, and hands the package to an independent reviewer. Use when asked to run, check, or report on the month-end close.
---
# Close orchestrator (v2.0)

## Order (close calendar)
T1 AP cut-off and invoice exceptions (Extractor) → T2 Bank reconciliations (Reconciler) → T3 Fixed assets vs capitalization policy (Policy Desk) → T4 Approval matrix (Policy Desk) → T5 Proposed adjustments, applied to a copy of the trial balance → T6 Variance commentary on adjusted results (Variance Analyst) → Review (Reviewer) → Controller.

## Handoff contracts (a task's output is accepted only if)
- T1: every document dated in the period is in the register or accrued; every register difference has a finding.
- T2: difference 0.00 on every account; items over 30 days listed; FX exceptions listed.
- T3: every addition to 1500 tested against the policy in force on its purchase date.
- T4: every invoice over $25,000 has a PO and CFO approval, or a finding.
- T5: debits equal credits; each adjustment has support and the status "Proposed - awaiting controller approval".
- T6: variances computed on the adjusted trial balance; tie-out passed; pending items disclosed.
A failed contract returns the task to its owner. Dependent tasks wait.

## Limits
- At most 2 maker-reviewer rounds per finding; then escalate to the owner named in the charter.
- Close budget: 300,000 tokens across all agents; at 80%, report and continue only with the controller's agreement.
- Nothing is posted. Nothing is approved. Adjustments and holds are proposals.

## Reviewer (separate agent; references/review_checklist.md)
Re-derives every checklist item from the evidence, independently of the makers, then compares. Re-performs samples. Returns "maker missed" when it finds what the makers didn't.
