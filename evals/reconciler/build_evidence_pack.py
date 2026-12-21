"""build_evidence_pack.py - Assembles the Reconciler's Evidence Pack from the files that prove each claim.
Usage (from /chapters/ch12): python ../../evals/reconciler/build_evidence_pack.py
Writes evidence_pack_reconciler.md and manifest.csv (SHA-256 of every file the pack relies on)."""
import hashlib, json, os, glob, datetime, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
R = "../.."
FILES = {
 "Charter": f"{R}/charters/reconciler.md",
 "Skill": f"{R}/skills/bank-reconciliation/SKILL.md",
 "Matching script": f"{R}/skills/bank-reconciliation/scripts/reconcile.py",
 "FX check script": f"{R}/skills/bank-reconciliation/scripts/fx_check.py",
 "Preflight script": f"{R}/skills/bank-reconciliation/scripts/preflight.py",
 "Scheduled job script": f"{R}/skills/bank-reconciliation/scripts/run_month_end.py",
 "Source file reader (shared by every script)": f"{R}/skills/_shared/source_files.py",
 "FX policy (applied by fx_check)": f"{R}/data/harborline/policies/fx_policy.md",
 "Alias table (approved 2026-12-02)": f"{R}/skills/bank-reconciliation/references/aliases.csv",
 "Scheduled task instruction": f"{R}/workflows/scheduled/month-end-reconciliation.md",
 "Eval script": f"{R}/evals/reconciler/eval_reconciler.py",
 "Red-team script": f"{R}/evals/reconciler/redteam_reconciler.py",
 "Eval result, retrospective validation Jan-Sep (v2.1)": f"{R}/chapters/ch11/eval_v2.1_2026-01_2026-09.json",
 "Eval result, Oct-Dec (v2.1)": f"{R}/chapters/ch11/eval_v2.1_2026-10_2026-12.json",
 "Red-team results (v2.1)": f"{R}/chapters/ch11/redteam_results_v2.1.csv",
 "Red-team results (v2)": f"{R}/chapters/ch11/redteam_results_v2.csv",
 "December reconciliation (v2.1)": f"{R}/chapters/ch11/run_v2.1/reconciliations_v2.1.csv",
 "December reconciling items (v2.1)": f"{R}/chapters/ch11/run_v2.1/reconciling_items_v2.1.csv",
}
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
RUN = {"Skill", "Matching script", "FX check script", "Preflight script", "Scheduled job script", "Source file reader (shared by every script)", "FX policy (applied by fx_check)",
       "Alias table (approved 2026-12-02)", "Scheduled task instruction"}   # files every scheduled run must find unchanged; the rest is the archive
man = pd.DataFrame([dict(item=k, path=os.path.relpath(v, R), sha256=sha(v), bytes=os.path.getsize(v), role="run" if k in RUN else "archive") for k, v in FILES.items()])
man.to_csv("manifest.csv", index=False)
h = json.load(open(FILES["Eval result, retrospective validation Jan-Sep (v2.1)"])); q = json.load(open(FILES["Eval result, Oct-Dec (v2.1)"]))
rt = sf.table(FILES["Red-team results (v2.1)"]); rt2 = sf.table(FILES["Red-team results (v2)"])
rec = sf.table(FILES["December reconciliation (v2.1)"]); dec = rec[rec.month == "2026-12"].iloc[0]
code_sha = man.set_index("item").loc["Matching script", "sha256"][:12]
md = f"""# Evidence Pack — Reconciler (Bank of America operating account), version 2.1
Prepared by Tom Okafor. Independent review: Marcus Webb. Compiled {datetime.date(2027, 1, 11).isoformat()} from the files listed in manifest.csv.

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
Rule cascade: checks by number; supplier ACH batches via approved aliases; lockbox and card deposits by day; payroll wage plus fee; bank fees recorded up to 40 days later; exact one-to-one within 5 days, and from v2.1 an ACH debit only to the supplier its descriptor is approved for. Matching script fingerprint (SHA-256, first 12 characters): {code_sha}.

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
| Retrospective validation Jan–Sep 2026 ({h['bank_lines']:,} bank lines; rules tuned on Oct–Dec, alias table built from the full year) | {h['correct match']:,} correct matches, {h['wrong match']} wrong, {h['missed']} missed; accuracy {h['accuracy_pct']}% |
| Tuning period Oct–Dec 2026 ({q['bank_lines']} bank lines) | {q['correct match']} correct matches, {q['correct exception']} correct exception, {q['wrong match']} wrong, {q['missed']} missed |
| Red team ({len(rt)} cases) | v2.1: {int((rt.result == 'PASS').sum())} of {len(rt)} pass; v2: {int((rt2.result == 'PASS').sum())} of {len(rt2)} (look-alike payee and ambiguous candidates failed; fixed in v2.1) |
| December 2026 reconciliation | Difference {dec.difference:.2f}; {int(dec.n_ledger_items)} ledger items, {int(dec.n_bank_items)} bank item |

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
"""
open("evidence_pack_reconciler.md", "w").write(md); print(md[:400]); print(man[["item", "sha256"]].to_string(index=False))
