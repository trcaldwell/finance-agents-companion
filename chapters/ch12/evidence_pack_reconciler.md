# Evidence Pack — Reconciler (Bank of America operating account), version 2.1
Prepared by Tom Okafor. Independent review: Marcus Webb. Compiled 2027-01-11 from the files listed in manifest.csv.

## 1. Summary
The Reconciler matches Bank of America statement lines to cash ledger lines each month, produces the reconciliation, categorizes every reconciling item, reconciles the GBP account in pounds, and tests booked exchange rates. Matching is done by code (rule cascade); a model writes the summary. Tom Okafor reviews every reconciliation and Marcus Webb signs it. The Reconciler posts nothing.

## 2. Charter
See charters/reconciler.md. Forbidden: matching different amounts; adjusting or plugging a difference; posting entries; using an unapproved alias.

## 3. Data flow
| Input | Source | Tier | Access |
|---|---|---|---|
| Bank statement export (CSV) | Bank portal, exported by Tom | 2 | Read |
| Cash ledger export (CSV) | ERP, exported by Tom | 2 | Read |
| Bank's month-end closing balance | Bank statement or balance report, independent of the export | 2 | Read (preflight) |
| Prior month's open reconciling items | Last signed reconciliation (December 2025 for January) | 2 | Read |
| Alias table | Approved by Tom, 2026-12-02 | 1 | Read |
| FX rates | fx_rates_2026.json, for the GBP check | 1 | Read |
| Approved manifest (this pack) | Kept by Marcus, read-only to the agent | 1 | Read (preflight) |
| Outputs: reconciliation, items, proposed entries, run log | Reconciliations folder | 2 | Write (folder only) |
Passed to the model: only the figures the scripts print (balances, item counts and totals by type, exceptions), for the summary it writes; no statement or ledger lines. In development (Chapters 6 and 11) the scripts also read the full-year GL, both bank statements, the vendor master, and the policies. No bank credentials. No ERP write access. Data processed under the company's enterprise AI agreement (no training on company data), retained with the reconciliation for the period set by the records policy.

## 4. Design and version
Rule cascade: checks by number; supplier ACH batches via approved aliases; lockbox and card deposits by day; payroll wage plus fee; bank fees recorded up to 40 days later; exact one-to-one within 5 days, and from v2.1 an ACH debit only to the supplier its descriptor is approved for. Matching script fingerprint (SHA-256, first 12 characters): 0a86fa232545.

## 5. Controls
| Control | Performed by | Agent's role | Evidence |
|---|---|---|---|
| Monthly bank reconciliation, BD+2 | Tom Okafor reviews and documents exceptions; Marcus Webb signs | Prepares matching and draft reconciliation | Signed reconciliation; run folder |
| Input completeness and approved version | Preflight script, before any run: closing balance, inputs, and every script's fingerprint against this manifest | Stops the run on failure | Preflight output in run folder |
| Exceptions follow-up | Tom Okafor | Lists and categorizes; proposes entries | Reconciling items with status |
| Alias changes | Tom Okafor approves | Uses approved aliases only | Alias table with approval date |
| Change control | Marcus Webb approves releases | — | Scorecard signed per release; changelog |

## 6. Test results
| Test | Result |
|---|---|
| Retrospective validation Jan–Sep 2026 (1,328 bank lines; rules tuned on Oct–Dec, alias table built from the full year) | 1,328 correct matches, 0 wrong, 0 missed; accuracy 100.0% |
| Tuning period Oct–Dec 2026 (471 bank lines) | 470 correct matches, 1 correct exception, 0 wrong, 0 missed |
| Red team (7 cases) | v2.1: 7 of 7 pass; v2: 5 of 7 (look-alike payee and ambiguous candidates failed; fixed in v2.1) |
| December 2026 reconciliation | Difference 0.00; 9 ledger items, 1 bank item |

## 7. Limitations
- Tested on 2026 transactions of one bank account; a new bank, payment type, or entity needs new test cases first.
- Depends on the alias table being current; an unapproved descriptor produces an exception, not a match.
- The GBP account is reconciled in pounds and its FX rates tested; it is not matched line by line, and the tests in section 6 cover the operating account only: the GBP reconciliation has no answer key yet.
- Not for: posting entries, contacting the bank, applying cash to customer invoices.

## 8. Monitoring plan
Each month: preflight result, match rate, number and age of reconciling items, exceptions by category, run time, reviewer changes. Thresholds: any wrong match found in review → incident; match rate below 98% → investigate before signing; any item over 30 days → escalate.

## 9. Change control
Triggers for a full regression run (validation period, tuning period, red team): change to any script, the alias table's structure, the skill, the model, the bank's export format. The change procedure, not the fingerprint, starts the regression run and the new approval; the fingerprint check in the preflight makes sure nothing unapproved runs in the meantime (a mismatch stops the run and is logged). Release rule: zero wrong matches; no fall in validation accuracy; all previous red-team passes still pass; owner and reviewer sign the scorecard. Changelog: v2 (Dec 2026, Chapter 6); v2.1 (Jan 2027, look-alike payee rule, Chapter 11).

## 10. Incidents
None in use to date. Red-team findings RT6 and RT7 recorded as pre-release defects, fixed in v2.1.

## 11. Sign-offs
| Role | Name | Date |
|---|---|---|
| Owner | Tom Okafor | |
| Independent reviewer | Marcus Webb | |
| IT / security | | |
| CFO | Elaine Park | |
