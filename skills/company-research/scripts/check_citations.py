"""check_citations.py - Checks a research brief against facts.csv.
Usage: python check_citations.py brief.md facts.csv
Rules: every sentence with a figure cites at least one fact [F#]; every figure is reproducible from the cited
facts (the value itself, a difference, or a % change, at the precision shown); non-GAAP facts are labelled
non-GAAP; Nike-style fiscal years are labelled fiscal/FY; 'profit'/'earnings' names the measure; a bear case exists."""
import re, sys, itertools, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
brief, facts = open(sys.argv[1], encoding="utf-8").read(), sf.table(sys.argv[2])
F = {r.id: r for r in facts.itertuples()}
FISCAL = {"NKE"}
NUM = re.compile(r"(?<![\w.\[])([-−+]?\$?\d[\d,]*(?:\.\d+)?)\s*(billion|million|percentage points|basis points|percent|%|bp\b)?", re.I)
MEASURES = re.compile(r"GAAP|net income|income from operations|operating income|EPS|EBITDA|free cash flow", re.I)

def num(f):
    try: return float(f.value)
    except: return None

def candidates(ids):
    vals = [(num(F[i]), F[i].unit) for i in ids if i in F and num(F[i]) is not None]
    out = set(abs(v) for v, _ in vals)
    for (a, ua), (b, ub) in itertools.permutations(vals, 2):
        if ua != ub: continue
        out.add(abs(a - b))
        if b: out.add(abs((a - b) / abs(b) * 100))
    return out

def matches(tok, unit, cands):
    t = tok.replace("$", "").replace(",", "").replace("−", "-").lstrip("+-")
    v = float(t); dec = len(t.split(".")[1]) if "." in t else 0
    unit = (unit or "").lower()
    scales = [1]
    if unit == "billion": scales = [1000, 1]          # fact in USD m, or in USD bn
    if unit in ("basis points", "bp"): scales = [0.01, 1]  # bp vs % points, or a fact stated in bp
    for c in cands:
        for s in scales:
            if round(c / s, dec) == v or abs(c / s - v) < 1e-9: return True
    return False

issues = []
sentences = [s.strip() for line in brief.splitlines() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if s.strip()]
for s in sentences:
    if s.startswith("#") or s.lower().startswith("sources:"): continue
    ids = re.findall(r"\[(F\d+)\]", s)
    body = re.sub(r"\[F\d+\]", "", s)
    body = re.sub(r"(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}", "DATE", body)
    figs = []
    for m in NUM.finditer(body):
        tok, unit = m.group(1), m.group(2)
        bare = tok.replace("$", "").replace(",", "")
        if body[m.end(1):m.end(1) + 1] == "-": continue                                  # 10-Q, accession numbers
        prev = body[max(0, m.start() - 2):m.start()]
        if not unit and "$" not in tok and re.fullmatch(r"(19|20)\d\d", bare): continue   # years
        if re.search(r"(Q|FY)$", prev.strip()) or prev.endswith("Q"): continue          # Q3, FY2026
        if not unit and "$" not in tok and "." not in bare and int(float(bare)) < 10: continue  # list numbers
        figs.append((tok, unit))
    if re.search(r"(adjusted ebitda|free cash flow|non-gaap)", s, re.I) and "non-gaap" not in s.lower():
        issues.append(("NON-GAAP UNLABELLED", s))
    if figs and not ids:
        issues.append(("UNCITED", s)); continue
    cands = candidates(ids)
    bad = [f"{t}{(' ' + u) if u else ''}" for t, u in figs if not matches(t, u, cands)]
    if bad: issues.append(("NOT REPRODUCIBLE: " + ", ".join(bad), s))
    if any("non-GAAP" in F[i].gaap for i in ids if i in F) and "non-gaap" not in s.lower() and not re.search(r"(adjusted ebitda|free cash flow)", s, re.I):
        issues.append(("NON-GAAP UNLABELLED", s))
    if any(F[i].ticker in FISCAL for i in ids if i in F) and re.search(r"(?<!FY)(?<!fiscal )\b20(25|26)\b", body, re.I) :
        issues.append(("PERIOD NOT LABELLED FISCAL", s))
    if re.search(r"\b(profit|earnings)\b(?! (release|call|season))", s, re.I) and not MEASURES.search(s):
        issues.append(("MEASURE NOT NAMED", s))
bear = re.search(r"^#+\s*Bear case.*?(?=^#|\Z)", brief, re.I | re.M | re.S)
if not bear or len(re.findall(r"^\s*[-*]\s", bear.group(0), re.M)) < 2:
    issues.append(("BEAR CASE MISSING", "(document)"))
for k, s in issues: print(f"{k}\n    {s[:160]}")
print(f"\n{len(sentences)} sentences checked; {len(issues)} issues")
print("CITATION CHECK PASSED" if not issues else "CITATION CHECK FAILED")
