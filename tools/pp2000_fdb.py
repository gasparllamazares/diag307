#!/usr/bin/env python3
"""Lector estático mínimo de bases Firebird/InterBase (ODS 10/11) sin cliente Firebird.

Fase 0: solo lista tablas (RDB$RELATIONS), sus columnas (RDB$RELATION_FIELDS) y un
recuento aproximado de registros por tabla (registros primarios en páginas de datos).
No interpreta tipos de columna: extrae las cadenas imprimibles de cada registro
descomprimido (RLE de Firebird). HIPÓTESIS de formato según el código abierto de Firebird
(ods.h: pag 16 bytes, data_page: sequence u32, relation u16, count u16, rpt[]{off u16,len u16};
rhd 13 bytes en ODS 10/11).
Uso: python3 -I pp2000_fdb.py FICHERO.FDB [--rows TABLA [max]]
"""
import struct, sys, re, collections

def rle(data):
    out = bytearray(); i = 0; n = len(data)
    while i < n:
        c = data[i]; i += 1
        if c < 128:
            out += data[i:i+c]; i += c
        else:
            k = 256 - c
            if i < n:
                out += bytes([data[i]]) * k
            i += 1
    return bytes(out)

def records(d, psize):
    """yield (relation_id, page_no, slot, flags, decompressed_record)"""
    for pno in range(len(d) // psize):
        p = d[pno*psize:(pno+1)*psize]
        if p[0] != 5:
            continue
        seq, rel, cnt = struct.unpack_from('<IHH', p, 16)
        for s in range(cnt):
            off, ln = struct.unpack_from('<HH', p, 24 + 4*s)
            if off == 0 or ln < 13 or off + ln > psize:
                continue
            rec = p[off:off+ln]
            flags = struct.unpack_from('<H', rec, 10)[0]
            # rhd_deleted=1, chain=2, fragment=4, incomplete=8, blob=16, large=32
            if flags & (1 | 4 | 16):
                yield rel, pno, s, flags, None
                continue
            hdr = 13 if not (flags & 8) else 22
            yield rel, pno, s, flags, rle(rec[hdr:])

def strs(b, n=2):
    return [x.decode('latin-1') for x in re.findall(rb'[\x20-\x7e\xa0-\xff]{%d,}' % n, b)]

def main():
    path = sys.argv[1]
    d = open(path, 'rb').read()
    psize = struct.unpack_from('<H', d, 0x10)[0]
    ods = struct.unpack_from('<H', d, 0x12)[0]
    rels = {}
    fields = collections.defaultdict(list)
    counts = collections.Counter()
    for rel, pno, s, fl, rec in records(d, psize):
        if rec is None:
            continue
        counts[rel] += 1
        if rel == 6:   # RDB$RELATIONS
            # RDB$RELATION_NAME es CHAR(31) rellenado con espacios: primer tramo imprimible de >=31 bytes
            name = None
            for x in strs(rec[28:], 31):
                x2 = x[:31].strip()
                if re.fullmatch(r'[A-Z][A-Z0-9_$]*', x2):
                    name = x2; break
            # RDB$RELATION_ID: smallint tras null-bitmap (4 bytes en ODS10 con <=32 campos) y 3 blobs (8 bytes)
            rid = struct.unpack_from('<H', rec, 4 + 24)[0] if len(rec) > 30 else None
            if name:
                rels[rid] = name
        elif rel == 5:  # RDB$RELATION_FIELDS
            ss = []
            for x in strs(rec, 31):
                # dos CHAR(31) seguidos pueden salir como un solo tramo
                for k in range(0, len(x) - 30, 31):
                    t = x[k:k+31].strip()
                    if re.fullmatch(r'[A-Z][A-Z0-9_$]*', t):
                        ss.append(t)
            if len(ss) >= 2:
                fields[ss[1]].append(ss[0])
    print('# %s  page_size=%d ods=0x%x' % (path, psize, ods))
    if len(sys.argv) > 2 and sys.argv[2] == '--rows':
        tname = sys.argv[3]; mx = int(sys.argv[4]) if len(sys.argv) > 4 else 20
        rid = [k for k, v in rels.items() if v == tname]
        if not rid:
            print('tabla no encontrada'); return
        k = 0
        for rel, pno, s, fl, rec in records(d, psize):
            if rel == rid[0] and rec is not None:
                print(' | '.join(x.strip() for x in strs(rec, 1)))
                k += 1
                if k >= mx: break
        return
    for rid in sorted(rels, key=lambda x: (x is None, x)):
        name = rels[rid]
        if name.startswith('RDB$') or name.startswith('MON$'):
            continue
        print('%s\tid=%s\tregistros~%d\tcols=%s' % (name, rid, counts.get(rid, 0), ','.join(dict.fromkeys(fields.get(name, [])))))

if __name__ == '__main__':
    main()
