"""eval_reconciler.py - Scores a Reconciler run against the answer key, bank line by bank line.
Usage: python eval_reconciler.py <run_dir> <version> [--from 2026-10-01 --to 2026-12-31]
A bank line is scored:
  correct match      - matched to exactly the ledger lines the answer key says it cleared
  wrong match        - matched, but to a different set of ledger lines (a false positive: the dangerous error)
  missed             - left unmatched although the answer key has ledger lines for it (a false negative: extra work)
  correct exception  - left unmatched and the answer key has no ledger line for it in the period (e.g. an unrecorded fee)
Two measures are reported separately:
  ID-based decision accuracy  - (correct match + correct exception) / bank lines: right ledger lines, or rightly left open
  amount-rule violations      - matches whose ledger lines don't sum to the bank amount to the cent (a breach of the
                                charter, whether or not the IDs are right); and the joint measure, ID-correct AND exact."""
import sys, re, json, pandas as pd
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared")); import source_files as sf   # every CSV is read through source_files
RUN, V = sys.argv[1], sys.argv[2]
FROM = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else "2026-10-01"
TO = sys.argv[sys.argv.index("--to") + 1] if "--to" in sys.argv else "2026-12-31"
D = "../../data/harborline" if len(sys.argv) < 6 or "--data" not in sys.argv else sys.argv[sys.argv.index("--data") + 1]
truth = sf.table(f"{D}/ANSWERS/bank_boa_with_refs.csv")
gl = sf.read(f"{D}/gl_2026.csv", dates=False); cash = gl[(gl.account == 1000) & (gl.source != "OPENING")]
bm = sf.table(f"{RUN}/bank_matched_{V}.csv"); lm = sf.table(f"{RUN}/ledger_matched_{V}.csv")
WEB, AMZ = "harborline.com web orders", "Amazon Marketplace"
def truth_lines(ref, bdate):
    ref = str(ref)
    if ref.startswith("DEP-"):
        md = ref[4:8]; d = f"{bdate[:4]}-{md[:2]}-{md[2:]}"
        rc = cash[(cash.source == "CASH_RECEIPT") & (cash.date == d)]
        rc = rc[rc.party == WEB] if ref.endswith("CARD") else rc[~rc.party.isin([WEB, AMZ])]
        return set(rc.line_id)
    if ref.startswith("CHK"):
        n = re.search(r"\d+", ref).group(0)
        if "FY" in ref: return {f"FY25-CHK{n}"}
        return set(cash[cash.description.str.contains(f"Check #{n}", regex=False)].line_id)
    if ref.startswith("FEE-"):
        return set(cash[(cash.source == "BANK") & (cash.description.str.contains("fee", case=False))].pipe(lambda x: x[x.date.str[:7] == bdate[:7]]).line_id) if False else set(cash[cash.doc_ref == ref].line_id)
    refs = ref.split(";")
    return set(cash[cash.doc_ref.isin(refs)].line_id)
lm_by_match = lm.groupby("match").line_id.apply(set).to_dict()
lm_sum = (lm.groupby("match").amount.sum().round(2) if "amount" in lm.columns else pd.Series(dtype=float)).to_dict()
bm_sum = bm.groupby("match").amount.sum().round(2).to_dict()     # a match can hold several bank lines (payroll: wage + fee)
t = truth[(truth.date >= FROM) & (truth.date <= TO)].merge(bm[["bank_txn_id", "match", "rule"]], on="bank_txn_id", how="left")
rows = []
for r in t.itertuples():
    want = truth_lines(r.ref, r.date)
    if any(str(x).startswith("FY25-CHK") for x in want):     # prior-year outstanding check: matched to the prior-year rec item
        got_ids = lm_by_match.get(r.match, set()) if pd.notna(r.match) else set()
        got = {"FY25-CHK" for x in got_ids if int(x) < 0}; want = {"FY25-CHK"}
    else:
        got = lm_by_match.get(r.match, set()) if pd.notna(r.match) else set()
        got = {x for x in got if int(x) > 0} | ({"FY25-CHK"} if any(int(x) < 0 for x in got) else set())
    if got and got == want: res = "correct match"
    elif got: res = "wrong match"
    elif want: res = "missed"
    else: res = "correct exception"
    exact = None if pd.isna(r.match) else (round(abs(lm_sum[r.match] - bm_sum[r.match]), 2) < 0.005 if r.match in lm_sum else not str(r.rule).startswith("within"))
    rows.append(dict(bank_txn_id=r.bank_txn_id, date=r.date, description=r.description, amount=r.amount, result=res, rule=r.rule, n_truth=len(want), n_got=len(got), amount_exact=exact))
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
