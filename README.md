# finance-agents-companion

Companion repository for *The AI Agents for Finance Bible: The Complete and Up-to-Date Guide to Building Reliable AI Agents That Automate Financial Research, Analysis, and Reporting with Speed and Accuracy* by Thomas R. Caldwell.

The book uses a December 2026 reference set. Changes since then are in `UPDATES.md`; each file in `platform-map/` shows the date it was last verified.

You can use the exercises in an approved code environment. The full workbook audit and the isolated workbook test require LibreOffice with soffice on PATH. Download the repository as a ZIP file, unzip it, and upload the files each chapter asks for to Claude or ChatGPT. For a local run use Python 3.10+ with pandas, openpyxl, and pdfplumber (OCR also needs Tesseract and Poppler, whose `pdftotext` the Chapter 10 reviewer uses on native PDFs too; regenerating the test documents needs ReportLab and Pillow). The OCR results in the book were obtained with Tesseract 5.3.4 and Poppler 24.02; other versions can read a scan differently, which is why the scripts flag low confidence rather than trust a reading. The Chapter 5 extraction test prints the versions it ran with.

| Folder | Contents |
|---|---|
| `data/harborline/` | The fictional Harborline Supply Co. FY2026 dataset used in every chapter |
| `skills/` | Every skill in the book, one folder each (SKILL.md + scripts + references) |
| `charters/` | The Agent Charter for each agent |
| `templates/` | Opportunity Scorecard, Agent Charter, Data Tier Map, and the Part III templates |
| `evals/` | Test sets and scorecards (Chapter 11) |
| `workflows/scheduled/` | Scheduled-task instructions: month-end reconciliation and invoice intake (Chapter 9) |
| `workflows/simulator/` | End-to-end run of the scheduled intake, and the simulator that measures the Chapter 9 controls |
| `workflows/n8n/` | Optional: the same intake as n8n workflows, for teams that need a workflow tool (Chapter 9) |
| `chapters/` | Outputs, results, and the scripts that reproduce each chapter's numbers |
| `platform-map/` | Current, dated instructions for each platform |
| `regulation/` | `current.md`, the current regulation summary (Chapter 12), with earlier versions in `archive/`; not legal advice |
| `UPDATES.md` | Changes since publication |
| `harborline-reader-pack.zip` | The agent files only, without answer material |
| `tools/` | `make_reader_pack.py`, which rebuilds the reader pack; `run_all_checks.py`, which runs every test suite and structural check and gives one verdict; `check_source_reads.py` and `source_mutation_checks.py`, which keep every CSV read going through `skills/_shared/source_files.py` and test each program against damaged copies of its source files; `check_run_inventories.py` |
| `skills/_shared/` | Not a skill: `source_files.py`, the one module through which every script reads a CSV (see its README) |

**Workbook check.** Work on a separate copy of the trusted exercise file. From the repository root, with the original reference results in place, run

```bash
python skills/cash-forecast/scripts/build_workbook.py data/harborline 2026-12-31 forecast.xlsx
python skills/cash-forecast/scripts/recalc.py forecast.xlsx
python skills/cash-forecast/scripts/audit_workbook.py forecast.xlsx --engine chapters/ch08/results.json
```

The recalculation helper replaces the working copy. The audit leaves it intact and writes a separate report. Require exit 0 and a PASS verdict. If you rerun the engine, see the archive behavior in Chapter 8 before rebuilding. See [UPDATES.md](UPDATES.md) for the other changes and regression commands.

**Agent files and answer material.** Agent files are the Harborline data and the files each chapter tells you to upload; `harborline-reader-pack.zip` contains exactly those (rebuild it with `python tools/make_reader_pack.py`). Answer material is everything that reveals a result: `data/harborline/ANSWERS/`, the test sets in `evals/`, `evals/traps.md`, and the finished outputs in `chapters/`. Never upload answer material, or a ZIP that contains it, to a project an agent works in. To score an attempt, open a separate chat with no project, upload only the scorer, its answer key, and your agent's output, and run the scorer there.

`FILES.md` lists every file in the repository, with the chapter that uses it.

Code and skills: MIT License. Dataset: licensed for educational use.

This is an independent publication, not affiliated with Anthropic, OpenAI, Microsoft, or n8n.
