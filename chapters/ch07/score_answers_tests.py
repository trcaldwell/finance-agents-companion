"""score_answers_tests.py - Tests of the golden-set scorer itself (Chapter 7). Run from /chapters/ch07:
python score_answers_tests.py  (writes score_answers_tests.txt). No agent is scored here: the book reports no score."""
import subprocess, sys, tempfile, os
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
cause = {19: "From $1,890 million to $1,447 million, down $443 million. The 10-Q MD&A attributes the decline to a legal and regulatory accrual."}
q, tot = score(answers(cause, {19: "UBER 10-Q Q3 2026 (0001543151-26-000041), Item 2 MD&A"})); lines += ["\nQ19 answered with a documented cause from the 10-Q (the other accepted form):", "  " + q[19]]
ok &= "automatic PASS" in q[19]
v = tempfile.mktemp(suffix=".csv"); pd.DataFrame([dict(id=i, validator="Maya Brooks", verdict="PASS", note="read against the filing") for i in (10, 19, 20)]).to_csv(v, index=False)
q, tot = score(answers(), ("--validated", v)); lines += ["\nReference answers, with the three traps validated by a person:"] + tot; ok &= "20/20." in tot[0].split("Counting")[1]
lines.append("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("score_answers_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
