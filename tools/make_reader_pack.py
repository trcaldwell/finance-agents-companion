"""make_reader_pack.py - Builds harborline-reader-pack.zip: the files an agent may see, and no answer material.
Run from the repository root: python tools/make_reader_pack.py
Included: data/harborline/ without ANSWERS/, data/public-companies/links.md, templates/, platform-map/.
Excluded on purpose (answer material): data/harborline/ANSWERS/, evals/, chapters/ (finished outputs), evals/traps.md.
Skills and charters stay in the full repository: the book asks you to build them, then compare."""
import os, zipfile
OUT = "harborline-reader-pack.zip"
INCLUDE = ["data/harborline", "data/public-companies/links.md", "templates", "platform-map"]
n = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for item in INCLUDE:
        paths = [item] if os.path.isfile(item) else [os.path.join(d, f) for d, _, fs in os.walk(item) for f in fs]
        for p in sorted(paths):
            if "/ANSWERS/" in p.replace(os.sep, "/") + "/" and "ANSWERS" in p or "__pycache__" in p: continue
            z.write(p, os.path.join("harborline-reader-pack", p)); n += 1
    z.writestr("harborline-reader-pack/README.txt", "Reader pack for The AI Agents for Finance Bible: agent files only, no answer keys, test sets, or finished outputs.\nUpload only the files each chapter asks for. Score your work in a separate chat with the scorer and its answer key from the full repository.\n")
print(f"{OUT}: {n} files")
