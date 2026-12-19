"""check_debate.py - Strikes figures in a committee paper that its cited sources don't contain.
Usage: python check_debate.py evidence.json paper.md [emails_dir]
Sources: evidence-pack items cited as [P#], and emails cited as (email E#). A sentence with a figure must cite a source,
and each figure must appear in a cited source. Invoice numbers and years are not figures."""
import sys, re, json, glob, os
ev = json.load(open(sys.argv[1])); text = open(sys.argv[2]).read(); edir = sys.argv[3] if len(sys.argv) > 3 else "../../../data/harborline/emails"
items = {k.split()[0]: k + " " + json.dumps(v) for k, v in ev.items() if k[:1] == "P"}
emails = {os.path.basename(f).split("_")[0]: open(f).read() for f in glob.glob(f"{edir}/*.md")}
def nums(s): return {re.sub(r"[,$%]", "", x).rstrip(".") for x in re.findall(r"\$?\d[\d,]*(?:\.\d+)?%?", s)}
issues = 0
text = re.sub(r"\*\*Unsupported claims struck\.\*\*.*?(?=\n\n|\Z)", "", text, flags=re.S)   # quoted claims the chair struck
for s in re.split(r"(?<=[.;])\s+|\n+", text):
    if s.startswith("#") or not s.strip(): continue
    s2 = re.sub(r"\[P\d+\]|\(email E\d+\)|SI-\d+|E\d+|P\d+", "", s)
    figs = {n for n in nums(s2) if not re.fullmatch(r"(19|20)\d\d|[1-9]", n)}
    cp = re.findall(r"\[(P\d+)\]", s); ce = re.findall(r"\(email (E\d+)\)", s)
    if not figs: continue
    if not cp and not ce: print("UNCITED:", s.strip()[:150]); issues += 1; continue
    blob = (" ".join(items.get(c, "") for c in cp) + " ".join(emails.get(c, "") for c in ce)).replace(",", "")
    bad = [f for f in figs if f not in blob and str(float(f)) not in blob]
    if bad: print("NOT IN CITED SOURCE", bad, ":", s.strip()[:150]); issues += 1
print(f"{issues} issue(s)")
