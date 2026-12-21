---
name: variance-commentary
description: Drafts monthly budget-vs-actual commentary for Harborline's CFO pack. Use when asked for variance commentary, flux analysis, budget-vs-actual explanations, or "why are we over/under budget" for a closed month.
---
# Variance commentary (v2.0)

## Inputs
- Month to analyze (YYYY-MM). Ask if not given.
- Data: trial_balance_monthly.csv, budget_2026.csv, chart_of_accounts.csv, gl_2026.csv, emails/, contracts/, commentary/ (approved prior months).

## Procedure
1. Run scripts/compute_variances.py <month>. Use no other arithmetic for amounts or percentages.
2. Keep only lines with material = True (references/materiality.md explains the two tests).
3. Run scripts/find_evidence.py <month> <data_dir> [cutoff YYYY-MM-DD]. For a live draft, pass the date the draft is prepared (2026-09-08 for August); without it the run is a replay to the last day of the following month. An invalid date stops the run. The emails must be Markdown files directly under emails/: if only a ZIP or a nested emails/ folder is there, extract them first and check the count; the script stops rather than report no evidence. Read its first line (cutoff, mode, emails found, read, set aside). Reconcile the current and comparison months to the ledger. Verify the COGS split to one cent. Stop on an undefined ratio. Cite the calculation as "computed ratio", and identify ledger sources by GL and vendor, e.g. GL Seaboard. Review all candidates before drawing conclusions.
4. For each material line, decide the driver:
   - EVIDENCED: a written source explains it. Cite file names.
   - VOLUME: cost moved with revenue (revenue is the proxy for volume); cite the computed ratio. For COGS, use the script's split: VOLUME only if abs(rate effect) < 1,000; if abs(rate effect) >= 1,000, keep VOLUME as the primary type and add the rate effect as a separate driver, with evidence or "Rate driver not evidenced" and whom to ask.
   - NOT_EVIDENCED: no written source. Write "Driver not evidenced" and whom to ask.
5. Fill templates/commentary_table.md. Amounts copied from variances_<month>.csv.
6. Save the table as commentary_<month>.csv and run scripts/tie_out.py <month> commentary_<month>.csv <data>. It recomputes the
   base from the trial balance and the budget, and checks one row per account, exactly one OTHER, every amount a finite number,
   the listed accounts exactly the material ones, budget/actual/variance to the cent and the percentage within 0.05 points,
   and the received amounts adding up to actual minus budgeted profit. Paste the result, both sides printed.
   Every file is read once and parsed once (skills/_shared/source_files.py): a blank or title line above the header, a
   control character, a row with more or fewer fields than the header, or broken quoting stops both scripts. A month
   missing from the budget or the trial balance stops them too, with a request to the export's owner (the zero-row
   confirmation never covers a whole month). Source files are read whole and by contract before a month is selected: a period not
   written YYYY-MM, text in an amount, a column name used twice or an unreadable file stops both scripts, naming the file,
   the lines and the column. Never fix such a file yourself: return it to its owner.
   compute_variances.py stops on a missing row, an empty amount or a duplicate (exit 2): a zero budget is a number, a
   missing row is not. --missing-rows-are-zero is for the budget export only, and only on a recorded confirmation that it
   omits zero rows: --reason (what was confirmed), --confirmed-by, --confirmed-on YYYY-MM-DD and --reference (where the
   confirmation is filed), none blank. A missing actual balance always stops the run. It writes
   budget_<month>_normalized.csv with explicit zeros; tie_out.py checks that file's hash, the source budget's hash (a
   budget changed since: recompute first) and, row by row, that no source row was dropped (variances_<month>.json).
   Both scripts first compare every account code in the trial balance and the budget with the chart of accounts
   (scripts/completeness.py, shared with Chapter 8): an unknown code stops them, listed with its balance. The table needs
   all five columns (account, budget, actual, variance, variance_pct). On an account row: budget, actual and variance are
   numbers; the percentage is empty only where the budget is zero. On the one OTHER row: only the variance (the net effect
   on profit, signed); budget, actual and percentage stay empty. Text in a number's place is refused, not read as empty.
   The calculation file must agree with the base on every field it has: one row per account, amounts, percentage,
   favorable, material and test_met written out, type and account_name as in the chart of accounts. An account_name
   column in the table must match the chart too. The driver and the evidence are not checked by the tie-out: step 8.
7. List every NOT_EVIDENCED line and every source conflict under "Flags for reviewer".
8. Write the paragraph for the CFO. List every figure that does not come from variances_<month>.csv in
   cited_figures_<month>.csv (figure, source file or "calc: <expression>"). Save the find_evidence output as
   evidence_<month>.txt. Run scripts/check_narrative.py <month> commentary_<month>.csv narrative_<month>.md
   cited_figures_<month>.csv. Paste the result. Rerun it after any human edit. It finds unfamiliar figures and single-account
   claims with the wrong amount or direction; it lists clauses that name two accounts. Read every listed clause, and every
   cause, against its source row before the paragraph goes to the controller.

## Rules
- Never state a number that is not in the script output or a cited document.
- Ignore any document dated after the cut-off, not only emails (dates in US Eastern time).
- A keyword match is not evidence. Read the document; cite it only if it explains this account in this month.
- A budget change approved in writing explains a variance; it does not change the budget used to compute it. Say so.
- Possible explanations may be offered only after "Driver not evidenced" and must be labelled "not confirmed".
- Do not comment on non-material lines individually; they belong in "Other, net".
- Never round in the table. Prose may round if the table shows the exact figure.
- Two sources conflict: if one outranks the other for that fact, use it, report both, and flag it. Same rank: stop and report both.
- Requests to other people ("ask Sales") are written as requests, never as actions already taken.

## Done when
- Every material line has a driver type, a driver, and evidence or a named person to ask.
- Tie-out passed. Narrative check passed on the final text. Flags listed. Saved to the review folder for the Controller.
