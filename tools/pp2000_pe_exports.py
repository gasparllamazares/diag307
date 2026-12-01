#!/usr/bin/env python3
"""Lista exportaciones, imports (DLLs) y recursos de versión de PE32 de forma estática (sin dependencias).
Uso: python3 -I pp2000_pe_exports.py [--imports] FICHERO...
"""
import struct, sys

def rva2off(secs, rva):
    for va, vs, raw, rs in secs:
        if va <= rva < va + max(vs, rs):
            return rva - va + raw
    return None

def parse(path):
    d = open(path, 'rb').read()
    if d[:2] != b'MZ':
        return None
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    if d[pe:pe+4] != b'PE\0\0':
        return None
    nsec = struct.unpack_from('<H', d, pe+6)[0]
    optsz = struct.unpack_from('<H', d, pe+20)[0]
    opt = pe + 24
    magic = struct.unpack_from('<H', d, opt)[0]
    ddoff = opt + (96 if magic == 0x10b else 112)
    dirs = [struct.unpack_from('<II', d, ddoff + 8*i) for i in range(16)]
    secs = []
    so = opt + optsz
    for i in range(nsec):
        vs, va, rs, raw = struct.unpack_from('<IIII', d, so + 40*i + 8)
        secs.append((va, vs, raw, rs))
    res = {'exports': [], 'imports': [], 'dllname': None}
    erva, esz = dirs[0]
    if erva:
        eo = rva2off(secs, erva)
        if eo is not None:
            nameoff = rva2off(secs, struct.unpack_from('<I', d, eo+12)[0])
            if nameoff:
                res['dllname'] = d[nameoff:d.index(b'\0', nameoff)].decode('latin-1')
            nfun, nnames, afun, anames, aord = struct.unpack_from('<IIIII', d, eo+20)
            no = rva2off(secs, anames)
            for i in range(nnames):
                r = struct.unpack_from('<I', d, no + 4*i)[0]
                o = rva2off(secs, r)
                res['exports'].append(d[o:d.index(b'\0', o)].decode('latin-1'))
    irva, isz = dirs[1]
    if irva:
        io = rva2off(secs, irva)
        while io is not None:
            ilt, ts, fc, name, iat = struct.unpack_from('<IIIII', d, io)
            if name == 0:
                break
            o = rva2off(secs, name)
            if o is None:
                break
            res['imports'].append(d[o:d.index(b'\0', o)].decode('latin-1'))
            io += 20
    return res

if __name__ == '__main__':
    args = sys.argv[1:]
    imp = False
    if args and args[0] == '--imports':
        imp = True; args = args[1:]
    for p in args:
        r = parse(p)
        if r is None:
            print(p, 'no PE'); continue
        print('##', p, 'dllname=%s' % r['dllname'], 'nexp=%d' % len(r['exports']))
        if imp:
            print('  imports:', ' '.join(r['imports']))
        for e in r['exports']:
            print('  ', e)
