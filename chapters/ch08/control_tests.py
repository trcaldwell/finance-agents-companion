"""control_tests.py - Tests of the forecast's own controls (Chapter 8). One change per case, on copies.
Run from /chapters/ch08: python control_tests.py  (writes control_tests.txt)
The tests don't depend on what was run before them: each sandbox that needs "the workbook of an earlier attempt" is given
one (a fixture file under the workbook's name) when this folder has none, as after run_all.py, which archives the workbooks."""
import os, sys, shutil, subprocess, tempfile, json
import pandas as pd
REPO = os.path.abspath("../.."); sys.path.insert(0, f"{REPO}/skills/cash-forecast/scripts")
import forecast_engine as fe, contract_items as ci
D = f"{REPO}/data/harborline"; REC = f"{REPO}/chapters/ch06/reconciling_items_v2.csv"
out = []; ok = True
def say(s): print(s); out.append(s)
def check(name, cond, detail):
    global ok; ok &= cond; say(f"{name}: {'OK' if cond else 'UNEXPECTED'} - {detail}")

# F01: the aging tie-out runs before the forward forecast is delivered, and stops on an unexplained difference.
# Each case starts from a clean copy that still holds the outputs of an earlier, good run: after a stop, no forward
# forecast may be left in place, and the earlier one must be in history/ with its own attempt record.
import tie_out_agings as ta
def sandbox():
    t = tempfile.mkdtemp()
    for p in ["data", "skills"]: shutil.copytree(f"{REPO}/{p}", f"{t}/{p}")
    os.makedirs(f"{t}/chapters/ch06"); shutil.copy(REC, f"{t}/chapters/ch06/"); shutil.copy(REC.replace("reconciling_items_", "reconciliations_"), f"{t}/chapters/ch06/")
    shutil.copytree(".", f"{t}/chapters/ch08", ignore=shutil.ignore_patterns("control_tests*", "history"))
    wbk = f"{t}/chapters/ch08/forecast_13w_2026-12-31.xlsx"   # the earlier attempt's workbook the cases start from: this folder's, or a fixture
    if not os.path.exists(wbk): open(wbk, "wb").write(b"fixture: stands for the workbook of an earlier attempt (control_tests.py)")
    return t
def run_case(name, change, expect_code=2):
    t = sandbox(); change(t)
    r = subprocess.run([sys.executable, "run_all.py"], cwd=f"{t}/chapters/ch08", capture_output=True, text=True)
    fwd = os.path.exists(f"{t}/chapters/ch08/forecast_lines_2026-12-31.csv"); hist = glob.glob(f"{t}/chapters/ch08/history/attempt_*/forecast_lines_2026-12-31.csv")
    msg = [x for x in (r.stdout + r.stderr).strip().splitlines() if x.startswith("- ") or "NOT DELIVERED" in x or "Error" in x]
    good = r.returncode == expect_code and (fwd if expect_code == 0 else not fwd) and len(hist) == 1
    check(name, good, f"exit {r.returncode}; forward forecast in place: {fwd}; earlier run kept in history: {len(hist)}; {'; '.join(msg[:3])[:260]}")
    shutil.rmtree(t)
def edit(t, f, fn):
    p = f"{t}/data/harborline/{f}" if "/" not in f else f"{t}/{f}"; d = pd.read_csv(p); fn(d).to_csv(p, index=False)
import glob
def northfork(d): d.loc[d[d.vendor.str.contains("Northfork")].index[0], "open_amount_usd"] += 1000; return d
run_case("F01 AP aging: first Northfork item +$1,000", lambda t: edit(t, "ap_aging_2026-12-31.csv", northfork))
run_case("F01 AP aging: first row duplicated (003-2611-1295)", lambda t: edit(t, "ap_aging_2026-12-31.csv", lambda d: pd.concat([d.iloc[[0]], d])))
run_case("F01 AP aging: second row replaced by a copy of the first", lambda t: edit(t, "ap_aging_2026-12-31.csv", lambda d: pd.concat([d.iloc[[0, 0]], d.iloc[2:]])))
def ar_cent(d):
    m = ~d.customer.str.contains("UK|Amazon") & (d.days_outstanding <= 90); d.loc[m, "open_amount"] = (d.loc[m, "open_amount"] + 0.01).round(2); return d
run_case("F07 AR aging: +$0.01 on every dealer and web item", lambda t: edit(t, "ar_aging_2026-12-31.csv", ar_cent))
run_case("F07 AP aging at December 31 missing", lambda t: os.remove(f"{t}/data/harborline/ap_aging_2026-12-31.csv"))
run_case("F01 Base case, earlier outputs present", lambda t: None, expect_code=0)
# F05b: a stop of another kind (the reconciliation detail doesn't match its summary) still ends the attempt, and no workbook
# of an earlier attempt is left where a validated forecast would be
t = sandbox(); p_ = f"{t}/chapters/ch06/reconciling_items_v2.csv"; d_ = pd.read_csv(p_); d_[d_.month != "2026-12"].to_csv(p_, index=False)
r = subprocess.run([sys.executable, "run_all.py"], cwd=f"{t}/chapters/ch08", capture_output=True, text=True)
att = json.load(open(f"{t}/chapters/ch08/attempt.json")); left = sorted(glob.glob(f"{t}/chapters/ch08/forecast_13w_*")) + sorted(glob.glob(f"{t}/chapters/ch08/forecast_lines_2026-12-31.csv"))
check("F05 December reconciling items removed: attempt record and workbooks", r.returncode != 0 and att["status"] == "FAILED" and not left and bool(glob.glob(f"{t}/chapters/ch08/history/attempt_*/forecast_13w_2026-12-31.xlsx")),
      f"exit {r.returncode}; attempt status {att['status']} ({att.get('reason', '')[:90]}); workbooks or forward forecast left in place: {len(left)}")
shutil.rmtree(t)

# F02: the opening must be the reconciliation's bank balance, and both adjusted balances must rebuild
def rec_or_data(name, data_fn=None, summ_fn=None):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); shutil.copy(REC, t); sp = REC.replace("reconciling_items_", "reconciliations_"); shutil.copy(sp, t)
    if data_fn: data_fn(f"{t}/d")
    if summ_fn: x = pd.read_csv(f"{t}/{os.path.basename(sp)}"); summ_fn(x).to_csv(f"{t}/{os.path.basename(sp)}", index=False)
    try: fe.build(f"{t}/d", "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=f"{t}/{os.path.basename(REC)}"); check(name, False, "accepted")
    except ValueError as e: check(name, True, f"refused: {str(e)[:230]}")
    shutil.rmtree(t)
def shift_boa(d):
    b = pd.read_csv(f"{d}/bank_boa_operating_2026.csv"); b["balance"] = (b.balance + 100000).round(2); b.to_csv(f"{d}/bank_boa_operating_2026.csv", index=False)
rec_or_data("F02 Every BoA statement balance +$100,000 (continuity intact)", data_fn=shift_boa)
rec_or_data("F02 December book balance in the summary +$100,000", summ_fn=lambda x: x.assign(book_balance=x.book_balance.where(x.month != "2026-12", x.book_balance + 100000)))

# F03b: the sales history and a new budget account
def sales_case(name, fn, asof="2026-12-31", file="sales_by_region_channel_2026.csv"):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/{file}"; d = pd.read_csv(p); fn(d).to_csv(p, index=False)
    try: fe.build(f"{t}/d", asof); check(name, False, "accepted")
    except ValueError as e: check(name, True, f"refused: {str(e)[:200]}")
    shutil.rmtree(t)
sales_case("F03 January 2026 Dealer rows removed", lambda d: d[~((d.period == "2026-01") & (d.channel == "Dealer"))])
sales_case("F03 January 2026 rows present, every amount empty", lambda d: d.assign(revenue_usd=d.revenue_usd.where(d.period != "2026-01")))
sales_case("F03 October budget: $200,000 on a new account 4999", lambda d: pd.concat([d, pd.DataFrame([dict(period="2026-10", account=4999, budget_usd=200000.0)])]), asof="2026-09-30", file="budget_2026.csv")

# F01b-F03b: months, keys and sources of the sales history (audit 6)
t = sandbox(); p_ = f"{t}/data/harborline/sales_by_region_channel_2026.csv"; d_ = pd.read_csv(p_); d_[d_.period != "2026-11"].to_csv(p_, index=False)
r = subprocess.run([sys.executable, "run_all.py"], cwd=f"{t}/chapters/ch08", capture_output=True, text=True)
att = json.load(open(f"{t}/chapters/ch08/attempt.json")); left = glob.glob(f"{t}/chapters/ch08/forecast_13w_*") + glob.glob(f"{t}/chapters/ch08/forecast_lines_2026-12-31.csv")
check("F03 November 2026 missing from the sales history (full run)", r.returncode != 0 and att["status"] == "FAILED" and "2026-11" in att.get("reason", "") and not left,
      f"exit {r.returncode}; attempt {att['status']}: {att.get('reason', '')[60:200]}; workbooks or forward forecast left: {len(left)}")
shutil.rmtree(t)
sales_case("F03 January 2026 missing (first month)", lambda d: d[d.period != "2026-01"])
sales_case("F03 December 2026 missing at December 31 (last month)", lambda d: d[d.period != "2026-12"])
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/sales_by_region_channel_2026.csv"; d = pd.read_csv(p); d[d.period != "2026-12"].to_csv(p, index=False)
l11, _, o11 = fe.build(f"{t}/d", "2026-12-11"); a11, _, b11 = fe.build(D, "2026-12-11")
check("F03 December missing, mid-month run on December 11 (the open month is excluded)", abs(fe.weekly(l11, o11, "2026-12-11")["Ending balance"].iloc[-1] - fe.weekly(a11, b11, "2026-12-11")["Ending balance"].iloc[-1]) < 0.005, "same forecast as with the full file")
shutil.rmtree(t)
for label, val in (("empty", None), ("spaces", "   "), ("an unknown code", "GB")):
    sales_case(f"F02 Region of every UK row {label}, whole year", lambda d, v=val: d.assign(region=d.region.where(d.region != "UK", v)))
def no_file(name, f, asof="2026-12-31", fn=None):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); os.remove(f"{t}/d/{f}")
    if fn: fn(f"{t}/d")
    try: fe.build(f"{t}/d", asof); check(name, False, "accepted")
    except ValueError as e: check(name, True, f"refused: {str(e)[:150]}")
    shutil.rmtree(t)
def halve_jan(d):
    s = pd.read_csv(f"{d}/sales_by_region_channel_2026.csv"); s.loc[s.period == "2026-01", "revenue_usd"] /= 2; s.to_csv(f"{d}/sales_by_region_channel_2026.csv", index=False)
no_file("F03 Trial balance removed", "trial_balance_monthly.csv")
no_file("F03 Trial balance removed and January revenue halved", "trial_balance_monthly.csv", fn=halve_jan)
def bud4999(d):
    b = pd.read_csv(f"{d}/budget_2026.csv"); pd.concat([b, pd.DataFrame([dict(period="2026-10", account=4999, budget_usd=200000.0)])]).to_csv(f"{d}/budget_2026.csv", index=False)
no_file("F03 Chart of accounts removed, $200,000 on 4999 in the October budget", "chart_of_accounts.csv", asof="2026-09-30", fn=bud4999)
# F13: rows after the forecast date can't stop or change it; they are checked when their month is read
base9 = fe.weekly(*[fe.build(D, "2026-09-30")[i] for i in (0, 2)], "2026-09-30")["Ending balance"].iloc[-1]
for label, fn in (("a zero row for Marine / Distributor / Northeast added in December", lambda d: pd.concat([d, pd.DataFrame([dict(period="2026-12", product_line="Marine", channel="Distributor", region="Northeast", revenue_usd=0.0)])])),
                  ("the last December amount written as 'bad'", lambda d: d.assign(revenue_usd=d.revenue_usd.astype(object).where(d.index != d.index[-1], "bad")))):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/sales_by_region_channel_2026.csv"; fn(pd.read_csv(p)).to_csv(p, index=False)
    l9, _, o9 = fe.build(f"{t}/d", "2026-09-30"); w9 = fe.weekly(l9, o9, "2026-09-30")["Ending balance"].iloc[-1]
    try: fe.build(f"{t}/d", "2026-12-31"); dec = "accepted"
    except ValueError as e: dec = "refused"
    check(f"F13 {label}: September 30 forecast, then December 31", abs(w9 - base9) < 0.005 and dec == "refused", f"September week 13 {w9:,.2f} (unchanged: {abs(w9 - base9) < 0.005}); December 31: {dec}")
    shutil.rmtree(t)
# F04b (audit 7): no row reaches the drivers without passing the checks. One row added, a copy of the first combination for
# $1,000,000, with only its period changed; and the trial balance's revenue rows, one per account and month, read after the cut.
dup1 = lambda per: (lambda d: pd.concat([d, d.iloc[[0]].assign(period=per, revenue_usd=1000000.0)], ignore_index=True))
def named(name, fn, must, asof="2026-12-31", file="sales_by_region_channel_2026.csv"):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/{file}"; d = pd.read_csv(p); fn(d).to_csv(p, index=False)
    try: fe.build(f"{t}/d", asof); check(name, False, "accepted")
    except ValueError as e: check(name, all(m in str(e) for m in must), f"refused: {str(e)[45:240]}")
    shutil.rmtree(t)
named("F04 One $1,000,000 row added with period '2026-1'", dup1("2026-1"), ["'2026-1' for 2026-01", "file lines 434"])
named("F04 One $1,000,000 row added with period '2026-00'", dup1("2026-00"), ["'2026-00'", "can't be placed in time", "file lines 434"])
named("F04 One $1,000,000 row added with no period", dup1(None), ["can't be placed in time", "file lines 434"])
named("F04 One $1,000,000 row added with period '2026-01' (a duplicate key)", dup1("2026-01"), ["2026-01: 2 rows share a product/channel/region key", "434"])
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/sales_by_region_channel_2026.csv"; dup1("2027-1")(pd.read_csv(p)).to_csv(p, index=False)
lf, df_, of = fe.build(f"{t}/d", "2026-12-31"); l0, d0_, o0 = fe.build(D, "2026-12-31"); shutil.rmtree(t)
wf, w0 = fe.weekly(lf, of, "2026-12-31")["Ending balance"].iloc[-1], fe.weekly(l0, o0, "2026-12-31")["Ending balance"].iloc[-1]
dd = pd.DataFrame(d0_).set_index("driver"); PUB13 = json.load(open("results.json"))["forward"]["week13"]
check("F04 The same row dated '2027-1' (after the last closed month): not read", abs(wf - w0) < 0.005, f"week 13 {wf:,.2f}, unchanged")
check("F04 Ordinary file: 12 months, HSC-US share 89%, week 13 unchanged", dd.loc["Sales history checked", "value"] == 12 and round(float(dd.loc["HSC-US share of consolidated revenue (YTD)", "value"]), 2) == 0.89 and abs(PUB13 - 4057985.22) < 0.005,
      f"months {dd.loc['Sales history checked', 'value']}, share {float(dd.loc['HSC-US share of consolidated revenue (YTD)', 'value']):.4f}, published week 13 (results.json) {PUB13:,.2f}")
# F01c (audit 8): a key typed with a stray space must not pass as a new combination and hide a duplicate. File line 7 is
# January, Marine, Dealer, UK (113,632.79); file line 2 is January, Marine, Dealer, Northeast (247,926.10). Totals unchanged.
def moved(col, val):   # $100,000 taken from the UK row and added as one more row whose key repeats line 2, with `col` written as `val`
    def f(d):
        d = d.copy(); d.loc[5, "revenue_usd"] = round(d.loc[5, "revenue_usd"] - 100000.0, 2)
        return pd.concat([d, d.iloc[[0]].assign(revenue_usd=100000.0, **{col: val})], ignore_index=True)
    return f
def split2(col, val):   # line 2 split in two rows of the same key, the second with `col` written as `val`: no dollars move at all
    def f(d):
        d = d.copy(); d.loc[0, "revenue_usd"] = round(d.loc[0, "revenue_usd"] - 100000.0, 2)
        return pd.concat([d, d.iloc[[0]].assign(revenue_usd=100000.0, **{col: val})], ignore_index=True)
    return f
named("F01 $100,000 moved from UK to a 434th row keyed 'Northeast ' (trailing space)", moved("region", "Northeast "), ["region:", "'Northeast '", "file lines 434", "2026-01: 2 rows share a product/channel/region key (file lines 2, 434)"])
named("F01 The same row keyed 'Northeast' (no space)", moved("region", "Northeast"), ["2026-01: 2 rows share a product/channel/region key (file lines 2, 434)"])
named("F01 The same row with channel 'Dealer '", moved("channel", "Dealer "), ["channel:", "'Dealer '", "file lines 434", "(file lines 2, 434)"])
named("F01 The same row with product ' Marine'", moved("product_line", " Marine"), ["product_line:", "' Marine'", "file lines 434", "(file lines 2, 434)"])
named("F01 Line 2 split into $147,926.10 and $100,000.00, the second keyed 'Northeast '", split2("region", "Northeast "), ["'Northeast '", "(file lines 2, 434)"])
named("F01 Line 2 split, the second with channel 'Dealer '", split2("channel", "Dealer "), ["'Dealer '", "(file lines 2, 434)"])
named("F01 Every 'UK' written 'UK ' all year (no duplicate, still not the case's value)", lambda d: d.assign(region=d.region.replace("UK", "UK ")), ["region: 72 rows write a value of the case's list with extra spaces"])
# F07 (audit 8): a base of zero has no ratio. October to December sales and revenue set to zero, every combination kept.
def zero_q4(dd):
    s_ = pd.read_csv(f"{dd}/sales_by_region_channel_2026.csv"); s_.loc[s_.period >= "2026-10", "revenue_usd"] = 0.0; s_.to_csv(f"{dd}/sales_by_region_channel_2026.csv", index=False)
    t_ = pd.read_csv(f"{dd}/trial_balance_monthly.csv"); t_.loc[(t_.period >= "2026-10") & t_.account.isin([4000, 4010]), "period_activity"] = 0.0; t_.to_csv(f"{dd}/trial_balance_monthly.csv", index=False)
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); zero_q4(f"{t}/d")
try: fe.build(f"{t}/d", "2026-12-31"); check("F07 October to December 2026 sales and revenue at zero", False, "accepted")
except ValueError as e: check("F07 October to December 2026 sales and revenue at zero", all(m in str(e) for m in ["purchase ratios undefined", "2026-10 to 2026-12", "HSC-US revenue", "Assumption Log"]), f"refused: {str(e)[:230]}")
except Exception as e: check("F07 October to December 2026 sales and revenue at zero", False, f"crashed: {type(e).__name__}: {e}")
shutil.rmtree(t)
# F01d (audit 9): a budget month that can't be read is not a missing budget. A 2027 budget arrives: January 2026's rows copied
# as January 2027 (file lines 230 onwards), with the period written right, then wrong; then the same with the
# two revenue accounts at zero. Forward forecast as published (contracts and reconciling items included), no override.
import build_workbook as bw
from openpyxl import load_workbook
def budget27(per="2027-01", zero=False, only=None, extra=None):
    def f(b):
        j = b[b.period == "2026-01"].copy(); j["period"] = per
        if only is not None: j = j[j.account.isin(only)]
        if zero: j.loc[j.account.isin([4000, 4010]), "budget_usd"] = 0.0
        return pd.concat([b, j] + ([extra(b)] if extra else []), ignore_index=True)
    return f
def fwd(fn):   # (driver name, January revenue, week 13) or the refusal
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/budget_2026.csv"; fn(pd.read_csv(p)).to_csv(p, index=False)
    try:
        l, dr, o = fe.build(f"{t}/d", "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC)
        j = pd.DataFrame(dr); j = j[j.driver.str.startswith("Revenue 2027-01")].iloc[0]
        return j.driver, float(j.value), float(fe.weekly(l, o, "2026-12-31")["Ending balance"].iloc[-1]), None
    except ValueError as e: return None, None, None, str(e)
    finally: shutil.rmtree(t)
for name, fn, exp in [("F01 No 2027 budget (the published case)", lambda b: b, ("no budget; same month prior year", 2755170.00, 4057985.22)),
                      ("F01 January 2027 budget, period '2027-01'", budget27(), ("budget, consolidated", 2722500.00, 4048823.97)),
                      ("F01 January 2027 budget with revenue accounts at zero, period '2027-01'", budget27(zero=True), ("budget, consolidated", 0.00, 3285338.10)),
                      ]:
    drv, val, w13, err = fwd(fn); good = err is None and exp[0] in drv and abs(val - exp[1]) < 0.005 and abs(w13 - exp[2]) < 0.005
    check(name, good, f"{drv}: {val:,.2f}; week 13 {w13:,.2f}" if err is None else f"refused: {err[:200]}")
def as_text(fn, ints=True, pending=False, reverse=False, dupcol=False):
    """The budget as an export could carry it: amounts without decimals, one word in an amount cell of another month, the two
    revenue rows in the other order, a second column with the same name."""
    def f(b):
        b = fn(b); j = b[b.period == "2027-01"]; b = pd.concat([b[b.period != "2027-01"], j.iloc[::-1] if reverse else j], ignore_index=True)
        b["budget_usd"] = b.budget_usd.map(lambda v: str(int(v)) if ints and float(v).is_integer() else str(v))
        if pending: b.loc[(b.period == "2026-08") & (b.account == 6100), "budget_usd"] = "pending"
        if dupcol: b.insert(len(b.columns), "second", "999"); b = b.rename(columns={"second": "budget_usd"})
        return b
    return f
def rev27(a4000=1633500.0, a4010=0.0):
    def f(b):
        b = budget27()(b); b.loc[(b.period == "2027-01") & (b.account == 4000), "budget_usd"] = a4000; b.loc[(b.period == "2027-01") & (b.account == 4010), "budget_usd"] = a4010; return b
    return f
import csv
def direct_sum(fn):   # the two revenue accounts added straight from the file, without the forecast's reader
    t = tempfile.mkdtemp(); p = f"{t}/b.csv"; fn(pd.read_csv(f"{D}/budget_2026.csv")).to_csv(p, index=False)
    tot = sum(float(r["budget_usd"]) for r in csv.DictReader(open(p)) if r["period"] == "2027-01" and r["account"] in ("4000", "4010")); shutil.rmtree(t); return tot
# Audit 10/02: the amounts that are added are the amounts that were checked. One word in an amount cell of another month once
# turned the whole column into text, and 1633500 + 0 into 16335000, delivered. Each accepted case is compared with the sum
# taken straight from the file.
for name, fn, exp in [("F01 January 2027 budget 1,633,500 + 0, amounts exported without decimals", as_text(rev27()), (1633500.00, 3743429.16)),
                      ("F01 The same, the two revenue rows in the other order", as_text(rev27(), reverse=True), (1633500.00, 3743429.16)),
                      ("F01 January 2027 budget 1,633,500 + 1,089,000, without decimals", as_text(rev27(a4010=1089000.0)), (2722500.00, 4048823.97)),
                      ("F01 January 2027 budget 1,633,500 + 1,089,000, with decimals", as_text(rev27(a4010=1089000.0), ints=False), (2722500.00, 4048823.97))]:
    drv, val, w13, err = fwd(fn); src = direct_sum(fn)
    check(name, err is None and abs(val - exp[0]) < 0.005 and abs(val - src) < 0.005 and abs(w13 - exp[1]) < 0.005, f"{drv}: {val:,.2f} (straight from the file: {src:,.2f}); week 13 {w13:,.2f}" if err is None else f"refused: {err[:200]}")
for name, fn, must in [("F01 1,633,500 + 0 without decimals, and the word 'pending' in the August 2026 budget of 6100", as_text(rev27(), pending=True), ["column budget_usd holds something other than a number", "'pending'", "file lines 142"]),
                       ("F01 1,633,500 + 1,089,000 without decimals, and 'pending' in August 2026", as_text(rev27(a4010=1089000.0), pending=True), ["column budget_usd holds something other than a number", "'pending'"]),
                       ("F01 1,633,500 + 1,089,000 with decimals, and 'pending' in August 2026", as_text(rev27(a4010=1089000.0), ints=False, pending=True), ["column budget_usd holds something other than a number"]),
                       ("F01 A second column named budget_usd", as_text(rev27(a4010=1089000.0), dupcol=True), ["column name used more than once: 'budget_usd' in columns 4, 5"]),
                       ("F01 A June 2026 row written '2026-6' (outside the forecast months: the file is still returned to its owner)", lambda b: pd.concat([b, b[b.period == "2026-06"].iloc[[0]].assign(period="2026-6")], ignore_index=True), ["write 2026-06 another way", "'2026-6'", "file lines 230"]),
                       ("F01 The same budget, every row written '2027-1'", budget27("2027-1"), ["write 2027-01 another way", "'2027-1'", "file lines 230", "accounts 4000, 4010", "not evidence that the month has no row"]),
                       ("F01 The same budget, every row written '2027-01 ' (trailing space)", budget27("2027-01 "), ["write 2027-01 another way", "'2027-01 '", "file lines 230"]),
                       ("F01 The zero budget, every row written '2027-1'", budget27("2027-1", zero=True), ["write 2027-01 another way", "'2027-1'", "accounts 4000, 4010"]),
                       ("F01 Regular January 2027 budget plus a second 4000 row written '2027-1'", budget27(extra=lambda b: b[(b.period == "2026-01") & (b.account == 4000)].assign(period="2027-1")), ["write 2027-01 another way", "accounts 4000 also have a row written 2027-01, a duplicate"]),
                       ("F01 One budget row with period '2027-00'", budget27(extra=lambda b: b.iloc[[0]].assign(period="2027-00")), ["no period or an impossible one", "'2027-00'", "can't be placed in time"]),
                       ("F01 One budget row with no period", budget27(extra=lambda b: b.iloc[[0]].assign(period=None)), ["no period or an impossible one", "can't be placed in time"])]:
    drv, val, w13, err = fwd(fn)
    check(name, err is not None and all(m in err for m in must), f"refused: {err[:300]}" if err else f"ACCEPTED: {drv}: {val:,.2f}; week 13 {w13:,.2f}")
t = sandbox(); p_ = f"{t}/data/harborline/budget_2026.csv"; budget27("2027-1", zero=True)(pd.read_csv(p_)).to_csv(p_, index=False)
r = subprocess.run([sys.executable, "run_all.py"], cwd=f"{t}/chapters/ch08", capture_output=True, text=True); att = json.load(open(f"{t}/chapters/ch08/attempt.json"))
check("F01 The zero budget written '2027-1', full run (run_all.py)", r.returncode != 0 and att["status"] == "FAILED" and "2027-01 another way" in att.get("reason", "") and not os.path.exists(f"{t}/chapters/ch08/forecast_lines_2026-12-31.csv"),
      f"exit {r.returncode}; attempt {att['status']}; forward forecast delivered: {os.path.exists(f'{t}/chapters/ch08/forecast_lines_2026-12-31.csv')}")
shutil.rmtree(t)
# F02 (audit 9): the workbook cites, month by month, the source the engine used. A budget for January 2027 only.
def wb_sources(fn):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/budget_2026.csv"; fn(pd.read_csv(p)).to_csv(p, index=False)
    bw.main(f"{t}/d", "2026-12-31", f"{t}/w.xlsx"); w = load_workbook(f"{t}/w.xlsx"); shutil.rmtree(t)
    inputs = {r[0].value: (r[1].value, r[2].value) for r in w["Inputs"].iter_rows(min_row=2) if r[0].value}; log1 = [c.value for c in w["Assumption Log"][2]]
    return inputs, log1
# the weeks in Assumption 1 are those of the first non-zero cash flow of each kind: 1/3/5 with January sales, 5/7/9 with January at zero
for name, fn, jan_val, jan_src, wks in [("F02 Workbook, no 2027 budget (the published case)", lambda b: b, 2755170.00, "No budget rows for 2027-01: actual sales of 2026-01", (1, 3, 5)),
                                   ("F02 Workbook, budget for January 2027 only", budget27(), 2722500.00, "Approved revenue budget for 2027-01, accounts 4000 and 4010", (1, 3, 5)),
                                   ("F02 Workbook, January 2027 budget with revenue at zero", budget27(zero=True), 0.00, "Approved revenue budget for 2027-01, accounts 4000 and 4010", (5, 7, 9))]:
    inputs, log1 = wb_sources(fn); v, src = inputs["Revenue 2027-01 (consolidated)"]; feb, mar = inputs["Revenue 2027-02 (consolidated)"][1], inputs["Revenue 2027-03 (consolidated)"][1]
    budgeted = "Approved" in jan_src
    good = (abs(float(v) - jan_val) < 0.005 and src.startswith(jan_src) and feb.startswith("No budget rows for 2027-02: actual sales of 2026-02") and mar.startswith("No budget rows for 2027-03: actual sales of 2026-03")
            and ("2027-01: approved revenue budget" in log1[1]) == budgeted and ("2027-01" in log1[1].split(": revenue = actual sales")[0]) != budgeted
            and all(f"{lab} first in week {w}" in log1[2] for lab, w in zip(("receipts from new sales", "freight payments", "inventory payments"), wks)))
    check(name, good, f"January {float(v):,.2f}, source: {src[:62]}; February: {feb[:50]}; Assumption 1: {log1[1][:150]} | {log1[2][:120]}")
TBF = "trial_balance_monthly.csv"; jan = lambda d, a: (d.period == "2026-01") & (d.account == a)
named("F10 Trial balance, January: account 4010 recoded 4000 (two rows of 4000, none of 4010)", lambda d: d.assign(account=d.account.where(~jan(d, 4010), 4000)), ["2026-01: revenue account 4000 has 2 rows", "2026-01: revenue account 4010 has 0 rows"], file=TBF)
def one_row(d):
    tot = d[jan(d, 4000) | jan(d, 4010)].period_activity.sum(); d = d.copy(); d.loc[jan(d, 4000), "period_activity"] = tot; d.loc[jan(d, 4010), "period_activity"] = None; return d
named("F10 Trial balance, January: both accounts' revenue on 4000, 4010 left empty", one_row, ["2026-01: revenue account 4010 has no numeric amount"], file=TBF)
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS")); p = f"{t}/d/{TBF}"; d = pd.read_csv(p)
d["period_activity"] = d.period_activity.astype(object); d.loc[(d.period == "2026-12") & (d.account == 4000), "period_activity"] = "bad"; d.to_csv(p, index=False)
l9, _, o9 = fe.build(f"{t}/d", "2026-09-30"); w9 = fe.weekly(l9, o9, "2026-09-30")["Ending balance"].iloc[-1]
try: fe.build(f"{t}/d", "2026-12-31"); dec = "accepted"
except ValueError as e: dec = "refused" if "2026-12: revenue account 4000 has no numeric amount" in str(e) else f"refused for another reason: {e}"
check("F10 Trial balance, December 4000 written as 'bad': September 30 forecast, then December 31", abs(w9 - base9) < 0.005 and abs(w9 - 5656327.68) < 0.005 and dec == "refused", f"September week 13 {w9:,.2f} (unchanged); December 31: {dec}")
shutil.rmtree(t)

# F04: a later month can't stop an earlier forecast; the backtest still checks the actuals it reads
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d", ignore=shutil.ignore_patterns("invoices", "emails", "ANSWERS"))
b = pd.read_csv(f"{t}/d/bank_boa_operating_2026.csv"); bad_id = b[b.date == "2026-12-15"].bank_txn_id.iloc[0]; b.loc[b.bank_txn_id == bad_id, "balance"] += 100; b.to_csv(f"{t}/d/bank_boa_operating_2026.csv", index=False)
l9, _, o9 = fe.build(f"{t}/d", "2026-09-30"); w9 = fe.weekly(l9, o9, "2026-09-30")["Ending balance"].iloc[-1]
try: fe.actual_weekly(f"{t}/d", "2026-09-30"); act = "accepted"
except ValueError as e: act = f"refused: {e}"
check(f"F04 December line {bad_id} balance +$100: September forecast, then its backtest actuals", abs(w9 - 5656327.68) < 0.005 and act.startswith("refused"), f"week-13 ending {w9:,.2f}; actuals: {act[:110]}")
shutil.rmtree(t)

# the document key: one number used by two suppliers is two documents
L = pd.DataFrame([dict(basis="open AP 77 due 2027-01-15", amount=-100.0, key="Alpha Co|77"), dict(basis="open AP 77 due 2027-01-20", amount=-250.0, key="Beta LLC|77")])
t = tempfile.mkdtemp()
pd.DataFrame([dict(invoice_no="77", vendor="Alpha Co", invoice_date="2026-12-01", due_date="2027-01-15", open_amount_usd=100.0, days_outstanding=30),
              dict(invoice_no="77", vendor="Beta LLC", invoice_date="2026-12-05", due_date="2027-01-20", open_amount_usd=250.0, days_outstanding=26)]).to_csv(f"{t}/ap_aging_2026-12-31.csv", index=False)
pd.DataFrame(columns=["invoice", "invoice_date", "customer", "channel", "open_amount", "days_outstanding", "bucket"]).to_csv(f"{t}/ar_aging_2026-12-31.csv", index=False)
s_, u_, _ = ta.tie_out(L, t, "2026-12-31", 0.85)
check("F01 Invoice number 77 used by two suppliers", s_["status"] == "PASS", f"{s_['status']}: {s_['ap_documents']:.0f} aging documents, {s_['engine_ap_documents']:.0f} engine documents")
shutil.rmtree(t)

# F05b: the detail file must be the same reconciliation as its summary
def rec_case(name, fn):
    t = tempfile.mkdtemp(); shutil.copy(REC, t); shutil.copy(REC.replace("reconciling_items_", "reconciliations_"), t); pth = f"{t}/{os.path.basename(REC)}"
    d = pd.read_csv(pth); fn(d).to_csv(pth, index=False)
    try: fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=pth); check(name, False, "accepted")
    except ValueError as e: check(name, True, f"refused: {str(e)[:220]}")
    shutil.rmtree(t)
rec_case("F05 Reconciling items: SI-52939 removed", lambda d: d[d.ref != "SI-52939"])
rec_case("F05 Reconciling items: all December items removed", lambda d: d[d.month != "2026-12"])
t = tempfile.mkdtemp(); shutil.copy(REC, t)
try: fe.build(D, "2026-12-31", rec_items=f"{t}/{os.path.basename(REC)}"); check("F05 Reconciling items without their summary file", False, "accepted")
except ValueError as e: check("F05 Reconciling items without their summary file", True, f"refused: {e}")
shutil.rmtree(t)

# F06b: a budgeted month must be complete; history is used only where there is no plan, and only if it exists
def bud_case(name, fn, asof="2026-09-30", file="budget_2026.csv"):
    t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d"); p = f"{t}/d/{file}"; d = pd.read_csv(p); fn(d).to_csv(p, index=False)
    try: fe.build(f"{t}/d", asof); check(name, False, "accepted")
    except ValueError as e: check(name, True, f"refused: {e}")
    shutil.rmtree(t)
bud_case("F06 Budget: October 4010 row removed", lambda d: d[~((d.period == "2026-10") & (d.account == 4010))])
bud_case("F06 Budget: October 4010 amount empty", lambda d: d.assign(budget_usd=d.budget_usd.where(~((d.period == "2026-10") & (d.account == 4010)))))
bud_case("F06 Budget: October 4010 row duplicated", lambda d: pd.concat([d, d[(d.period == "2026-10") & (d.account == 4010)]]))
bud_case("F06 No budget for 2027 and January 2026 sales removed", lambda d: d[d.period != "2026-01"], asof="2026-12-31", file="sales_by_region_channel_2026.csv")

# F03: a mid-month run reads only what existed on its date
try: fe.build(D, "2026-12-11", rec_items=REC); check("F03 December 11 run with the month-end reconciling items", False, "accepted")
except ValueError as e: check("F03 December 11 run with the month-end reconciling items", True, f"refused: {e}")
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d")
s = pd.read_csv(f"{t}/d/sales_by_region_channel_2026.csv"); s.loc[(s.period == "2026-09") & (s.region == "UK"), "revenue_usd"] *= 2; s.to_csv(f"{t}/d/sales_by_region_channel_2026.csv", index=False)
a_l, a_d, a_o = fe.build(D, "2026-09-11"); b_l, b_d, b_o = fe.build(f"{t}/d", "2026-09-11")
ea, eb = fe.weekly(a_l, a_o, "2026-09-11")["Ending balance"].iloc[-1], fe.weekly(b_l, b_o, "2026-09-11")["Ending balance"].iloc[-1]
check("F03 September 11 run, September UK sales doubled", abs(ea - eb) < 0.005, f"week-13 ending {ea:,.2f} vs {eb:,.2f}: the month not yet closed is not read ({a_d[a_d.driver.str.startswith('Last closed')].value.iloc[0]})")
shutil.rmtree(t)

# F04: the opening balance does not depend on the order of the statement file
t = tempfile.mkdtemp(); shutil.copytree(D, f"{t}/d")
b = pd.read_csv(f"{t}/d/bank_boa_operating_2026.csv"); b.iloc[::-1].to_csv(f"{t}/d/bank_boa_operating_2026.csv", index=False)
l1, _, o1 = fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC)
l2, _, o2 = fe.build(f"{t}/d", "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC)
w1, w2 = fe.weekly(l1, o1, "2026-12-31"), fe.weekly(l2, o2, "2026-12-31")
act1, _ = fe.actual_weekly(D, "2026-09-30"); act2, _ = fe.actual_weekly(f"{t}/d", "2026-09-30")
check("F04 Statement file in reverse order", o1 == o2 and (w1["Ending balance"] == w2["Ending balance"]).all() and act1.equals(act2),
      f"opening {o1:,.2f} vs {o2:,.2f}; forecast and September backtest actuals identical")
b = pd.read_csv(f"{D}/bank_boa_operating_2026.csv"); b.loc[b.index[100], "balance"] += 1; b.to_csv(f"{t}/d/bank_boa_operating_2026.csv", index=False)
try: fe.build(f"{t}/d", "2026-12-31"); check("F04 A running-balance break in the statement", False, "accepted")
except ValueError as e: check("F04 A running-balance break in the statement", True, f"refused: {e}")
shutil.rmtree(t)

# F05: a reconciliation for the wrong quarter is not "no open items"
for asof in ("2026-06-30", "2026-09-30"):
    try: fe.build(D, asof, rec_items=REC); check(f"F05 {asof} run with the Q4 reconciling items", False, "accepted: outstanding checks would be skipped")
    except ValueError as e: check(f"F05 {asof} run with the Q4 reconciling items", True, f"refused: {e}")

# F06: an approved zero is a value, not a missing budget
l0, d0, o0 = fe.build(D, "2026-12-31", extra_lines=ci.lines(), end_recurring=ci.END_RECURRING, rec_items=REC, revenue_override={"2027-01": 0.0})
jan_new = l0[(l0.kind == "new_sales") & (l0.month == "2027-01")].amount.sum()
open_ar0, open_ar1 = l0[l0.basis.str.startswith("open AR")].amount.sum(), l1[l1.basis.str.startswith("open AR")].amount.sum()
check("F06 January 2027 revenue overridden to zero", jan_new == 0 and abs(open_ar0 - open_ar1) < 0.005,
      f"new January sales receipts {jan_new:,.2f}; receipts from invoices already issued {open_ar0:,.2f} (unchanged); driver: {d0[d0.driver.str.startswith('Revenue 2027-01')].driver.iloc[0]}")
say("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open("control_tests.txt", "w").write("\n".join(out) + "\n")
sys.exit(0 if ok else 1)
