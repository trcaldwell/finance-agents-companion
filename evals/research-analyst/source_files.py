"""source_files.py - The one place where this repository reads a CSV file.

Why it exists. A spreadsheet reader guesses: it decides what a column is from what it finds in it. One word in a column
of amounts turns every amount into text, and text "adds up" by being glued together (1633500 + 0 becomes 16335000). Two
columns with the same name are quietly renamed, and the second is never looked at. A month written 2026-08 with a space
after it is simply not August. None of these raises an error, and each one has produced a wrong figure that agreed with
its own check. So the rule here is the opposite of guessing:

  1. The file is read whole and checked whole, before any row is selected.
  2. What a column is comes from the contract below (SCHEMAS), never from the cells.
  3. The value that was checked is the value that is used: the checked column replaces the raw one, once, here.
  4. Anything that can't be read as what its column is stops the run, with the file, the file line and the column.
     Nothing is skipped, guessed, trimmed into shape or replaced by zero.

Structure first, once (snapshot): the file is read and parsed a single time; the header that is checked, the table that is
built and the line numbers in every message all come from that one parse. A NUL or other control character, a blank or
title line above the header, a record with too many or too few fields, broken quoting: the file is refused.

Two entry points:
  read(path)            a source export (the files under data/, the bank confirmations, the alias list): typed by contract.
  table(path, ...)      a file this repository wrote itself, or a table handed to a check: same structural checks (readable,
                        every column name once), then pandas' own reading, with any column named in `text` kept as written.

Column kinds: "text" (as written; an empty cell is a missing value; NA, null and None are text like any other),
"num" (a finite number), "int" (a whole number, no decimals), "period" (YYYY-MM), "date" (YYYY-MM-DD).
A "?" after the kind means the cell may be empty; a later check decides what an empty cell means for the month in hand.
Without it, an empty cell stops the run. A column that is empty in every row stops the run in either case (optional text
columns apart): that is an export that lost a column, not a file of missing values.

tools/check_source_reads.py fails if any program in this repository calls pandas.read_csv directly."""
import csv, io, math, os, re, sys
import pandas as pd

class SourceError(ValueError):
    """A file that can't be used as it is. The message names the file, the lines and the columns."""

PERIOD_RX = r"\d{4}-(0[1-9]|1[0-2])"   # a month is written YYYY-MM and nothing else
DATE_RX = r"\d{4}-\d{2}-\d{2}"

SCHEMAS = {
    "budget": dict(period="period", account="int?", account_name="text?", budget_usd="num?"),
    "trial_balance": dict(period="period", account="int?", account_name="text?", period_activity="num?", ending_balance="num?"),
    "chart_of_accounts": dict(account="int?", account_name="text?", type="text"),
    "gl": dict(line_id="int", je_id="text", date="date", entity="text", account="int", account_name="text?", description="text?", party="text?",
               doc_ref="text?", debit="num", credit="num", currency="text", amount_local="num?", fx_rate="num?", source="text"),   # an empty rate or local amount is judged line by line by the FX check
    "ap_register": dict(ap_id="text", vendor_id="text", vendor_name="text", invoice_no="text", invoice_date="date", due_date="date", gl_account="int",
                        amount_usd="num", currency="text", amount_local="num", description="text?", je_id="text?"),
    "vendor_master": dict(vendor_id="text", vendor_name="text", category="text", default_gl="int", terms_days="int", payment_method="text?"),
    "bank_usd": dict(bank_txn_id="text", date="date", description="text?", amount="num", balance="num"),
    "bank_gbp": dict(bank_txn_id="text", date="date", description="text?", amount_gbp="num", balance_gbp="num"),
    "prior_outstanding": dict(item="text", date="date", description="text?", amount="num"),
    "sales": dict(period="period", product_line="text", channel="text", region="text", revenue_usd="num"),
    "ar_aging": dict(invoice="text", invoice_date="date", customer="text", channel="text?", open_amount="num", days_outstanding="int", bucket="text?"),
    "ap_aging": dict(invoice_no="text", vendor="text", invoice_date="date", due_date="date", open_amount_usd="num", days_outstanding="int"),
    "contract_register": dict(contract_id="text", vendor_name="text", file="text?", gl_account="int", covered_charge="text?", amount_rule="text", amount_usd="num?",
                              valid_from="date", valid_to="date?"),
    "aliases": dict(bank_descriptor="text", vendor_name="text", approved_by="text?", approved_on="text?"),
    # the bank's confirmations: every cell is kept as written (an ID is text: 00057 is not 57); the FX check reads the values
    "fx_confirmations": dict(line_id="text?", confirmed_rate="text?", evidence="text?", confirmed_by="text?", confirmed_on="text?"),
}
FILES = [(r"budget_\d{4}(-\d{2}_normalized)?\.csv", "budget"), (r"trial_balance_monthly\.csv", "trial_balance"), (r"chart_of_accounts\.csv", "chart_of_accounts"),
         (r"gl_\d{4}\.csv", "gl"), (r"ap_invoice_register_\d{4}\.csv", "ap_register"), (r"vendor_master\.csv", "vendor_master"),
         (r"bank_boa_operating_\d{4}\.csv", "bank_usd"), (r"bank_barclays_gbp_\d{4}\.csv", "bank_gbp"), (r"bank_rec_\d{4}-\d{2}_outstanding\.csv", "prior_outstanding"),
         (r"sales_by_region_channel_\d{4}\.csv", "sales"), (r"ar_aging_\d{4}-\d{2}-\d{2}\.csv", "ar_aging"), (r"ap_aging_\d{4}-\d{2}-\d{2}\.csv", "ap_aging"),
         (r"aliases\.csv", "aliases"), (r"contract_register\.csv", "contract_register"), (r"fx_confirmations\.csv", "fx_confirmations")]
def kind_of(path):
    base = os.path.basename(str(path))
    return next((k for rx, k in FILES if re.fullmatch(rx, base)), None)

def _lines(idx, cap=6, d=None):
    """File line numbers for row labels of a table built by snapshot(): exact even with blank or multi-line records."""
    idx = list(idx); fl = (d.attrs.get("file_lines") if d is not None else None) or []
    at = lambda i: fl[i] if isinstance(i, (int,)) and 0 <= i < len(fl) else i + 2
    return ", ".join(str(at(i)) for i in idx[:cap]) + ("..." if len(idx) > cap else "")

def period_problems(d, name, window=None, col="period"):
    """The period labels of a monthly file, read once, before anyone asks whether a month has rows. `window` is the list of
    months (YYYY-MM) a caller is about to use; None means every month in the file. Cases kept apart:
    - a label that is no month at all (empty, 2027-00, text): the row can't be placed in time, so it could belong to any
      month: reported with its file line;
    - a month written another way (2027-1, '2027-01 ' with a space, 2027/01): reported by name with its file lines and
      accounts, and never read as "no row for that month". If the same account also has a row written the regular way,
      the message says so: once the label is read, that is a duplicate.
    Returns a list of problems (empty = every label is a regular month)."""
    per = d[col].map(lambda v: "" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
    canon = per.map(lambda v: bool(re.fullmatch(PERIOD_RX, v)))
    def loose(v):
        m = re.fullmatch(r"(\d{4})[-/.]?(\d{1,2})", v.strip())
        return f"{m.group(1)}-{int(m.group(2)):02d}" if m and 1 <= int(m.group(2)) <= 12 else None
    norm = per.map(loose); out = []
    undated = d.index[~canon & norm.isna()]
    if len(undated): out.append(f"{name}: {len(undated)} rows with no period or an impossible one, e.g. '{per[undated[0]]}' (file lines {_lines(undated, d=d)}): they can't be placed in time")
    for m in (sorted(set(norm[~canon & norm.notna()])) if window is None else window):
        var = d.index[~canon & (norm == m)]
        if not len(var): continue
        accts = sorted(set(str(a) for a in d.loc[var, "account"])) if "account" in d else []
        regular = set(str(a) for a in d.loc[canon & (per == m), "account"]) if "account" in d else set()
        both = sorted(set(accts) & regular)
        out.append(f"{name}: {len(var)} rows write {m} another way, e.g. '{per[var[0]]}' (file lines {_lines(var, d=d)}" + (f"; accounts {', '.join(accts[:8])}{'...' if len(accts) > 8 else ''}" if accts else "")
                   + f"): write the period as {m}, exactly. A row that can't be read is not evidence that the month has no row"
                   + (f"; accounts {', '.join(both)} also have a row written {m}, a duplicate once the label is read" if both else ""))
    return out

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")   # NUL and the other control characters; tab, line feed and carriage return are allowed

def snapshot(path, name=None, unnamed_ok=False):
    """The file read once, and parsed once: (column names, records, file line of each record). Every other view of the file
    (the header that is checked, the table that is built, the line numbers in a message) comes from this one parse, so
    two readers can never see two different files. Refused, with the file and the line:
    - a missing, empty, non-UTF-8 file;
    - a NUL or another control character anywhere (a reader may silently cut the cell there: 68<NUL>500.0 read as 68);
    - a first line that isn't the header (a blank line or a title above it: another reader would skip it and take the
      second line as the header, or the first data row);
    - a column name that is empty (unless unnamed_ok, for a table this repository wrote with its row index), written with
      spaces around it, or used twice (compared without case or spaces);
    - a record with more or fewer fields than the header (an extra field would otherwise be taken as a row label, and a
      missing one filled with nothing), and broken quoting.
    Blank lines after the header carry no record; they are skipped here, once, and the file lines stay exact."""
    name = name or os.path.basename(str(path))
    try: raw = open(path, "rb").read()
    except OSError as e: raise SourceError(f"{name} can't be read ({type(e).__name__}): the file is missing or not accessible")
    if not raw.strip(): raise SourceError(f"{name} is empty (0 bytes or blanks only): the export can't be read, which is not evidence that it has no rows; request it again")
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError: raise SourceError(f"{name} can't be read (not UTF-8 text; a workbook saved with a .csv name?): request the export again")
    m = CONTROL.search(text)
    if m:
        line = text.count("\n", 0, m.start()) + 1; col = m.start() - (text.rfind("\n", 0, m.start()) + 1) + 1
        raise SourceError(f"{name}: control character {m.group()!r} at line {line}, position {col}: a reader can cut the cell there, so no value of this file is used; request the export again")
    rd = csv.reader(io.StringIO(text, newline=""), strict=True); recs, lines = [], []
    try:
        for r in rd: recs.append(r); lines.append(rd.line_num)
    except csv.Error as e: raise SourceError(f"{name}: broken quoting at line {rd.line_num + 1} ({e}): the records can't be told apart; request the export again")
    if not recs or not any(c.strip() for c in recs[0]):
        raise SourceError(f"{name}: line 1 is blank: the column names must be on the first line (another reader would skip it and take the next line as the header)")
    cols = recs[0]; keys = [c.strip().lower() for c in cols]
    twice = sorted({c for c in keys if c and keys.count(c) > 1})
    if twice: raise SourceError(f"{name}: column name used more than once: " + "; ".join(f"'{c}' in columns {', '.join(str(i + 1) for i, k in enumerate(keys) if k == c)}" for c in twice)
                                + ". Two columns claim the same field: ask for a corrected export before using either")
    if any(not k for k in keys) and not (unnamed_ok and keys[0] == "" and keys.count("") == 1): raise SourceError(f"{name}: column {keys.index('') + 1} has no name")
    spaced = [c for c in cols if c != c.strip()]
    if spaced: raise SourceError(f"{name}: column name written with surrounding spaces: {', '.join(repr(c) for c in spaced)}")
    body, where = [], []
    for r, ln in zip(recs[1:], lines[1:]):
        if not r: continue                                   # a blank line: no record
        body.append(r); where.append(ln)
    wrong = [(ln, len(r)) for r, ln in zip(body, where) if len(r) != len(cols)]
    if wrong: raise SourceError(f"{name}: {len(wrong)} records don't have the {len(cols)} fields of the header, e.g. line {wrong[0][0]} has {wrong[0][1]} "
                                f"(lines {', '.join(str(w[0]) for w in wrong[:6])}{'...' if len(wrong) > 6 else ''}): a field would be shifted into the wrong column; request the export again")
    return cols, body, where

def header(path, name=None, unnamed_ok=False):
    """The column names, after every structural check of snapshot()."""
    return snapshot(path, name, unnamed_ok)[0]

def _frame(cols, body, where):
    d = pd.DataFrame(body, columns=cols, dtype=str) if body else pd.DataFrame({c: pd.Series(dtype=str) for c in cols})
    d.attrs["file_lines"] = list(where); return d

def _raw(path, name):
    return _frame(*snapshot(path, name))

def _num(v):
    try: f = float(v)
    except (TypeError, ValueError): return None
    return f if math.isfinite(f) and re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", v.strip()) and v == v.strip() else None
def _int(v):
    return int(v) if re.fullmatch(r"-?\d+", v) else (int(v[:-2]) if re.fullmatch(r"-?\d+\.0", v) else None)   # 1020 or 1020.0, never 1020.9
def _date(v):
    if not re.fullmatch(DATE_RX, v): return None
    t = pd.to_datetime(v, format="%Y-%m-%d", errors="coerce"); return None if pd.isna(t) else t

def typed(raw, schema, name, dates=True, check_periods=True):
    """A table read as text (every cell as written) turned into the columns the contract describes, or SourceError listing
    every cell that isn't what its column is. The typed column replaces the raw one: nothing downstream sees the text."""
    lacking = [c for c in schema if c not in raw.columns]
    if lacking: raise SourceError(f"{name} lacks the column(s) {', '.join(lacking)}: it can't be used")
    probs, out = [], raw.copy()
    if check_periods:
        for c, k in schema.items():
            if k.rstrip("?") == "period": probs += period_problems(raw, name, None, c)
    for c, k in schema.items():
        kind, blank_ok = k.rstrip("?"), k.endswith("?"); col = raw[c]; empty = col.map(lambda v: v.strip() == "")
        if len(col) and empty.all() and k != "text?":   # a column of the contract with nothing in it, in any row, is a failed export, even where single cells may be empty
            probs.append(f"{name}: column {c} is empty in every row"); continue
        if not blank_ok and empty.any() and kind != "period": probs.append(f"{name}: column {c} is empty in {int(empty.sum())} rows (file lines {_lines(raw.index[empty], d=raw)})")
        if kind == "text": out[c] = col.where(~empty, None); continue
        if kind == "period": out[c] = col; continue   # labels are judged by period_problems, above
        conv = {"num": _num, "int": _int, "date": _date}[kind]; val = col.map(lambda v: None if v.strip() == "" else conv(v))
        bad = ~empty & val.isna()
        if bad.any():
            what = {"num": "a number", "int": "a whole number", "date": "a date written YYYY-MM-DD"}[kind]
            probs.append(f"{name}: column {c} holds something other than {what} in {int(bad.sum())} rows, e.g. '{col[bad].iloc[0]}' (file lines {_lines(raw.index[bad], d=raw)})")
            continue
        if kind == "num": out[c] = pd.to_numeric(val, errors="coerce").astype("float64")
        elif kind == "int": out[c] = val.astype("int64") if not empty.any() else pd.to_numeric(val, errors="coerce").astype("float64")
        elif kind == "date": out[c] = pd.to_datetime(val) if dates else col
    for c in raw.columns:
        if c not in schema: out[c] = raw[c].where(raw[c].map(lambda v: v.strip() != ""), None)   # a column outside the contract stays text
    if probs: raise SourceError(f"{name} can't be used as it is: " + "; ".join(p[len(name) + 2:] if p.startswith(f"{name}: ") else p for p in probs))
    return out

def read(path, kind=None, dates=True, name=None):
    """A source export, typed by its contract. dates=False keeps date columns as the checked YYYY-MM-DD text."""
    name = name or os.path.basename(str(path)); kind = kind or kind_of(path)
    if kind not in SCHEMAS: raise SourceError(f"{name}: no contract for this file in source_files.SCHEMAS; add one before reading it")
    return typed(_raw(path, name), SCHEMAS[kind], name, dates=dates)

def table(path, text=(), name=None, **kw):
    """A file this repository wrote, or a table handed to a check. The file is read and parsed once by snapshot(), with all
    its structural checks; the records are then written back in one canonical form, which pandas reads with the given
    options (dates, types). That pandas reading is compared with the snapshot (same columns, same number of rows): two
    readings of one file that disagree stop the run. Columns named in `text` are kept exactly as written (IDs, codes)."""
    name = name or os.path.basename(str(path)); cols, body, where = snapshot(path, name, unnamed_ok=True)   # a table written with its row index has one unnamed column
    if text:
        kw["dtype"] = {**{c: str for c in text if c in cols}, **(kw.get("dtype") or {})} if not isinstance(kw.get("dtype"), type) else kw["dtype"]
        kw.setdefault("keep_default_na", False); kw.setdefault("na_values", {c: [""] for c in cols if c not in text} or None)
    buf = io.StringIO(); w = csv.writer(buf, lineterminator="\n"); w.writerow(cols); w.writerows(body); buf.seek(0)
    try: d = pd.read_csv(buf, **kw)
    except Exception as e: raise SourceError(f"{name} can't be read ({type(e).__name__}: {str(e)[:80]})")
    if len(d) != len(body) or ("index_col" not in kw and "usecols" not in kw and [str(c) for c in d.columns] != [c if c else f"Unnamed: {i}" for i, c in enumerate(cols)]):
        raise SourceError(f"{name}: two readings of this file disagree ({len(body)} records and columns {cols[:6]} against {len(d)} rows and {list(d.columns)[:6]}): nothing is used")
    d.attrs["file_lines"] = list(where); return d

def numbers(series, what):
    """A column that is about to be added up, as numbers, or SourceError. For tables read with table(): the sum is taken on
    what this returns, so the series that was checked is the series that is summed."""
    s = pd.to_numeric(series, errors="coerce")
    bad = s.isna() | ~s.map(lambda v: isinstance(v, (int, float)) and math.isfinite(v))
    if bad.any(): raise SourceError(f"{what}: {int(bad.sum())} values are not finite numbers, e.g. '{series[bad].iloc[0]}'")
    return s.astype("float64")

def gate(paths):
    """Read every file in `paths` by its contract and return the list of problems (empty = all usable). For a program that
    wants one verdict on its inputs before it starts, instead of failing on the first file it happens to open."""
    out = []
    for p in paths:
        try: read(p) if kind_of(p) else header(p)
        except SourceError as e: out.append(str(e))
    return out

def _clean_exit(kind, err, tb, _prev=sys.excepthook):
    """A program that doesn't handle SourceError itself still ends with the reason and no traceback, and never with code 0."""
    if isinstance(err, SourceError): print(f"SOURCE FILE NOT USABLE, nothing was computed: {err}"); sys.exit(2)
    _prev(kind, err, tb)
sys.excepthook = _clean_exit
