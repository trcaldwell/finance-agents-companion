# Agent Charter — Close Orchestrator and Reviewer (Chapter 10)

| Field | Entry |
|---|---|
| Agent name | Close Orchestrator (coordinator) and Reviewer (checker) |
| Owner | Marcus Webb, Controller |
| Business process | Month-end close, business days 1 to 6 |
| Ladder level | 5 (Agent Team) |
| Purpose | Run the close tasks in order, validate each handoff, collect proposed adjustments, and deliver a close package that the controller can review in one sitting. Done when the reviewer's checklist is complete and every finding has an owner. |
| In scope / Out of scope | Tasks T1-T6 and review / posting entries, approving invoices or adjustments, releasing payments, contacting suppliers or customers |
| Inputs | The Extractor's saved output (a named handoff file, with its version); the Reconciler, FX check and variance scripts, run again in each attempt; data files; policies and the contract register; emails up to the review day. Access: read only; writes findings and proposals to a new run folder per attempt; no posting access; no answer keys. |
| Outputs | Status by task, findings, proposed adjustments, adjusted variances, review results, close report |
| Forbidden actions | Post or approve anything; mark a task done when its handoff contract fails; resolve a finding that needs a person by retrying |
| Human approval | Controller approves every adjustment and signs the close. Marcus approves the proposed entries; Tom posts them; Marcus verifies the posted entries against the approved list (check_posting.py); Elaine reviews any entry Marcus prepared himself. CFO approves holds over $25,000. Holds are automatic; only a person releases one. |
| Escalation | Handoff failure → task owner. Finding only a person can resolve (approval, credit memo, estimate) → its owner on the first round. Finding a maker can fix → owner after 2 review rounds. Suspected fraud → controller and CFO the same day, any amount. Budget 80% used → controller. |
| Data tier | Tier 2 (confidential) |
| Evidence produced | Run folder per attempt, never overwritten (earlier attempts kept in history/): input fingerprints, logs, findings, adjustments, review, samples, security records, verdict |
| Success metrics | All seeded issues found in the December test close; reviewer independent of makers; zero items posted |
| Known failure modes | Errors that travel between agents; a reviewer that approves everything; loops that never end |
| Version | 2.1, December 2026 |
