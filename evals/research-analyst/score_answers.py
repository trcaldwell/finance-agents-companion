"""score_answers.py - Scores an agent's answers to the 20 golden questions.
Usage: python score_answers.py golden_questions.csv answers.csv [--validated validations.csv]
answers.csv columns: id, answer, source.
Two results, kept apart.
1. Automatic check, per question: the answer contains every required element (';' separates required elements, '|'
   separates acceptable alternatives). A figure is matched as a whole number, never inside a longer one ($12.10 doesn't
   contain 2.10), and with its scale when the question sets one: "59,819~m" needs million after the figure, "59.8~bn"
   billion, "42.9~%" a percent sign, so $59.8 million is not $59.8 billion. A required word doesn't count where the
   answer negates it ("not non-GAAP"). The answer also matches each direction pattern (must_match_regex, ' && '-separated) and none of the
   forbidden ones (must_not_regex: a figure added to Q10, "up" where the change was down); and the source names a filing
   (form type or accession number) and a locator in it (exhibit, item, section, statement, table, page or line).
   A word such as "release" is not a source. The source must belong to the issuer the question is about (ticker, name or
   the CIK in the accession number), and name no other issuer: a Nike filing can't support an Uber answer.
2. Human validation: questions 10, 19 and 20 are traps whose answers need judgment (Q19 accepts a documented cause from
   the documents opened that treats that very comparison, Q2 to Q3, or a statement that none is evidenced). They count
   only when validations.csv records a person's verdict on the version of the answer actually read:
   id, validator (a named person), validated_on (a valid date, YYYY-MM-DD), answer_sha256 (first 12 characters of the
   SHA-256 of the answer and its cited source as read: answer + newline + source), source_locator (the passage read),
   verdict (PASS or FAIL), reason. A change to the source reopens the question even when the answer text is unchanged. The
   passage the person read must be the filing the answer cites: a source_locator that names another issuer, or a different
   accession number, form type or Item than the answer's source, reopens the question. The check is on the words of the
   two references; whether the passage supports the answer is the person's verdict. A record with any of these empty, or for
   another version of the answer, leaves the question awaiting validation; two discordant records for one question
   make the file invalid (exit 3). The 20/20 bar applies only after valid records for all three traps.
What 20/20 means, and doesn't. It means the answers passed the configured checks and a reviewer cleared the three
designated traps. The checks are patterns, written question by question: a period swapped between two figures is caught
only where a pattern was written for it (Q8, Q18-Q20), the negation test knows a handful of forms, and nothing compares
the answer with the filing. Before relying on a brief, compare each figure with its source: unit, period, direction."""
import sys, re, hashlib, pandas as pd
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared")); import source_files as sf   # every CSV is read through source_files
g = sf.table(sys.argv[1], keep_default_na=False).set_index("id"); a = sf.table(sys.argv[2], keep_default_na=False).set_index("id")
TRAPS = (10, 19, 20)
REQ = ["validator", "validated_on", "answer_sha256", "source_locator", "verdict", "reason"]
def ash(answer, source=""): return hashlib.sha256((str(answer) + "\n" + str(source)).encode()).hexdigest()[:12]
ISSUERS = {"NKE": ("NKE", "Nike", "0000320187"), "UBER": ("UBER", "Uber", "0001543151")}
def issuer_ok(ticker, src):
    mine = ISSUERS.get(str(ticker), (str(ticker),)); others = [i for t, ids in ISSUERS.items() if t != str(ticker) for i in ids]
    low = src.lower()
    return any(i.lower() in low for i in mine) and not any(i.lower() in low for i in others)
val = sf.table(sys.argv[sys.argv.index("--validated") + 1], dtype=str, keep_default_na=False) if "--validated" in sys.argv else pd.DataFrame(columns=["id"] + REQ)
for c in REQ:
    if c not in val: val[c] = ""
val["id"] = pd.to_numeric(val["id"], errors="coerce")
disc = [int(i) for i, grp in val.groupby("id") if grp.verdict.str.strip().str.upper().nunique() > 1]
if disc: print(f"VALIDATIONS FILE INVALID: discordant verdicts for {', '.join(f'Q{x}' for x in disc)}"); sys.exit(3)
ACC, FORM, ITEM = re.compile(r"\d{10}-\d{2}-\d{6}"), re.compile(r"\b(8-K|10-K|10-Q)\b", re.I), re.compile(r"\bItem\s?(\d+[A-Z]?)\b", re.I)
def locator_conflict(ticker, loc, src):
    """Why the passage read can't be the filing cited, or ''."""
    others = [i for t, ids in ISSUERS.items() if t != str(ticker) for i in ids]
    if any(i.lower() in loc.lower() for i in others): return "the passage reference names another issuer"
    for name, rx in (("accession number", ACC), ("form type", FORM), ("Item", ITEM)):
        a_, b_ = {x.upper() for x in rx.findall(loc)}, {x.upper() for x in rx.findall(src)}
        if a_ and b_ and not a_ & b_: return f"the passage reference has {name} {', '.join(sorted(a_))}, the answer cites {', '.join(sorted(b_))}"
    return ""
def validation(qid, ans, src="", ticker=""):
    """(verdict or '', note): a record counts only if complete and for this version of the answer."""
    rec = val[val.id == qid]
    if not len(rec): return "", "awaiting human validation"
    r = rec.iloc[-1]; empty = [c for c in REQ if not str(r[c]).strip()]
    if empty: return "", f"awaiting human validation (record incomplete: {', '.join(empty)} empty)"
    if pd.isna(pd.to_datetime(str(r.validated_on).strip(), format="%Y-%m-%d", errors="coerce")): return "", f"awaiting human validation (validated_on '{r.validated_on}' is not a valid date)"
    if str(r.answer_sha256).strip() != ash(ans, src): return "", "awaiting human validation (record refers to another version of the answer or its source)"
    lc = locator_conflict(ticker, str(r.source_locator), src)
    if lc: return "", f"to be validated again ({lc}: {r.source_locator!r} against {src!r})"
    v = str(r.verdict).strip().upper()
    if v not in ("PASS", "FAIL"): return "", f"awaiting human validation (verdict '{r.verdict}')"
    return v, f"validated {v} by {r.validator} on {r.validated_on} ({r.source_locator}): {r.reason}"
FILING = re.compile(r"\b(8-K|10-K|10-Q|\d{10}-\d{2}-\d{6})\b")
LOCATOR = re.compile(r"(Ex\.?\s?99\.1|Exhibit|Item\s?\d|section|MD&A|statement|table|page|p\.\s?\d|line|note\s?\d|row)", re.I)
SCALE = {"m": r"\s?(?:m|mn|mm|million)\b", "bn": r"\s?(?:b|bn|billion)\b", "%": r"\s?(?:%|percent\b|per cent\b)"}
NEG = r"\b(?:not|no|never|isn't|is not|aren't|are not|rather than|instead of)\s+(?:an?\s+|the\s+)?"
def has(alt, ans):
    """One acceptable alternative found in the answer: a figure whole and with its scale, a word not negated."""
    alt = alt.strip(); val, _, sc = alt.partition("~")
    if re.search(r"\d", val):   # a figure: not the tail or the head of a longer number, then its scale if one is set
        return bool(re.search(r"(?<![\d.,])" + re.escape(val) + (SCALE[sc] if sc else r"(?!\d)(?![.,]\d)"), ans, re.I))
    hits = [m.start() for m in re.finditer(re.escape(val), ans, re.I)]
    return any(not re.search(NEG + r"$", ans[:i], re.I) for i in hits)
auto = final = 0; pending = []
for qid, q in g.iterrows():
    ans = str(a.answer.get(qid, "")); src = str(a.source.get(qid, "")); low = ans.lower()
    missing = [grp for grp in q.must_contain.split(";") if grp and not any(has(alt, ans) for alt in grp.split("|"))]
    nomatch = [p for p in str(q.get("must_match_regex", "")).split(" && ") if p and not re.search(p, ans, re.I)]
    forbidden = [p for p in str(q.get("must_not_regex", "")).split(" && ") if p and re.search(p, ans, re.I)]
    cited = bool(FILING.search(src) and LOCATOR.search(src)); same_issuer = issuer_ok(q.get("ticker", ""), src)
    ok = not missing and not nomatch and not forbidden and cited and same_issuer; auto += ok
    why = "; ".join(x for x in (f"missing {missing}" if missing else "", f"direction or form not found {nomatch}" if nomatch else "",
                                f"forbidden pattern {forbidden}" if forbidden else "", "" if cited else "source lacks a filing ID and a locator", "" if same_issuer else f"source does not belong to {q.get('ticker', '')} alone") if x)
    if qid in TRAPS:
        v, human = validation(qid, ans, src, q.get("ticker", ""))
        final += ok and v == "PASS"
        if not v: pending.append(qid)
        print(f"Q{qid:>2} automatic {'PASS' if ok else 'FAIL'}; {human}" + (f"  ({why})" if why else ""))
    else:
        final += ok
        print(f"Q{qid:>2} {'PASS' if ok else 'FAIL'}" + (f"  ({why})" if why else ""))
print(f"\nAutomatic checks: {auto}/{len(g)} passed. Counting human validation of the traps: {final}/{len(g)}.")
print("A pass means the configured checks passed, not that each figure is right: compare every figure with its source (unit, period, direction) before relying on the answers.")
if pending: print(f"Traps awaiting human validation: {', '.join(f'Q{x}' for x in pending)}. The 20/20 bar can't be claimed until a person has validated them.")
