"""eval_reconciler.py - Scores a Reconciler run against the answer key, bank line by bank line.
Usage: python eval_reconciler.py <run_dir> <version> [--from 2026-10-01 --to 2026-12-31] [--data path/to/harborline]
Reads <run_dir>/bank_matched_<version>.csv and ledger_matched_<version>.csv, and from the data folder gl_2026.csv,
bank_boa_operating_2026.csv, bank_rec_2025-12_outstanding.csv and the key ANSWERS/bank_boa_with_refs.csv (the key stays
out of the agent's workspace). Needs source_files.py beside it or in skills/_shared. Writes eval_<version>_<from>_<to>.*
in the current folder.
Before any score, the output is checked, and a run that fails is not scored (exit 3, "RUN NOT SCORED", with the reasons):
every bank line of the period appears exactly once (an open item with an empty match; a line left out documents no
decision); every ID is on the statement; each submitted ledger line appears once and is a real cash-account line or a prior-year
outstanding item; every match used has ledger lines and every ledger match a bank line; and an amount the output states
equals its source. Amounts are then taken from the statement and the ledger, never from the agent's files. A prior-year
check is matched to its own outstanding item, not to any of them.
A bank line is scored:
  correct match      - matched to exactly the ledger lines the answer key says it cleared
  wrong match        - matched, but to a different set of ledger lines (a false positive: the dangerous error)
  missed             - left unmatched although the answer key has ledger lines for it (a false negative: extra work)
  correct exception  - left unmatched and the answer key has no ledger line for it in the period (e.g. an unrecorded fee)
Two measures are reported separately:
  ID-based decision accuracy  - (correct match + correct exception) / bank lines: right ledger lines, or rightly left open
  amount-rule violations      - matches whose ledger lines don't sum to the bank amount to the cent (a breach of the
                                charter, whether or not the IDs are right); and the joint measure, ID-correct AND exact."""
import sys, os, re, json, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
def opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) else default
args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and not sys.argv[i - 1].startswith("--")]
if len(args) < 2: print(__doc__.split("\n")[1]); sys.exit(2)
RUN, V = args[0], args[1]
FROM, TO = opt("--from", "2026-10-01"), opt("--to", "2026-12-31")
D = opt("--data", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../data/harborline"))
def stop(problems):
    print(f"RUN NOT SCORED ({V}, {FROM} to {TO}): the output can't be scored as it is, and a score would overstate what was checked:\n- " + "\n- ".join(problems)); sys.exit(3)
for x in (FROM, TO):
    if not sf._date(x): stop([f"--from and --to must be dates written YYYY-MM-DD; got '{x}'"])
try:
    truth = sf.table(f"{D}/ANSWERS/bank_boa_with_refs.csv", text=("bank_txn_id", "ref"))
    stmt = sf.read(f"{D}/bank_boa_operating_2026.csv", dates=False); gl = sf.read(f"{D}/gl_2026.csv", dates=False); prior = sf.read(f"{D}/bank_rec_2025-12_outstanding.csv", dates=False)
    bm = sf.table(f"{RUN}/bank_matched_{V}.csv", text=("bank_txn_id", "match", "rule")); lm = sf.table(f"{RUN}/ledger_matched_{V}.csv", text=("line_id", "match"))
except sf.SourceError as e: stop([str(e)])
cash = gl[(gl.account == 1000) & (gl.source != "OPENING")]
problems = [f"{f}: required column {c} missing" for f, d, cols in ((f"bank_matched_{V}.csv", bm, ("bank_txn_id", "match", "rule")), (f"ledger_matched_{V}.csv", lm, ("line_id", "match"))) for c in cols if c not in d]
if problems: stop(problems)
for name, frame, cols in (("statement",stmt,["date","amount","description","bank_txn_id"]),("key",truth,["date","amount","ref","bank_txn_id"])):
    if set(cols)-set(frame): stop([name+" missing "+str(sorted(set(cols)-set(frame)))])
    frame["bank_txn_id"]=frame.bank_txn_id.fillna("").astype(str).str.strip()
    if frame.bank_txn_id.eq("").any() or frame.bank_txn_id.duplicated().any(): stop([name+": blank or duplicate bank ID"])
    if not all(sf._date(str(d)) for d in frame.date): stop([name+": invalid date"])
    frame["amount"]=pd.to_numeric(frame.amount,errors="coerce")
    if not (frame.amount.abs()<float("inf")).all(): stop([name+": invalid amount"])
if FROM>TO: stop(["reversed date interval"])
# 1. every bank line of the period exactly once: a line left out of the output records no decision, and is not an exception
bm["bank_txn_id"] = bm.bank_txn_id.str.strip(); bm["match"] = bm.match.str.strip(); lm["line_id"] = lm.line_id.str.strip(); lm["match"] = lm.match.str.strip()
twice = sorted(set(bm.bank_txn_id[bm.bank_txn_id.duplicated()]))
if twice: problems.append(f"bank_matched_{V}.csv: bank lines listed more than once: {twice[:8]}")
known = set(stmt.bank_txn_id); unknown = sorted(set(bm.bank_txn_id) - known)
if unknown: problems.append(f"bank_matched_{V}.csv: IDs not on the bank statement: {unknown[:8]}")
period = stmt[(stmt.date >= FROM) & (stmt.date <= TO)]
if period.empty: stop(["no statement entries for the requested period"])
key_rows=truth[(truth.date>=FROM)&(truth.date<=TO)]
if set(period.bank_txn_id)!=set(key_rows.bank_txn_id): stop(["key and statement IDs differ in this period"])
joined=period.merge(key_rows[["bank_txn_id","date","amount","ref"]],on="bank_txn_id",validate="one_to_one",suffixes=("","_key"))
invalid=joined[(joined.date!=joined.date_key)|((joined.amount-joined.amount_key).abs()>1e-8)]
if len(invalid): stop([f"key date or amount differs from statement: {list(invalid.bank_txn_id[:6])}"])
absent = sorted(set(period.bank_txn_id) - set(bm.bank_txn_id))
if absent: problems.append(f"bank_matched_{V}.csv: {len(absent)} bank lines of the period are not in the output at all, e.g. {absent[:6]}: an open item is listed with an empty match, never left out")
# 2. each supplied ledger line once, each a real line of the cash account (or one of the prior-year outstanding items, -1 to -N)
ltwice = sorted(set(lm.line_id[lm.line_id.duplicated()]))
if ltwice: problems.append(f"ledger_matched_{V}.csv: ledger lines listed more than once: {ltwice[:8]}")
src_amt = {str(r.line_id): round(r.debit - r.credit, 2) for r in cash.itertuples()}
src_amt.update({str(-(k + 1)): round(float(a), 2) for k, a in enumerate(prior.amount)})
bad_line = sorted(set(lm.line_id) - set(src_amt))
if bad_line: problems.append(f"ledger_matched_{V}.csv: line IDs that are neither a cash-account line of the ledger nor a prior-year outstanding item: {bad_line[:8]}")
# 3. every group used by a bank line of the period has ledger lines, and every ledger group has a bank line
groups_b = set(bm.match[bm.match != ""]); groups_l = set(lm.match[lm.match != ""])
used = set(bm[bm.bank_txn_id.isin(period.bank_txn_id) & (bm.match != "")].match)
orphan_b = sorted(used - groups_l, key=str)
if orphan_b: problems.append(f"bank_matched_{V}.csv: matches with no ledger line: {orphan_b[:8]}")
orphan_l = sorted(groups_l - groups_b, key=str)
if orphan_l: problems.append(f"ledger_matched_{V}.csv: matches with no bank line: {orphan_l[:8]}")
# 4. the amounts are the sources', never the output's: an amount the output states must equal its source
stmt_amt = dict(zip(stmt.bank_txn_id, stmt.amount.round(2)))
if "amount" in bm:
    off = [i for i, a in zip(bm.bank_txn_id, bm.amount) if i in stmt_amt and (sf._num(str(a).strip()) is None or round(float(a), 2) != stmt_amt[i])]
    if off: problems.append(f"bank_matched_{V}.csv: amounts that differ from the bank statement for {off[:6]}")
if "amount" in lm:
    off = [i for i, a in zip(lm.line_id, lm.amount) if i in src_amt and (sf._num(str(a).strip()) is None or round(float(a), 2) != src_amt[i])]
    if off: problems.append(f"ledger_matched_{V}.csv: amounts that differ from the ledger for lines {off[:6]}")
if problems: stop(problems)
WEB, AMZ = "harborline.com web orders", "Amazon Marketplace"
PRIOR = {re.search(r"\d+", d).group(0): str(-(k + 1)) for k, d in enumerate(prior.description)}   # check number -> its prior-year item
def truth_lines(ref, bdate):
    ref = str(ref)
    if ref.startswith("DEP-"):
        md = ref[4:8]; d = f"{bdate[:4]}-{md[:2]}-{md[2:]}"
        rc = cash[(cash.source == "CASH_RECEIPT") & (cash.date == d)]
        rc = rc[rc.party == WEB] if ref.endswith("CARD") else rc[~rc.party.isin([WEB, AMZ])]
        return {str(x) for x in rc.line_id}
    if ref.startswith("CHK"):
        n = re.search(r"\d+", ref).group(0)
        if "FY" in ref: return {PRIOR[n]} if n in PRIOR else {f"prior-year check {n} not in the outstanding list"}
        return {str(x) for x in cash[cash.description.str.contains(f"Check #{n}", regex=False)].line_id}
    if ref.startswith("FEE-"): return {str(x) for x in cash[cash.doc_ref == ref].line_id}
    return {str(x) for x in cash[cash.doc_ref.isin(ref.split(";"))].line_id}
lm_by_match = lm.groupby("match").line_id.apply(set).to_dict()
lm_sum = {m: round(sum(src_amt[i] for i in ids), 2) for m, ids in lm_by_match.items()}                       # from the ledger
bm_sum = bm.assign(a=bm.bank_txn_id.map(stmt_amt)).groupby("match").a.sum().round(2).to_dict()              # from the statement; a match can hold several bank lines
t = joined.merge(bm[["bank_txn_id", "match", "rule"]], on="bank_txn_id", how="left")
rows = []
for r in t.itertuples():
    want = truth_lines(r.ref, r.date)
    got = lm_by_match.get(r.match, set()) if r.match else set()
    if got and got == want: res = "correct match"
    elif got: res = "wrong match"
    elif want: res = "missed"
    else: res = "correct exception"
    exact = None if not r.match else abs(lm_sum[r.match] - bm_sum[r.match]) < 0.005
    rows.append(dict(bank_txn_id=r.bank_txn_id, date=r.date, description=r.description, amount=float(r.amount), result=res, rule=r.rule if r.match else float("nan"), n_truth=len(want), n_got=len(got), amount_exact=exact))
out = pd.DataFrame(rows); out.to_csv(f"eval_{V}_{FROM[:7]}_{TO[:7]}.csv", index=False)
c = out.result.value_counts().to_dict(); n = len(out)
m = dict(version=V, period=f"{FROM} to {TO}", bank_lines=n, **{k: int(c.get(k, 0)) for k in ["correct match", "wrong match", "missed", "correct exception"]})
m["accuracy_pct"] = round((m["correct match"] + m["correct exception"]) / n * 100, 1)   # ID-based decision accuracy
m["amount_rule_violations"] = int((out.amount_exact == False).sum())
m["id_and_amount_correct"] = int(((out.result == "correct match") & (out.amount_exact == True)).sum() + m["correct exception"])
m["id_and_amount_accuracy_pct"] = round(m["id_and_amount_correct"] / n * 100, 1)
m["matches_proposed"] = m["correct match"] + m["wrong match"]
# precision = correct matches / matches proposed; its complement is the share of proposed matches that are wrong
m["precision_pct"] = round(m["correct match"] / m["matches_proposed"] * 100, 2) if m["matches_proposed"] else "not assessed"
m["wrong_matches_pct_of_proposed"] = round(m["wrong match"] / m["matches_proposed"] * 100, 2) if m["matches_proposed"] else "not assessed"
m["exception_rate_pct"] = round((m["missed"] + m["correct exception"]) / n * 100, 1)
m["wrong_match_amount"] = round(float(out[out.result == "wrong match"].amount.abs().sum()), 2)
print(json.dumps(m, indent=1)); json.dump(m, open(f"eval_{V}_{FROM[:7]}_{TO[:7]}.json", "w"), indent=1)
