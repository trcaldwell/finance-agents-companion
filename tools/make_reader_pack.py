"""make_reader_pack.py - Builds harborline-reader-pack.zip: the files an agent may see, and no answer material.
Run from the repository root: python tools/make_reader_pack.py
Included: data/harborline/ without ANSWERS/, data/public-companies/links.md, templates/, platform-map/.
Excluded on purpose (answer material): data/harborline/ANSWERS/, evals/, chapters/ (finished outputs), evals/traps.md.
Skills and charters stay in the full repository: the book asks you to build them, then compare."""
README = """Reader pack for The AI Agents for Finance Bible: agent files only, no answer keys, test sets, or finished outputs.
Upload only the files each chapter asks for. Never upload a scorer, an answer key or a finished output to the agent's workspace.

Scoring your work: open a separate session with no project and upload, for the scorer you need, exactly these files from
the full repository (Appendix B, B.1 lists them with the command line, checked from an empty folder):
- every scorer needs source_files.py, which sits in the scorer's own folder in evals/;
- Chapter 4: evals/variance-commentary/score_commentary.py, golden_set.csv, and your commentary tables;
- Chapter 5: evals/invoice-extraction/score_extraction.py, data/harborline/ANSWERS/invoices_truth.csv, your extraction CSV;
- Chapter 7: evals/research-analyst/score_answers.py, golden_questions.csv, your answers CSV (id, answer, source);
- Chapter 11: evals/reconciler/eval_reconciler.py, your bank_matched_<version>.csv and ledger_matched_<version>.csv, and from
  data/harborline: gl_2026.csv, bank_boa_operating_2026.csv, bank_rec_2025-12_outstanding.csv, ANSWERS/bank_boa_with_refs.csv.

Running the reference scripts: copy a skill's whole scripts/ folder (the programs need the modules beside them). For the
Chapter 8 December 31 workbook, keep chapters/, data/ and skills/ under one project root and copy both files of the same
Chapter 6 run into chapters/ch06/: reconciling_items_v2.csv and reconciliations_v2.csv (they are not in this pack: they
are Chapter 6 outputs). June and September backtests don't use them.
"""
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
    z.writestr("harborline-reader-pack/README.txt", README)
print(f"{OUT}: {n} files")
