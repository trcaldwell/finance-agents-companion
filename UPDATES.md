# Updates

Changes that affect a build in the book, newest first. Each entry: date, chapter, what changed, what to do.

## December 21, 2026 · Finance controls

- **Chapter 4.** Reconcile monthly activity to the ledger before attributing causes. Use one row per account and month. Cite complete evidence codes, GL plus vendor, or computed ratio. A person still verifies the cause.
- **Chapter 5.** The score counts nonblank exception text. Check actual queue receipt separately. A malformed total is reported by filename and counted as a field error.
- **Chapter 7.** Use the revised answer sources and the precision field in facts.csv. Keep approximate bases approximate. See tariff_cash.md for the NIKE collection disclosure outside the 73-row exercise. Revalidate any human review tied to a changed answer or source. Question 1 needs a full date. In question 8, label each amount with its year or use a clear paired list with “respectively”. REVIEW gives no automatic credit.
- **Chapter 8.** Replace the old audit script before use. Always keep an original and recalculate a trusted working copy. The audit now checks all weekly cash bridges and three ending balances. Use the README commands. The pasted-values example is supposed to fail. Stop on any nonzero exit.
- **Chapter 10.** T6 applies the review date. The December replay excludes emails after January 8. A later retrospective evidence search is separate.
- **Chapter 11.** Compare statement and key before scoring. The denominator comes from the bank. Verify the completeness of unmatched ledger items separately. The original scorer suite has 18 cases. The new revision tests are separate.
- **Chapter 12.** Check the scope of the revised EU dates in regulation/current.md with counsel.

Run python tools/audit12_tests.py from the project root for the new controls. Its finance, research, close and workbook groups also run individually, for example python tools/audit12_tests.py research. Use a disposable working directory for the broader suites. The synthetic cases illustrate known failure modes and cannot certify a live model.
