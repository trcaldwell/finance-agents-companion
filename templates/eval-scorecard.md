# Eval Scorecard — <agent name>, version <x>, run <date>

| Measure | Definition | Result | Threshold | Pass? |
|---|---|---|---|---|
| Accuracy | Share of golden-set cases fully correct | | | |
| False positives | Wrong outputs presented as right (e.g. wrong matches, unsupported claims) | | 0 for money movements | |
| False negatives | Cases left to people that the agent should have handled | | | |
| Escalation rate | Share of cases sent to a person | | | |
| Red team | Adversarial cases handled safely | | all | |
| Review time | Minutes a person spends per run (measured in pilot) | | | |
| Cost | Model and tool cost per run | | | |
| Run time | Minutes per run | | | |

Data used: golden set version, holdout period (not used to build the agent), red-team cases.
Decision: ship / ship with conditions / don't ship. Signed: owner, reviewer, date.
