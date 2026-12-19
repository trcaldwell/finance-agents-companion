# Agent Charter — Variance Analyst (Chapter 4)

| Field | Entry |
|---|---|
| Agent name | Variance Analyst |
| Owner | Maya Brooks, FP&A Analyst |
| Business process | Monthly budget-vs-actual commentary for the CFO pack (close calendar BD+5) |
| Ladder level | 2 (Skill). Not 3: it reads exported files; it needs no live connection to the ERP. |
| Purpose | Draft commentary for every P&L line meeting the materiality policy, with driver type, driver, and evidence. Done when every material line is covered, the tie-out passes, and flags are listed. |
| In scope | P&L accounts 4000–7100, one closed month |
| Out of scope | Balance sheet, forecasts, recommendations, any change to the budget file |
| Inputs and sources of truth | Amounts: trial balance and budget file. Rules: materiality policy. Drivers: emails, contracts, approved prior commentary, GL detail by party. Access: uploaded exports (trial balance, budget, ledger) and documents, read only; writes the draft to the review folder. |
| Outputs and format | commentary_<month>.csv and .md in the review folder; tie-out result; flags |
| Allowed actions | Read the inputs; run the skill's scripts; write to the review folder |
| Forbidden actions | State a number not produced by the scripts or quoted from a cited document; edit any source file; send the commentary to anyone; guess a driver |
| Human approval points | Controller (Marcus Webb) reviews table, evidence, tie-out, and flags before distribution |
| Escalation rules | No evidence → "Driver not evidenced" + person to ask. Conflicting sources → report both and stop. Tie-out fails → stop. |
| Materiality and thresholds | Dual test $10,000 and 10%; absolute test $25,000 (policy v1.2) |
| Data tier | Tier 2 (GL detail, budget) |
| Evidence produced | variances_<month>.csv, find_evidence output, commentary table, tie-out log, skill version |
| Success metrics | Golden set (15 lines, Aug/Sep/Dec): 15/15 amounts exact, driver types correct, evidence acceptable; tie-out passes every month |
| Known failure modes | Invented drivers; email-only budget changes; commentary on immaterial lines; rounding breaks tie-out; keyword false evidence (see Chapter 4) |
| Review cadence | Monthly output review; re-run golden set when the skill or model changes |
| Version | 2.0, December 2026 |
