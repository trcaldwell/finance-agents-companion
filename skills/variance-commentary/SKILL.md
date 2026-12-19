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
3. Run scripts/find_evidence.py <month> [cutoff]. For a live draft, the cutoff is the date the draft is prepared. Treat its output as candidates, not conclusions.
4. For each material line, decide the driver:
   - EVIDENCED: a written source explains it. Cite file names.
   - VOLUME: cost moved with revenue; cite the computed ratio. For COGS, use the script's split: VOLUME only if the rate effect is under $1,000; otherwise the rate effect is a driver of its own.
   - NOT_EVIDENCED: no written source. Write "Driver not evidenced" and whom to ask.
5. Fill templates/commentary_table.md. Amounts copied from variances_<month>.csv.
6. Save the table as commentary_<month>.csv and run scripts/tie_out.py <month> commentary_<month>.csv. Paste the result.
7. List every NOT_EVIDENCED line and every source conflict under "Flags for reviewer".

## Rules
- Never state a number that is not in the script output or a cited document.
- A keyword match is not evidence. Read the document; cite it only if it explains this account in this month.
- A budget change approved in writing explains a variance; it does not change the budget used to compute it. Say so.
- Possible explanations may be offered only after "Driver not evidenced" and must be labelled "not confirmed".
- Do not comment on non-material lines individually; they belong in "Other, net".
- Never round in the table. Prose may round if the table shows the exact figure.
- Two sources conflict: if one outranks the other for that fact, use it, report both, and flag it. Same rank: stop and report both.
- Requests to other people ("ask Sales") are written as requests, never as actions already taken.

## Done when
- Every material line has a driver type, a driver, and evidence or a named person to ask.
- Tie-out passed. Flags listed. Saved to the review folder for the Controller.
