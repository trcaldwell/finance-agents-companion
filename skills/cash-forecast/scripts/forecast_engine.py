"""forecast_engine.py - Driver-based 13-week cash forecast for Harborline's operating account (Bank of America).
Every driver is derived from data available on the as-of date and written to drivers_<asof>.csv with its source.
Usage: python forecast_engine.py DATA_DIR AS_OF [--variant base|double_count] [--scenario base|downside|late_dealers|downside_inconsistent]
Scenarios: downside = receipts from new sales, new inventory purchases and the freight tied to those sales 15% lower; late_dealers = every dealer receipt, open or new, 10 days later (LATE_DEALER_DAYS).
Outputs: forecast_lines_<asof>.csv (one row per expected cash movement), forecast_weekly_<asof>.csv, drivers_<asof>.csv
Data available on the as-of date: dated lines (ledger, register, statement) up to the as-of date; monthly files (sales)
for closed months only; reconciling items only for a month-end as-of date and a month the file covers. The opening
balance comes from the statement sorted by date and sequence, with the running balance checked. Run tie_out_agings.py
on the lines before the forecast is used."""
import sys, os, argparse, numpy as np, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
from pandas.tseries.offsets import BDay
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../variance-commentary/scripts")); import completeness   # the Chapter 4 population check

CHECK_VENDORS = ["Pacific Hull Coatings Inc.", "Lakeside Paddle Works", "Saltwater Creative Studio", "Mercer & Hale CPAs LLP", "Dunmore Legal PLLC"]
FREIGHT = ["United Parcel Service", "FedEx Freight", "Seaboard Logistics Partners"]
LATE_DEALER_DAYS = 10              # late_dealers scenario: extra collection days for dealers
# This example treats Monday through Friday as business days. Some forecast dates fall on bank holidays (in the Dec 31
# window: January 1, January 18 and February 15, 2027). See Chapter 8 for the effect of rolling settlement dates and for
# the separate treatment of daily sales assumptions.

from decimal import Decimal, ROUND_HALF_UP
def money(x):
    """Round to the cent, half away from zero (Excel ROUND). Decimal(repr) avoids binary artefacts: money(1.005) = 1.01."""
    return float(Decimal(repr(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

def biz(d):                       # next business day if weekend
    d = pd.Timestamp(d)
    return d if d.weekday() < 5 else d + BDay(1)

def prev_biz(d):
    d = pd.Timestamp(d)
    return d if d.weekday() < 5 else d - BDay(1)

def statement_continuity(b):
    """First line where the running balance breaks (balance = previous balance + amount), or None."""
    c = (b.amount * 100).round().astype("int64").values; bal = (b.balance * 100).round().astype("int64").values
    breaks = [i for i in range(1, len(b)) if bal[i] != bal[i - 1] + c[i]]
    return b.iloc[breaks[0]].bank_txn_id if breaks else None

def statement_balance(bank, A, upto=None):
    """Closing balance on the statement at A, independent of the file's row order: lines sorted by date and bank
    sequence, the running balance checked line by line (each balance = previous + amount). Only the lines up to the date
    the caller is entitled to read (upto, default A) are checked, so a later month can't stop an earlier forecast;
    the backtest checks the actuals it reads separately. A break stops the forecast."""
    b = bank.sort_values(["date", "bank_txn_id"], kind="stable")
    b = b[b.date <= pd.Timestamp(upto if upto is not None else A)]
    brk = statement_continuity(b)
    if brk:
        raise ValueError(f"statement running balance breaks at {brk}: confirm the bank's sequence before forecasting")
    return float(b[b.date <= pd.Timestamp(A)].balance.iloc[-1])

SALES_KEY = ["period", "product_line", "channel", "region"]
# The case's own schema for the monthly sales file, not inferred from the file: a systematic corruption of the file would
# otherwise look like a new normal. Each region belongs to one entity; HSC-US sells to Canada, so "HSC-US" is an entity,
# not a geography. With another data set, this map and the two lists are what to change, here and nowhere else.
PRODUCTS = ["Marine", "Outdoor"]; CHANNELS = ["Dealer", "E-commerce", "Marketplace"]
REGION_ENTITY = {"Northeast": "HSC-US", "Southeast": "HSC-US", "Gulf": "HSC-US", "West": "HSC-US", "Canada": "HSC-US", "UK": "HSC-UK"}
CASE_START = "2026-01"   # first month of the data set: windows that would start earlier are reported as insufficient

PERIOD_RX = r"\d{4}-(0[1-9]|1[0-2])"   # a month is written YYYY-MM and nothing else
def sales_problems(sales, months, data):
    """The monthly sales file is used for the mix, the HSC-US share and the prior-year fallback. Returns (problems, rows):
    the rows are the validated ones, and the only ones the forecast may use, so a row can't skip the checks and still
    reach the drivers. Checked in this order, on the rows up to the last closed month (later rows can't stop or change
    the forecast):
    0. periods, read once: a period is YYYY-MM. A row with no period, an impossible month (2026-00) or anything that isn't
       a month can't be placed in time and stops the forecast, with its file line; a month written another way (2026-1)
       is refused by name if it falls in the window, never silently merged or silently dropped;
    1. months: every month expected (from CASE_START to the last closed month) is present; a month at zero is a value,
       a missing month is not;
    2. keys: product, channel and region filled and in the case's lists (region mapped to its entity), each
       product/channel/region combination of the case exactly once per month;
    3. amounts: numeric and finite (an approved zero is a value, an empty or text cell is missing evidence), and each
       month's total within $1.00 of revenue 4000+4010 in the trial balance, the rounding of the sales file. The trial
       balance is cut to the same months before its amounts are read, and must carry exactly one row for 4000 and one
       for 4010 in each, with a finite amount: two rows of one account, or an empty amount, are not a revenue total.
    The trial balance is required: without it the revenue check can't run and the forecast is withheld."""
    out = []; none = sales.iloc[0:0]
    tbp = os.path.join(data, "trial_balance_monthly.csv")
    if not os.path.exists(tbp): return ["trial_balance_monthly.csv not found: the revenue check can't run, the forecast is withheld"], none
    expected = [str(p) for p in pd.period_range(CASE_START, max(months), freq="M")] if len(months) else []
    per = sales.period.map(lambda v: "" if pd.isna(v) else str(v))   # as written: '2026-01 ' with a space is not a regular month, here as in every other file
    canon = per.str.fullmatch(PERIOD_RX)
    loose = per.str.strip().str.extract(r"^(\d{4})[-/.]?(\d{1,2})$")   # a month written another way, to tell in-window from later
    norm = pd.Series([f"{y}-{int(m):02d}" if isinstance(y, str) and isinstance(m, str) and 1 <= int(m) <= 12 else None for y, m in zip(loose[0], loose[1])], index=sales.index)
    lines = lambda idx: ", ".join(str(i + 2) for i in idx[:5]) + ("..." if len(idx) > 5 else "")
    undated = sales.index[~canon & norm.isna()]
    if len(undated): out.append(f"period: {len(undated)} rows with no month or an impossible one, e.g. '{per[undated[0]]}' (file lines {lines(undated)}): they can't be placed in time")
    variant = sales.index[~canon & norm.notna() & norm.isin(expected)]
    if len(variant): out.append(f"period: {len(variant)} rows write a month of the window another way, e.g. '{per[variant[0]]}' for {norm[variant[0]]} (file lines {lines(variant)}): write YYYY-MM")
    x_all = sales[canon & per.isin(expected)].copy(); x_all["period"] = per[x_all.index]
    missing_months = [m for m in expected if m not in set(x_all.period)]
    if missing_months: out.append(f"months missing from the sales history: {', '.join(missing_months)}")
    # keys are read once, exactly as written: a value must BE one of the case's values, not merely look like one. "Northeast "
    # with a space is refused by name; were it trimmed for this test and compared raw for the next, it would pass as a new
    # combination and hide a duplicate. The same columns, unchanged, then serve the uniqueness test and the calculation.
    for c, allowed in (("product_line", PRODUCTS), ("channel", CHANNELS), ("region", list(REGION_ENTITY))):
        raw = x_all[c].map(lambda v: "" if pd.isna(v) else str(v))
        spaced = x_all[~raw.isin(allowed) & raw.str.strip().isin(allowed)]
        if len(spaced): out.append(f"{c}: {len(spaced)} rows write a value of the case's list with extra spaces, e.g. '{raw[spaced.index[0]]}' (file lines {lines(spaced.index)}): they would hide a duplicate of the same key")
        bad = x_all[~raw.str.strip().isin(allowed)]
        if len(bad): out.append(f"{c}: {len(bad)} rows blank or not in the case's list (file lines {lines(bad.index)})")
        x_all[c] = raw.str.strip()   # the uniqueness test below runs on the normalized key, so a spaced duplicate is also named as a duplicate
    combos = {(p, c, r) for p in PRODUCTS for c in CHANNELS for r in REGION_ENTITY}
    strict = lambda v: (lambda n: float("nan") if n is None else n)(None if pd.isna(v) else sf._num(str(v)))   # a number written as a number: no spaces, no separators
    x_all["amt"] = x_all.revenue_usd.map(strict)
    tb = sf.table(tbp, dtype=str)
    tb = tb[tb.period.astype(str).isin(expected)].copy()        # the time cut first: a later month's cell can't change this one; labels as written
    tb["acct"] = tb.account.astype(str); tb["act"] = tb.period_activity.map(strict)
    for m in expected:
        x = x_all[x_all.period == m]
        if not len(x): continue
        dup = x[x.duplicated(SALES_KEY, keep=False)]
        if len(dup): out.append(f"{m}: {len(dup)} rows share a product/channel/region key (file lines {lines(dup.index)})")
        have = set(map(tuple, x[SALES_KEY[1:]].astype(str).values)); miss = combos - have
        if miss: out.append(f"{m}: {len(miss)} product/channel/region combinations missing (e.g. {sorted(miss)[0]})")
        if not len(dup) and not miss and (have != combos or len(x) != len(combos)): out.append(f"{m}: {len(x)} rows for the {len(combos)} combinations of the case's lists")
        empty = x[~x.amt.map(lambda v: pd.notna(v) and np.isfinite(v))]
        if len(empty): out.append(f"{m}: {len(empty)} rows with no numeric amount")
        t = tb[(tb.period == m) & tb.acct.isin(["4000", "4010"])]; tbok = True
        for a_ in ("4000", "4010"):
            ta = t[t.acct == a_]
            if len(ta) != 1: out.append(f"{m}: revenue account {a_} has {len(ta)} rows in the trial balance, one expected"); tbok = False
            elif not (pd.notna(ta.act.iloc[0]) and np.isfinite(ta.act.iloc[0])): out.append(f"{m}: revenue account {a_} has no numeric amount in the trial balance"); tbok = False
        if tbok and not len(empty) and abs(round(x.amt.sum() + t.act.sum(), 2)) > 1.0:
            out.append(f"{m}: sales total {x.amt.sum():,.2f} vs revenue in the trial balance {-t.act.sum():,.2f}")
    x_all["revenue_usd"] = x_all.amt; x_all["entity"] = x_all.region.map(REGION_ENTITY)
    return out, (x_all.drop(columns="amt") if not out else none)

def month_end(A): return pd.Timestamp(A) == pd.Timestamp(A) + pd.offsets.MonthEnd(0)

def load(data):
    g = sf.read(f"{data}/gl_2026.csv")
    ap = sf.read(f"{data}/ap_invoice_register_2026.csv")
    bank = sf.read(f"{data}/bank_boa_operating_2026.csv").sort_values(["date", "bank_txn_id"], kind="stable").reset_index(drop=True)
    bud = sf.read(f"{data}/budget_2026.csv", dates=False)
    # the sales history and the trial balance grow month by month: a forecast as of September must not be stopped or changed by
    # a December row. So these two are read for structure only here (every column name once), and sales_problems() then
    # converts and checks, cell by cell, exactly the rows up to the last closed month, and hands on only what it checked.
    # Every other file is read whole and by contract: one unreadable cell anywhere stops the forecast.
    sales = sf.table(f"{data}/sales_by_region_channel_2026.csv", dtype=str, keep_default_na=False)
    return g, ap, bank, bud, sales

def build(data, asof, variant="base", scenario="base", horizon_weeks=13, revenue_override=None, extra_lines=None, inv_ratio_override=None, end_recurring=None, rec_items=None):
    A = pd.Timestamp(asof); end = A + pd.Timedelta(days=7 * horizon_weeks)
    try: g, ap, bank, bud, sales = load(data)
    except sf.SourceError as e: raise ValueError(f"source file not usable, forecast not built: {e}")
    if not os.path.exists(f"{data}/chart_of_accounts.csv"): raise ValueError("chart_of_accounts.csv not found: the budget check can't run, the forecast is withheld")
    try: COA = sf.read(f"{data}/chart_of_accounts.csv", dates=False)
    except sf.SourceError as e: raise ValueError(f"source file not usable, forecast not built: {e}")
    g = g[g.entity == "HSC-US"]
    drivers, lines = [], []
    def D(name, value, source): drivers.append(dict(driver=name, value=value, source=source))
    def L(date, cat, amount, basis, kind="data", month=None, key=None, base_date=None):
        # money rounding: to the cent, half away from zero, the same rule as Excel's ROUND in the workbook
        date = pd.Timestamp(date).normalize()
        if A < date <= end:
            lines.append(dict(date=date, category=cat, amount=money(amount), basis=basis,
                              kind=kind, month=month, key=key, base_date=base_date))

    known = g[g.date <= A]
    # monthly files (sales by month) count only for closed months: on a mid-month run, the current month's total
    # did not exist yet. Month-end runs use the month that has just closed.
    last_closed = A.strftime("%Y-%m") if month_end(A) else (A - pd.offsets.MonthEnd(1)).strftime("%Y-%m")
    D("Last closed month used for monthly files", last_closed, "as-of date" + ("" if month_end(A) else " is mid-month: current month excluded"))
    # ---------- revenue forecast (USD, US entity) ----------
    months = pd.period_range(A + pd.Timedelta(days=1), end, freq="M").astype(str)
    # the budget's period labels are read before any month is declared "not budgeted": a month that can't be read is not
    # evidence that no budget exists. A forecast month written another way (2027-1, a stray space) or a row with no readable
    # period stops the forecast with its file lines; only a month with no row in any spelling falls back on last year.
    bp = completeness.period_problems(bud, "budget", list(months))
    if bp: raise ValueError("budget periods unreadable, forecast not built: " + "; ".join(bp) + ". A month that can't be read is not evidence that no budget exists")
    bud["m"] = bud.period.astype(str)
    sp, s = sales_problems(sales, [last_closed], data)
    if sp: raise ValueError("sales history incomplete, forecast not built: " + "; ".join(sp))
    sales = s   # from here on only the validated rows exist: the months of the calendar, each read once
    assert sorted(s.period.unique()) == [str(p) for p in pd.period_range(CASE_START, last_closed, freq="M")]
    D("Sales history checked", int(s.period.nunique()), f"months {CASE_START} to {last_closed}, all present; keys in the case lists, every product/channel/region once; amounts numeric; each month within $1.00 of revenue 4000+4010 in the trial balance")
    us_share = s[s.entity == "HSC-US"].revenue_usd.sum() / s.revenue_usd.sum()
    mix = s[s.entity == "HSC-US"].groupby("channel").revenue_usd.sum(); mix = mix / mix.sum()
    D("HSC-US share of consolidated revenue (YTD)", round(us_share, 4), "sales_by_region_channel_2026.csv, Jan to as-of month; HSC-US books the Northeast, Southeast, Gulf, West and Canada, HSC-UK the UK (REGION_ENTITY in forecast_engine.py)")
    for ch, v in mix.items(): D(f"Channel mix (HSC-US): {ch}", round(v, 4), "sales_by_region_channel_2026.csv, HSC-US regions including Canada, YTD")
    scen = {"base": 1.0, "downside": 0.85, "late_dealers": 1.0, "downside_inconsistent": 0.85}[scenario]
    late = LATE_DEALER_DAYS if scenario == "late_dealers" else 0
    if late: D("Late dealers: extra collection days", late, f"scenario = {scenario}")
    D("Scenario revenue factor", scen, f"scenario = {scenario}")
    rev, rev_source = {}, {}   # rev_source: where each month's revenue came from, carried to the workbook with the value
    for m in months:
        # order of precedence: scenario override (zero is a value), then the approved budget (zero is a value),
        # then, only when the month has no budget rows at all, the same month last year (flagged). A budgeted month must
        # have one finite row for each revenue account: a missing or empty row stops the forecast, it never falls back.
        status, probs = completeness.budget_month(bud, [4000, 4010], m, COA)
        brow = bud[(bud.m == m) & bud.account.isin([4000, 4010])]
        if revenue_override is not None and m in revenue_override:
            total = float(revenue_override[m]); D(f"Revenue {m} (scenario override)", round(total, 2), "override supplied by the user")
            rev_source[m] = ("override", "Scenario override supplied by the user")
        elif status == "incomplete":
            raise ValueError("budget incomplete, forecast not built: " + "; ".join(probs))
        elif status == "budgeted":
            total = float(sf.numbers(brow.budget_usd, f"budget {m}, accounts 4000 and 4010").sum()); D(f"Revenue {m} (budget, consolidated)", round(total, 2), "budget_2026.csv accounts 4000+4010")
            rev_source[m] = ("budget", f"Approved revenue budget for {m}, accounts 4000 and 4010 (budget_2026.csv)")
        else:   # beyond the budget year
            ly = f"{int(m[:4]) - 1}{m[4:]}"
            if not (sales.period == ly).any(): raise ValueError(f"no budget for {m} and no sales history for {ly}: forecast not built")
            total = sales[sales.period == ly].revenue_usd.sum()
            D(f"Revenue {m} (no budget; same month prior year)", round(total, 2), f"sales_by_region_channel_2026.csv, {ly}; budget_2026.csv has no row for {m} in any spelling (period labels checked)")
            rev_source[m] = ("prior year", f"No budget rows for {m}: actual sales of {ly} (sales_by_region_channel_2026.csv)")
        rev[m] = {ch: total * us_share * mix[ch] * scen for ch in mix.index}

    # ---------- receipts ----------
    ar = known[(known.source == "AR") & (known.account == 1100)][["date", "party", "doc_ref", "debit"]]
    cr = known[(known.source == "CASH_RECEIPT") & (known.account == 1100)][["date", "doc_ref", "credit"]]
    # Amazon settlements carry their own reference (AMZ-MMDD): match them to invoices by amount
    amz_i = ar[ar.party == "Amazon Marketplace"].copy(); amz_r = known[(known.source == "CASH_RECEIPT") & (known.account == 1100) & (known.party == "Amazon Marketplace")]
    used = set(); rows = []
    for r in amz_r.sort_values("date").itertuples():
        cand = amz_i[(amz_i.date <= r.date) & ~amz_i.doc_ref.isin(used)]
        hit = cand[abs(cand.debit - r.credit) < 0.01]
        if len(hit): docs = [hit.doc_ref.iloc[0]]
        else:   # one settlement can pay two weekly invoices (marine + outdoor)
            docs = next(([x.doc_ref, y.doc_ref] for x in cand.itertuples() for y in cand.itertuples()
                         if x.doc_ref < y.doc_ref and abs(x.debit + y.debit - r.credit) < 0.01), [])
        for dref in docs:
            used.add(dref); rows.append(dict(date=r.date, doc_ref=dref, credit=float(amz_i[amz_i.doc_ref == dref].debit.iloc[0])))
    cr = pd.concat([cr[~cr.index.isin(amz_r.index)], pd.DataFrame(rows, columns=["date", "doc_ref", "credit"])])
    paid = cr.groupby("doc_ref").agg(rdate=("date", "max"), received=("credit", "sum"))
    hist = ar.merge(paid, left_on="doc_ref", right_index=True)
    hist = hist[hist.date > A - pd.Timedelta(days=180)]
    lag = (hist.rdate - hist.date).dt.days.groupby(hist.party).median()
    net_rate = known[(known.source == "CASH_RECEIPT") & (known.account == 1000) & (known.party == "Amazon Marketplace")].debit.sum() / \
               known[(known.source == "CASH_RECEIPT") & (known.account == 1100) & (known.party == "Amazon Marketplace")].credit.sum()
    D("Amazon net settlement rate", round(net_rate, 4), "GL cash receipts, Amazon, YTD (net of marketplace fees)")
    for p, v in lag.items(): D(f"Collection days: {p}", float(v), "GL invoice date to receipt date, median, last 180 days")
    openar = ar.merge(paid, left_on="doc_ref", right_index=True, how="left").fillna({"received": 0})
    openar["open"] = openar.debit - openar.received
    openar = openar[openar.open > 0.01]
    lags_all = (hist.rdate - hist.date).dt.days
    for r in openar.itertuples():
        age = (A - r.date).days
        if age > 90:                       # rule: AR older than 90 days is not forecast; listed for review
            D(f"Excluded from forecast (over 90 days): {r.doc_ref}", round(r.open, 2), f"{r.party}, invoice {r.date.date()}"); continue
        if "naive_overdue" in variant:     # first draft: median lag, anything past it lands a week after the as-of date
            exp = r.date + pd.Timedelta(days=float(lag.get(r.party, 42)))
            overdue = exp <= A
            if overdue: exp = A + pd.Timedelta(days=7)
        else:                              # conditional: median of this customer's past lags longer than the invoice's age
            cl = lags_all[(hist.party == r.party) & (lags_all > age)]
            overdue = len(cl) == 0
            exp = r.date + pd.Timedelta(days=float(cl.median())) if not overdue else A + pd.Timedelta(days=14)
        amt = r.open * (net_rate if r.party == "Amazon Marketplace" else 1)
        if scenario == "downside_inconsistent": amt *= scen          # error: scales cash from invoices already issued
        dealer = r.party != "Amazon Marketplace" and "web" not in r.party
        pd_ = biz(biz(exp).normalize() + pd.Timedelta(days=late)) if dealer and late else biz(exp)
        L(pd_, "Receipts: " + ("Amazon" if r.party == "Amazon Marketplace" else "Web" if "web" in r.party else "Dealers"),
          amt, f"open AR {r.doc_ref}" + (" (overdue: assumed +7 days)" if overdue else ""), key=f"{r.party}|{r.doc_ref}")
    dealer_lag = float(np.average(lag.drop([x for x in lag.index if x in ("Amazon Marketplace", "harborline.com web orders")], errors="ignore")))
    D("Collection days: new dealer invoices (average of dealers)", round(dealer_lag, 1), "derived from dealer medians")
    chan_lag = {"Dealer": dealer_lag, "E-commerce": float(lag.get("harborline.com web orders", 3)), "Marketplace": float(lag.get("Amazon Marketplace", 17))}
    for m in months:
        days = pd.bdate_range(pd.Period(m).start_time, pd.Period(m).end_time); days = days[days > A]
        alld = pd.bdate_range(pd.Period(m).start_time, pd.Period(m).end_time)
        for ch, total in rev[m].items():
            per = total / len(alld)
            for d in days:
                amt = per * (net_rate if ch == "Marketplace" else 1)
                L(biz(d + pd.Timedelta(days=chan_lag[ch] + (late if ch == "Dealer" else 0))), "Receipts: " + {"Dealer": "Dealers", "E-commerce": "Web", "Marketplace": "Amazon"}[ch], amt, f"new {ch} sales {m}",
                  kind="new_sales", month=m, key=ch, base_date=d)

    # ---------- disbursements: open AP ----------
    pay = known[(known.source == "AP_PAYMENT") & (known.account == 2000)][["date", "doc_ref", "debit"]]
    paid_ap = pay.groupby("doc_ref").debit.sum()
    apk = ap[ap.invoice_date <= A].copy()
    apk["paid"] = apk.invoice_no.map(paid_ap).fillna(0)
    apk["open"] = apk.amount_usd - apk.paid
    apk = apk[(apk.open > 0.01) & (apk.currency == "USD")]
    # check clearing lag from bank vs GL check payments
    ck = g[(g.source == "AP_PAYMENT") & (g.account == 1000) & g.description.str.contains("Check")][["date", "description", "credit"]]
    ck["no"] = ck.description.str.extract(r"(\d+)")[0]
    bk = bank[bank.description.str.startswith("CHECK")].copy(); bk["no"] = bk.description.str.extract(r"(\d+)")[0]
    m_ = ck.merge(bk[["no", "date"]], on="no", suffixes=("_gl", "_bank"))
    m_ = m_[m_.date_bank <= A]
    clear = float((m_.date_bank - m_.date_gl).dt.days.median())
    D("Check clearing days (median)", clear, "GL check date to bank clearing date, checks cleared by as-of date")
    if rec_items is not None:   # the Reconciler's month-end list: everything in the books that the bank hasn't seen yet
        if not month_end(A):
            raise ValueError(f"reconciling items are month-end lists; {A.date()} is not a month end. Reconcile at the as-of date, or run without them")
        ri = sf.table(rec_items, parse_dates=["date"])
        recs = os.path.join(os.path.dirname(rec_items), os.path.basename(rec_items).replace("reconciling_items_", "reconciliations_"))
        if not os.path.exists(recs): raise ValueError(f"{os.path.basename(recs)} not found: the detail file is used only with the summary of the same reconciliation")
        summ = sf.table(recs); covered = set(summ.month); M = A.strftime("%Y-%m")
        if M not in covered:
            raise ValueError(f"{os.path.basename(rec_items)} covers {sorted(covered)}, not {M}: period not covered (not the same as no open items)")
        # the detail must be the same reconciliation as the summary: count and signed sum on each side, and the summary's own identity
        s_ = summ[summ.month == M].iloc[0]; det = ri[ri.month == M]; c = lambda x: int(round(float(x) * 100))
        chk = [("ledger", int(s_.n_ledger_items), s_.ledger_items_not_in_bank), ("bank", int(s_.n_bank_items), s_.bank_items_not_in_ledger)]
        bad = [f"{side}: summary {n} items {tot:+,.2f}, detail {len(det[det.side == side])} items {det[det.side == side].amount.sum():+,.2f}"
               for side, n, tot in chk if len(det[det.side == side]) != n or c(det[det.side == side].amount.sum()) != c(tot)]
        if c(s_.bank_balance + s_.ledger_items_not_in_bank) != c(s_.adjusted_bank) or c(s_.adjusted_bank) != c(s_.adjusted_book) or c(s_.difference) != 0:
            bad.append("summary does not reconcile on its own")
        # the summary must be the one for this statement and this ledger: both sides rebuilt from their components, in cents
        if (summ.month == M).sum() != 1: bad.append(f"{(summ.month == M).sum()} summary rows for {M} (needs exactly one)")
        st_bal = statement_balance(bank, A)
        if c(st_bal) != c(s_.bank_balance): bad.append(f"statement balance at {A.date()} {st_bal:,.2f} is not the reconciliation's bank balance {s_.bank_balance:,.2f}")
        if c(s_.book_balance) + c(s_.bank_items_not_in_ledger) != c(s_.adjusted_book): bad.append("book side does not rebuild: book balance + bank items is not the adjusted book balance")
        gl1000 = g[(g.account == 1000) & (g.date <= A)]; led = round(float(gl1000.debit.sum() - gl1000.credit.sum()), 2)
        if c(led) != c(s_.book_balance): bad.append(f"reconciliation's book balance {s_.book_balance:,.2f} is not account 1000 in the ledger at {A.date()} ({led:,.2f})")
        if bad: raise ValueError(f"{os.path.basename(rec_items)} does not match {os.path.basename(recs)} for {M}: " + "; ".join(bad) + ". Forecast not built")
        D("Reconciling items, ledger side (signed, tied to the summary)", round(float(s_.ledger_items_not_in_bank), 2),
          f"{os.path.basename(recs)}: {int(s_.n_ledger_items)} items, reconciled balance {s_.adjusted_bank:,.2f}; bank-side items ({int(s_.n_bank_items)}) are already in the statement balance")
        ri = ri[(ri.month == M) & (ri.side == "ledger")]
        D("Reconciling items carried in", len(ri), f"{os.path.basename(rec_items)}, {A.strftime('%Y-%m')}, ledger side")
        for r in ri.itertuples():
            if r.category == "Outstanding check":
                L(biz(max(r.date + pd.Timedelta(days=clear), A + pd.Timedelta(days=1))), "Payments: outstanding checks", r.amount, f"{r.description} written {r.date.date()} (reconciliation)")
            else:
                L(biz(A + pd.Timedelta(days=1)), "Receipts: Dealers" if r.amount > 0 else "Payments: in transit", r.amount, f"{r.category}: {r.party} {r.ref} (reconciliation)")
    else:                       # no reconciliation supplied: derive outstanding checks from the ledger and the bank
        outst = ck[(ck.date <= A) & ~ck.no.isin(bk[bk.date <= A].no)]
        for r in outst.itertuples(): L(biz(max(r.date + pd.Timedelta(days=clear), A + pd.Timedelta(days=1))), "Payments: outstanding checks", -r.credit, f"check {r.no} written {r.date.date()}")
    for r in apk.itertuples():
        d = max(r.due_date, A + pd.Timedelta(days=1))
        if r.vendor_name in CHECK_VENDORS: d = d + pd.Timedelta(days=clear)
        cat = "Payments: inventory" if r.gl_account == 1200 else "Payments: freight" if r.vendor_name in FREIGHT else "Payments: operating vendors"
        L(biz(d), cat, -r.open, f"open AP {r.invoice_no} due {r.due_date.date()}", key=f"{r.vendor_name}|{r.invoice_no}")

    # ---------- new purchases (invoices dated after as-of) ----------
    t3 = ap[(ap.invoice_date > A - pd.DateOffset(months=3)) & (ap.invoice_date <= A) & (ap.currency == "USD")]
    rev3 = sales[(sales.period > (pd.Period(last_closed) - 3).strftime("%Y-%m")) & (sales.period <= last_closed) & (sales.entity == "HSC-US")].revenue_usd.sum()
    if not month_end(A):   # numerator on the same three closed months as the denominator
        t3 = ap[(ap.invoice_date > (pd.Period(last_closed) - 3).end_time) & (ap.invoice_date <= pd.Period(last_closed).end_time) & (ap.currency == "USD")]
    inv = t3[t3.gl_account == 1200]; fr = t3[t3.vendor_name.isin(FREIGHT)]
    # the ratios divide by HSC-US revenue of the last three closed months: a base of zero (or not a number) has no ratio. It is
    # never replaced by zero or by another period on the engine's own initiative: the forecast stops and says what to supply.
    if not (np.isfinite(rev3) and rev3 > 0) and inv_ratio_override is None:
        lo = (pd.Period(last_closed) - 2).strftime("%Y-%m")
        raise ValueError(f"purchase ratios undefined, forecast not built: HSC-US revenue for {lo} to {last_closed} is {rev3:,.2f}, so "
                         "'Inventory purchases / HSC-US revenue' and 'Freight invoices / HSC-US revenue' have no base. Supply an approved "
                         "alternative (a documented inventory ratio as an override, or another base period) and record it in the Assumption Log")
    if not (np.isfinite(rev3) and rev3 > 0):
        raise ValueError(f"freight ratio undefined, forecast not built: HSC-US revenue for the three months to {last_closed} is {rev3:,.2f}; the inventory ratio was overridden, 'Freight invoices / HSC-US revenue' has no base")
    inv_ratio = inv.amount_usd.sum() / rev3; fr_ratio = fr.amount_usd.sum() / rev3
    if inv_ratio_override is not None: inv_ratio = inv_ratio_override
    D("Inventory purchases / HSC-US revenue (last 3 months)", round(inv_ratio, 4), "AP register, inventory account 1200, USD vendors")
    D("Freight invoices / HSC-US revenue (last 3 months)", round(fr_ratio, 4), "AP register, UPS, FedEx, Seaboard; HSC-US revenue includes Canadian sales and excludes sales booked by HSC-UK")
    apA = ap[ap.invoice_date <= A]   # only invoices known on the as-of date
    terms = ((apA.due_date - apA.invoice_date).dt.days).groupby(apA.vendor_name).median()
    def spread(group, ratio, cat, label, rev_scale=True):
        share = group.groupby("vendor_name").amount_usd.sum(); share = share / share.sum()
        for m in months:
            mrev = sum(rev[m].values()) if not (scenario == "downside_inconsistent") else sum(rev[m].values()) / scen  # error: purchases not cut
            days = pd.bdate_range(pd.Period(m).start_time, pd.Period(m).end_time)
            for d in days:
                if d <= A: continue
                for v, sh in share.items():
                    amt = mrev * ratio * sh / len(days)
                    if "double_count" in variant: pdate = d                      # error: paid when bought, on top of open AP
                    else:
                        pdate = d + pd.Timedelta(days=float(terms[v]))
                        if v in CHECK_VENDORS: pdate += pd.Timedelta(days=clear)
                    L(biz(pdate), cat, -amt, f"{label} {m} {v}", kind=label.replace(" ", "_"), month=m, key=v, base_date=d)
    spread(inv, inv_ratio, "Payments: inventory", "new purchases")
    spread(fr, fr_ratio, "Payments: freight", "new freight")

    # ---------- recurring operating vendors ----------
    other = t3[(t3.gl_account != 1200) & ~t3.vendor_name.isin(FREIGHT)]
    for v, grp in other.groupby("vendor_name"):
        monthly = grp.amount_usd.sum() / 3; dom = int(grp.invoice_date.dt.day.median())
        D(f"Recurring vendor: {v} (monthly)", round(monthly, 2), "AP register, average of last 3 months")
        for m in months:
            idate = pd.Period(m).start_time + pd.Timedelta(days=dom - 1)
            if idate <= A: continue
            if end_recurring and v in end_recurring and idate > pd.Timestamp(end_recurring[v]): continue   # contract replaces the monthly fee
            pdate = idate + pd.Timedelta(days=float(terms[v])) + (pd.Timedelta(days=clear) if v in CHECK_VENDORS else pd.Timedelta(0))
            L(biz(pdate), "Payments: operating vendors", -monthly, f"recurring {v} {m}", kind="recurring", month=m, key=v)
    if extra_lines is not None:
        for e in extra_lines: L(e["date"], e["category"], e["amount"], e["basis"], kind="contract", key=e["basis"])

    # ---------- payroll, loan, reimbursements, bank fees ----------
    pr = bank[(bank.date <= A) & bank.description.str.startswith("ADP WAGE")].tail(6).amount.mean()
    pf = bank[(bank.date <= A) & bank.description.str.startswith("ADP PAYROLL FEES")].tail(6).amount.mean()
    ex = bank[(bank.date <= A) & bank.description.str.contains("EXP REIMB")].tail(3).amount.mean()
    fee = bank[(bank.date <= A) & bank.description.str.contains("ANALYSIS FEE")].tail(3).amount.mean()
    D("Payroll per run (avg last 6)", round(pr, 2), "bank statement, ADP WAGE PAY; debited one business day before payday (15th and 30th)"); D("ADP fee per run", round(pf, 2), "bank statement")
    D("Expense reimbursements per month", round(ex, 2), "bank statement, last 3"); D("Bank analysis fee per month", round(fee, 2), "bank statement, last 3")
    D("Term loan payment", -72000.0, "C2 term loan, s.2.4: $72,000 on the 25th or next business day")
    for m in pd.period_range(A, end, freq="M"):
        st = m.start_time
        for day in (15, m.days_in_month if m.days_in_month < 31 else 30):
            d = prev_biz(st + pd.Timedelta(days=day - 1))
            if "payday_timing" not in variant: d = d - BDay(1)     # ADP debits the account one business day before payday
            L(d, "Payments: payroll", pr, "payroll", kind="payroll"); L(d, "Payments: payroll", pf, "ADP fee", kind="adp_fee")
        L(biz(st + pd.Timedelta(days=24)), "Payments: loan", -72000.0, "term loan C2", kind="loan")
        L(biz(st + pd.Timedelta(days=9)), "Payments: operating vendors", ex, "expense reimbursements", kind="reimb")
        L(biz(st + pd.Timedelta(days=7)), "Payments: bank fees", fee, "analysis fee", kind="bank_fee")

    params = dict(rev=rev, rev_source=rev_source, rev_total={m: sum(v.values()) / scen / us_share for m, v in rev.items()}, us_share=us_share, mix=mix.to_dict(), net_rate=net_rate, chan_lag=chan_lag,
                  inv_ratio=inv_ratio, fr_ratio=fr_ratio, inv_share=(inv.groupby("vendor_name").amount_usd.sum() / inv.amount_usd.sum()).to_dict(),
                  fr_share=(fr.groupby("vendor_name").amount_usd.sum() / fr.amount_usd.sum()).to_dict(), terms=terms.to_dict(), clear=clear,
                  payroll=pr, adp_fee=pf, reimb=ex, bank_fee=fee, scenario=scenario, scen=scen, late=late)
    build.params = params
    lines_df = pd.DataFrame(lines).sort_values("date")
    lines_df["week"] = ((lines_df.date - A).dt.days - 1) // 7 + 1
    opening = statement_balance(bank, A)
    D("Opening bank balance", opening, f"bank statement balance at {A.date()} (sorted by date and sequence, running balance checked)")
    return lines_df, pd.DataFrame(drivers), opening

def weekly(lines_df, opening, A, horizon_weeks=13):
    A = pd.Timestamp(A)
    w = lines_df.pivot_table(index="week", columns="category", values="amount", aggfunc="sum").reindex(range(1, horizon_weeks + 1)).fillna(0)
    w.insert(0, "week_start", [(A + pd.Timedelta(days=7 * (i - 1) + 1)).date() for i in w.index])
    rc = [c for c in w.columns if str(c).startswith("Receipts")]; pc = [c for c in w.columns if str(c).startswith("Payments")]
    w["Total receipts"] = w[rc].sum(axis=1); w["Total payments"] = w[pc].sum(axis=1)
    w["Net cash flow"] = w["Total receipts"] + w["Total payments"]
    w["Ending balance"] = opening + w["Net cash flow"].cumsum()
    return w.round(2)

def actual_weekly(data, A, horizon_weeks=13):
    A = pd.Timestamp(A); end = A + pd.Timedelta(days=7 * horizon_weeks)
    b = sf.read(f"{data}/bank_boa_operating_2026.csv").sort_values(["date", "bank_txn_id"], kind="stable")
    opening = statement_balance(b, A, upto=end)   # the actuals: every line read for the backtest is checked too
    b = b[(b.date > A) & (b.date <= end)].copy()
    b["week"] = ((b.date - A).dt.days - 1) // 7 + 1
    w = pd.DataFrame(index=range(1, horizon_weeks + 1))
    w["Total receipts"] = b[b.amount > 0].groupby("week").amount.sum(); w["Total payments"] = b[b.amount < 0].groupby("week").amount.sum()
    w = w.fillna(0); w["Net cash flow"] = w.sum(axis=1); w["Ending balance"] = opening + w["Net cash flow"].cumsum()
    return w.round(2), opening

if __name__ == "__main__":
    ap_ = argparse.ArgumentParser(); ap_.add_argument("data"); ap_.add_argument("asof")
    ap_.add_argument("--variant", default="base"); ap_.add_argument("--scenario", default="base")
    a = ap_.parse_args()
    lines, drivers, opening = build(a.data, a.asof, a.variant, a.scenario)
    tag = f"{a.asof}_{a.variant}_{a.scenario}"
    lines.to_csv(f"forecast_lines_{tag}.csv", index=False); drivers.to_csv(f"drivers_{a.asof}.csv", index=False)
    w = weekly(lines, opening, a.asof); w.to_csv(f"forecast_weekly_{tag}.csv")
    print(w[["week_start", "Total receipts", "Total payments", "Net cash flow", "Ending balance"]].to_string())
