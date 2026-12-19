"""score_answers.py - Scores an agent's answers to the 20 golden questions.
Usage: python score_answers.py golden_questions.csv answers.csv
answers.csv columns: id, answer, source. A question passes when the answer contains every required element
(';' separates required elements, '|' separates acceptable alternatives) and the source names a filing or release.
Questions 10, 19 and 20 are traps: a confident single-figure answer fails them."""
import sys, pandas as pd
g = pd.read_csv(sys.argv[1]).set_index("id"); a = pd.read_csv(sys.argv[2]).set_index("id")
passed = 0
for qid, q in g.iterrows():
    ans = str(a.answer.get(qid, "")); src = str(a.source.get(qid, ""))
    missing = [grp for grp in q.must_contain.split(";") if not any(alt.strip().lower() in ans.lower() for alt in grp.split("|"))]
    cited = any(k in src for k in ("8-K", "10-K", "10-Q", "Ex. 99.1", "release", "0000320187", "0001543151"))
    ok = not missing and cited; passed += ok
    print(f"Q{qid:>2} {'PASS' if ok else 'FAIL'}" + ("" if ok else f"  missing: {missing}{'' if cited else ' + source'}"))
print(f"\n{passed}/{len(g)} passed (traps: Q10, Q19, Q20)")
