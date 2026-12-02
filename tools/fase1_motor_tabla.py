#!/usr/bin/env python3
"""Genera, para las funciones nombradas de un binario, quién las llama y a quién llaman.

Entrada: la tabla de nombres (tools/ghidra/fase1_motor_nombres.tsv) y el volcado de Ghidra
(tools/ghidra/Fase1MotorDump.java: <prog>.calls.tsv e <prog>.importcalls.tsv).
Salida: TSV con dirección, nombre, llamantes y llamados (nombres propios si existen; si no, FUN_xxxxxxxx),
limitados a N por celda. Sirve para rellenar docs/binarios/<binario>.md.

Uso: python3 -I tools/fase1_motor_tabla.py PROGRAMA DIR_VOLCADO [--n 5]
"""
import collections
import os
import sys


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    prog, dump = argv[0], argv[1]
    n = int(argv[argv.index('--n') + 1]) if '--n' in argv else 5
    here = os.path.dirname(os.path.abspath(__file__))
    names = {}
    for line in open(os.path.join(here, 'ghidra', 'fase1_motor_nombres.tsv'), encoding='utf-8'):
        if line.startswith('#') or not line.strip():
            continue
        p = line.rstrip('\n').split('\t')
        if p[0].lower() == prog.lower():
            names[p[1].lower().zfill(8)] = p[2]
    callers = collections.defaultdict(set)
    callees = collections.defaultdict(set)
    for line in open(os.path.join(dump, prog + '.calls.tsv'), encoding='utf-8'):
        a, an, b, bn = line.rstrip('\n').split('\t')
        callers[b].add(a)
        callees[a].add(b)
    imps = collections.defaultdict(set)
    for line in open(os.path.join(dump, prog + '.importcalls.tsv'), encoding='utf-8'):
        a, an, lib, fn = line.rstrip('\n').split('\t')
        short = fn.split('::')[-1]
        if lib.upper() in ('CW3230.DLL', 'STREAM32.DLL') or '@string@' in short or 'DebugStream' in short:
            continue
        imps[a].add(lib.split('.')[0] + ':' + short)

    def nm(a):
        return names.get(a, 'FUN_' + a)

    def fmt(addrs):
        named = sorted(nm(x) for x in addrs if x in names)
        other = sorted(nm(x) for x in addrs if x not in names)
        lst = named + other
        extra = len(lst) - n
        return ', '.join(lst[:n]) + (f' (+{extra})' if extra > 0 else '')

    for a in sorted(names):
        ce = fmt(callees[a])
        im = sorted(imps[a])
        if im:
            ce = (ce + '; ' if ce else '') + ', '.join(im[:n]) + (f' (+{len(im) - n})' if len(im) > n else '')
        print('\t'.join([a, names[a], fmt(callers[a]) or '—', ce or '—']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
