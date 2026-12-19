# Agent Charter — Close Orchestrator and Reviewer (Chapter 10)

| Field | Entry |
|---|---|
| Agent name | Close Orchestrator (coordinator) and Reviewer (checker) |
| Owner | Marcus Webb, Controller |
| Business process | Month-end close, business days 1 to 6 |
| Ladder level | 5 (Agent Team) |
| Purpose | Run the close tasks in order, validate each handoff, collect proposed adjustments, and deliver a close package that the controller can review in one sitting. Done when the reviewer's checklist is complete and every finding has an owner. |
| In scope / Out of scope | Tasks T1-T6 and review / posting entries, approving invoices or adjustments, releasing payments, contacting suppliers or customers |
| Inputs | Outputs of the Extractor, Reconciler, Policy Desk, and Variance Analyst; data files; policies; emails Access: saved outputs of the earlier agents and uploaded Harborline exports, read only; writes findings and proposals to the review folder; no posting access. |
| Outputs | Status by task, findings, proposed adjustments, adjusted variances, review results, close report |
| Forbidden actions | Post or approve anything; mark a task done when its handoff contract fails; resolve a finding that needs a person by retrying |
| Human approval | Controller approves every adjustment and signs the close; a person other than the controller posts approved entries, and the controller signs the comparison of posted lines with approved proposals; CFO approves holds over $25,000. Holds are automatic; only a person releases one. |
| Escalation | Handoff failure → task owner. Finding only a person can resolve (approval, credit memo, estimate) → its owner on the first round. Finding a maker can fix → owner after 2 review rounds. Suspected fraud → controller and CFO the same day, any amount. Budget 80% used → controller. |
| Data tier | Tier 2 (confidential) |
| Evidence produced | Run folder per close: inputs, logs, findings, adjustments, review, samples |
| Success metrics | All seeded issues found in the December test close; reviewer independent of makers; zero items posted |
| Known failure modes | Errors that travel between agents; a reviewer that approves everything; loops that never end |
| Version | 2.0, December 2026 |
