#!/usr/bin/env python3
"""Fase 1 (CAL): imports por función, exports y secciones de PE32, de forma estática.

Uso:
    python3 -I tools/fase1_cal_pe.py imports FICHERO...      # DLL!función por fichero
    python3 -I tools/fase1_cal_pe.py families FICHERO...     # familias de exports (_<FUNC><ID>) por fichero, en CSV
    python3 -I tools/fase1_cal_pe.py sections FICHERO...     # secciones (nombre, VA, tamaño)

Solo lee los ficheros; no ejecuta nada. Pensado para los CAL<n>.dll y FNC*.DLL de PP2000.
"""
import re
import struct
import sys


def load(path):
    d = open(path, 'rb').read()
    if d[:2] != b'MZ':
        return None
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    if d[pe:pe + 4] != b'PE\0\0':
        return None
    nsec = struct.unpack_from('<H', d, pe + 6)[0]
    optsz = struct.unpack_from('<H', d, pe + 20)[0]
    opt = pe + 24
    imagebase = struct.unpack_from('<I', d, opt + 28)[0]
    dirs = [struct.unpack_from('<II', d, opt + 96 + 8 * i) for i in range(16)]
    secs = []
    so = opt + optsz
    for i in range(nsec):
        name = d[so + 40 * i:so + 40 * i + 8].rstrip(b'\0').decode('latin-1')
        vs, va, rs, raw = struct.unpack_from('<IIII', d, so + 40 * i + 8)
        secs.append((name, va, vs, raw, rs))
    return d, imagebase, dirs, secs


def rva2off(secs, rva):
    for _n, va, vs, raw, rs in secs:
        if va <= rva < va + max(vs, rs):
            return rva - va + raw
    return None


def cstr(d, o):
    return d[o:d.index(b'\0', o)].decode('latin-1')


def imports(path):
    r = load(path)
    if not r:
        return []
    d, ib, dirs, secs = r
    out = []
    io = rva2off(secs, dirs[1][0]) if dirs[1][0] else None
    while io is not None:
        ilt, _ts, _fc, name, iat = struct.unpack_from('<IIIII', d, io)
        if name == 0:
            break
        dll = cstr(d, rva2off(secs, name))
        t = rva2off(secs, ilt or iat)
        k = 0
        while t is not None:
            v = struct.unpack_from('<I', d, t + 4 * k)[0]
            if v == 0:
                break
            if v & 0x80000000:
                fn = '#%d' % (v & 0xffff)
            else:
                fn = cstr(d, rva2off(secs, v) + 2)
            out.append((dll, fn, ib + iat + 4 * k))
            k += 1
        io += 20
    return out


def exports(path):
    r = load(path)
    if not r:
        return []
    d, ib, dirs, secs = r
    if not dirs[0][0]:
        return []
    eo = rva2off(secs, dirs[0][0])
    nfun, nnames, afun, anames, aord = struct.unpack_from('<IIIII', d, eo + 20)
    no, oo, fo = rva2off(secs, anames), rva2off(secs, aord), rva2off(secs, afun)
    out = []
    for i in range(nnames):
        nm = cstr(d, rva2off(secs, struct.unpack_from('<I', d, no + 4 * i)[0]))
        ordi = struct.unpack_from('<H', d, oo + 2 * i)[0]
        rva = struct.unpack_from('<I', d, fo + 4 * ordi)[0]
        out.append((nm, ib + rva))
    return out


# Familias de exports. El orden importa: se prueba de arriba abajo.
FAMILIES = [
    ('INITDIAG', r'INITDIAG'), ('FINDIAG', r'FINDIAG'),
    ('LECTUREZI', r'LECTUREZI'), ('LECTDEF', r'LECTDEF'), ('EFFDEF', r'EFFDEF|EffDefGen'),
    ('MESUREPARAMETRE', r'MESUREPARAMETRE'), ('MESUREGLOBALE', r'MESUREGLOBALE'),
    ('TESTACTIONNEUR', r'TESTACTIONNEUR'), ('ACT', r'ACT'),
    ('TELE_flasheo', r'TELECHARGEMENT|TELECH_|LECTUREZIFLASH|TELE_'),
    ('TEL_DLPR', r'TEL_DLPR|TLCD_DLPR|TELECODAGE_DLPR|LECTURE_DLPR|MENUTELPR'),
    ('TELECODAGE', r'TELECODAGE'), ('TEL', r'TEL'),
    ('APPRENTISSAGE', r'APPRENTISSAGE'),
    ('TRAME', r'TRAME|SPEC_TRAME'),
    ('CONTEXTE', r'VARCONTEXTE|OPTIONSVEHICULE|ESTSECURITAIRE|COUPERCONTACT|INFOBUREAUDIAG|IDENTIF'),
    ('PVN', r'PVN'),
    ('LLAVES_INMO', r'CLE|CODEACCES|CODEADC|ECMVERROUILLE|ANTIDEM|TRANSPONDEUR'),
    ('JDD', r'JDD'),
]


def family(name):
    n = name.lstrip('_')
    for fam, rx in FAMILIES:
        if re.match(rx, n):
            return fam
    return 'MEDIDA_U_OTRA'


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    cmd, files = sys.argv[1], sys.argv[2:]
    if cmd == 'imports':
        for p in files:
            print('##', p)
            for dll, fn, iat in imports(p):
                print('  %08x %s!%s' % (iat, dll, fn))
    elif cmd == 'exports':
        for p in files:
            print('##', p)
            for nm, va in exports(p):
                print('  %08x %-40s %s' % (va, nm, family(nm)))
    elif cmd == 'families':
        fams = [f for f, _ in FAMILIES] + ['MEDIDA_U_OTRA']
        print('fichero,' + ','.join(fams) + ',total')
        for p in files:
            c = {f: 0 for f in fams}
            ex = [e for e in exports(p) if not e[0].startswith('__')]
            for nm, _va in ex:
                c[family(nm)] += 1
            print(p.split('/')[-1] + ',' + ','.join(str(c[f]) for f in fams) + ',%d' % len(ex))
    elif cmd == 'sections':
        for p in files:
            r = load(p)
            print('##', p, 'imagebase=%08x' % r[1])
            for n, va, vs, raw, rs in r[3]:
                print('  %-8s va=%08x vs=%08x raw=%08x rs=%08x' % (n, r[1] + va, vs, raw, rs))


if __name__ == '__main__':
    main()
