Last verified: 2026-12-07 (against Anthropic's help center and product pages; menu names change, check the linked articles)

# Claude

| Blueprint block | Where it lives in Claude | Notes |
|---|---|---|
| Mandate, Knowledge | A project: instructions + uploaded files | One project per agent (Chapter 3) |
| Skills | Agent Skills: upload a skill folder (SKILL.md + scripts/references) | Same folder works in ChatGPT |
| Tools & Connectors | Connectors (many MCP-based); custom MCP connectors where your plan allows | Record what each connector can read and write |
| Calculation Layer | Code execution on uploaded files | Ask the agent to run the scripts, not to describe them |
| Triggers | Scheduled tasks: available on paid plans (Pro, Max, Ultra, Team, Enterprise); they run in the cloud with your connectors and the files saved to your account | Team/Enterprise: admins control access |
| Controls | Approval mode on scheduled tasks; confirmation before connector actions; your own gates | Never give an agent bank or payment credentials |

## Running a build from the book
1. Create a project for the agent; paste the charter's purpose and forbidden actions into the instructions.
2. Upload the files listed in the chapter's "What You Need From Earlier Chapters" box and the skill folder.
3. Ask for each step as written in the chapter; ask the agent to run the repository scripts and show the output.
4. For Chapter 9 Build A: create a scheduled task from `/workflows/scheduled/month-end-reconciliation.md`. Check where its outputs are saved and who is notified.
5. For Chapter 9 Build B: upload `/skills/invoice-intake/` (and `/skills/invoice-extraction/`, whose script it calls), connect the AP mailbox read only and one cloud-storage folder, and create the two scheduled tasks in `/workflows/scheduled/invoice-intake.md`. Run both in a shadow period first.

## Official pages
- Scheduled tasks: support.claude.com, article "Schedule recurring tasks" (13854387)
- Getting started with Cowork / the unified Claude experience: support.claude.com (13345190)
- Skills, connectors, projects: support.claude.com (search "skills", "connectors", "projects")
