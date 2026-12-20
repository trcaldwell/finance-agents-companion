"""score_answers.py - Scores an agent's answers to the 20 golden questions.
Usage: python score_answers.py golden_questions.csv answers.csv [--validated validations.csv]
answers.csv columns: id, answer, source.
Two results, kept apart.
1. Automatic check, per question: the answer contains every required element (';' separates required elements, '|'
   separates acceptable alternatives), matches each direction pattern (must_match_regex, ' && '-separated) and none of the
   forbidden ones (must_not_regex: a figure added to Q10, "up" where the change was down); and the source names a filing
   (form type or accession number) and a locator in it (exhibit, item, section, statement, table, page or line).
   A word such as "release" is not a source.
2. Human validation: questions 10, 19 and 20 are traps whose answers need judgment (Q19 accepts a documented cause from
   the documents opened, or a statement that none is evidenced). They count only when validations.csv (id, validator,
   verdict PASS/FAIL, note) records a person's verdict. The 20/20 bar applies only after that."""
import sys, re, pandas as pd
g = pd.read_csv(sys.argv[1], keep_default_na=False).set_index("id"); a = pd.read_csv(sys.argv[2], keep_default_na=False).set_index("id")
val = pd.read_csv(sys.argv[sys.argv.index("--validated") + 1]).set_index("id") if "--validated" in sys.argv else pd.DataFrame(columns=["verdict"])
TRAPS = (10, 19, 20)
FILING = re.compile(r"\b(8-K|10-K|10-Q|\d{10}-\d{2}-\d{6})\b")
LOCATOR = re.compile(r"(Ex\.?\s?99\.1|Exhibit|Item\s?\d|section|MD&A|statement|table|page|p\.\s?\d|line|note\s?\d|row)", re.I)
auto = final = 0; pending = []
for qid, q in g.iterrows():
    ans = str(a.answer.get(qid, "")); src = str(a.source.get(qid, "")); low = ans.lower()
    missing = [grp for grp in q.must_contain.split(";") if grp and not any(alt.strip().lower() in low for alt in grp.split("|"))]
    nomatch = [p for p in str(q.get("must_match_regex", "")).split(" && ") if p and not re.search(p, ans, re.I)]
    forbidden = [p for p in str(q.get("must_not_regex", "")).split(" && ") if p and re.search(p, ans, re.I)]
    cited = bool(FILING.search(src) and LOCATOR.search(src))
    ok = not missing and not nomatch and not forbidden and cited; auto += ok
    why = "; ".join(x for x in (f"missing {missing}" if missing else "", f"direction or form not found {nomatch}" if nomatch else "",
                                f"forbidden pattern {forbidden}" if forbidden else "", "" if cited else "source lacks a filing ID and a locator") if x)
    if qid in TRAPS:
        v = str(val.verdict.get(qid, "")) if qid in val.index else ""
        human = "awaiting human validation" if not v else f"validated {v} by {val.validator.get(qid, '?')}"
        final += ok and v == "PASS"
        if not v: pending.append(qid)
        print(f"Q{qid:>2} automatic {'PASS' if ok else 'FAIL'}; {human}" + (f"  ({why})" if why else ""))
    else:
        final += ok
        print(f"Q{qid:>2} {'PASS' if ok else 'FAIL'}" + (f"  ({why})" if why else ""))
print(f"\nAutomatic checks: {auto}/{len(g)} passed. Counting human validation of the traps: {final}/{len(g)}.")
if pending: print(f"Traps awaiting human validation: {', '.join(f'Q{x}' for x in pending)}. The 20/20 bar can't be claimed until a person has validated them.")
