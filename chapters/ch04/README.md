# Chapter 4 outputs (answer material: don't upload to the agent's project)

| File | What it is |
|---|---|
| `variances_2026-MM.csv` | Calculation files from `compute_variances.py` |
| `commentary_2026-08_v2.csv`, `commentary_2026-09_v2.csv` | Version 2 tables for full months; `tie_out.py` passes on both |
| `commentary_2026-12_v2.csv` | December **line-level test only**: one golden-set line (6300 Marketing). It is not a full-month table, so a full tie-out fails by design |
| `commentary_2026-08_v1_rounded.csv` | Diagnostic for Failure 4: the August table rounded to thousands, to show the tie-out failing |
| `evidence_2026-08.txt`, `narrative_2026-08.md`, `cited_figures_2026-08.csv` | Inputs to `check_narrative.py` for August |
| `narrative_tests.py` / `.txt` | Negative tests: changed prose, swapped amounts, a reversed direction, and a changed contract rate fail the narrative check while the table still ties |
| `tie_out_tests.py` / `.txt` | Negative tests for the tie-out: one change at a time (a cent, a percentage, an empty cell, a budget, a second OTHER row, offsetting errors, a sign) |
| `score_limits_test.py` / `.txt` | What the golden-set score doesn't measure: a contradicted cause with the right codes still scores |
| `rate_rule_tests.py` / `.txt` | Boundary tests for the COGS rate-effect rule |
| `score_default.txt`, `score_strict.txt` | Golden-set scores: one pertinent source per line, and a sufficient source per claim |
| `v1/specification_v1.md` | Version 1's specification, to reproduce Break It |
| `optional/` | Tom's sample reply. Use it only in a temporary copy of the dataset |
