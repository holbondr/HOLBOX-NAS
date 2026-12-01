#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
"""Kontrola před sestavením balíčku: projde v kódu webu všechna volání run(…) / sh([…])
a ověří, že každý tvar příkazu projde pojistkou povolených příkazů v helper.py (check_cmd).

Web běží jako uživatel archa – příkaz, který pojistka nezná, by na NASu skončil chybou
(tak spadla 1.42.0: nový tvar smartctl chyběl v check_cmd → automatický návrat verze).
Proměnné části příkazu se zkouší dosadit ukázkovými hodnotami (pool, dataset, disk, uživatel…),
pomocné funkce helperu (seznam poolů, systémové disky…) jsou nahrazené pevnou ukázkou.

Použití: packaging/check_helper_cmds.py [cesta k app/] – návratový kód 1 = některý tvar neprojde.
"""
import ast
import glob
import itertools
import os
import sys
import types

APP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
FILES = sorted(glob.glob(os.path.join(APP, "archaweb", "*.py"))) + [os.path.join(APP, "mininas.py")]

POOL, DS = "tank", "tank/data"
SAMPLES = [POOL, DS, DS + "@rucni-2026-01-01_00-00-00", "/dev/sdb", "/dev/disk/by-id/ata-TEST_DISK_123",
           "jan", "archa-users", "1", "10G", "none", "lz4", "on", "visible", "eth0", "192.168.1.10",
           "archanas", "short", "Jan Novák", "mirror", "raidz1", "/" + POOL, "rucni-2026-01-01_00-00-00",
           "123456789", "1G", "-r", "-f"]
MAX_COMBOS = 1000000


class Dynamic(Exception):
    """Příkaz skládaný za běhu – staticky ho ověřit nejde (vypíše se jen pro informaci)."""


def load_helper():
    src = open(os.path.join(APP, "helper.py"), encoding="utf-8").read()
    m = types.ModuleType("archa_helper_check")
    m.__file__ = os.path.join(APP, "helper.py")
    exec(compile(src, m.__file__, "exec"), m.__dict__)
    # ukázkový NAS: jeden datový pool tank s datasetem tank/data, uživatelé nas + jan, systémový disk sda
    m.pools = lambda: {POOL}
    m.datasets = lambda: {POOL, DS}
    m.system_disks = lambda: {"/dev/sda"}
    m.base_disk = lambda p: "/dev/sdb" if "sdb" in p or "by-id" in p else p
    m.data_ds = lambda t: t.split("@")[0].split("/")[0] == POOL
    m.unsafe_mounts = lambda *a: []
    m.our_users = lambda: {"nas", "jan"}
    m.group_members = lambda *a: set()
    m.owner_mode_datasets = lambda *a: set()
    m.sh = lambda *a, **k: {"rc": 0, "out": "", "err": ""}
    return m


def load_local_ok():
    """local_ok() z core.py – příkazy, které web spouští sám (bez pomocníka)."""
    src = open(os.path.join(APP, "archaweb", "core.py"), encoding="utf-8").read()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "local_ok")
    ns = {}
    exec(compile(ast.Module([fn], []), "core.py", "exec"), ns)
    return ns["local_ok"]


def elem_alts(e, assigns):
    """Prvek argv → seznam variant; každá varianta = seznam částí (str = pevný text, None = proměnná,
    ('f', [části]) = f-řetězec)."""
    if isinstance(e, ast.Constant) and isinstance(e.value, (str, int)):
        return [[str(e.value)]]
    if isinstance(e, ast.JoinedStr):
        parts = []
        for v in e.values:
            parts.append(v.value if isinstance(v, ast.Constant) else None)
        return [[("f", parts)]]
    if isinstance(e, ast.IfExp):                 # "-e" if zapnout else "-d" → obě varianty
        return elem_alts(e.body, assigns) + elem_alts(e.orelse, assigns)
    if isinstance(e, ast.Starred):
        return seq_alts(e.value, assigns)
    return [[None]]


def seq_alts(node, assigns):
    """Výraz s posloupností (seznam, n-tice, podmínka mezi seznamy, součet seznamů) → varianty."""
    if isinstance(node, (ast.List, ast.Tuple)):
        alts = [[]]
        for e in node.elts:
            alts = [a + b for a in alts for b in elem_alts(e, assigns)]
        return alts
    if isinstance(node, ast.IfExp):
        return seq_alts(node.body, assigns) + seq_alts(node.orelse, assigns)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [a + b for a in seq_alts(node.left, assigns) for b in seq_alts(node.right, assigns)]
    if isinstance(node, (ast.ListComp, ast.GeneratorExp)):   # [cesta(x) for x in disky] → zkusí se jeden prvek
        return [[None]]
    if isinstance(node, ast.Name) and node.id in assigns:
        return seq_alts(assigns[node.id], assigns)
    raise Dynamic(ast.unparse(node)[:80])


def call_sites():
    for f in FILES:
        tree = ast.parse(open(f, encoding="utf-8").read())
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            assigns, multi = {}, set()
            for n in ast.walk(fn):           # jednorázově přiřazené seznamy v téže funkci (argv = […])
                if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    k = n.targets[0].id
                    (multi.add(k) if k in assigns else assigns.__setitem__(k, n.value))
                elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                    multi.add(n.target.id)
                elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "extend", "insert") \
                        and isinstance(n.func.value, ast.Name):
                    multi.add(n.func.value.id)
            for k in multi:
                assigns.pop(k, None)
            if os.path.basename(f) == "core.py" and fn.name in ("run", "sh"):
                continue                     # samotné definice run()/sh()
            for n in ast.walk(fn):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("run", "sh")):
                    continue
                where = f"{os.path.basename(f)}:{n.lineno} ({fn.name})"
                try:
                    if n.func.id == "sh":
                        if not n.args:
                            continue
                        alts = seq_alts(n.args[0], assigns)
                    else:
                        alts = seq_alts(ast.Tuple(n.args, ast.Load()), assigns)
                    yield where, alts, None
                except Dynamic as e:
                    yield where, None, str(e)


def expand(parts):
    """Části argv → seznam konkrétních argv (dosazení ukázkových hodnot)."""
    slots = []
    for p in parts:
        if p is None:
            slots.append(SAMPLES)
        elif isinstance(p, tuple):
            pieces = p[1]
            holes = sum(1 for x in pieces if x is None)
            vals = []
            for combo in itertools.product(SAMPLES, repeat=holes) if holes <= 2 else [tuple([SAMPLES[0]] * holes)]:
                it = iter(combo)
                vals.append("".join(x if x is not None else next(it) for x in pieces))
            slots.append(vals)
        else:
            slots.append([p])
    total = 1
    for s in slots:
        total *= len(s)
    if total > MAX_COMBOS:
        raise Dynamic(f"příliš mnoho proměnných částí ({total} kombinací)")
    return (list(x) for x in itertools.product(*slots))


def main():
    h = load_helper()
    local_ok = load_local_ok()
    bad, dyn, ok = [], [], 0
    for where, alts, why in call_sites():
        if alts is None:
            dyn.append(f"{where}: {why}")
            continue
        for parts in alts:
            shape = " ".join(p if isinstance(p, str) else "…" for p in parts)
            if parts and isinstance(parts[0], str) and local_ok(parts[:2] if len(parts) > 1 and isinstance(parts[1], str) else parts[:1] + ["?"]):
                ok += 1
                continue
            try:
                passed = False
                for argv in expand(parts):
                    try:
                        h.check_cmd(argv)
                        passed = True
                        break
                    except (h.Deny, IndexError, ValueError, KeyError, TypeError):
                        continue
            except Dynamic as e:
                dyn.append(f"{where}: {shape} – {e}")
                continue
            if passed:
                ok += 1
            else:
                bad.append(f"{where}: {shape}")
    print(f"check_helper_cmds: {ok} tvarů příkazů prošlo pojistkou pomocníka, {len(dyn)} skládaných za běhu (neověřeno staticky)")
    for d in dyn:
        print("  ~ " + d)
    if bad:
        print("CHYBA – tyto tvary pomocník (helper.py check_cmd) odmítne:")
        for b in bad:
            print("  ✗ " + b)
        sys.exit(1)


if __name__ == "__main__":
    main()
