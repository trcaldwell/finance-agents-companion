# skills/_shared

Not a skill: one module used by the scripts of every skill.

`source_files.py` is the only place where this repository reads a CSV file. Each file is read once and parsed once
(`snapshot()`): the header that is checked, the table that is built and the line numbers in every message come from that
single parse, so two readers can never see two different files. A blank or title line above the header, a NUL or other
control character, a record with more or fewer fields than the header, or broken quoting refuses the file. A source export (the files under
`data/`, the bank confirmations, the alias table) is read whole, checked against a fixed description of its columns
(`SCHEMAS`: a month, a date, a number, a whole number, text), and returned with those types, or the run stops with the
file, the file lines and the column. Column types never depend on what the cells happen to hold, a column name may
appear once, and the value that was checked is the value that is used.

Each skill's `scripts/` folder also carries an identical copy of `source_files.py`, so a skill folder uploaded on its own
still runs: the scripts use this folder when it is beside them and their own copy when it isn't. Change the module here,
then copy it over the others; `tools/check_source_reads.py` fails if a copy differs.

Two checks keep it that way: `tools/check_source_reads.py` fails if any program reads a CSV on its own, and
`tools/source_mutation_checks.py` damages every column of every source file, one way at a time, and requires each
program either to stop with a reason or to leave its result exactly as it was.
