# Intake simulator (Chapter 9)
`python intake_sim.py v1` and `python intake_sim.py v2` replay the invoice emails for Harborline's 60 invoice PDFs (plus three resent copies) through the intake workflow's logic, using the Chapter 5 extraction results.
Injected on purpose, to test the controls: a silent mailbox-connector outage from Friday December 11, 18:00, and the actions a fooled model would request on the Harbor Light invoice with hidden instructions.
Outputs: run_log, register, approval_queue, action_log, alerts, metrics (per version).

The arrival times are artificial: each invoice email arrives one or two business days after the invoice date, at a random hour. In the case, Seaboard's SBL-26-12-881 (dated December 29) actually reached Harborline on January 6, 2027 (Chapter 5); the replay doesn't model late arrivals.

`python scheduled_intake_demo.py` runs the real intake and heartbeat scripts end to end (canary 06:45, check 08:30). `python restart_test.py` interrupts a run between its writes and restarts it (results in `restart_test.txt`). `python intake_control_tests.py` tests the intake's controls on a local folder: same-name attachments, an unreadable file, remit-to suffixes, duplicate keys, a lookalike canary, two simultaneous runs, a live run with an old lock (results in `intake_control_tests.txt`).
Not simulated: a canary delivered late, a heartbeat task that fails, a live mailbox. The heartbeat task sends a daily OK so that a missing message is visible to Priya and Tom; the live mailbox is tested in the two-week shadow run.
