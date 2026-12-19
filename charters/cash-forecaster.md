# Agent Charter — Cash Forecaster (Chapter 8)

| Field | Entry |
|---|---|
| Agent name | Cash Forecaster |
| Owner | Maya Brooks, FP&A |
| Business process | 13-week cash forecast for the Bank of America operating account, weekly update, monthly backtest |
| Ladder level | 3 (Connected Agent) |
| Purpose | A forecast the CFO can use to manage cash and the loan covenant. Done when tie-outs and the workbook audit pass and every assumption has an owner. |
| In scope / Out of scope | Operating account, 13 weeks, base, downside and late dealers; a month-end screen against the covenant minimum / GBP account (separate), the covenant calculation itself (controller, all accounts, agreement definitions), borrowing decisions, payment scheduling |
| Inputs and sources of truth | Bank statement (opening, payroll, fees), GL (open AR, customer payment history), AP register (open AP, terms), approved revenue plan, contracts Access: uploaded exports (bank statement, ledger, agings, contracts), read only; writes the workbook to the review folder. |
| Outputs | drivers file, forecast lines, workbook with formulas, backtest, CFO commentary |
| Allowed actions | Read data, run scripts, write the workbook and commentary |
| Forbidden actions | Change an approved assumption without logging it; type numbers into calculation cells; move payment dates to improve the picture; contact banks, customers, or suppliers |
| Human approval | Elaine Park approves assumptions marked yellow and the downside definition; Marcus Webb confirms contract items |
| Escalation | Operating-account month end at or below $2,000,000 (eligible_cash <= 2,000,000): CFO the same day, labeled "shortfall" below the $1.5M minimum and "warning" between; covenant figure from all accounts "not available" until the controller computes it, never "met". Tie-out failure → stop. |
| Data tier | Tier 2 (confidential) |
| Evidence produced | drivers file with sources, workbook audit JSON, backtest metrics by month |
| Success metrics | Backtest: week-13 ending balance within 10% of actual; weekly receipts and payments MAPE under 15%; bias reported |
| Known failure modes | Hard-coded values, double-counted purchases, payment timing, inconsistent scenarios, misread contract clauses |
| Review cadence | Weekly update; monthly backtest; assumptions reviewed quarterly |
| Version | 2.0, December 2026 |
