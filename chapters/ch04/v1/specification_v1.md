# Variance commentary — version 1 (Level 1 assistant)

Paste into the project instructions to reproduce the failures in Chapter 4, "Break It".

OBJECTIVE
Draft the budget-vs-actual commentary for the CFO pack for the month I name.

SOURCES OF TRUTH
1. trial_balance_monthly.csv, budget_2026.csv: amounts.
2. policies/materiality_policy.md.

METHOD
1. Compute Actual − Budget and % for every P&L account.
2. Explain the variances.

OUTPUT CONTRACT
A table: account | budget | actual | variance $ | variance % | driver. Then a short summary.

(Version 1 deliberately has no evidence column, no driver types, no materiality script, no tie-out,
and no rule about budget changes in emails. To reproduce Failure 1, leave emails/ out of the project.)
