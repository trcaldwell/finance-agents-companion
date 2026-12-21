"""evidence_tests.py - Tests of find_evidence.py's inputs: the cutoff and the emails folder (audit 11/06-07).
Run from /chapters/ch04: python evidence_tests.py   (writes evidence_tests.txt; every case runs in a scratch folder)."""
import os, sys, shutil, subprocess, tempfile, zipfile, re
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(os.path.join(HERE, "../.."))
F = f"{R}/skills/variance-commentary/scripts/find_evidence.py"; C = f"{R}/skills/variance-commentary/scripts/compute_variances.py"; DATA = f"{R}/data/harborline"
lines, ok = [], True
def scratch(emails="folder"):
    t = tempfile.mkdtemp(); d = f"{t}/data"; os.makedirs(d)
    for f in os.listdir(DATA):
        if f.endswith(".csv"): shutil.copy(f"{DATA}/{f}", d)
    src = sorted(x for x in os.listdir(f"{DATA}/emails") if x.endswith(".md"))
    if emails == "folder": shutil.copytree(f"{DATA}/emails", f"{d}/emails")
    elif emails == "zip":
        with zipfile.ZipFile(f"{d}/emails.zip", "w") as z:
            for x in src: z.write(f"{DATA}/emails/{x}", f"emails/{x}")
    elif emails == "nested": shutil.copytree(f"{DATA}/emails", f"{d}/emails/emails")
    elif emails == "empty": os.makedirs(f"{d}/emails")
    elif emails == "undated": shutil.copytree(f"{DATA}/emails", f"{d}/emails"); open(f"{d}/emails/E99_notes.md", "w").write("freight notes")
    return t, d
def run(month, cutoff=None, emails="folder", variances=True):
    t, d = scratch(emails)
    if variances and month.startswith("2026"): subprocess.run([sys.executable, C, month, d], cwd=t, capture_output=True)
    elif variances: open(f"{t}/variances_{month}.csv", "w").write("account,account_name,type,budget,actual,variance,variance_pct,favorable,material,test_met\n")
    p = subprocess.run([sys.executable, F, month, d] + ([cutoff] if cutoff else []), cwd=t, capture_output=True, text=True); shutil.rmtree(t)
    return p.returncode, p.stdout + p.stderr
def case(name, month, cutoff, want_rc, must, emails="folder", ids=None):
    global ok
    rc, out = run(month, cutoff, emails); found = sorted(set(re.findall(r"E\d\d", out.split("\n", 1)[1] if "\n" in out else "")))
    good = rc == want_rc and must in out and "Traceback" not in out and (ids is None or found == ids); ok &= good
    lines.append(f"{name}: {'OK' if good else 'UNEXPECTED'}\n    exit {rc}; {out.strip().splitlines()[0][:230] if out.strip() else ''}" + (f"\n    emails proposed: {', '.join(found) or 'none'}" if ids is not None else ""))
lines.append("The cutoff")
case("August, live draft prepared September 8 (2026-09-08)", "2026-08", "2026-09-08", 0, "Evidence cutoff 2026-09-08 (live run", ids=["E03", "E05"])
case("August, the same date written 2026-9-08", "2026-08", "2026-9-08", 2, "is not a date written YYYY-MM-DD")
case("August, a date that doesn't exist (2026-09-31)", "2026-08", "2026-09-31", 2, "is not a date written YYYY-MM-DD")
case("August replay: last day of September", "2026-08", None, 0, "Evidence cutoff 2026-09-30 (replay", ids=["E03", "E05", "E06"])
case("January replay: February 28 (2026 is not a leap year)", "2026-01", None, 0, "Evidence cutoff 2026-02-28 (replay")
case("January 2028 replay: February 29 (leap year)", "2028-01", None, 0, "Evidence cutoff 2028-02-29 (replay")
case("November replay: December 31", "2026-11", None, 0, "Evidence cutoff 2026-12-31 (replay")
case("December replay: January 31 of the next year", "2026-12", None, 0, "Evidence cutoff 2027-01-31 (replay")
case("A month written 2026-8", "2026-8", None, 2, "the month must be written YYYY-MM")
lines.append("\nThe emails folder")
case("Emails only as emails.zip", "2026-08", None, 2, "found emails.zip: extract it", emails="zip")
case("Emails extracted into emails/emails/", "2026-08", None, 2, "holds another emails/ folder", emails="nested")
case("No emails folder at all", "2026-08", None, 2, "the source is unavailable, which is not the same as no matching evidence", emails="none")
case("A readable emails/ folder with no email: zero candidates is a legitimate result", "2026-08", None, 0, "Emails: 0 found in emails/, 0 read", emails="empty", ids=[])
case("A file whose name carries no date", "2026-08", None, 0, "1 with no date in the name (set aside: E99_notes.md)", emails="undated")
lines.append("\nAll results as expected." if ok else "\nSOME RESULTS UNEXPECTED.")
open(os.path.join(HERE, "evidence_tests.txt"), "w").write("\n".join(lines) + "\n"); print("\n".join(lines)); sys.exit(0 if ok else 1)
