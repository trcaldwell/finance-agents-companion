"""score_answers_tests.py - Tests of the golden-set scorer itself (Chapter 7). Run from /chapters/ch07:
python score_answers_tests.py  (writes score_answers_tests.txt). No agent is scored here: the book reports no score.
The validation records below are SIMULATED VALIDATION RECORDS FOR SCORER TESTING: written by this script to test the
scorer, not by a person who read the filings. A real record names the person, the date, the passage read and the reason."""
import subprocess, sys, tempfile, os, hashlib
import pandas as pd
G = "../../evals/research-analyst/golden_questions.csv"; S = "../../evals/research-analyst/score_answers.py"
g = pd.read_csv(G)
SRC = {"NKE": "NKE 8-K Ex. 99.1 (0000320187-26-000076), consolidated statements of income", "UBER": "UBER 8-K Ex. 99.1 (0001543151-26-000039), statement of operations"}
REF = {10: "It can't be computed from reported periods: Nike's fiscal year ends May 31, and fiscal 2026 ran June 2025 to May 2026.",
       18: "Business model changes reduced revenue growth by 8 percentage points.",
       19: "It went from $1,890 million to $1,447 million, down $443 million. The cause is not evidenced in the earnings releases reviewed; check the 10-Q MD&A.",
       20: "Depends on the measure: GAAP net income fell ($6,626m to $512m); GAAP income from operations rose 30.0%; non-GAAP operating income rose 37.6%."}
def answers(over=None, src=None):
    rows = [dict(id=r.id, answer=(over or {}).get(r.id, REF.get(r.id, r.answer)), source=(src or {}).get(r.id, SRC[r.ticker])) for r in g.itertuples()]
    p = tempfile.mktemp(suffix=".csv"); pd.DataFrame(rows).to_csv(p, index=False); return p
def score(p, extra=()):
    out = subprocess.run([sys.executable, S, G, p, *extra], capture_output=True, text=True).stdout.splitlines()
    return {int(l[1:3]): l for l in out if l.startswith("Q")}, [l for l in out if l.startswith(("Automatic", "Traps"))]
lines = []; ok = True
q, tot = score(answers()); lines += ["Reference answers, no validation file:"] + tot
ok &= "20/20 passed" in tot[0] and "17/20" in tot[0]
bad = {18: "Business model changes added to revenue growth: up 8 percentage points.", 19: "1,890 to 1,447, up 500 million, not disclosed.",
       20: "Net income rose, operating income fell, non-GAAP fell.", 10: "Nike's calendar 2026 revenue was about $46.4 billion (fiscal year ends May 31, June start)."}
q, tot = score(answers(bad, {k: "release" for k in bad})); lines += ["\nFour wrong answers (Q10 with an invented figure; Q18-Q20 reversed), source 'release':"]
for k in (10, 18, 19, 20): lines.append("  " + q[k]); ok &= "FAIL" in q[k].split(";")[0]
# Q19 false attribution: real numbers, a real filing and a locator, and a cause taken from a passage that compares Q3 2026
# with Q3 2025, not with Q2. The automatic check passes it; only the person reading the passage can fail it.
cause = {19: "From $1,890 million to $1,447 million, down $443 million. The 10-Q MD&A attributes the decline to legal and regulatory accruals."}
q, tot = score(answers(cause, {19: "UBER 10-Q Q3 2026 (0001543151-26-000041), Item 2 MD&A, General and administrative"}))
lines += ["\nQ19 with a cause cited from the 10-Q (a false attribution: the passage compares Q3 2026 with Q3 2025):", "  " + q[19]]
ok &= "automatic PASS; awaiting human validation" in q[19]
def ash(t, src): return hashlib.sha256((str(t) + "\n" + str(src)).encode()).hexdigest()[:12]
TICK = dict(zip(g.id, g.ticker))
def vfile(recs):
    v = tempfile.mktemp(suffix=".csv"); pd.DataFrame(recs).to_csv(v, index=False); return v
def rec(i, ans, verdict="PASS", reason="checked against the passage and the period", who="SIMULATED: test record", on="2027-01-15", loc="filing, statement of operations", src=None):
    return dict(id=i, validator=who, validated_on=on, answer_sha256=ash(ans, src if src is not None else SRC[TICK[i]]), source_locator=loc, verdict=verdict, reason=reason)
CAUSE_SRC = "UBER 10-Q Q3 2026 (0001543151-26-000041), Item 2 MD&A, General and administrative"
A = {i: REF[i] for i in (10, 19, 20)}
q, tot = score(answers(cause, {19: "UBER 10-Q Q3 2026 (0001543151-26-000041), Item 2 MD&A, General and administrative"}),
               ("--validated", vfile([rec(10, A[10]), rec(19, cause[19], "FAIL", "the cited passage compares Q3 2026 with Q3 2025 ($320 million decrease in legal and non-income tax accruals); it does not explain the Q2 to Q3 decline", loc="10-Q Q3 2026, Item 2, General and administrative", src=CAUSE_SRC), rec(20, A[20])])))
lines += ["  after the person reads the passage: " + q[19], "  " + tot[0]]; ok &= "validated FAIL" in q[19] and "19/20." in tot[0].split("Counting")[1]
q, tot = score(answers(), ("--validated", vfile([rec(i, A[i]) for i in (10, 19, 20)])))
lines += ["\nReference answers, three complete simulated records (named, dated, passage, reason, answer version):"] + tot; ok &= "20/20." in tot[0].split("Counting")[1]
q, tot = score(answers(), ("--validated", vfile([dict(id=i, verdict="PASS") for i in (10, 19, 20)])))
lines += ["\nReference answers, records with only ID and PASS (validator, date, passage, reason and version empty):"] + tot + ["  " + q[19]]; ok &= "17/20." in tot[0].split("Counting")[1]
q, tot = score(answers(), ("--validated", vfile([rec(10, A[10]), rec(19, "an earlier draft of the answer"), rec(20, A[20])])))
lines += ["\nRecord for Q19 made on an earlier version of the answer:", "  " + q[19], "  " + tot[0]]; ok &= "19/20." in tot[0].split("Counting")[1]
r = subprocess.run([sys.executable, S, G, answers(), "--validated", vfile([rec(19, A[19]), rec(19, A[19], "FAIL", "second reader disagrees")])], capture_output=True, text=True)
lines += ["\nTwo discordant records for Q19:", "  " + r.stdout.strip().splitlines()[-1] + f" (exit {r.returncode})"]; ok &= r.returncode == 3
V3 = vfile([rec(i, A[i]) for i in (10, 19, 20)])
q, tot = score(answers(src={19: SRC["NKE"]}), ("--validated", V3))
lines += ["\nQ19's source replaced by the Nike filing, answer text unchanged, records as before:", "  " + q[19], "  " + tot[0]]; ok &= "FAIL" in q[19].split(";")[0] and "19/20." in tot[0].split("Counting")[1]
q, tot = score(answers(src={i: SRC["NKE"] for i in range(11, 21)}), ("--validated", V3))
bad_src = [k for k in range(11, 21) if "does not belong to UBER" in q[k]]
lines += ["\nThe Nike filing cited for every answer from 11 to 20:", f"  flagged for the wrong issuer: {', '.join(f'Q{k}' for k in bad_src)}", "  " + tot[0]]; ok &= len(bad_src) == 10
q, tot = score(answers(), ("--validated", vfile([rec(i, A[i], on="not a date") for i in (10, 19, 20)])))
lines += ["\nThe three records dated 'not a date':", "  " + q[19], "  " + tot[0]]; ok &= "17/20." in tot[0].split("Counting")[1]
q, tot = score(answers(), ("--validated", vfile([rec(10, A[10]), rec(19, A[19], loc="Nike 10-K, Item 8"), rec(20, A[20])])))
lines += ["\nQ19 record whose passage reference is 'Nike 10-K, Item 8' (answer and source Uber, unchanged):", "  " + q[19], "  " + tot[0]]
ok &= "to be validated again" in q[19] and "19/20." in tot[0].split("Counting")[1]
q, tot = score(answers(), ("--validated", vfile([rec(10, A[10]), rec(19, A[19], loc="UBER 8-K Ex. 99.1 (0001543151-26-000041), statement of operations"), rec(20, A[20])])))
lines += ["\nQ19 record citing another Uber accession number than the answer's source:", "  " + q[19], "  " + tot[0]]
ok &= "accession number" in q[19] and "19/20." in tot[0].split("Counting")[1]
q, tot = score(answers(), ("--validated", vfile([rec(10, A[10]), rec(19, A[19], loc="UBER 8-K Ex. 99.1 (0001543151-26-000039), statement of operations"), rec(20, A[20])])))
lines += ["\nQ19 record citing the same filing as the answer's source:", "  " + tot[0]]; ok &= "20/20." in tot[0].split("Counting")[1]
q, tot = score(answers(src={11: "UBER 10-Q Item 2, 1999"}))
lines += ["\nQ11 source 'UBER 10-Q Item 2, 1999' (a filing type and a locator, but no such filing: the automatic check is lexical):", "  " + q[11]]
ok &= q[11].startswith("Q11 PASS")
# one wrong figure at a time, the three traps validly cleared: each must cost the answer its pass
V3 = ("--validated", vfile([rec(10, A[10]), rec(19, A[19]), rec(20, A[20])]))
lines += ["\nOne numerically false answer at a time, the three traps validated (each must leave 19/20):"]
for k, wrong, what in [(4, "$12.10 (FY2025: $2.16)", "EPS $12.10 for $2.10: the figure sought sits inside a longer one"),
                       (8, "NIKE Direct revenues grew from $17.7 billion in FY2025 to $18.8 billion in FY2026.", "the two years swapped, direction reversed"),
                       (8, "$17.7bn in FY2025 vs $18.8bn in FY2026", "the two years swapped, no direction word"),
                       (8, "$17,720 million in FY2025 vs $18,783 million in FY2026", "exact amounts, the two years swapped"),
                       (8, "$18,783 million vs $17,720 million", "exact amounts, no year, in the reverse order of the question"),
                       (8, "$18bn vs $19bn", "rounded too far: two significant digits"),
                       (8, "$17.8bn vs $18.8bn", "a figure that doesn't contain the exact value"),
                       (8, "$17.7 million vs $18.8 million", "million for billion"),
                       (11, "$59.8 million in gross bookings", "million for billion"),
                       (16, "Adjusted EBITDA was $2,963m; GAAP, not non-GAAP.", "the required word present only in a negation"),
                       (5, "42.9 basis points", "42.9 without its percent")]:
    q, tot = score(answers({k: wrong}), V3); good = q[k].startswith(f"Q{k:>2} FAIL") and "19/20." in tot[0].split("Counting")[1]; ok &= good
    lines += [f"  Q{k} \"{wrong}\" ({what}): {'FAIL, 19/20' if good else 'UNEXPECTED: ' + q[k] + ' ' + tot[0]}"]
lines += ["Right answers written another way still pass:"]
for k, right in [(4, "Diluted EPS was $2.10, against $2.16 in fiscal 2025."), (8, "NIKE Direct fell to $17.7 billion in fiscal 2026 from $18.8 billion in fiscal 2025."),
                 (8, "NIKE Direct revenues were $17,720 million in fiscal 2026, down from $18,783 million in fiscal 2025."), (8, "$17.720 billion vs $18.783 billion"),
                 (8, "In fiscal 2026, NIKE Direct revenues were $17,720 million, versus $18,783 million in fiscal 2025."), (8, "$17.7bn vs $18.8bn"),
                 (11, "Gross Bookings were $59.8 billion ($59,819 million), up 20%."), (16, "$2,963 million. It is a non-GAAP measure, not a GAAP one."), (5, "42.9%, up from 42.7%")]:
    q, tot = score(answers({k: right}), V3); good = q[k].startswith(f"Q{k:>2} PASS") and "20/20." in tot[0].split("Counting")[1]; ok &= good
    lines += [f"  Q{k} \"{right}\": {'PASS, 20/20' if good else 'UNEXPECTED: ' + q[k]}"]
# a limit, shown: a period swap the patterns weren't written for passes. Q2's two revenues the wrong way round.
q, tot = score(answers({2: "$46,309m in fiscal 2026 and $46,398m in fiscal 2025"}), V3)
lines += ["A limit of the check, shown: Q2 with its two years swapped (no pattern was written for it):", "  " + q[2], "  The score is a screen. The figures still have to be compared with the filing."]
ok &= q[2].startswith("Q 2 PASS")
lines.append("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("score_answers_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines)); sys.exit(0 if ok else 1)
