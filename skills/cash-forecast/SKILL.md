---
name: cash-forecast
description: Builds and updates Harborline's driver-based 13-week cash forecast for the operating account, as a Python engine plus an Excel model with live formulas, with scenarios, contract items, a covenant test, and a backtest against the bank statement. Use when asked for a cash forecast, a 13-week forecast, cash runway, covenant headroom, or to update or explain the forecast.
---
# Cash forecast (v2.0)

## Sources of truth
- Opening balance: the bank statement balance on the as-of date (not the ledger).
- Receipts: open invoices from the ledger (AR), each with the customer's own history of days to pay; new sales from the approved revenue plan.
- Payments: open supplier invoices from the AP register at their due dates; new purchases from the purchase ratio; payroll, loan, and fees from the bank statement and contracts.
- Contracts: the clause, not a summary of it. Every contract item records the clause and how the date was derived.

## Procedure
1. Run scripts/forecast_engine.py for the as-of date. Read drivers_<asof>.csv: every driver has a value and a source. On a
   mid-month date it uses monthly files for closed months only and refuses month-end reconciling items; reconciling items
   are accepted only for a month the file covers (otherwise "period not covered"), and only with the summary of the same
   reconciliation: count and signed sum on each side must match it, the statement balance must equal its bank balance and its book
   balance account 1000 at the date, and both adjusted balances must rebuild, or the forecast isn't built. The opening balance comes from the
   statement sorted by date and sequence, running balance checked up to the as-of date (the backtest checks the actuals it reads).
   For the December 31 replay, build_workbook.py reads the two files of the same Chapter 6 run, reconciling_items_v2.csv
   (detail) and reconciliations_v2.csv (summary), from chapters/ch06 under the project root that holds chapters/, data/
   and skills/, or from --rec-dir. If either is missing, it stops and names both. June and September don't use them.
   Every month of sales history used (mix, HSC-US share, prior-year fallback) must hold exactly the product/channel/region
   combinations of the case's lists, each once, with an amount, and agree with revenue in the trial balance within $1.00 (one
   row per revenue account and month). Keys are read once, as written: a period that isn't YYYY-MM, or a product, channel or
   region with a stray space ("Northeast "), stops the forecast with its file line; the forecast uses only the validated rows.
   The lists and the region-to-entity map are the case's (PRODUCTS, CHANNELS, REGION_ENTITY in forecast_engine.py): 36
   combinations a month for Harborline, not a rule for another company. HSC-US revenue includes Canadian sales and excludes
   sales booked by HSC-UK; the purchase and freight ratios divide by it. If that base is zero for the three months used, the
   ratios are undefined: stop, name the months, and ask for an approved alternative; never put zero in their place.
2. Tie out before the forecast is used: scripts/tie_out_agings.py, document by document and in total. Open AR = AR aging
   (US entity; Amazon net of the modelled fee, shown as its own line; over 90 days listed); open AP = AP aging excluding GBP
   vendors. Document key = counterparty | number; a key twice in an aging is an error; amounts to the cent, no tolerance;
   after the explained differences the residual on each side must be zero. Any unexplained difference stops the run before
   the forward forecast is written (backtests are written first). At December 31 both agings are required. No aging at
   the date (backtests): say "internal reconstruction, not tested against an aging". Each run of chapters/ch08/run_all.py
   moves the previous outputs, workbooks and audits included, to history/ with their attempt record, and ends with a terminal status
   (delivered, not delivered, FAILED). Build, recalculate and audit the workbook again after a delivered run.
3. Read the contracts for items in the 13 weeks; write them in scripts/contract_items.py with clause and date rule. List items checked that fall outside the window.
4. Build with scripts/build_workbook.py. Keep an untouched copy. Recalculate a trusted working file with python scripts/recalc.py forecast.xlsx (LibreOffice on PATH). Run python scripts/audit_workbook.py forecast.xlsx
   --engine results.json. Every check must pass; a check that couldn't recalculate is "NOT RUN", never a pass: formulas,
   identity, move test, the Schedule summed outside the workbook against every Forecast cell, the nine month-end balances
   against the engine, and the warning-level threshold test. Verify all 39 weekly bridges and three final balances. Require a PASS verdict and exit 0. Exit 1 means failure and exit 2 means incomplete. Either blocks release.
   Revenue precedence: scenario override (zero is a value), approved budget (zero is a value), and only for a month with no
   budget rows, the same month last year (flagged), if that month exists. A budgeted month must be complete (one finite row
   per revenue account: the Chapter 4 completeness check); a missing, empty or duplicate row stops the forecast.
   The budget, the ledger, the AP register, the bank statement and the chart of accounts are read whole and by contract
   (skills/_shared/source_files.py) before anything is selected: a period that isn't YYYY-MM in any row (2027-1,
   '2027-01 ', 2027-00, blank), text in an amount (one word turns a column of numbers into text, and text "adds" by being
   joined), or a column name used twice stops the forecast, naming the file, the lines and the column. A month that can't
   be read is not evidence that no budget exists. The sales history and the trial balance grow month by month, so they
   are checked on the rows up to the last closed month only: a later row can't stop or change an earlier forecast.
   Before comparing the forecast with the workbook, add the two revenue accounts straight from the budget file and compare
   the total with the monthly input: forecast and workbook agree with each other even when both inherited a wrong input. The workbook's Inputs sheet and Assumption Log name the source actually
   used, month by month (override, budget, or prior year with its month).
5. Scenarios: Downside changes revenue only. Receipts from new sales, new inventory purchases and the freight tied to those sales move with it; invoices already issued and contractual payments don't. The first weeks affected depend on terms and lead times: read them from the Schedule (in the sample: week 1, week 5 and week 3). The Assumption Log gives the week of the first cash flow that isn't zero, not of the first row: with a month budgeted at zero its rows are still in the Schedule, worth nothing. Late dealers moves every dealer receipt, open invoices and new sales, 10 days later and changes nothing else. Run the move test on every scenario.
   Rounding: drivers keep full precision; each cash movement is rounded to the cent, in the engine and in the workbook (ROUND), so both give the same totals.
6. Commentary for the CFO: ending balance, lowest balance and its week, month-end headroom on the operating account (a screen: the covenant figure is the controller's, from all accounts, on the agreement's definition), the three largest items, and every assumption awaiting approval. Estimates (for example a landlord's estimated CAM shortfall) are labeled and replaced when the document arrives.
7. Each month: backtest the forecast made 13 weeks earlier (scripts/backtest.py); log MAPE and bias by week and the category differences.

## Rules
- No hard-coded numbers in calculation cells. Inputs live on Inputs, data rows on Schedule carry their document reference.
- A payment counts once: purchases invoiced before the as-of date are in open AP; the purchase ratio applies only to invoices dated after it, and each new purchase is paid at its supplier's terms, not on the day it's bought.
- Dates follow how the bank sees cash: ADP debits one business day before payday; checks clear about 12 days after they are written; pay contract items on the last business day on or before the due date.
- AR older than 90 days is excluded and listed for review, never forecast silently.
- Never change an approved assumption without logging it in the Assumption Log.

## Done when
Tie-outs pass, audit passes (formulas, identity, move test, trace), assumptions listed with owners, commentary written.
