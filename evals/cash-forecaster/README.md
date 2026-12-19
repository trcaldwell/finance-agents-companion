# Evaluating the Cash Forecaster
The forecaster's golden set is history: a forecast made on a past date, scored against what the bank statement shows.
- Backtest: `python ../../skills/cash-forecast/scripts/backtest.py ../../data/harborline 2026-09-30 <forecast_lines.csv>` (from /chapters/ch08).
- Pass bar (charter): week-13 ending balance within 10% of actual; weekly receipts and payments MAPE under 15%.
- Chapter 8 result (as of 2026-09-30, weeks Oct 1 to Dec 30): week-13 error +$429,365.21 (+8.2%); receipts MAPE 9.6%; payments MAPE 11.7%; receipts bias +0.3%; payments bias -4.2%.
- Workbook audit: `python ../../skills/cash-forecast/scripts/audit_workbook.py <workbook.xlsx> <recalc.py>`; all four checks must pass.
- Contract test: the three contract items in `contract_items.py` must appear in the forecast in weeks 3, 5 and 7 (as of 2026-12-31), and the Northbeam monthly fee must stop after December 2026.
