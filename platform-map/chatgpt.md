Last verified: 2026-12-07 (against OpenAI's announcements and help center; menu names change, check the linked pages)

# ChatGPT

| Blueprint block | Where it lives in ChatGPT | Notes |
|---|---|---|
| Mandate, Knowledge | Projects (instructions + files); workspace agents for shared agents | |
| Skills | Agent Skills supported; workspace agents can include skills | Same SKILL.md folder as Claude |
| Tools & Connectors | Apps and connectors; workspace agents can use connected tools; admins (Enterprise/Edu) control which tools and actions groups can use | |
| Calculation Layer | Code execution on uploaded files; workspace agents run with a cloud workspace for files and code | |
| Triggers | Workspace agents (introduced April 22, 2026; Business, Enterprise, Edu, Teachers) can keep working when you're away; triggers that start work automatically were announced as coming | Check your plan; pricing is credit-based |
| Controls | Approvals when needed; admin controls; monitoring dashboards for workspace agents | |

## Running a build from the book
Same steps as `claude.md`. Each chapter's "Same Agent in ChatGPT" section lists what changes. If the code environment cannot recalculate an Excel file (Chapter 8), recalculate it in Excel and run the move test by hand.

## Official pages
- "Introducing workspace agents in ChatGPT," openai.com, April 22, 2026
- help.openai.com: projects, apps and connectors, workspace agents
