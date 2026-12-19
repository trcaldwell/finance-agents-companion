---
name: credit-committee
description: Runs a structured debate (bull, bear, chair) on a dealer credit-limit request or similar finance decision, from a fixed evidence pack, and produces a decision memo for the people who decide. Use when asked to assess a credit limit, a customer or supplier risk decision, or to prepare a committee paper.
---
# Credit committee (structured debate), v1.0

Decision support only. The committee never approves, declines, or changes a limit. Elaine Park and Marcus Webb decide.

## Inputs
- The request (email or form) and the evidence pack produced by scripts/credit_evidence.py (items E1, E2, ...).
- Relevant policies. Nothing else: no figures from memory, no new calculations.

## Roles (run as separate agents or separate conversations, so each sees only the request, the pack, and its own role)
**Bull.** Make the strongest honest case for approving the request. Every factual sentence cites evidence IDs. Concede nothing you can't support, invent nothing.
**Bear.** Make the strongest honest case against, or for a smaller or conditional approval. Same citation rule.
**Chair.** Read both. For each claim: does the cited item say that? Strike claims that fail. Then write the memo:
1. The request, in one sentence.
2. Facts both sides accept (cited).
3. Where they disagree, and what evidence would settle it.
4. Options: approve, approve with conditions (state them), decline. For each: what it risks, what it gains.
5. Open questions for the deciders.
No recommendation unless the deciders ask for one.

## Rules
- Bull and bear write independently, before seeing each other's case.
- One round of rebuttal at most. Then the chair writes.
- Any figure not in the pack is struck by the chair and listed under "unsupported claims".
