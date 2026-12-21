"""judge_calibration.py - How far can you trust an AI grader? Compares its labels with a person's on the same sample.
Usage: python judge_calibration.py labels.csv      (columns: item_id, human, judge; values PASS or FAIL)
Reports agreement, Cohen's kappa, false passes (judge PASS, human FAIL) and false fails."""
import sys, pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../skills/_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
d = sf.table(sys.argv[1]); n = len(d)
agree = (d.human == d.judge).mean()
p_h = (d.human == "PASS").mean(); p_j = (d.judge == "PASS").mean(); pe = p_h * p_j + (1 - p_h) * (1 - p_j)
kappa = (agree - pe) / (1 - pe) if pe < 1 else 1.0
fp = ((d.judge == "PASS") & (d.human == "FAIL")).sum(); ff = ((d.judge == "FAIL") & (d.human == "PASS")).sum()
print(f"items {n}; agreement {agree:.0%}; kappa {kappa:.2f}; false passes {fp} of {(d.human == 'FAIL').sum()} human FAILs; false fails {ff} of {(d.human == 'PASS').sum()} human PASSes")
