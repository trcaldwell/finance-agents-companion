# Scheduled task: month-end bank reconciliation (Chapter 9)

**Schedule:** business day 1 of each month, 07:30 US Eastern (business days exclude US bank holidays). **Owner:** Tom Okafor. **Reviewer:** Marcus Webb. If your plan can't schedule tasks, Tom runs the same prompt by hand at the same time.

**Inputs, by who receives them.**
- *Version check* (preflight `--manifest`): the approved manifest, kept by Marcus, read-only to this task; it fixes the scripts, the alias table, and this instruction.
- *Reconciliation, for each account* (operating USD, GL 1000; Barclays GBP, GL 1020): the bank export, the bank's month-end closing balance from the statement or balance report (independent of the export), the GL export (`gl_2026.csv`), the trial balance (`trial_balance_monthly.csv`, the control total for the GL export), the prior month's open reconciling items, the approved alias table, the policies, and `fx_rates_2026.json` for the GBP rate check.
- *Summary for Tom*: only the reconciliation outputs and the preflight results.

## Prompt (the scheduled task's instruction)
Run the month-end reconciliation for the month that just ended, using the bank-reconciliation skill. Run it as one job:
`python scripts/run_month_end.py --month <month> --data <exports> --out <reconciliations folder> --log run_log.csv --outbox <outbox> --closing-balance 1000=<BoA closing balance> --closing-balance 1020=<Barclays closing balance> --manifest <approved manifest>`.
The job performs steps 0 to 5 below in this order, records every command it ran in the log line, and stops where they say
stop; never run the steps one by one instead. Then send the messages of this attempt only: the folder named in `<outbox>/latest.txt`, to the recipients each message names. Earlier attempts keep their own folders and are never re-sent.
The steps, for the record:
0. Append a line to `run_log.csv`: attempt ID (month and start time), started, month. Every outcome below, including a missing or unreadable manifest and any unforeseen error, ends by completing that line with a terminal result (reconciled, preflight failed, difference, failed to run), so a stop is logged as a stop.
1. Run `scripts/preflight.py` for each account on its bank export and the GL export for that month, with `--account`, `--closing-balance` and `--require-closing-balance`, `--tb` for the trial balance, `--inputs` for the other files, and `--manifest` for the approved manifest, so that only the approved versions of the scripts, the alias table, and this instruction run. The version check and the data checks are reported separately. If any check fails, stop. Don't reconcile. Complete the log line (stage: preflight, result: preflight failed, reason) and send Tom the preflight output with the subject "Reconciliation NOT run: preflight failed".
2. Run `scripts/reconcile.py <data> references/aliases.csv <work> --version v2.1 --months <month>` and `scripts/fx_check.py <data> --out <work> --month <month> --evidence-through <the day of the run>` for the GBP account: the month cuts the transactions, and evidence about them (a bank confirmation in `fx_confirmations.csv`) counts if dated up to the day the job runs. The job first checks preflight.py's own fingerprint against the manifest.
3. If either account does not reconcile, stop, complete the log line (stage: reconciliation, result: difference, the account and amount), and send Tom and Marcus the reconciliation with the subject "Reconciliation difference: <account and amount>" (for example "1020 Barclays GBP not reconciled"). Never adjust, never propose a plug.
4. Otherwise, write the reconciliation and reconciling items to the reconciliations folder (a subfolder per attempt, plus the latest copy), and send Tom a summary: bank balance, adjusted bank, book balance, number and total of reconciling items by type, items older than 30 days, FX exceptions (open: new this month and from earlier; proposed and awaiting posting; unresolved in all; data quality; bank confirmations used and not counted), whether the GBP opening was independent or assumed, proposed entries.
5. Complete the log line: preflight result, difference, items, minutes taken, result: reconciled.

Every outcome sends Tom a message. **Check at 09:00** (a separate scheduled task, or Tom): a completed log line means the run finished, with the result it records; a line marked started but not completed is incomplete: the run broke partway or is still running late, and no second run starts until Tom has checked the first; no line at all means it never started. The last two are alerts to Tom and Marcus. And because every outcome sends Tom a message, no message by 09:30 is his signal to check by hand, even if the 09:00 check itself failed.

**First run.** The opening check needs the previous month's statement and a verified prior close. On the first month of a data set there is none, and preflight stops: the first month is run only after the prior close has been verified by hand. That prerequisite is separate from the retrospective replay of the year, which is not this job.

## Permissions
Read: the bank and GL exports, the trial balance, the closing balances, the alias table, the policies, the manifest. Write: the reconciliations folder and run_log.csv. Send: email to Tom and Marcus only. Nothing else.
