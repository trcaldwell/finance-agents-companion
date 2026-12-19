---
name: bank-reconciliation
description: Reconciles bank statements to the cash ledger (USD operating and GBP accounts) and produces month-end reconciliations with reconciling items and exceptions. Use when asked for a bank rec, cash reconciliation, matching bank lines to the GL, or explaining a cash difference.
---
# Bank reconciliation (v2.1)

## Inputs
- Month(s) to reconcile. Data: gl_2026.csv (account 1000 and 1020), bank statements, bank_rec_2025-12_outstanding.csv, fx_rates_2026.json.
- references/aliases.csv: approved bank descriptor → vendor table. Propose new aliases; never use one until a person approves it.

## Procedure
1. Run scripts/reconcile.py <data> references/aliases.csv <out> --version v2.1 --months <list>.
2. Run scripts/fx_check.py <data> for the GBP account.
3. For each month: confirm difference = 0.00. If not, STOP and report; do not adjust.
4. Classify reconciling items: outstanding checks, deposits in transit, payments in transit, bank items not in ledger.
   For each, state whether it cleared after month end (from later statements).
5. Exceptions: unmatched bank lines with no category; items older than 30 days; FX rates outside tolerance; unrecorded bank charges. Propose journal entries for the Controller; do not post them.
6. Produce the reconciliation (templates/reconciliation.md) and the review list.

## Rules
- Never match items with different amounts. A near match is an exception, not a match.
- Never force the reconciliation to zero. An unexplained difference is the most important output.
- Matching groups (one bank line to several ledger lines) must sum exactly.
- Aliases are approved by a person before use.
- Report in pounds and in dollars for the GBP account; a GBP rec that ties does not prove the USD amounts are right.
- Propose adjustments; never post them.

- (v2.1) A supplier ACH debit is matched one-to-one only to a payment to the supplier its bank descriptor is approved for. Unknown descriptors are exceptions.
- (v2.1) Candidates are open lines of the same account, the same sign, and (for ACH) the approved supplier, filtered before any grouping. Amounts compare in integer cents. Date windows are calendar days.
- (v2.1) A bank line with two or more valid candidates (or groups) at any rule is held for review and never offered to a later rule. There is no "nearest date" or "first found".
- A partial receipt can be part of an exact deposit match: clear the bank item and leave the unpaid invoice balance open in AR. Escalate any unexplained difference.
- Every result reports the date it was computed at: matched as of the close, and subsequently cleared by a later date. An alias approved after a month end is not used for that month's live reconciliation; a replay that uses it says so.
- Run scripts/preflight.py first, for each account, with the independent closing balance and the trial balance; never reconcile on a failed preflight.

## Done when
- Each month shows bank balance, ledger items not in bank, book balance, bank items not in ledger, and difference 0.00.
- Every reconciling item is categorized; every exception has a proposed action and owner.
