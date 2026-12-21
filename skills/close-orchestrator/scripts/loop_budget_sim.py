"""loop_budget_sim.py - How many tokens does a maker-checker loop burn on an item no agent can resolve?
Usage (from /chapters/ch10): python ../../skills/close-orchestrator/scripts/loop_budget_sim.py
The close package size is measured from run_v2 (characters / 4 ~ tokens). Per-turn output and history growth are assumptions,
stated below; change them to your own platform's usage figures."""
import glob, os, json
pkg_chars = sum(os.path.getsize(f) for f in glob.glob("run_v2/*.csv") + glob.glob("run_v2/*.txt") + glob.glob("run_v2/*.json"))
import pandas as pd
import os as _os, sys as _sys; _sys.path[:0] = [_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../_shared"), _os.path.dirname(_os.path.abspath(__file__))]   # every CSV is read through source_files
try: import source_files as sf
except ImportError: _sys.exit("source_files.py not found: copy it next to this script (it is in skills/_shared, in every skill's scripts folder and in every scorer's folder)")
g = sf.read("../../data/harborline/gl_2026.csv", dates=False); a = sf.read("../../data/harborline/ap_invoice_register_2026.csv", dates=False)
raw_chars = len(g[g.date.str.startswith("2026-12")].to_csv(index=False)) + len(a[a.invoice_date.str.startswith("2026-12")].to_csv(index=False))
CONTEXTS = {"summaries (findings, review, variances)": pkg_chars // 4, "December ledger and AP register, reread each turn": raw_chars // 4}
PKG = None
OUT_PER_TURN = 800                    # assumption: tokens written per turn (review comments or revised finding)
HISTORY_PER_ROUND = 2 * OUT_PER_TURN  # each round adds both agents' messages to what the next turn reads
PRICE_IN, PRICE_OUT = 3.0, 15.0       # illustrative USD per million tokens; check current pricing
def run(max_rounds, budget=None, PKG=0):
    tin = tout = 0; rounds = 0
    while rounds < max_rounds:
        hist = rounds * HISTORY_PER_ROUND
        step_in = 2 * (PKG + hist); step_out = 2 * OUT_PER_TURN        # maker turn + checker turn
        if budget and tin + tout + step_in + step_out > budget: return rounds, tin, tout, "stopped by budget"
        tin += step_in; tout += step_out; rounds += 1
    return rounds, tin, tout, "round limit reached"
res = {}
for cname, ctx in CONTEXTS.items():
    print(f"context: {cname} ~ {ctx:,} tokens per read")
    for name, mr, b in [("no limits (25 rounds = 50 turns, platform cap)", 25, None), ("2 rounds per item, then escalate", 2, None), ("close budget 300,000 tokens", 25, 300000)]:
        r, i, o, why = run(mr, b, ctx); res[f"{cname} | {name}"] = dict(rounds=r, input_tokens=i, output_tokens=o, cost_usd=round(i * PRICE_IN / 1e6 + o * PRICE_OUT / 1e6, 2), ended=why)
        print("  ", name, res[f"{cname} | {name}"])
json.dump(dict(contexts=CONTEXTS, results=res), open("loop_budget.json", "w"), indent=1)
