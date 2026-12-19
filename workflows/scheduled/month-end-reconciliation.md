# Scheduled task: month-end bank reconciliation (Chapter 9)

**Schedule:** business day 1 of each month, 07:30 US Eastern (business days exclude US bank holidays). **Owner:** Tom Okafor. **Reviewer:** Marcus Webb. If your plan can't schedule tasks, Tom runs the same prompt by hand at the same time.

**Inputs, checked before anything runs:** the bank export (`bank_boa_operating_2026.csv`), the bank's month-end closing balance from the statement or balance report (independent of the export), the GL export (`gl_2026.csv`), the prior month's open reconciling items, the approved alias table, the policies, and `fx_rates_2026.json` for the GBP check.

## Prompt (the scheduled task's instruction)
Run the month-end reconciliation of the Bank of America operating account for the month that just ended, using the bank-reconciliation skill.
0. Append a line to `run_log.csv`: started, date, month. Every outcome below ends by completing that line, so a stop is logged as a stop.
1. Run `scripts/preflight.py` on the bank export and the GL export for that month, with `--closing-balance`, `--inputs` for the other files, and `--manifest` for the approved manifest (kept by Marcus, read-only to this task), so that only the approved versions of the scripts, the alias table, and this instruction run. If any check fails, stop. Don't reconcile. Complete the log line (stage: preflight, result: failed, reason) and send Tom the preflight output with the subject "Reconciliation NOT run: preflight failed".
2. Run `scripts/reconcile.py --version v2 --months <month>` and `scripts/fx_check.py` for the GBP account.
3. If the difference is not 0.00, stop, complete the log line (stage: reconciliation, result: difference, amount), and send Tom and Marcus the reconciliation with the subject "Reconciliation difference: <amount>". Never adjust, never propose a plug.
4. Otherwise, write the reconciliation and reconciling items to the reconciliations folder, and send Tom a summary: bank balance, adjusted bank, book balance, number and total of reconciling items by type, items older than 30 days, FX exceptions, proposed entries.
5. Complete the log line: preflight result, difference, items, minutes taken, result: reconciled.

Every outcome sends Tom a message. **Check at 09:00** (a separate scheduled task, or Tom): a completed log line means the run finished, with the result it records; a line marked started but not completed means the run broke partway; no line at all means it never started. The last two are alerts to Tom and Marcus. And because every outcome sends Tom a message, no message by 09:30 is his signal to check by hand, even if the 09:00 check itself failed.

## Permissions
Read: the two exports, the alias table, the policies. Write: the reconciliations folder and run_log.csv. Send: email to Tom and Marcus only. Nothing else.
