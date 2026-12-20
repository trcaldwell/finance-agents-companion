"""fx_check.py - Reconcile the GBP account in pounds and test every booked FX rate.
Usage: python fx_check.py <data_dir> [tolerance_pct=2] [--out DIR] [--month 2026-12] [--opening-gbp 186420.00]
--month M is the cut-off: only ledger and statement lines dated on or before the end of M are read, before any matching,
so later months can never change M's output. Rate anomalies are then split in two sets: those dated in M ("new this
month") and those dated earlier ("open from an earlier month", with their date of origin); the job cannot know whether
an earlier one was resolved outside the ledger, so it is shown, once, until it is. Without --month the whole year is
read: that is the retrospective reconstruction, kept separate from the month-end job.
1. In GBP, three tests on account 1020 against the Barclays statement:
   a. net movement by month (a summary only: two errors that offset each other in a month pass it);
   b. closing balance by month: opening balance in pounds plus the ledger's GBP movements, against the statement; and
      the statement's own arithmetic, line by line (each balance = previous balance + amount; the first break is named
      and the account is not reconciled), so a middle balance can't change while the closing balance stays put.
      The opening must come from outside the statement: --opening-gbp, the closing of the prior signed reconciliation.
      Without it the opening is taken from the statement itself (first balance less first movement) and the result says
      so: movements and continuity are verified, the opening is ASSUMED, and a shift applied to every statement balance
      would pass. That needs an external confirmation before sign-off;
   c. line by line: each ledger line matched to one statement line, same amount in pence, dates within 5 days. A ledger
      line with more than one such candidate is matched on its reference when the statement description carries it;
      otherwise the money matches but the identity of the movement does not, and the line is listed in gbp_ambiguous.csv
      for review.
2. Rates, on every ledger line of the account: the booked rate must be a finite positive number, the month must have a
   published average (fx_rates_2026.json), and the USD amount must equal pounds x booked rate (to the cent). Each failure
   is an exception, never a silent exclusion: a missing rate is "rate missing or invalid: FX not verified". Then the
   deviation from the average is tested unrounded; only the display is rounded. Exceptions carry the USD effect when it
   can be computed. The average is a benchmark for a diagnostic estimate, not the rate of the payment: the correction
   needs the rate on the bank confirmation (fx_policy.md). Data-quality exceptions propose no correction.
Remeasurements (an entry that corrects the dollar carrying amount of an earlier line and moves no pounds) are recognized
only with zero pounds, source CLOSE_ADJ or FX_REMEASURE and "remeasures line N" in the description; they are never matched
to a bank line, and they mark the exception they correct as resolved (column resolution) only for its exact effect.
With --out: fx_rate_exceptions.csv (one row per ledger line, with kind and scope), gbp_monthly.csv, gbp_unmatched.csv,
gbp_ambiguous.csv and fx_check_status.json. Exit 0 when the check ran, whatever it found; 2 when an input is missing."""
import sys, os, json, math, re
import pandas as pd
args = sys.argv[1:]
def opt(k): return args[args.index(k) + 1] if k in args else None
OUT, MONTH, OPEN_GBP = opt("--out"), opt("--month"), opt("--opening-gbp")
pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--out", "--month", "--opening-gbp"))]
DATA = pos[0]; TOL = float(pos[1]) if len(pos) > 1 else 2.0
try:
    gl = pd.read_csv(os.path.join(DATA, "gl_2026.csv"))
    bk = pd.read_csv(os.path.join(DATA, "bank_barclays_gbp_2026.csv"))
    rates = {int(k): v for k, v in json.load(open(os.path.join(DATA, "fx_rates_2026.json")))["gbpusd_monthly_avg"].items()}
except Exception as e:
    print(f"FX CHECK NOT RUN: input missing or unreadable ({e})"); sys.exit(2)
CUT = (pd.Period(MONTH) .end_time.strftime("%Y-%m-%d")) if MONTH else "9999-12-31"
LAST = int(MONTH[5:7]) if MONTH else 12

bk = bk.sort_values(["date", "bank_txn_id"], kind="stable").reset_index(drop=True)
bk["pence"] = bk.amount_gbp.mul(100).round().astype("int64"); bk["month"] = bk.date.str[5:7].astype(int)
stmt_opening_p = int(round((bk.balance_gbp.iloc[0] - bk.amount_gbp.iloc[0]) * 100))   # from the statement itself
# the statement's own arithmetic, line by line: each balance = previous balance + amount (first break reported)
_bal = bk.balance_gbp.mul(100).round().astype("int64").values; _amt = bk.pence.values
BREAK = next((bk.iloc[i].bank_txn_id for i in range(1, len(bk)) if _bal[i] != _bal[i - 1] + _amt[i] and bk.iloc[i].date <= CUT), None)
opening_p = int(round(float(OPEN_GBP) * 100)) if OPEN_GBP else stmt_opening_p
OPENING = "independent (--opening-gbp)" if OPEN_GBP else "ASSUMED from the statement (no independent opening supplied)"
g_all = gl[(gl.account == 1020) & (gl.source != "OPENING")].copy()
g = g_all[g_all.date <= CUT].copy(); bk = bk[bk.date <= CUT].copy()           # the cut-off, before any matching
# remeasurements: entries that correct the dollar carrying amount of an earlier GBP line and move no pounds. They are recognized
# only with zero pounds, an allowed source (CLOSE_ADJ proposed by the close, FX_REMEASURE posted) and the line they correct named
# in the description ("remeasures line N"). They never look for a bank line; any other line without pounds or rate stays an exception.
REM_SOURCES = {"CLOSE_ADJ": "proposed, pending approval", "FX_REMEASURE": "posted"}
g["link"] = g.description.astype(str).str.extract(r"remeasures line (\d+)", expand=False)
rem_mask = (pd.to_numeric(g.amount_local, errors="coerce").fillna(0).round(2) == 0) & g.source.isin(list(REM_SOURCES)) & g.link.notna()
rem = g[rem_mask].copy(); g = g[~rem_mask].copy()
g["pence"] = g.apply(lambda r: r.amount_local if r.debit > 0 else -r.amount_local, axis=1).mul(100).round().astype("int64")
g["month"] = g.date.str[5:7].astype(int)

# 1a-b. net movement and closing balance by month, in pounds
rows = []
for m in range(1, LAST + 1):
    lm, bm = int(g[g.month == m].pence.sum()), int(bk[bk.month == m].pence.sum())
    led_close = opening_p + int(g[g.month <= m].pence.sum())
    st = bk[bk.month <= m]
    st_close = int(round(st.balance_gbp.iloc[-1] * 100)) if len(st) else stmt_opening_p
    rows.append(dict(month=m, ledger_movement_gbp=lm / 100, bank_movement_gbp=bm / 100, movement_difference=(lm - bm) / 100,
                     ledger_closing_gbp=led_close / 100, statement_closing_gbp=st_close / 100, closing_difference=(led_close - st_close) / 100))
monthly = pd.DataFrame(rows)

# 1c. line by line; several candidates of the same amount are told apart by reference, or held for review
b_open = bk.copy(); b_open["used"] = False; unmatched, ambiguous = [], []
for r in g.sort_values(["date", "line_id"]).itertuples():
    c = b_open[(~b_open.used) & (b_open.pence == r.pence) & ((pd.to_datetime(b_open.date) - pd.Timestamp(r.date)).abs().dt.days <= 5)]
    if len(c) > 1:
        ref = str(r.doc_ref) if pd.notna(r.doc_ref) else ""
        byref = c[c.description.str.contains(re.escape(ref), na=False)] if ref else c.iloc[0:0]
        if len(byref) == 1: c = byref
        else: ambiguous.append(dict(date=r.date, line_id=r.line_id, ref=r.doc_ref, amount_gbp=r.pence / 100, candidates=";".join(c.bank_txn_id)))
    if len(c): b_open.loc[c.index[0], "used"] = True
    else: unmatched.append(dict(side="ledger", date=r.date, ref=r.doc_ref, description=r.description, amount_gbp=r.pence / 100))
for r in b_open[~b_open.used].itertuples():
    unmatched.append(dict(side="bank", date=r.date, ref=r.bank_txn_id, description=r.description, amount_gbp=r.pence / 100))
unmatched = pd.DataFrame(unmatched, columns=["side", "date", "ref", "description", "amount_gbp"])
ambiguous = pd.DataFrame(ambiguous, columns=["date", "line_id", "ref", "amount_gbp", "candidates"])

print(f"GBP account, in pounds (ledger vs statement), through {CUT if MONTH else 'year end'}; opening {OPENING}; statement running balance: {'broken at ' + BREAK if BREAK else 'consistent line by line'}:")
print(monthly.to_string(index=False))
print(f"Line by line: {len(unmatched)} unmatched lines; {len(ambiguous)} matched on amount only, identity to review")
if len(unmatched): print(unmatched.to_string(index=False))

# 2. booked rates: data quality first, then the benchmark test
def valid(x):
    try: f = float(x); return math.isfinite(f) and f > 0
    except (TypeError, ValueError): return False
g["published"] = g.month.map(rates)
g["rate_ok"] = g.fx_rate.map(valid); g["bench_ok"] = g.published.map(valid)
g["usd"] = g.debit.where(g.debit > 0, g.credit)
g["usd_ok"] = [ok and abs(round(a * float(f), 2) - u) <= 0.005 for ok, a, f, u in zip(g.rate_ok, g.amount_local, g.fx_rate.where(g.rate_ok, 0), g.usd)]
g["deviation_pct_raw"] = [(float(f) - p) / p * 100 if ok and b else float("nan") for ok, b, f, p in zip(g.rate_ok, g.bench_ok, g.fx_rate, g.published)]
def kind(r):
    if not r.rate_ok: return "data", "rate missing or invalid: FX not verified"
    if not r.usd_ok: return "data", f"USD amount {r.usd:,.2f} is not pounds x booked rate ({r.amount_local * float(r.fx_rate):,.2f}): FX not verified"
    if not r.bench_ok: return "benchmark", "no benchmark for the month"
    if round(abs(r.deviation_pct_raw), 9) > TOL: return "rate", f"booked rate more than {TOL}% from the month's average"
    return None, None
k = [kind(r) for r in g.itertuples()]; g["kind"] = [a for a, b in k]; g["reason"] = [b for a, b in k]
ex = g[g.kind.notna()].copy()
ex["deviation_pct"] = ex.deviation_pct_raw.round(3)
ex["usd_effect"] = [round(a * (float(f) - p), 2) if kd == "rate" else None for kd, a, f, p in zip(ex.kind, ex.amount_local, ex.fx_rate, ex.published)]
ex["resolution"] = ""
for r in rem.itertuples():   # a remeasurement resolves the exception it names only for the exact effect, in the right direction
    hit = ex[(ex.line_id == int(r.link)) & (ex.kind == "rate")]
    eff = r.debit - r.credit
    orig = g[g.line_id == int(r.link)]
    want = (hit.usd_effect.iloc[0] if (len(orig) and orig.credit.iloc[0] > 0) else -hit.usd_effect.iloc[0]) if len(hit) else None   # a payment booked too high was credited too much: debit it back
    if len(hit) and abs(eff - want) <= 0.005:
        ex.loc[hit.index, "resolution"] = f"corrected by {r.je_id} ({REM_SOURCES[r.source]}): {eff:+,.2f} on the dollar carrying amount, pounds unchanged"
    else:
        ex = pd.concat([ex, pd.DataFrame([dict(line_id=r.line_id, je_id=r.je_id, date=r.date, entity=r.entity, party=r.party, doc_ref=r.doc_ref, currency=r.currency,
                         amount_local=0.0, fx_rate=r.fx_rate, published=None, deviation_pct=None, usd_effect=None, kind="data",
                         reason=f"remeasurement of line {r.link} does not match an open rate exception of that amount: FX not verified", resolution="")])], ignore_index=True)
ex["scope"] = ["new this month" if (MONTH and d[:7] == MONTH) else ("open from an earlier month" if MONTH else "year") for d in ex.date]
ex["origin_date"] = ex.date
ex = ex[["line_id", "je_id", "date", "entity", "party", "doc_ref", "currency", "amount_local", "fx_rate", "published", "deviation_pct", "usd_effect",
         "kind", "reason", "scope", "origin_date", "resolution"]]
print(f"\nRate exceptions (rate, benchmark or data quality): {len(ex)}")
if len(ex): print(ex.to_string(index=False))

if OUT:
    os.makedirs(OUT, exist_ok=True)
    ex.to_csv(os.path.join(OUT, "fx_rate_exceptions.csv"), index=False)
    monthly.to_csv(os.path.join(OUT, "gbp_monthly.csv"), index=False)
    unmatched.to_csv(os.path.join(OUT, "gbp_unmatched.csv"), index=False)
    ambiguous.to_csv(os.path.join(OUT, "gbp_ambiguous.csv"), index=False)
    mrow = monthly[monthly.month == LAST].iloc[0]
    json.dump(dict(month=MONTH, cutoff=CUT if MONTH else None, tolerance_pct=TOL, rate_exceptions=int((ex.kind == "rate").sum()),
                   benchmark_exceptions=int((ex.kind == "benchmark").sum()), data_exceptions=int((ex.kind == "data").sum()),
                   new_this_month=int((ex.scope == "new this month").sum()), open_from_earlier=int((ex.scope == "open from an earlier month").sum()),
                   fx_verified=bool(not ex.kind.isin(["data", "benchmark"]).any()), remeasurements=len(rem),
                   rate_exceptions_resolved=int(((ex.kind == "rate") & (ex.resolution != "")).sum()),
                   gbp_unmatched_lines=len(unmatched), gbp_ambiguous_lines=len(ambiguous), opening=OPENING, opening_independent=bool(OPEN_GBP),
                   gbp_closing_difference=float(mrow.closing_difference), gbp_movement_difference=float(mrow.movement_difference),
                   statement_continuity=("broken at " + BREAK) if BREAK else "line by line",
                   gbp_reconciled=bool(len(unmatched) == 0 and mrow.closing_difference == 0 and not BREAK)),
              open(os.path.join(OUT, "fx_check_status.json"), "w"), indent=1)
