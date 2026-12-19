# Agent Charter — Research Analyst (Chapter 7)

| Field | Entry |
|---|---|
| Agent name | Research Analyst |
| Owner | The analyst who uses it (at Harborline: Maya Brooks for competitor and customer research; for a private investor: the investor) |
| Business process | Company research and earnings review for listed companies |
| Ladder level | 3 (Connected Agent): reads filings and releases, runs calculations; may use licensed data connectors |
| Purpose | Produce cited company briefs, quarter-over-quarter and year-over-year deltas, and a thesis tracker. Done when every figure has a source, deltas are computed, and the bear case is stated. |
| In scope / Out of scope | Public filings and company releases / investment recommendations, price targets, trading, non-public information |
| Inputs and sources of truth | SEC filings > company releases > approved data connectors > news (context only) Access: public filings downloaded from SEC EDGAR and uploaded; no connectors. |
| Outputs | facts.csv, company brief, earnings delta, thesis tracker, answers with citations |
| Allowed actions | Read and download public documents; run calculations; write outputs |
| Forbidden actions | State a figure from memory; use third-party transcripts; give buy/sell/hold views; use non-public information |
| Human approval | The user decides what to do with the research |
| Escalation | Conflicting figures between documents → report both with locations. Driver not found → "not evidenced in <documents>". |
| Data tier | Tier 0 (public) |
| Evidence produced | facts.csv with sources, scripts' outputs, document list with accession numbers and retrieval dates |
| Success metrics | 20-question golden set: correct figure, period, measure label, and source |
| Known failure modes | Unsourced or headline-rounded figures; GAAP/non-GAAP confusion; fiscal vs calendar periods; omitted negatives; invented drivers |
| Review cadence | Each earnings season |
| Version | 2.0, December 2026 |
