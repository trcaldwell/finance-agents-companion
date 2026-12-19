Last verified: 2026-12-07 (workflow JSON validated against n8n-nodes-base 3.4.4 node definitions; not yet import-tested in a running instance, see /workflows/n8n/README.md)

# n8n (optional)

The book builds every agent, including Chapter 9's invoice intake, on Claude or ChatGPT alone. n8n is an alternative runner for the cases Chapter 9 lists: triggers within seconds, high volume, systems without a connector, or an execution log IT already monitors.

| Blueprint block | Where it lives in n8n |
|---|---|
| Triggers | Schedule Trigger; Email Trigger (IMAP); webhooks; file triggers |
| Tools & Connectors | Built-in nodes (Google Sheets, email, HTTP Request); MCP client nodes |
| Calculation Layer | Code nodes (JavaScript); or a call to an AI model that runs code |
| Controls | Wait/approval steps; IF routing; error workflows; credentials scoped per node |

## Setup for Chapter 9
Follow `/workflows/n8n/README.md`. Use a test instance and test credentials first. Set the error workflow on the intake workflow. Send the three test emails described in the README before connecting a real mailbox.

## Official pages
- docs.n8n.io: Email Trigger (IMAP), Google Sheets, HTTP Request, Code, Schedule Trigger, Error Trigger, credentials
