"""scripts/check_undefined_globals.py -- split-package landmine detector.

Dependency-free (stdlib `symtable`, no pip install). Flags every name a
function/closure resolves against the GLOBAL namespace that is neither defined
at module level nor a builtin -- i.e. a guaranteed `NameError` the moment that
code path RUNS. This is the exact bug class that made UI-only sessions appear to
"break the main code" (e.g. `DEADLINE_AVAILABLE` and `subprocess` were used in
func/app_core.py but never imported there after the monolith was split).

Run it after ANY edit to a func/ module. See CLAUDE.md
"Split-package import invariant".

Usage (from the Headless Launcher root):
    python scripts/check_undefined_globals.py            # scan func/ + ui/ + app.py
    python scripts/check_undefined_globals.py func/app_core.py   # scan specific files

Exit code 0 = clean, 1 = at least one undefined global (or a syntax error).
ASCII output only (Windows cp1252 console safe).
"""
import sys, os, ast, builtins, symtable, glob

BUILTINS = set(dir(builtins)) | {
    "__name__", "__file__", "__doc__", "__builtins__", "__spec__",
    "__loader__", "__package__", "__path__", "__dict__", "__class__",
    "__annotations__", "__qualname__", "__module__",
}


def _module_globals(top):
    names = set()
    for s in top.get_symbols():
        if s.is_assigned() or s.is_imported() or s.is_namespace():
            names.add(s.get_name())
    return names


def _walk(table, mglobals, found):
    for s in table.get_symbols():
        if s.is_global() and s.is_referenced():
            n = s.get_name()
            if n not in mglobals and n not in BUILTINS:
                found.add(n)
    for child in table.get_children():
        _walk(child, mglobals, found)


def _lines_for(src, names):
    out = {}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names:
            out.setdefault(node.id, []).append(node.lineno)
    return out


def check(path):
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    try:
        top = symtable.symtable(src, path, "exec")
    except SyntaxError as e:
        print("[FAIL] %s : syntax error: %s" % (path, e))
        return 1
    mglobals = _module_globals(top)
    found = set()
    _walk(top, mglobals, found)
    if not found:
        print("[OK]   %s : no undefined global names" % path)
        return 0
    locs = _lines_for(src, found)
    print("[FAIL] %s : %d undefined global name(s)" % (path, len(found)))
    for n in sorted(found):
        ls = locs.get(n, [])
        shown = ", ".join("L%d" % x for x in ls[:8]) + (" ..." if len(ls) > 8 else "")
        print("         %-32s used at %s" % (n, shown))
    return 1


def _default_targets():
    targets = []
    for base in ("func", "ui"):
        targets += glob.glob(os.path.join(base, "**", "*.py"), recursive=True)
    if os.path.exists("app.py"):
        targets.append("app.py")
    # hython_scripts.py is huge embedded strings only; still safe to scan.
    return sorted(targets)


def main(argv):
    targets = argv[1:] or _default_targets()
    if not targets:
        print("[WARN] no .py targets found (run from the Headless Launcher root)")
        return 1
    rc = 0
    for p in targets:
        rc |= check(p)
    print("---- %s ----" % ("CLEAN" if rc == 0 else "LANDMINES FOUND"))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
