"""check_run_inventories.py - Do the close runs in /chapters/ch10 describe the files distributed with them?
Run from the repository root: python tools/check_run_inventories.py
Each run folder (run_v1, run_v2, ...) carries inputs.csv, the inventory of every file the run could read, programs
included, with the first 16 characters of its SHA-256 and its size. This script compares every row with the file as it
is now. A run is current only if all its rows agree: a run made before the last change to a program or an instruction
is a photograph of an earlier revision, and must be made again, not have its fingerprints edited.
Exit 0 when every run agrees on every row, 1 otherwise."""
import glob, hashlib, os, sys
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = 0
for inv in sorted(glob.glob(os.path.join(ROOT, "chapters", "ch10", "run_*", "inputs.csv"))):
    df = sf.table(inv); diff = []
    for r in df.itertuples():
        p = os.path.join(ROOT, r.path)
        if not os.path.exists(p): diff.append(f"{r.path}: not in the repository"); continue
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]; n = os.path.getsize(p)
        if h != r.sha256_16 or n != r.bytes: diff.append(f"{r.path}: inventory {r.sha256_16} / {r.bytes:,} bytes, file {h} / {n:,} bytes")
    print(f"{os.path.relpath(os.path.dirname(inv), ROOT)}: {len(df) - len(diff)}/{len(df)} files agree with the inventory")
    for d in diff: print("  " + d)
    bad += len(diff)
print("All runs describe the files distributed with them." if not bad else f"{bad} differences: rerun the close after the last change, then distribute results and inventories together.")
sys.exit(1 if bad else 0)
