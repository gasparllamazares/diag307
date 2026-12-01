#!/usr/bin/env python3
"""Cruza tablas de GPC_PP2000.FDB (PP2000) / GPC.FDB (Lexia) para listar tipos de centralita por vehículo.

Fase 0. Desplazamientos de campos deducidos a mano de registros descomprimidos (ODS 10,
bitmap de nulos de 4 bytes). HIPÓTESIS hasta contrastarlo con el código que lee la base:
  VEHICULE: VEHID i32 @4, VEHMUX i16 @8, VEHCOMTYPE varchar @10
  FAMTYPE : FAMTYID i32 @4, FAMNAME varchar @12
  FAMILY  : FAMTYID i32 @12, VEHID i32 @16, FAMID i32 @20
  ECU     : varchar(6) @4 (PHASEx), ECUTYID i32 @12, FAMID i32 @16, ECUID i32 @20, ECUIEACODE char(2) @24
  ECUTYPE : ECUCOMMENT varchar(50) @12, PROTID i32 @64, ECUTYID i32 @68, resto: cadenas (EQU, ECUNAME, ECUMARQUE)
Uso: python3 -I pp2000_gpc_ecus.py GPC.FDB [DIR_CAL_DLLS] [--veh NOMBRE[,NOMBRE]]
Salida TSV: vehiculo  famtype  ecutyid  ecuname  marque  equ  comment  cal_dll_existe  ieacode  n_ecu
"""
import importlib.util, os, re, struct, sys, collections

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('fdb', os.path.join(here, 'pp2000_fdb.py'))
fdb = importlib.util.module_from_spec(spec); spec.loader.exec_module(fdb)

def vc(rec, off):
    n = struct.unpack_from('<H', rec, off)[0]
    return rec[off+2:off+2+n].decode('latin-1')

def main():
    path = sys.argv[1]
    caldir = None; vehs = None
    rest = sys.argv[2:]
    if rest and not rest[0].startswith('--'):
        caldir = rest[0]; rest = rest[1:]
    if rest and rest[0] == '--veh':
        vehs = set(rest[1].split(','))
    d = open(path, 'rb').read()
    psize = struct.unpack_from('<H', d, 0x10)[0]
    # localizar ids de relación por nombre
    rels = {}
    for rel, p, s, fl, rec in fdb.records(d, psize):
        if rel == 6 and rec:
            rid = struct.unpack_from('<H', rec, 28)[0]
            for x in fdb.strs(rec[28:], 31):
                t = x[:31].strip()
                if re.fullmatch(r'[A-Z][A-Z0-9_$]*', t):
                    rels[t] = rid; break
    want = {rels[k]: k for k in ('VEHICULE', 'FAMTYPE', 'FAMILY', 'ECU', 'ECUTYPE') if k in rels}
    veh = {}; famt = {}; fam = {}; ecus = collections.defaultdict(list); ecut = {}
    for rel, p, s, fl, rec in fdb.records(d, psize):
        if rec is None or rel not in want:
            continue
        t = want[rel]
        try:
            if t == 'VEHICULE':
                veh[struct.unpack_from('<i', rec, 4)[0]] = vc(rec, 10)
            elif t == 'FAMTYPE':
                famt[struct.unpack_from('<i', rec, 4)[0]] = vc(rec, 12)
            elif t == 'FAMILY':
                famtyid, vehid, famid = struct.unpack_from('<iii', rec, 12)
                fam[famid] = (vehid, famtyid)
            elif t == 'ECU':
                o = 12
                ecutyid, famid, ecuid = struct.unpack_from('<iii', rec, o)
                iea = rec[o+12:o+14].decode('latin-1')
                ecus[ecutyid].append((famid, ecuid, iea))
            elif t == 'ECUTYPE':
                comment = vc(rec, 12)
                protid, ecutyid = struct.unpack_from('<ii', rec, 64)
                ss = [x.strip() for x in fdb.strs(rec[72:], 2)]
                equ = next((x for x in ss if x.upper().endswith('.EQU')), '')
                after = ss[ss.index(equ)+1:] if equ in ss else ss
                after = [x for x in after if not (re.fullmatch(r'[0-9]+', x) or re.fullmatch(r'[0-9A-F]{16,}', x))]
                name = after[0] if after else ''
                marque = after[1] if len(after) > 1 else ''
                ecut[ecutyid] = (name, marque, equ, comment, protid)
        except Exception as e:
            pass
    rows = []
    for ecutyid, lst in ecus.items():
        by = collections.defaultdict(list)
        for famid, ecuid, iea in lst:
            vehid, famtyid = fam.get(famid, (None, None))
            by[(veh.get(vehid, '?%s' % vehid), famt.get(famtyid, '?%s' % famtyid))].append(iea)
        for (vname, fname), ieas in by.items():
            if vehs and vname not in vehs:
                continue
            name, marque, equ, comment, protid = ecut.get(ecutyid, ('', '', '', '', ''))
            cal = ''
            if caldir:
                cal = 'si' if os.path.exists(os.path.join(caldir, 'CAL%d.dll' % ecutyid)) else 'no'
            rows.append((vname, fname, ecutyid, name, marque, equ, comment, cal, ','.join(sorted(set(ieas))), len(ieas)))
    rows.sort(key=lambda r: (r[0], r[1], r[3], r[2]))
    print('vehiculo\tfamtype\tecutyid\tecuname\tmarque\tequ\tcomment\tcal_dll\tieacode\tn_ecu')
    for r in rows:
        print('\t'.join(str(x) for x in r))

if __name__ == '__main__':
    main()
