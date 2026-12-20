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
   the documents opened that treats that very comparison, Q2 to Q3, or a statement that none is evidenced). They count
   only when validations.csv records a person's verdict on the version of the answer actually read:
   id, validator (a named person), validated_on (date), answer_sha256 (first 12 characters of the SHA-256 of the answer
   text read), source_locator (the passage read), verdict (PASS or FAIL), reason. A record with any of these empty, or for
   another version of the answer, leaves the question awaiting validation; two discordant records for one question
   make the file invalid (exit 3). The 20/20 bar applies only after valid records for all three traps."""
import sys, re, hashlib, pandas as pd
g = pd.read_csv(sys.argv[1], keep_default_na=False).set_index("id"); a = pd.read_csv(sys.argv[2], keep_default_na=False).set_index("id")
TRAPS = (10, 19, 20)
REQ = ["validator", "validated_on", "answer_sha256", "source_locator", "verdict", "reason"]
def ash(text): return hashlib.sha256(str(text).encode()).hexdigest()[:12]
val = pd.read_csv(sys.argv[sys.argv.index("--validated") + 1], dtype=str, keep_default_na=False) if "--validated" in sys.argv else pd.DataFrame(columns=["id"] + REQ)
for c in REQ:
    if c not in val: val[c] = ""
val["id"] = pd.to_numeric(val["id"], errors="coerce")
disc = [int(i) for i, grp in val.groupby("id") if grp.verdict.str.strip().str.upper().nunique() > 1]
if disc: print(f"VALIDATIONS FILE INVALID: discordant verdicts for {', '.join(f'Q{x}' for x in disc)}"); sys.exit(3)
def validation(qid, ans):
    """(verdict or '', note): a record counts only if complete and for this version of the answer."""
    rec = val[val.id == qid]
    if not len(rec): return "", "awaiting human validation"
    r = rec.iloc[-1]; empty = [c for c in REQ if not str(r[c]).strip()]
    if empty: return "", f"awaiting human validation (record incomplete: {', '.join(empty)} empty)"
    if str(r.answer_sha256).strip() != ash(ans): return "", "awaiting human validation (record refers to another version of the answer)"
    v = str(r.verdict).strip().upper()
    if v not in ("PASS", "FAIL"): return "", f"awaiting human validation (verdict '{r.verdict}')"
    return v, f"validated {v} by {r.validator} on {r.validated_on} ({r.source_locator}): {r.reason}"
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
        v, human = validation(qid, ans)
        final += ok and v == "PASS"
        if not v: pending.append(qid)
        print(f"Q{qid:>2} automatic {'PASS' if ok else 'FAIL'}; {human}" + (f"  ({why})" if why else ""))
    else:
        final += ok
        print(f"Q{qid:>2} {'PASS' if ok else 'FAIL'}" + (f"  ({why})" if why else ""))
print(f"\nAutomatic checks: {auto}/{len(g)} passed. Counting human validation of the traps: {final}/{len(g)}.")
if pending: print(f"Traps awaiting human validation: {', '.join(f'Q{x}' for x in pending)}. The 20/20 bar can't be claimed until a person has validated them.")
