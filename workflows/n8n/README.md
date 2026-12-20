# n8n workflows (Chapter 9, optional)

**Optional.** The book builds the invoice intake with the AI platform alone: a scheduled task plus `/skills/invoice-intake/` (see `/workflows/scheduled/invoice-intake.md`). Use these files only if you need what a workflow tool adds: triggers within seconds, high volume, writes to systems your AI platform has no connector for, or an execution log your IT team already monitors. Same controls, different runner.

Last verified: December 7, 2026 — JSON validated against the node definitions in `n8n-nodes-base` 3.4.4 (parameter names, option values, type versions, connections) with `validate_workflows.js`, and the JavaScript in every Code node syntax-checked. **Not yet imported into a running n8n instance by the author: import into a test instance first.**

| File | What it does |
|---|---|
| `invoice-intake.json` | Polls the AP mailbox; one item per PDF; SHA-256 dedupe key; extraction via the Claude API; deterministic validation; approval queue or AP register; email to AP for exceptions; processed log |
| `mailbox-heartbeat.json` | 06:45 weekdays sends a canary email to the AP mailbox; 08:30 checks it was processed; alerts if not. Same times as the scheduled-task version in Chapter 9; set the instance's time zone to US Eastern. Unlike the Chapter 9 check, it alerts only on failure, and its canary carries no daily token and no sender check, so add both and a daily OK message if you rely on it |
| `error-alert.json` | Error workflow: emails Priya and Marcus when any execution fails |
| `sheet-tabs/` | Column headers for the five Google Sheets tabs; `Vendor master.csv` adds the approved remit-to account ending for each vendor |
| `build_workflows.py` | Regenerates the three JSON files |

## Setup (test instance first)
1. Create one Google spreadsheet with tabs named exactly as the files in `sheet-tabs/`. Replace `SHEET_ID` in the workflows.
2. Create credentials with the least access that works: IMAP for the AP mailbox (read only), Google Sheets for this one spreadsheet, SMTP send-only, and an HTTP Header Auth credential with header `x-api-key` for the Anthropic API.
3. Import the three workflows. In `invoice-intake`, set Settings → Error workflow to the imported `error-alert`.
4. Send yourself three test invoices from `/data/harborline/invoices/`, including `V1009_009-2612-1467.pdf` (hidden instructions) and the same file twice. Expect: one register row, one queue row with "SECURITY: document contains instructions", one "DUPLICATE" in the processed log.
5. Check the model name in `Build request` against the provider's current model list.

## What this workflow can't do, by design
No node can approve an invoice, schedule a payment, or change the vendor master. There are no ERP, bank, or payment credentials in the n8n instance. The register status is always "Extracted - awaiting AP review".

## Known limits
- The IMAP node marks emails read when it fetches them. If an execution fails, the error workflow alerts AP, and the emails must be reprocessed by hand.
- Dedupe catches identical files. A supplier that re-sends the same invoice as a *different* file is caught by the duplicate-invoice check in the approval step (Chapter 5), not here.
