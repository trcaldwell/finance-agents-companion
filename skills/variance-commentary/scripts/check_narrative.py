"""check_narrative.py - Verify every figure in the final commentary against its source. Run it last,
after the paragraph for the CFO is written and after any human edit.

Usage: python check_narrative.py 2026-08 commentary_2026-08.csv narrative_2026-08.md cited_figures_2026-08.csv [data_dir]

Checks every number in the narrative paragraph and in the table's driver column:
  - amounts and percentages from the calculation file (variances_<month>.csv) or the tie-out totals:
    exact, or rounded in prose to the nearest $1,000 (or the nearest whole percent);
  - a figure computed from traced figures may be listed with source "calc: <expression>";
  - any other figure (a contract rate, a ledger amount, a computed ratio) must be listed in
    cited_figures_<month>.csv with its source, and the checker confirms that the figure really
    appears in that source: a data file (CSV, Markdown, or PDF under data_dir) or the saved
    evidence output (evidence_<month>.txt).
Ignored: years, day numbers next to month names, account codes, and small counts (31 or less)
written without $ or %.
Then, claim by claim: a clause of the narrative that names one account (or profit) and an amount must give that
account's variance and its direction (over / under). A familiar number attached to the wrong account fails here.
Clauses that name two accounts, or none, are listed for the reviewer, who reads every claim against its source row:
the checker finds unfamiliar numbers and single-account mismatches; it does not prove the commentary right.
Exit code 0 when every figure traces; 1 otherwise, with the untraced figures listed."""
import sys, os, re
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")

month, table, narrative, cited = sys.argv[1:5]
data = sys.argv[5] if len(sys.argv) > 5 else "."
v = sf.table(f"variances_{month}.csv")
c = sf.table(table)
text_parts = [("narrative", open(narrative).read())]
text_parts += [(f"driver {r.account}", str(r.driver)) for r in c.itertuples() if str(r.account) != "OTHER"]

def impact(df):
    return sum(r.variance if r.type == "Revenue" else -r.variance for r in df.itertuples())
listed = v[v.account.isin(pd.to_numeric(c.account, errors="coerce").dropna().astype(int))]
totals = [impact(v), impact(listed), impact(v) - impact(listed)]
amounts = set()
for x in list(v.variance) + list(v.budget) + list(v.actual) + totals:
    amounts.add(round(abs(float(x)), 2))
pcts = set(round(abs(float(p)), 1) for p in v.variance_pct.dropna())
codes = set(int(a) for a in v.account)

def src_text(path):
    p = path if os.path.isabs(path) else (path if os.path.exists(path) else os.path.join(data, path))
    if p.lower().endswith(".pdf"):
        import pdfplumber
        return "".join(pg.extract_text() or "" for pg in pdfplumber.open(p).pages)
    return open(p, encoding="utf-8").read()

def norm(s):
    return s.replace(",", "").replace("$", "")

cited_ok, problems = set(), []
cf = sf.table(cited)
calcs = []
for r in cf.itertuples():
    fig = round(abs(float(r.figure)), 4)
    if str(r.source).startswith("calc:"):
        calcs.append((fig, str(r.source)[5:].strip())); continue
    try:
        body = norm(src_text(str(r.source)))
    except Exception as e:
        problems.append(f"cited figure {r.figure}: source {r.source} not readable ({e})"); continue
    variants = {f"{fig:.2f}", f"{fig:g}", f"{int(fig)}" if fig == int(fig) else f"{fig}"}
    if any(re.search(rf"(?<![\d.]){re.escape(s)}(?![\d])", body) for s in variants):
        cited_ok.add(fig)
    else:
        problems.append(f"cited figure {r.figure} not found in {r.source}")

def traces(x):
    x = round(abs(x), 2)
    return x in amounts or x in cited_ok
for fig, expr in calcs:
    ops = [float(o) for o in re.findall(r"\d+(?:\.\d+)?", expr)]
    if not re.fullmatch(r"[\d.\s+\-*/()]+", expr):
        problems.append(f"calc for {fig}: expression not allowed"); continue
    if abs(abs(eval(expr)) - fig) > 0.005 or not all(traces(o) or o in (100,) for o in ops):
        problems.append(f"calc for {fig}: '{expr}' does not reproduce it from traced figures")
    else:
        cited_ok.add(fig)

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
num_re = re.compile(r"(?P<cur>\$)?(?P<num>[−-]?\d[\d,]*(?:\.\d+)?)(?P<pct>\s?%)?")
for where, txt in text_parts:
    for m in num_re.finditer(txt):
        raw, cur, pct = m.group("num"), m.group("cur"), m.group("pct")
        val = abs(float(norm(raw).replace("−", "-")))
        before = txt[max(0, m.start() - 12):m.start()]
        if not cur and not pct:
            if val == int(val) and (2000 <= val <= 2099 or val <= 31 or int(val) in codes):
                continue
            if re.search(rf"({MONTHS})\s*$", before):
                continue
        if pct:
            ok = round(val, 1) in pcts or any(round(p) == val for p in pcts) or round(val, 4) in cited_ok
        else:
            ok = (round(val, 2) in amounts or round(val, 4) in cited_ok
                  or (val % 1000 == 0 and any(round(a, -3) == val for a in amounts)))
        if not ok:
            problems.append(f"{where}: '{m.group(0).strip()}' does not trace to the calculation file or a cited source")

# Claims: a clause that names exactly one account (or profit) and gives an amount must carry that account's variance
# (exact or to the nearest $1,000) and the right direction. Clauses that name two accounts, or none, are listed for
# the reviewer: the checker can find an unfamiliar number; it cannot read every claim.
coa = sf.read(os.path.join(data, "chart_of_accounts.csv"), dates=False) if os.path.exists(os.path.join(data, "chart_of_accounts.csv")) else None
KEYS = {}
for r in v.itertuples():
    n = r.account_name.lower()
    KEYS[int(r.account)] = [n.split(" - ", 1)[1]] if " - " in n else (["cost of goods", "cogs"] if n.startswith("cost of goods") else [n.split()[0].rstrip("&,")])
UNDER = r"\b(under|below|short|lower|less|fell|down)\b"; OVER = r"\b(over|above|higher|more|exceeded|up)\b"
total_imp = impact(v)
claims, unread = 0, []
for clause in re.split(r"(?<=[.;])\s+", open(narrative).read()):
    low = clause.lower(); amts = [abs(float(norm(m))) for m in re.findall(r"\$([\d,]+(?:\.\d+)?)", clause)]
    hits = [a for a, ks in KEYS.items() if any(re.search(rf"\b{re.escape(k)}\b", low) for k in ks)]
    is_profit = re.search(r"\bprofit\b", low) is not None
    if not amts:
        if len(hits) + int(is_profit) >= 2: unread.append(clause.strip())
        continue
    if len(hits) + int(is_profit) != 1: unread.append(clause.strip()); continue
    claims += 1
    if is_profit: var, below = total_imp, total_imp < 0
    else:
        row = v[v.account == hits[0]].iloc[0]; var = row.variance; below = var < 0
    a = amts[0]
    if not (round(abs(var), 2) == round(a, 2) or round(abs(var), -3) == a):
        problems.append(f"claim: '{clause.strip()[:90]}' gives ${a:,.0f}, but {'profit' if is_profit else hits[0]} varies by {var:,.2f}")
    said_under, said_over = re.search(UNDER, low), re.search(OVER, low)
    if (below and said_over and not said_under) or (not below and said_under and not said_over):
        problems.append(f"claim: '{clause.strip()[:90]}' gives the wrong direction ({'below' if below else 'above'} budget)")

print(f"Figures checked in narrative and {len(text_parts) - 1} driver texts; {len(cf)} cited figures listed.")
print(f"Single-account claims checked for amount and direction: {claims}. Clauses for the reviewer to read against the source: {len(unread)}")
for u in unread: print(f"  - {u[:120]}")
print("NARRATIVE CHECK PASSED" if not problems else "NARRATIVE CHECK FAILED\n- " + "\n- ".join(problems))
sys.exit(0 if not problems else 1)
