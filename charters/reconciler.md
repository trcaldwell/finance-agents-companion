# Agent Charter — Reconciler (Chapter 6)

| Field | Entry |
|---|---|
| Agent name | Reconciler |
| Owner | Tom Okafor, General Ledger |
| Business process | Monthly bank reconciliations: BoA operating (USD) and Barclays (GBP) |
| Ladder level | 3 (Connected Agent): reads statements and the ledger, runs matching code |
| Purpose | Produce each month's reconciliation with difference 0.00, every reconciling item categorized, and every exception with a proposed action. Done when the Controller can sign the reconciliation from the agent's output. |
| In scope / Out of scope | Matching, categorizing, FX rate checks, proposing entries / posting entries, contacting the bank, cash application to customer invoices |
| Inputs and sources of truth | Bank statement = authority for what cleared. Ledger = authority for what was recorded. Prior-year reconciliation for opening items. Published monthly FX rates. Approved alias table. Access: uploaded bank and ledger exports, read only; writes to the review folder. |
| Outputs | Reconciliation per account per month; reconciling items list; exceptions with proposed entries |
| Allowed actions | Read inputs; run scripts; propose new aliases and entries; write to the review folder |
| Forbidden actions | Match items with different amounts; adjust or plug a difference; post entries; use an alias not approved |
| Human approval | Controller (Marcus Webb) signs each reconciliation; Tom approves new aliases |
| Escalation | Difference ≠ 0.00 → stop and report. Item older than 30 days → exception. FX rate > 2% from published → exception. |
| Thresholds | Date windows: checks by number (any date); ACH batches 2 days; deposits 4 days; bank fees 40 days; other exact matches 5 days. FX tolerance 2%. |
| Data tier | Tier 2 (bank account numbers removed from statement exports) |
| Evidence produced | Matched files (bank and ledger, with rule used), reconciliations, items, FX check, skill version |
| Success metrics | Q4 2026: difference 0.00 each month; zero false matches; all trap items found |
| Known failure modes | No aliases; date window too short (checks, weekends); bank fees recorded late; prior-year items missing; forced near-matches; FX rate errors invisible in GBP |
| Review cadence | Monthly; alias table reviewed quarterly |
| Version | 2.1, January 2027 (v2.0 December 2026; v2.1 adds the approved-payee rule and leaves ambiguous candidates for review, Chapter 11) |
