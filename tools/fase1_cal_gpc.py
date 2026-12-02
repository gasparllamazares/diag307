#!/usr/bin/env python3
"""Fase 1 (CAL): tabla COMMAND de GPC_PP2000.FDB por tipo de centralita, con sus blobs.

Lector estático (sin cliente Firebird), sobre la base de tools/pp2000_fdb.py:
  - registros de datos: rhd de 13 bytes + RLE (pp2000_fdb.rle);
  - blob de nivel 0: cabecera blh de 28 bytes (max_segment@8, flags@10=0x10, level@12,
    count@16, length@20, sub_type@24) y después segmentos <u16 longitud><bytes>;
  - id de blob = (relación u32, número de registro u32); número de registro =
    dpg_sequence * 239 + línea (239 registros por página de datos con página de 4096,
    calibrado en COMMAND: el registro de la línea 4 de la página de secuencia 1 apunta a
    los blobs 0xF0..0xF2, que están en las líneas 1..3 de esa página).

Formato del registro de COMMAND (relación 146; calibrado a mano, ver fase1 cal.md §2):
  +0  bitmap de nulos (u32)       +4  COMDATA  blob id (8)   +12 COMCODE blob id (8)
  +20 COMECU blob id (8)          +28 COMNAME  VARCHAR(30) (u16 longitud + 30)
  +60 ECUTYID (i32)               +64 COMID (i32)            +68 COMDATANB (i16)
  +70 (i16, sin nombre: 1 en todas las filas vistas)         +72 COMDATATYPE CHAR(1)

Uso:
    python3 -I tools/fase1_cal_gpc.py FICHERO.FDB command ECUTYID [ECUTYID...]
    python3 -I tools/fase1_cal_gpc.py FICHERO.FDB command-stats   # nº de comandos por ECUTYID y nombre
Solo lectura.
"""
import collections
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pp2000_fdb as fdb  # noqa: E402

PS = 4096
MAXREC = 239
REL_COMMAND = 146


class Db:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        self.ps = struct.unpack_from('<H', self.d, 0x10)[0]
        assert self.ps == PS
        self.pages = {}  # (rel, seq) -> page number
        for pno in range(len(self.d) // PS):
            q = self.d[pno * PS:(pno + 1) * PS]
            if q[0] == 5:
                seq, rel, _cnt = struct.unpack_from('<IHH', q, 16)
                self.pages[(rel, seq)] = pno

    def raw(self, rel, recno):
        seq, line = divmod(recno, MAXREC)
        pno = self.pages.get((rel, seq))
        if pno is None:
            return None
        q = self.d[pno * PS:(pno + 1) * PS]
        cnt = struct.unpack_from('<H', q, 22)[0]
        if line >= cnt:
            return None
        off, ln = struct.unpack_from('<HH', q, 24 + 4 * line)
        return q[off:off + ln]

    def blob(self, bid):
        """bid = 8 bytes (rel u32, recno u32). Devuelve lista de segmentos o None."""
        rel, recno = struct.unpack('<II', bid)
        if rel == 0 and recno == 0:
            return None
        r = self.raw(rel, recno)
        if r is None or len(r) < 28:
            return ['<blob no encontrado>']
        flags, level = struct.unpack_from('<H', r, 10)[0], r[12]
        if not flags & 0x10:
            return ['<no es blob>']
        if level != 0:
            return ['<blob de nivel %d no soportado>' % level]
        segs, i = [], 28
        while i + 2 <= len(r):
            n = struct.unpack_from('<H', r, i)[0]
            segs.append(r[i + 2:i + 2 + n])
            i += 2 + n
        return segs

    def records(self, rel):
        for r, _p, _s, _fl, rec in fdb.records(self.d, PS):
            if r == rel and rec is not None:
                yield rec


def commands(db):
    for rec in db.records(REL_COMMAND):
        if len(rec) < 73:
            continue
        nulls = struct.unpack_from('<I', rec, 0)[0]
        n = struct.unpack_from('<H', rec, 28)[0]
        yield {
            'COMDATA': None if nulls & 1 else db.blob(rec[4:12]),
            'COMCODE': None if nulls & 2 else db.blob(rec[12:20]),
            'COMECU': None if nulls & 4 else db.blob(rec[20:28]),
            'COMNAME': rec[30:30 + n].decode('latin-1'),
            'ECUTYID': struct.unpack_from('<i', rec, 60)[0],
            'COMID': struct.unpack_from('<i', rec, 64)[0],
            'COMDATANB': struct.unpack_from('<h', rec, 68)[0],
            'X70': struct.unpack_from('<h', rec, 70)[0],
            'COMDATATYPE': chr(rec[72]),
        }


def fmt(segs):
    if segs is None:
        return '-'
    return ' '.join(s.hex().upper() if isinstance(s, bytes) else s for s in segs)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    db = Db(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == 'command':
        want = {int(x) for x in sys.argv[3:]}
        rows = [c for c in commands(db) if c['ECUTYID'] in want]
        rows.sort(key=lambda c: (c['ECUTYID'], c['COMID']))
        print('ECUTYID|COMID|COMNAME|TYPE|NB|COMDATA|COMCODE|COMECU')
        for c in rows:
            print('%d|%d|%s|%s|%d|%s|%s|%s' % (c['ECUTYID'], c['COMID'], c['COMNAME'], c['COMDATATYPE'],
                                              c['COMDATANB'], fmt(c['COMDATA']), fmt(c['COMCODE']),
                                              fmt(c['COMECU'])))
    elif cmd == 'command-stats':
        per = collections.Counter()
        names = collections.Counter()
        for c in commands(db):
            per[c['ECUTYID']] += 1
            names[c['COMNAME']] += 1
        print('# ECUTYID con comandos:', len(per), ' filas:', sum(per.values()))
        for k, v in names.most_common(60):
            print('%6d %s' % (v, k))


if __name__ == '__main__':
    main()
