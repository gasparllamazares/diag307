#!/usr/bin/env python3
"""Fase 1 (CAL): ¿el CAL construye y decodifica las tramas él mismo o delega en COMMVEH/DSD?

Dos modos, solo lectura:

  python3 -I tools/fase1_cal_stats.py imports DIR_COM [ECUS_TSV]
      Recorre todos los CAL<n>.dll de DIR_COM y clasifica cada uno por los imports de CommVEH.DLL:
        com     = Buf::com(nombre, Buf*)       -> comando con nombre de la tabla COMMAND de GPC
        dsd     = Buf::createServiceUnit/executeServiceUnit/getServiceUnitParamValue -> servicios DSD (CommCAL)
        lid     = TableLID::*                  -> tablas LID de la BSI (BSI.ini)
        fnc     = Buf::ExecuteFnc              -> llama a otra función por nombre
        tep     = Stock::Get/SetContexteTEP    -> variables de contexto
      Con ECUS_TSV (salida de tools/pp2000_gpc_ecus.py) añade vehículo, familia y EQU.

  python3 -I tools/fase1_cal_stats.py dump DIR_DUMP
      Lee calls.tsv/funcs.tsv/strings.tsv generados por tools/ghidra/Fase1CalDump.java y cuenta, por
      programa: funciones, exports, llamadas a Buf::com, a servicios DSD, a TableLID, a la IHM (ACTDIAL)
      y cadenas con forma de descriptor LID ("C50AFFFFFF") o de código de avería ("96C").
"""
import collections
import csv
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fase1_cal_pe as pe  # noqa: E402

DSD = re.compile(r'@Buf@(createService|createServiceUnit|executeServiceUnit|getServiceUnit\w*|setServiceUnit\w*)\$')
CLASSES = [
    ('com', re.compile(r'@Buf@com\$')),
    ('dsd', DSD),
    ('lid', re.compile(r'@TableLID@')),
    ('fnc', re.compile(r'@Buf@ExecuteFnc\$')),
    ('tep', re.compile(r'@Stock@(Get|Set)ContexteTEP')),
]


def cls_imports(path):
    imp = [fn for dll, fn, _ in pe.imports(path) if dll.lower() == 'commveh.dll']
    return {k: sum(1 for f in imp if rx.search(f)) for k, rx in CLASSES}, len(imp)


def cmd_imports(d, ecus):
    meta = collections.defaultdict(list)
    if ecus:
        for r in csv.DictReader(open(ecus, encoding='utf-8'), delimiter='\t'):
            meta[r['ecutyid']].append(r)
    rows = []
    for fn in sorted(os.listdir(d)):
        m = re.fullmatch(r'(?i)cal(\d+)\.dll', fn)
        if not m:
            continue
        c, n = cls_imports(os.path.join(d, fn))
        ex = [e for e in pe.exports(os.path.join(d, fn)) if not e[0].startswith('__')]
        ms = meta.get(m.group(1), [])
        rows.append((int(m.group(1)), c, n, len(ex), ms))
    print('ecutyid,exports,commveh_imports,com,dsd,lid,fnc,tep,modo,vehiculos,familia,equ')
    tot = collections.Counter()
    for ecu, c, n, nex, ms in rows:
        modo = 'dsd' if c['dsd'] else ('com' if c['com'] else 'otro')
        tot[modo] += 1
        vehs = ' '.join(sorted({x['vehiculo'] for x in ms}))
        fam = ' '.join(sorted({x['famtype'] for x in ms}))
        equ = ' '.join(sorted({x['equ'] for x in ms}))
        print('%d,%d,%d,%d,%d,%d,%d,%d,%s,%s,%s,%s' % (ecu, nex, n, c['com'], c['dsd'], c['lid'], c['fnc'], c['tep'],
                                                     modo, vehs, fam, equ))
    print('# total por modo:', dict(tot), file=sys.stderr)


LIDDESC = re.compile(r'^[0-9A-F]{4}F{6}$|^[0-9A-F]{10}$')
FAULTCODE = re.compile(r'^[0-9A-Z]{2}[ZLC]$')


def cmd_dump(d):
    print('programa,funciones,exports,instrucciones,buf_com,dsd,tablelid,actdial,descriptores_lid,codigos_averia')
    for prog in sorted(os.listdir(d)):
        p = os.path.join(d, prog)
        if not os.path.isfile(os.path.join(p, 'calls.tsv')):
            continue
        funcs = [l.rstrip('\n').split('\t') for l in open(os.path.join(p, 'funcs.tsv'), encoding='latin-1')]
        calls = [l.rstrip('\n').split('\t') for l in open(os.path.join(p, 'calls.tsv'), encoding='latin-1')]
        strs = [l.rstrip('\n').split('\t') for l in open(os.path.join(p, 'strings.tsv'), encoding='latin-1')]
        tgt = [c[3] for c in calls if len(c) > 3]
        nfun = len(funcs)
        nexp = sum(1 for f in funcs if len(f) > 3 and f[3] == 'E')
        nins = sum(int(f[4]) for f in funcs if len(f) > 4)
        com = sum(1 for t in tgt if '@Buf@com$' in t)
        dsd = sum(1 for t in tgt if DSD.search(t))
        lid = sum(1 for t in tgt if '@TableLID@' in t)
        ui = sum(1 for t in tgt if t.upper().startswith('ACTDIAL'))
        sv = {s[2] for s in strs if len(s) > 2}
        print('%s,%d,%d,%d,%d,%d,%d,%d,%d,%d' % (prog, nfun, nexp, nins, com, dsd, lid, ui,
                                              sum(1 for s in sv if LIDDESC.match(s)),
                                              sum(1 for s in sv if FAULTCODE.match(s))))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    if sys.argv[1] == 'imports':
        cmd_imports(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif sys.argv[1] == 'dump':
        cmd_dump(sys.argv[2])


if __name__ == '__main__':
    main()
