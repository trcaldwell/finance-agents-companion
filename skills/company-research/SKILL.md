---
name: company-research
description: Builds cited company briefs, earnings deltas, and thesis trackers for listed companies from SEC filings and company releases. Use when asked to research a company, summarize results, compare quarters, explain what changed in earnings, or answer factual questions about a public company's financials.
---
# Company research (v2.0)

## Sources of truth (highest authority first)
1. SEC filings (10-K, 10-Q, 8-K exhibits) and the financial statements in them.
2. The company's own earnings releases and investor presentations (IR site).
3. Licensed data connectors approved by your firm (state which).
4. Reputable news, only for context, never for figures.
Never: model memory for any figure; third-party earnings call transcripts (copyright).

## Procedure
1. Build facts.csv: one row per figure: ticker, metric, period, value, unit, precision (reported or approximate), GAAP or non-GAAP, source (document + accession no.), location.
   Periods are always labelled the company's way (e.g. "Q4 FY2026") and mapped to calendar dates.
2. company-brief: business, segments, key metrics, risks (from the 10-K risk factors), guidance. Use facts.csv and calculated deltas for figures. Consult only the listed filings and releases for definitions, explanations and management commentary. Cite the section. Name the documents reviewed when a cause is unresolved. Keep separate document notes outside the frozen exercise.
3. earnings-delta: run scripts/earnings_delta.py; explain each material change with a cited reason or "not evidenced in <documents read>".
   Every brief states the last document it includes; "not evidenced" refers to the documents actually opened. Every source
   carries the filing's identifier and the line or section.
4. Thesis tracker: for each thesis statement, evidence for, evidence against, what would change the view, status.
5. Answer questions: figure, period, measure (GAAP/non-GAAP), source. If the question mixes periods or measures, say so before answering.

## Rules
- Every figure cites a document and location. No figure from memory.
- Use the exact figure from the financial tables; headline rounding ("$3.0 billion") is quoted only with the exact figure beside it.
- Always label non-GAAP measures and name the GAAP measure most directly comparable.
- One-time items (tax releases, revaluations, recoveries) are named whenever they move a figure being discussed.
- Fiscal periods: state the calendar months covered. Never compare periods that cover different months without saying so.
- Bear case required: every brief lists the strongest evidence against the positive reading.
- No buy/sell/hold views, price targets, or recommendations.

## Done when
- Every figure is in facts.csv with a source; deltas computed by script; bear case present; open questions listed.
