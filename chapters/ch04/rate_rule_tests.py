"""rate_rule_tests.py - Boundary tests for the COGS rate-effect rule in find_evidence.py. Writes rate_rule_tests.txt."""
import ast
src = open("../../skills/variance-commentary/scripts/find_evidence.py").read()
tree = ast.parse(src); ns = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "RATE_LIMIT" or isinstance(node, ast.FunctionDef) and node.name == "cogs_rule":
        exec(compile(ast.Module([node], []), "fe", "exec"), ns)
cases = [(999.99, "VOLUME"), (-999.99, "VOLUME"), (1000.00, "RATE_NEEDS_EVIDENCE"), (-1000.00, "RATE_NEEDS_EVIDENCE"),
         (202.79, "VOLUME"), (16971.00, "RATE_NEEDS_EVIDENCE"), (-16971.00, "RATE_NEEDS_EVIDENCE")]
lines = []
for x, exp in cases:
    got = ns["cogs_rule"](x); lines.append(f"rate effect {x:>+11,.2f}: expected {exp}, got {got} -> {'OK' if got == exp else 'MISMATCH'}")
open("rate_rule_tests.txt", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))

# the suite fails when any case does: the report names it, the exit code says it
import sys as _sys
_bad = [l for l in lines if "MISMATCH" in l or "UNEXPECTED" in l]
if _bad: print(f"{len(_bad)} unexpected result(s)")
_sys.exit(1 if _bad else 0)
