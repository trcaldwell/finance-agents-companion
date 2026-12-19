"""contract_items.py - Cash items read from Harborline's contracts for a forecast starting after 2026-12-31.
Each item records the clause it comes from and how the payment date was derived. Edit only with the contract open."""
import pandas as pd
from pandas.tseries.offsets import BDay
def last_biz_on_or_before(d):
    d = pd.Timestamp(d); return d if d.weekday() < 5 else d - BDay(1)
ITEMS = [
    dict(item="Northbeam annual subscription 2027", amount=-162000.00, category="Payments: operating vendors",
         clause="C3 Renewal Fees: $162,000.00 invoiced in full on January 1, 2027, payable net fifteen (15) days",
         due=pd.Timestamp("2027-01-16"), rule="Jan 1 + 15 days = Sat Jan 16; pay last business day on or before"),
    dict(item="Keel & Compass volume rebate 2026", amount=-62255.25, category="Payments: operating vendors",
         clause="C5 s.6.1-6.2: 2% of 2026 net purchases ($3,112,762.64) if over $3,000,000; payable in cash by January 31",
         due=pd.Timestamp("2027-01-31"), rule="Sun Jan 31; pay last business day on or before"),
    dict(item="Bayview 2026 CAM shortfall", amount=-18420.00, category="Payments: operating vendors",
         clause="C1 s.5.2: shortfall payable within 15 days of statement; statement to be delivered January 29, 2027",
         due=pd.Timestamp("2027-02-13"), rule="Jan 29 + 15 days = Sat Feb 13; pay last business day on or before"),
]
END_RECURRING = {"Northbeam Planning Cloud": "2026-12-31"}   # C3: monthly fees end with the initial term
NOT_IN_WINDOW = [
    "C1 s.4.2: base rent rises 3% on July 1, 2027 (outside a forecast ending April 2027): rent stays $68,500.00",
    "C2 s.6.2: unrestricted cash of at least $1,500,000.00 at each month end (covenant test, not a cash item)",
]
def lines():
    return [dict(date=last_biz_on_or_before(i["due"]), category=i["category"], amount=i["amount"], basis=f'{i["item"]} ({i["clause"].split(":")[0]})') for i in ITEMS]
if __name__ == "__main__":
    for i in ITEMS: print(f'{i["item"]}: {i["amount"]:,.2f} on {last_biz_on_or_before(i["due"]).date()}  [{i["rule"]}]')
    for n in NOT_IN_WINDOW: print("Checked, no cash in window:", n)
