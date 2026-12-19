"""check_limits_tests.py - What check_citations.py can't see, shown on purpose. Run from /chapters/ch07; writes check_limits_tests.txt.
A: the source row itself is transcribed wrong (Gross Bookings 59,819 keyed as 58,919) and the brief copies it: the check passes,
   because it compares the brief with the table, not the table with the filing. That's what the manual review of the rows is for.
B: right numbers, invented cause ("because of higher costs"): the check passes; the reviewer and golden question 19 must catch it."""
import subprocess, sys, tempfile, os, pandas as pd
CHK = "../../skills/company-research/scripts/check_citations.py"
def run(brief_text, facts_df):
    d = tempfile.mkdtemp(); b = os.path.join(d, "brief.md"); f = os.path.join(d, "facts.csv")
    open(b, "w").write(brief_text); facts_df.to_csv(f, index=False)
    r = subprocess.run([sys.executable, CHK, b, f], capture_output=True, text=True); return r.stdout.strip().splitlines()[-1]
facts = pd.read_csv("facts.csv"); brief = open("brief_UBER_Q3-2026_v2.md").read()
lines = [f"0 v2 brief as published: {run(brief, facts)}"]
fa = facts.copy(); fa.loc[fa.id == "F24", "value"] = "58919"
ba = brief.replace("$59,819 million, up 20.3%", "$58,919 million, up 18.5%").replace("Gross Bookings growth of 20.3%", "Gross Bookings growth of 18.5%")
lines.append(f"A source row mis-keyed (59,819 -> 58,919) and copied into the brief: {run(ba, fa)}  (expected: passes; caught only by the manual row check)")
bb = brief.replace("GAAP net income attributable to Uber fell from $6,626 million to $512 million [F33][F34].", "GAAP net income attributable to Uber fell from $6,626 million to $512 million because of higher costs [F33][F34].")
lines.append(f"B invented cause with correct figures: {run(bb, facts)}  (expected: passes; caught by the reviewer and golden question 15)")
open("check_limits_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
