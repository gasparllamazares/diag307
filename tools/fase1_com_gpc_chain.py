#!/usr/bin/env python3
"""Fase 1 (comunicación): para un vehículo de GPC_PP2000.FDB, lista cada centralita con los datos
que usa la capa de comunicación de PP2000 para abrir el diálogo:
familia (FAMILY/FAMTYPE) -> ECU -> ECUTYPE -> PROTOCOL -> PROTTYPE.

Es la misma consulta que hace COMMVEH.DLL (cadena «select ec.ECUID, ec.ECUTYID , ect.ECUNAME, f.FAMID,
ect.PROTID, p.PROTTYID, ec.ECUINGLOBTST, ec.ECUKLINVERT, ec.ECUP2TIMEOUT, ec.ECUP3TIMEOUT, ec.ECUSTMIN,
ect.ECUTYPEINIT from FAMILY f , ECU ec , ECUTYPE ect , PROTOCOL p ...», COMMVEH.DLL +0x54e55).
Solo metadatos: no vuelca el contenido de los ficheros de protocolo (solo nombre y tamaño).

Uso: python3 -I tools/fase1_com_gpc_chain.py GPC_PP2000.FDB VEHCOMTYPE [--csv]
     (VEHCOMTYPE: 307 = 307 VAN, T5_CAN = 307 CAN)
"""
import sys, os, importlib.util

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('fase1_com_fdb', os.path.join(here, 'fase1_com_fdb.py'))
fdb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fdb)


def blen(db, v):
    if isinstance(v, tuple) and v[0] == 'BLOB':
        b = db.blob(v[1])
        return None if b is None else len(b)
    return None


def bbyte(db, v):
    if isinstance(v, tuple) and v[0] == 'BLOB':
        b = db.blob(v[1])
        return None if not b else '%02X' % b[0]
    return None


def main():
    path, veh = sys.argv[1], sys.argv[2]
    csv = '--csv' in sys.argv
    db = fdb.FDB(path)
    vehs = [r for r in db.rows('VEHICULE') if r.get('VEHCOMTYPE') == veh]
    if not vehs:
        raise SystemExit('vehículo no encontrado')
    vehid = vehs[0]['VEHID']
    famtype = {r['FAMTYID']: r for r in db.rows('FAMTYPE')}
    fams = {r['FAMID']: r for r in db.rows('FAMILY') if r.get('VEHID') == vehid}
    ecutype = {r['ECUTYID']: r for r in db.rows('ECUTYPE')}
    prot = {r['PROTID']: r for r in db.rows('PROTOCOL')}
    ptype = {r['PROTTYID']: r for r in db.rows('PROTTYPE')}
    hdr = ['famid', 'familia', 'gateway', 'mux', 'codetarget', 'canbus', 'idcanE', 'idcanR',
           'ecuid', 'ecutyid', 'ecuname', 'equ', 'typeinit', 'reveil', 'p2', 'p3', 'stmin', 'klinvert',
           'globtst', 'protid', 'prottype', 'hdroff', 'ficheros(nombre:tamaño:cmd)']
    print(('\t' if not csv else ',').join(hdr))
    for e in sorted(db.rows('ECU'), key=lambda r: (r.get('FAMID') or 0, r.get('ECUID') or 0)):
        f = fams.get(e.get('FAMID'))
        if f is None:
            continue
        ft = famtype.get(f.get('FAMTYID'), {})
        et = ecutype.get(e.get('ECUTYID'), {})
        p = prot.get(et.get('PROTID'), {})
        pt = ptype.get(p.get('PROTTYID'), {})
        files = []
        for i in range(1, 6):
            n = p.get('PROTFNAME%d' % i)
            if n:
                files.append('%s:%s:%s' % (n, blen(db, p.get('PROTFILE%d' % i)), bbyte(db, pt.get('PROTCMD%d' % i))))
        row = [f.get('FAMID'), ft.get('FAMNAME'), ft.get('FAMGATEWAY'), f.get('FAMMUX'), f.get('FAMCODETARGET'),
               f.get('FAMCANBUS'), f.get('FAMIDCANE'), f.get('FAMIDCANR'),
               e.get('ECUID'), e.get('ECUTYID'), et.get('ECUNAME'), et.get('ECUEQUFNAME'), et.get('ECUTYPEINIT'),
               et.get('ECUREVEIL'), e.get('ECUP2TIMEOUT'), e.get('ECUP3TIMEOUT'), e.get('ECUSTMIN'),
               e.get('ECUKLINVERT'), e.get('ECUINGLOBTST'), et.get('PROTID'), pt.get('PROTNAME'),
               pt.get('PROTHEADEROFFSET'), ' '.join(files)]
        print(('\t' if not csv else ',').join('' if x is None else str(x) for x in row))


if __name__ == '__main__':
    main()
