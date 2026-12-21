---
name: bank-reconciliation
description: Reconciles bank statements to the cash ledger (USD operating and GBP accounts) and produces month-end reconciliations with reconciling items and exceptions. Use when asked for a bank rec, cash reconciliation, matching bank lines to the GL, or explaining a cash difference.
---
# Bank reconciliation (v2.1)

## Inputs
- Month(s) to reconcile. Data: gl_2026.csv (account 1000 and 1020), bank statements, bank_rec_2025-12_outstanding.csv, fx_rates_2026.json.
- references/aliases.csv: approved bank descriptor → vendor table. Propose new aliases; never use one until a person approves it.

## Procedure
Scheduled month end: run scripts/run_month_end.py, which does steps 0-3 in order and stops on any failed preflight (see
workflows/scheduled/month-end-reconciliation.md). By hand:
1. Run scripts/reconcile.py <data> references/aliases.csv <out> --version v2.1 --months <list>. All four are required;
   the script refuses to run without a version.
2. Run scripts/fx_check.py <data> --out <out> --month <month> [--opening-gbp <prior signed GBP closing>]
   [--evidence-through <day>] for the GBP account: net movement, closing balance in pounds, line-by-line match, and
   exceptions, one row per transaction (fx_rate_exceptions.csv).
   Two dates, kept apart. --month cuts the transactions: no ledger or statement line dated after the month end is read.
   --evidence-through cuts the evidence about them: a bank confirmation counts if dated on or after its payment and on or
   before that day. Default: the month end. The month-end job passes the day it runs; the close passes its review day.
   An exception keeps its origin (new this month or from an earlier month, with its date) and has a status. Report three
   counts, never one: open (to investigate), proposed (pro forma, awaiting posting), and unresolved (both together).
   Bank confirmations (fx_confirmations.csv: line_id, confirmed_rate, evidence, confirmed_by, confirmed_on; optional
   confirmation_id, supersedes) are read first. A usable one sets the correction rate and is compared with the booked
   dollars even when the rate passes the 2% screen: the screen flags unusual rates, the confirmation documents the payment.
   Order of the tests. (0) Every column name appears once: two columns named confirmed_rate (or line_id, or any other)
   mean two claims for one field; neither is used, both are named, and a corrected export is requested. (1) The export is readable: a file of zero bytes, of blanks only, that can't be parsed, or without
   one of its five columns is reported as a file that can't be read and nothing in it is used; that is not evidence
   that there are no confirmations: request the export again (a file with its header and no rows is simply no
   confirmation). (2) Each record names a GBP bank movement: one that doesn't is reported on its own row and keeps the
   review open, whatever its date. (3) For a linked movement, a record dated after the evidence day is outside the run
   even if incomplete, listed as not counted. (4) Only then the other evidence fields. Incomplete, dated before the payment, or two at different rates for one line with
   neither replacing the other: hold the line. Replacement is by ID: the later record names in supersedes the
   confirmation_id it replaces, and both records need a permanent confirmation_id. A row number locates a record in
   this export and is never an ID: a supersedes that names "row N", or a record with no ID that supersedes another,
   holds the line in either order. IDs are text, compared exactly as written ('00057' is not '57'; 'NA' is an ID);
   the only form refused as an ID is "row N" itself.
   A chain leaves its last link; a record that supersedes itself, an unknown ID, an older
   record "replacing" a newer one, or a cycle holds the line and names the IDs. The order of the rows never decides.
   Report the confirmation applied by its confirmation_id (a single confirmation with no ID is used and reported as
   "row N", for locating it only) and the ones set aside, with the reason.
   Naming no GBP cash line: reported on its own row. Line IDs are whole numbers, written without decimals. Without a confirmation the month's average is used, as illustrative.
   A missing or invalid rate, or USD not equal to pounds x rate, is "FX not verified": hold it, propose no correction.
   Without --opening-gbp the opening is assumed from the statement: say so, and get it confirmed before sign-off. Lines
   matched on amount only (gbp_ambiguous.csv) are reviewed. The statement's running balance is checked line by line
   (statement_continuity).
   A remeasurement (source CLOSE_ADJ or FX_REMEASURE, "remeasures line N at rate R") is never matched to the bank. It
   counts only whole, on both legs: pounds explicitly 0, one 7100 counter-line for the same dollars, same entity, currency
   and date, dated on or after the payment date, rate stated. The stated rate must explain the dollars: corrections are
   summed per original line against booked dollars less pounds x R, and the residual decides: zero resolves, anything else
   holds the line. With a confirmation on file R must be the bank's rate; without one the line is "reconciled
   arithmetically, bank confirmation not on file" (rate_evidence), a condition before sign-off, not a documented rate.
   A CLOSE_ADJ proposal already in the ledger is accepted only for the whole residual (status proposed, unresolved until
   posted); any other amount holds the line, because what the balances include can't be established.
   Read the files, not the printout.
3. For each month: confirm difference = 0.00. If not, STOP and report; do not adjust.
4. Classify reconciling items: outstanding checks, deposits in transit, payments in transit, bank items not in ledger.
   Each item has a category and, separately, a reason (for a bank line: description not in alias table, alias approved for
   another supplier, more than one candidate). State whether it cleared after month end (cleared_later, from later
   statements); before the next statement exists that is "not yet observed", and false never proves it didn't clear.
5. Exceptions: unmatched bank lines with no category; items older than 30 days; FX rates outside tolerance; unrecorded bank charges. Propose journal entries for the Controller; do not post them.
6. Produce the reconciliation (templates/reconciliation.md) and the review list.

## Rules
- Never match items with different amounts. A near match is an exception, not a match.
- Never force the reconciliation to zero. An unexplained difference is the most important output.
- Matching groups (one bank line to several ledger lines) must sum exactly.
- Aliases are approved by a person before use.
- Report in pounds and in dollars for the GBP account; a GBP rec that ties does not prove the USD amounts are right. The monthly
  net-movement table is a summary; the closing balance and the line-by-line match are the tests.
- The 2% rate test applies to the unrounded deviation; a month without a published rate is an exception. A rate exception is
  a diagnostic estimate: the correction uses the rate on the bank confirmation, in the reporting currency, pounds unchanged.
- The book balance comes from the GL's opening line (source OPENING); prior-year items are matched, never added to it.
- Sample precision = correct matches / reviewed matches; record the sample size, how it was drawn, and the incorrect matches.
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
