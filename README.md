# finance-agents-companion

Companion repository for *The AI Agents for Finance Bible: The Complete and Up-to-Date Guide to Building Reliable AI Agents That Automate Financial Research, Analysis, and Reporting with Speed and Accuracy* by Thomas R. Caldwell.

Everything in the book was verified in December 2026. Changes since then are in `UPDATES.md`; each file in `platform-map/` shows the date it was last verified.

Nothing here needs to be installed. Download the repository as a ZIP file, unzip it, and upload the files each chapter asks for to Claude or ChatGPT. The Python scripts run in the code environments of both; if you prefer to run them yourself, Python 3.10+ with pandas, openpyxl, and pdfplumber is enough (OCR also needs Tesseract and Poppler).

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

`data/harborline/ANSWERS/` contains answer keys. The scoring scripts read it for you. Open it only after finishing a chapter's Break It section, and never upload it, or a ZIP that contains it, to a project an agent works in.

`FILES.md` lists every file in the repository, with the chapter that uses it.

Code and skills: MIT License. Dataset: licensed for educational use.

This is an independent publication, not affiliated with Anthropic, OpenAI, Microsoft, or n8n.
