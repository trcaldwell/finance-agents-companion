"""fx_check.py - Reconcile the GBP account in pounds and test every booked FX rate.
Usage: python fx_check.py <data_dir> [tolerance_pct=2] [--out DIR] [--month 2026-12] [--opening-gbp 186420.00]
       [--evidence-through 2027-01-08]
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
Two dates, kept apart. --month cuts the transactions: ledger and statement lines. --evidence-through cuts the evidence about
them: a bank confirmation (fx_confirmations.csv) counts if it is dated on or after the line it confirms and on or before
that day. The default is the month end; the month-end job passes the day it runs, the close its review day, so a
confirmation of January 6 serves a review of January 8 and a later one is listed as not counted, never applied. A
confirmation dated before its payment, incomplete, or naming no GBP cash line holds the line; so do two confirmations of
one line at different rates, in whatever order they are written, unless one names the other in its supersedes column
(with confirmation_id) and is not dated before it: a chain leaves its last link, while a record that supersedes itself,
an ID that isn't a usable confirmation of the line, or a cycle holds the line and names the IDs. The export is
read first: a file of zero bytes, of blanks only, unparsable, or without its required columns is reported as such and
nothing in it is used (an export that can't be read is not evidence that there are no confirmations). Then each record
must name a GBP bank movement: one that doesn't is reported on its own and keeps the review open, whatever its date. For
a linked movement, a record dated after the evidence day is outside the run even if incomplete: listed, not applied.
IDs are text and are compared exactly ('00057' is not '57'; 'NA' is an ID); any text is an ID except the form "row N",
which is refused as an ID because it is how a record without one is located. The confirmation applied is recorded by its
confirmation_id; one with no ID is recorded as "row N", which says where it sits in this export and is never accepted in
supersedes: to replace a confirmation, both records need permanent IDs (columns confirmation_id, confirmations_excluded). A usable confirmation is compared with the booked dollars even when
the rate passes the 2% screen: the screen flags unusual rates, the confirmation documents the payment.
Remeasurements (an entry that corrects the dollar carrying amount of an earlier line and moves no pounds) are recognized
only with source CLOSE_ADJ or FX_REMEASURE and "remeasures line N at rate R" in the description; they are never matched
to a bank line. A journal counts only whole: both legs with pounds explicitly zero, the same entity, currency and date, one
7100 counter-line for the same dollars. The stated rate must explain the dollars: the correction required at that rate is
booked dollars less pounds x R, and the journals of a line must add up to it; with a confirmation on file R must be the
bank's rate, without one the line is reconciled arithmetically and the missing confirmation is reported (rate_evidence).
A CLOSE_ADJ proposal already in the ledger read is accepted only for the whole residual: any other amount means the
balances include a correction this check can't account for, and the line is held.
With --out: fx_rate_exceptions.csv (one row per ledger line, with kind and scope), gbp_monthly.csv, gbp_unmatched.csv,
gbp_ambiguous.csv and fx_check_status.json. Exit 0 when the check ran, whatever it found; 2 when an input is missing."""
import sys, os, json, math, re
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
args = sys.argv[1:]
def opt(k): return args[args.index(k) + 1] if k in args else None
OUT, MONTH, OPEN_GBP, EVID = opt("--out"), opt("--month"), opt("--opening-gbp"), opt("--evidence-through")
pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--out", "--month", "--opening-gbp", "--evidence-through"))]
DATA = pos[0]; TOL = float(pos[1]) if len(pos) > 1 else 2.0
try:
    gl = sf.read(os.path.join(DATA, "gl_2026.csv"), dates=False)
    bk = sf.read(os.path.join(DATA, "bank_barclays_gbp_2026.csv"), dates=False)
    rates = {int(k): v for k, v in json.load(open(os.path.join(DATA, "fx_rates_2026.json")))["gbpusd_monthly_avg"].items()}
except Exception as e:
    print(f"FX CHECK NOT RUN: input missing or unreadable ({e})"); sys.exit(2)
CUT = (pd.Period(MONTH) .end_time.strftime("%Y-%m-%d")) if MONTH else "9999-12-31"
LAST = int(MONTH[5:7]) if MONTH else 12
if EVID is not None and pd.isna(pd.to_datetime(EVID, format="%Y-%m-%d", errors="coerce")):
    print(f"FX CHECK NOT RUN: --evidence-through '{EVID}' is not a date (YYYY-MM-DD)"); sys.exit(2)
EVID = EVID or (CUT if MONTH else pd.Timestamp.today().strftime("%Y-%m-%d"))   # the last day evidence may be dated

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
# remeasurements: entries that correct the dollar carrying amount of an earlier GBP line and move no pounds. A candidate is a
# 1020 line with an allowed source (CLOSE_ADJ proposed by the close, FX_REMEASURE posted) naming the line it corrects
# ("remeasures line N at rate R"). It never looks for a bank line. It counts only if the whole journal is right: pounds
# explicitly zero, exactly one counter-line on 7100 for the same amount, same entity as the original, dated on or after it,
# and a stated rate. Any other line without pounds or rate stays an exception.
REM_SOURCES = {"CLOSE_ADJ": "proposed (pro forma)", "FX_REMEASURE": "posted"}
g["link"] = g.description.astype(str).str.extract(r"remeasures line (\d+)", expand=False)
rem_mask = g.source.isin(list(REM_SOURCES)) & g.link.notna()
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
g_lines = gl.set_index("line_id"); cash = g.set_index("line_id")          # cash: the GBP lines read (cut-off applied, no remeasurements)
def booked_usd(o): return float(o.credit if o.credit > 0 else o.debit)
def required(o, rate):   # dollars to add to the cash carrying amount so the line stands at `rate`: booked dollars less pounds x rate
    return round((1 if o.credit > 0 else -1) * (booked_usd(o) - round(float(o.amount_local) * rate, 2)), 2)

# bank confirmations, read before deciding anything: fx_confirmations.csv (line_id, confirmed_rate, evidence, confirmed_by,
# confirmed_on; optional confirmation_id and supersedes). CONF: the usable rate per line. HOLD: lines whose confirmations
# can't be used and can't be ignored. NOT_COUNTED: dated after the evidence day, so not available to this run.
CONF, HOLD, NOT_COUNTED, ORPHANS, EXCLUDED = {}, {}, [], [], {}
cp = os.path.join(DATA, "fx_confirmations.csv")
CONF_REQUIRED = ["line_id", "confirmed_rate", "evidence", "confirmed_by", "confirmed_on"]
def read_confirmations(path):
    """(table or None, problem or None). The export is read before anything else is asked of it. A file of zero bytes or of
    blanks only, or one that can't be parsed, is not "no confirmations": the export failed, and the answer is to request it
    again. So is a file in which two columns carry the same name (two 'confirmed_rate', two 'line_id'): a reader that
    quietly keeps the first has chosen between two documents without saying so; here neither is used. A file with its
    header and no rows is the ordinary case of no confirmation. IDs are text from end to end: '00057'
    is not '57', and 'NA' is an ID, not a missing value."""
    try:
        raw = open(path, "rb").read()
        if not raw.strip(): return None, "is empty (0 bytes or blanks only): the export can't be read, which is not evidence that there are no confirmations; request it again"
        cf = sf.table(path, dtype=str, keep_default_na=False)   # the header is read as written first: every column name once
    except sf.SourceError as e:
        if "used more than once" in str(e): return None, "has a " + str(e).split(": ", 1)[1] + ". No rate, date or ID is taken from either column"
        return None, str(e).split(" ", 1)[1][:200] + " (not evidence that there are no confirmations)"
    except Exception as e:
        return None, f"can't be read ({type(e).__name__}: {str(e)[:80]}): not evidence that there are no confirmations; request the export again"
    lacking = [c for c in CONF_REQUIRED if c not in cf.columns]
    if lacking: return None, f"lacks the column(s) {', '.join(lacking)}: no confirmation can be read from it"
    for col in ("confirmation_id", "supersedes"):
        if col not in cf: cf[col] = ""
    return cf, None
def live_confirmations(rows):
    """rows: the usable confirmations of one line (dicts with id, explicit, label, rate, on, supersedes). Returns (live rows,
    problem or None). A row is replaced when another usable row of the same line names its ID in supersedes and is not
    dated before it. A replacement needs a permanent ID on both records: "row N" only says where a record sits in this
    export, and changes when the export is sorted, so it is used in messages and never accepted as the ID a record replaces
    or as the ID of a record that replaces another. A row naming itself, an ID that isn't a usable confirmation of the line,
    a row dated before the one it replaces, or a cycle (A replaces B, B replaces A) leaves no order that can be trusted: the
    line is held and the records are named. A chain A <- B <- C leaves C. The order of the rows in the file plays no part."""
    ids = [x["label"] for x in rows]; by = {x["id"]: x for x in rows if x["explicit"]}
    if len(set(ids)) != len(ids): return [], "confirmation_id used twice: " + ", ".join(sorted({i for i in ids if ids.count(i) > 1}))
    for x in sorted(rows, key=lambda x: x["label"]):
        t = x["supersedes"]
        if not t: continue
        if not x["explicit"]: return [], f"a record with no confirmation_id supersedes '{t}': to replace a confirmation, both records need permanent IDs"
        if t == x["id"]: return [], f"confirmation {x['id']} supersedes itself"
        if t not in by:
            if re.fullmatch(r"row \d+", t): return [], f"confirmation {x['id']} supersedes '{t}': a row number locates a record in this export, it is not an ID; give both records permanent IDs"
            return [], f"confirmation {x['id']} supersedes '{t}', which is not a usable confirmation of this line"
    for x in sorted(rows, key=lambda x: x["label"]):   # a cycle: following supersedes from x comes back to a record already seen
        seen, t = [x["label"]], x["supersedes"]
        while t:
            if t in seen: return [], "supersedes cycle among confirmations " + ", ".join(sorted(seen))
            seen.append(t); t = by[t]["supersedes"]
    for x in sorted(rows, key=lambda x: x["label"]):
        t = x["supersedes"]
        if t and by[t]["on"] > x["on"]: return [], f"confirmation {x['id']} ({x['on'].date()}) is dated before {t} ({by[t]['on'].date()}), which it claims to replace"
    replaced = {x["supersedes"] for x in rows if x["supersedes"]}
    return [x for x in rows if not (x["explicit"] and x["id"] in replaced)], None
if os.path.exists(cp):
    cf, problem = read_confirmations(cp); usable = {}
    if problem: ORPHANS.append(problem); cf = pd.DataFrame(columns=CONF_REQUIRED + ["confirmation_id", "supersedes"])
    # the order of the tests on a record: first, does it name a GBP bank movement (if not, it is reported on its own and the
    # review stays open, whatever its date); then, for a linked movement, is it dated after the evidence day (then it is
    # outside this run, listed and never applied, whatever else it lacks); only then the other evidence fields.
    for n, r in enumerate(cf.itertuples(), start=2):
        cid = r.confirmation_id.strip(); label = cid or f"row {n}"
        lid = int(r.line_id) if re.fullmatch(r"\d+", r.line_id.strip()) and int(r.line_id) > 0 else None
        on = pd.to_datetime(r.confirmed_on.strip(), format="%Y-%m-%d", errors="coerce")
        if lid is None or lid not in g_all.line_id.values: ORPHANS.append(f"{label} (row {n}): line '{r.line_id}' is not a GBP cash line of the ledger"); continue
        if lid in set(rem.line_id): ORPHANS.append(f"{label} (row {n}): line {lid} is a remeasurement, not a bank movement"); continue
        if lid not in cash.index: NOT_COUNTED.append(f"{label} (row {n}): line {lid} is dated after the cut-off"); continue
        if pd.notna(on) and on.strftime("%Y-%m-%d") > EVID:
            NOT_COUNTED.append(f"{label} (row {n}): line {lid}, dated {on.date()}, after the evidence day {EVID}"); EXCLUDED.setdefault(lid, []).append(f"{label} dated {on.date()}, after the evidence day"); continue
        if re.fullmatch(r"row \d+", cid):   # the one form an ID can't take: it is how this check names a record that has no ID
            HOLD.setdefault(lid, []).append(f"confirmation_id '{cid}' (row {n}) has the form of a row label, which only locates a record in an export: give the record a permanent ID"); continue
        if not (valid(r.confirmed_rate) and r.evidence.strip() and r.confirmed_by.strip() and pd.notna(on)):
            HOLD.setdefault(lid, []).append(f"{label} (row {n}) incomplete (rate, evidence, who, date)"); continue
        if on.strftime("%Y-%m-%d") < str(cash.loc[lid].date): HOLD.setdefault(lid, []).append(f"{label} (row {n}) dated {on.date()}, before the line's date {cash.loc[lid].date}"); continue
        usable.setdefault(lid, []).append(dict(rate=float(r.confirmed_rate), evidence=r.evidence.strip(), by=r.confirmed_by.strip(), on=on, id=cid, explicit=bool(cid), label=label, supersedes=r.supersedes.strip()))
    for lid, rows in usable.items():
        live, problem = live_confirmations(rows)
        if problem: HOLD.setdefault(lid, []).append(problem); continue
        for x in sorted(rows, key=lambda x: x["label"]):
            if x not in live: EXCLUDED.setdefault(lid, []).append(f"{x['label']} ({x['rate']:g}, {x['on'].date()}) superseded by " + sorted(y["id"] for y in rows if y["supersedes"] == x["id"])[0])
        if len({x["rate"] for x in live}) > 1:   # two usable records at different rates, neither replacing the other
            HOLD.setdefault(lid, []).append("conflicting confirmations (" + ", ".join(f"{x['label']}: {x['rate']:g}" for x in sorted(live, key=lambda x: x["label"])) + "): none is documented as replacing the other")
        elif lid not in HOLD: x = sorted(live, key=lambda x: (x["on"], x["label"]))[-1]; CONF[lid] = dict(x, on=str(x["on"].date()), id=x["label"])
# a usable confirmation is compared with the booked payment even inside the screen
for lid, c in CONF.items():
    o = cash.loc[lid]
    if pd.isna(o.kind) and abs(required(o, c["rate"])) > 0.005:
        g.loc[g.line_id == lid, ["kind", "reason"]] = ["rate", f"booked rate inside the {TOL}% screen, but the bank confirmation states {c['rate']:g}"]
ex = g[g.kind.notna()].copy()
ex["deviation_pct"] = ex.deviation_pct_raw.round(3)
ex["usd_effect"] = [round(a * (float(f) - p), 2) if kd == "rate" else None for kd, a, f, p in zip(ex.kind, ex.amount_local, ex.fx_rate, ex.published)]
RATE_RX = r"at rate (\d+(?:\.\d+)?)(?![\d.])"
def stated(d): m = re.search(RATE_RX, str(d)); return float(m.group(1)) if m and valid(m.group(1)) else None
def zero(v): n = pd.to_numeric(v, errors="coerce"); return pd.notna(n) and float(n) == 0
def rem_problem(r):
    """Why a remeasurement journal can't count, or None. The whole journal is read, not the cash leg alone."""
    lid = int(r.link)
    if lid not in cash.index: return f"line {lid} is not a GBP cash line read by this check"
    o = cash.loc[lid]; je = gl[gl.je_id == r.je_id]; other = je[je.line_id != r.line_id]; eff = r.debit - r.credit
    if not zero(r.amount_local): return "pounds not explicitly zero"
    if len(other) != 1 or int(other.account.iloc[0]) != 7100 or round(float(other.credit.iloc[0] - other.debit.iloc[0]), 2) != round(eff, 2): return "the counter-line is not one 7100 line for the same amount"
    c = other.iloc[0]
    if not zero(c.amount_local): return f"the 7100 leg carries {c.amount_local} in local currency: a remeasurement moves no pounds on either leg"
    if str(r.entity) != str(o.entity): return f"entity {r.entity}, the original is {o.entity}"
    if str(c.entity) != str(r.entity): return f"the 7100 leg is in {c.entity}, the cash leg in {r.entity}"
    if str(c.currency) != str(r.currency) or str(c.date) != str(r.date): return "the two legs disagree on currency or date"
    if str(r.date) < str(o.date): return f"dated {r.date}, before the original line of {o.date}"
    if stated(r.description) is None: return "no rate stated (\"at rate R\")"
    return None
rem["problem"] = [rem_problem(r) for r in rem.itertuples()]
rem["rate"] = [stated(d) for d in rem.description]; rem["eff"] = (rem.debit - rem.credit).round(2); rem["link"] = rem.link.astype(int)
okrem = rem[rem.problem.isna()]
def add_row(lid, kind_, reason):   # a line that isn't an exception yet: its own row if it is a cash line read, else a bare one
    global ex
    row = g[g.line_id == lid].copy() if lid in cash.index else pd.DataFrame([dict(line_id=lid)])
    row["kind"], row["reason"] = kind_, reason; ex = pd.concat([ex, row], ignore_index=True)
for r in rem[rem.problem.notna() & ~rem.link.isin(cash.index)].itertuples():   # names no line this check reads: reported on the journal's own line
    ex = pd.concat([ex, pd.DataFrame([dict(line_id=r.line_id, je_id=r.je_id, date=r.date, entity=r.entity, party=r.party, doc_ref=r.doc_ref, currency=r.currency, amount_local=r.amount_local,
                     fx_rate=r.fx_rate, kind="data", reason=f"remeasurement of line {r.link} not valid: {r.problem}: FX not verified")])], ignore_index=True)
for lid in sorted((set(HOLD) | set(rem[rem.link.isin(cash.index)].link)) - set(ex.line_id.astype(int))):
    add_row(lid, "rate", "corrected by a remeasurement although the booked rate passes the screen" if lid not in HOLD else "bank confirmation not usable")
for msg in ORPHANS: ex = pd.concat([ex, pd.DataFrame([dict(kind="data", reason=f"fx_confirmations.csv {msg}: FX not verified")])], ignore_index=True)
ex["line_id"] = ex.line_id.astype("Int64")   # a row with no line (a confirmation that names none) must not turn 7842 into 7842.0
# one account per original line: the correction required at the documented rate, less what is posted, and what a proposal covers
for col in ("correction_rate", "rate_source", "rate_evidence", "confirmation_id", "confirmations_excluded", "required_correction", "posted_corrections", "residual", "journals", "status", "resolution"): ex[col] = None
for i, e in ex[ex.line_id.notna() & ex.line_id.isin(cash.index)].iterrows():
    lid = int(e.line_id); o = cash.loc[lid]
    mine = okrem[okrem.link == lid]; posted = mine[mine.source == "FX_REMEASURE"]; prop = mine[mine.source == "CLOSE_ADJ"]
    invalid = rem[(rem.link == lid) & rem.problem.notna()]
    if e.kind != "rate" and lid not in HOLD and not len(mine) and not len(invalid): continue   # a data or benchmark exception with nothing else to say
    ex.loc[i, ["confirmation_id", "confirmations_excluded"]] = [CONF[lid]["id"] if lid in CONF else None, "; ".join(EXCLUDED.get(lid, [])) or None]
    def hold(reason): ex.loc[i, ["kind", "status", "residual", "journals", "reason"]] = ["data", "open", None, ";".join(list(mine.je_id) + list(invalid.je_id)), reason + ": FX not verified"]
    if lid in HOLD: hold("bank confirmation not usable: " + "; ".join(HOLD[lid])); continue
    if len(invalid): hold("remeasurement " + "; ".join(f"{r.je_id}: {r.problem}" for r in invalid.itertuples()) + ": the correction already made is unknown"); continue
    if e.kind != "rate": hold(f"{e.reason.replace(': FX not verified', '')}; remeasured by {', '.join(mine.je_id)} although the line itself can't be tested"); continue
    said = sorted(set(mine.rate))
    if lid in CONF: rc, src, evd = CONF[lid]["rate"], f"bank confirmation {CONF[lid]['id']} ({CONF[lid]['evidence']}; {CONF[lid]['by']}, {CONF[lid]['on']})", "bank confirmation on file"
    elif len(said) == 1: rc, src, evd = said[0], "the rate stated by the remeasurement; no bank confirmation on file", "not on file: reconciled arithmetically at the stated rate"
    else: rc, src, evd = float(e.published), "the month's average, pending the bank confirmation", "not on file"
    if len(said) > 1 and lid not in CONF: hold(f"remeasurements {', '.join(mine.je_id)} state different rates ({', '.join(f'{v:g}' for v in said)}) and no bank confirmation is on file"); continue
    off = [r.je_id for r in mine.itertuples() if abs(r.rate - rc) > 1e-9]
    req = required(o, rc); pe, pp_ = round(posted.eff.sum(), 2), round(prop.eff.sum(), 2); resid = round(req - pe, 2)
    ex.loc[i, ["correction_rate", "rate_source", "rate_evidence", "required_correction", "posted_corrections", "residual", "journals"]] = [rc, src, evd, req, pe, resid, ";".join(mine.je_id)]
    if off: hold(f"remeasurement {', '.join(off)} at a rate other than the bank's {rc:g}")
    elif len(prop) and abs(resid) > 0.005 and abs(pp_ - resid) <= 0.005:
        ex.loc[i, ["status", "resolution"]] = ["proposed (pro forma)", f"proposal {', '.join(prop.je_id)} in the ledger copy (simulated) for the whole residual {resid:+,.2f}: awaiting posting, the exposure is unresolved until then"]
    elif len(prop): hold(f"pro forma proposal {', '.join(prop.je_id)} of {pp_:+,.2f} already in the ledger read, but the residual to correct is {resid:+,.2f} at {rc:g}: what the balances include can't be established, so no new correction is proposed")
    elif len(posted) and abs(resid) <= 0.005:
        ex.loc[i, ["status", "resolution"]] = ["resolved", f"corrected by {', '.join(posted.je_id)} (posted): {pe:+,.2f} on the dollar carrying amount at {rc:g}, pounds unchanged"
                                               + ("" if lid in CONF else "; reconciled arithmetically, the bank confirmation of the rate is not on file")]
    elif len(posted): hold(f"{'over' if abs(pe) > abs(req) or pe * req < 0 else 'under'}-corrected: posted {pe:+,.2f} by {', '.join(posted.je_id)}, required {req:+,.2f} at {rc:g}, residual {resid:+,.2f}")
    elif abs(req) <= 0.005: ex.loc[i, ["status", "resolution"]] = ["resolved", f"the bank confirmed the booked rate {rc:g}: no correction"]
    else: ex.loc[i, "status"] = "open"
ex["status"] = ex.status.fillna("open")
ex["origin_date"] = ex.date   # the event keeps its origin; its current state is in status
ex["scope"] = ["new this month" if (MONTH and str(d)[:7] == MONTH) else ("from an earlier month" if MONTH else "year") for d in ex.date]
if NOT_COUNTED: print("\nBank confirmations not counted:\n" + "\n".join("- " + m for m in NOT_COUNTED))
ex = ex[["line_id", "je_id", "date", "entity", "party", "doc_ref", "currency", "amount_local", "fx_rate", "published", "deviation_pct", "usd_effect",
         "kind", "reason", "scope", "origin_date", "status", "resolution", "correction_rate", "rate_source", "rate_evidence", "confirmation_id", "confirmations_excluded", "required_correction", "posted_corrections", "residual", "journals"]]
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
                   open_new_this_month=int(((ex.scope == "new this month") & (ex.status == "open")).sum()),
                   open_from_earlier=int(((ex.scope == "from an earlier month") & (ex.status == "open")).sum()),
                   new_this_month=int(((ex.scope == "new this month") & (ex.status == "open")).sum()),
                   rate_exceptions_resolved=int(((ex.kind == "rate") & (ex.status == "resolved")).sum()),
                   rate_exceptions_proposed=int(((ex.kind == "rate") & (ex.status == "proposed (pro forma)")).sum()),
                   rate_exceptions_open=int(((ex.kind == "rate") & (ex.status == "open")).sum()), open_exceptions=int((ex.status == "open").sum()),
                   # three states, never merged: to investigate (open), proposed and awaiting posting, and their total, everything not resolved
                   awaiting_posting=int((ex.status == "proposed (pro forma)").sum()), unresolved_exceptions=int((ex.status != "resolved").sum()),
                   resolved_without_bank_confirmation=[int(l) for l in ex[(ex.status == "resolved") & ex.rate_evidence.astype(str).str.startswith("not on file")].line_id],
                   evidence_through=EVID, confirmations_used=len(CONF), confirmations_not_counted=NOT_COUNTED,
                   fx_verified=bool(not ex.kind.isin(["data", "benchmark"]).any()), remeasurements=len(rem), remeasurements_invalid=int(rem.problem.notna().sum()),
                   gbp_unmatched_lines=len(unmatched), gbp_ambiguous_lines=len(ambiguous), opening=OPENING, opening_independent=bool(OPEN_GBP),
                   gbp_closing_difference=float(mrow.closing_difference), gbp_movement_difference=float(mrow.movement_difference),
                   statement_continuity=("broken at " + BREAK) if BREAK else "line by line",
                   gbp_reconciled=bool(len(unmatched) == 0 and mrow.closing_difference == 0 and not BREAK)),
              open(os.path.join(OUT, "fx_check_status.json"), "w"), indent=1)
