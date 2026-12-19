# Runbook — <agent name>, version <x>

**Owner:** <name> · **Backup:** <name> · **Reviewer:** <name>

## Normal run
| Step | When | Who / what | Output | Check |
|---|---|---|---|---|
| 1 | | Preflight | | Pass / fail |

## If something goes wrong
| Symptom | First action | Who to tell | Fallback (manual process) |
|---|---|---|---|
| Preflight fails | Don't run; fix inputs | Owner | — |
| Output fails review | Mark incident; don't use output | Owner, reviewer | Manual procedure, section X |
| Provider outage on a deadline day | Switch to manual procedure | Owner | |
| Model or script change announced | Freeze version; schedule regression run | Owner | |

## Incident record (one per incident)
Date found · Found by · What happened · Outputs affected (runs, periods, amounts) · Contained how · Corrected how · Who was told · Root cause · Test added · Closed by / date
