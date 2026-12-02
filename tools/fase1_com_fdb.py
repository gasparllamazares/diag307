#!/usr/bin/env python3
"""Lector tipado de tablas Firebird ODS 10 (sin cliente), con blobs. Fase 1, área comunicación.

Amplía tools/pp2000_fdb.py: decodifica cada registro con su formato real (RDB$FORMATS) y lee
los blobs (nivel 0 en página de datos y nivel 1 en páginas de blob). Solo lectura.

Formato (según el código abierto de Firebird 2.x, ods.h / met.epp; HIPÓTESIS verificadas con
los propios ficheros):
- página de datos (tipo 5): pag(16) + dpg_sequence u32 + relation u16 + count u16 + {off,len}[]
- registro: rhd(13 bytes; flags u16 en +10, formato u8 en +12) + datos comprimidos RLE;
  registro incompleto: rhdf(22 bytes; página y línea del fragmento siguiente en +16/+20)
- RDB$FORMATS (relación 8): [4 B nulos][u16 rel][u16 formato][blob 8 B]; el blob es una lista de
  descriptores de 12 B: dtype u8, scale s8, length u16, sub_type s16, flags u16, offset u32
- id de blob en un registro: u16 relación, u8 reservado, u8 número alto, u32 número de registro;
  número de registro = dpg_sequence * max_records + línea
- cabecera de blob (blh): nivel en +12, longitud total en +20, datos o vector de páginas en +28
- página de blob (tipo 8): datos a partir de +28 (longitud u16 en +24)

Los nombres de columna se asignan por orden de RDB$FIELD_ID leído de RDB$RELATION_FIELDS de forma
heurística; si falla, se muestran como c0, c1...

Uso:
  python3 -I tools/fase1_com_fdb.py BASE.FDB --format TABLA
  python3 -I tools/fase1_com_fdb.py BASE.FDB --rows TABLA [max] [--cols C1,C2] [--where COL=VAL]
  python3 -I tools/fase1_com_fdb.py BASE.FDB --blob TABLA COL --where COL=VAL --out FICHERO
  --raw: nombra las columnas c0, c1... por su posición en el formato (cuando el orden heurístico
  de los nombres no es fiable)
Los blobs se muestran resumidos (longitud y primeros bytes); con --out se guardan en un fichero
(que debe ir a un directorio de trabajo fuera del repositorio: son datos de PSA/Actia).
"""
import struct, sys, collections, re

# dtype interno de Firebird (dsc.h): 1 text, 3 varying, 8 short, 9 long, 10 quad, 11 real,
# 12 double, 14 date, 15 time, 16 timestamp, 17 blob, 18 array, 19 int64
DT = {1: 'text', 2: 'cstring', 3: 'varying', 7: 'byte', 8: 'short', 9: 'long', 10: 'quad',
      11: 'float', 12: 'double', 13: 'd_float', 14: 'date', 15: 'time', 16: 'timestamp',
      17: 'blob', 18: 'array', 19: 'int64'}


def rle(data):
    out = bytearray(); i = 0; n = len(data)
    while i < n:
        c = data[i]; i += 1
        if c < 128:
            out += data[i:i + c]; i += c
        else:
            k = 256 - c
            if i < n:
                out += bytes([data[i]]) * k
            i += 1
    return bytes(out)


class FDB:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        self.ps = struct.unpack_from('<H', self.d, 0x10)[0]
        self.npages = len(self.d) // self.ps
        # índice: (rel, seq) -> página
        self.dp = {}
        for pno in range(self.npages):
            o = pno * self.ps
            if self.d[o] == 5:
                seq, rel, cnt = struct.unpack_from('<IHH', self.d, o + 16)
                self.dp[(rel, seq)] = pno
        # máx. registros por página: (ps - 28) / (4 + 13) en ODS 10 (HIPÓTESIS, se valida con los blobs)
        self.maxrec = (self.ps - 28) // (4 + 13)
        self.formats = {}
        self._load_formats()
        self.rels = self._load_relations()
        self.fields = self._load_fields()
        self.raw = False

    def page(self, pno):
        return self.d[pno * self.ps:(pno + 1) * self.ps]

    def raw_records(self, rel):
        for (r, seq), pno in sorted(self.dp.items()):
            if r != rel:
                continue
            p = self.page(pno)
            cnt = struct.unpack_from('<H', p, 22)[0]
            for s in range(cnt):
                off, ln = struct.unpack_from('<HH', p, 24 + 4 * s)
                if off == 0 or ln < 13 or off + ln > self.ps:
                    continue
                yield seq, s, p[off:off + ln]

    def records(self, rel):
        """Registros primarios no borrados: (formato, datos descomprimidos)."""
        for seq, s, rec in self.raw_records(rel):
            flags = struct.unpack_from('<H', rec, 10)[0]
            if flags & (1 | 2 | 16):       # borrado, versión antigua, blob
                continue
            fmt = rec[12]
            if flags & 4:                  # fragmento: no es primario
                continue
            if flags & 8:                  # incompleto: concatenar fragmentos
                fpage, fline = struct.unpack_from('<IH', rec, 16)
                body = rec[22:]
                data = bytearray(body)
                for _ in range(64):
                    if fpage >= self.npages:
                        break
                    p = self.page(fpage)
                    off, ln = struct.unpack_from('<HH', p, 24 + 4 * fline)
                    frag = p[off:off + ln]
                    ff = struct.unpack_from('<H', frag, 10)[0]
                    if ff & 8:
                        fpage, fline = struct.unpack_from('<IH', frag, 16)
                        data += frag[22:]
                    else:
                        data += frag[13:]
                        break
                yield fmt, rle(bytes(data))
            else:
                yield fmt, rle(rec[13:])

    def blob(self, bid):
        rel, _res, up, num = struct.unpack_from('<HBBI', bid, 0)
        recno = (up << 32) | num
        seq, line = divmod(recno, self.maxrec)
        pno = self.dp.get((rel, seq))
        if pno is None:
            return None
        p = self.page(pno)
        cnt = struct.unpack_from('<H', p, 22)[0]
        if line >= cnt:
            return None
        off, ln = struct.unpack_from('<HH', p, 24 + 4 * line)
        rec = p[off:off + ln]
        flags = struct.unpack_from('<H', rec, 10)[0]
        if not flags & 16:
            return None
        level = rec[12]
        length = struct.unpack_from('<I', rec, 20)[0]
        if level == 0:
            data = rec[28:]
        else:
            data = bytearray()
            pages = [struct.unpack_from('<I', rec, 28 + 4 * i)[0] for i in range((len(rec) - 28) // 4)]
            if level == 2:
                p2 = []
                for pg in pages:
                    bp = self.page(pg)
                    n = struct.unpack_from('<H', bp, 24)[0]
                    p2 += [struct.unpack_from('<I', bp, 28 + 4 * i)[0] for i in range(n // 4)]
                pages = p2
            for pg in pages:
                bp = self.page(pg)
                n = struct.unpack_from('<H', bp, 24)[0]
                data += bp[28:28 + n]
            data = bytes(data)
        # blob segmentado: [u16 len][seg]... ; si encaja exactamente, se quitan las cabeceras
        segs = bytearray(); i = 0; ok = True
        while i < len(data):
            if i + 2 > len(data):
                ok = False; break
            n = struct.unpack_from('<H', data, i)[0]
            if i + 2 + n > len(data):
                ok = False; break
            segs += data[i + 2:i + 2 + n]; i += 2 + n
        if ok and len(segs) == length:
            return bytes(segs)
        return data[:length]

    def _load_formats(self):
        for fmt, rec in self.records(8):
            if len(rec) < 16:
                continue
            rel, f = struct.unpack_from('<HH', rec, 4)
            b = self.blob(rec[8:16])
            if not b:
                continue
            descs = []
            for i in range(len(b) // 12):
                dt, sc, ln, st, fl, off = struct.unpack_from('<BbHhHI', b, 12 * i)
                descs.append((dt, sc, ln, st, off))
            self.formats[(rel, f)] = descs

    def _load_relations(self):
        rels = {}
        for fmt, rec in self.records(6):
            for m in re.finditer(rb'[A-Z][A-Z0-9_$]{1,30} *', rec):
                pass
            # nombre CHAR(31) relleno con espacios; id smallint en +28 (como pp2000_fdb.py)
            names = [x.decode('latin-1')[:31].strip() for x in re.findall(rb'[\x20-\x7e]{31,}', rec[28:])]
            names = [n for n in names if re.fullmatch(r'[A-Z][A-Z0-9_$]*', n)]
            if names and len(rec) > 30:
                rels[struct.unpack_from('<H', rec, 28)[0]] = names[0]
        return rels

    def _load_fields(self):
        """RDB$RELATION_FIELDS: nombre de campo, relación y RDB$FIELD_ID (heurístico)."""
        out = collections.defaultdict(dict)
        for fmt, rec in self.records(5):
            # FIELD_NAME CHAR(31) en +4, RELATION_NAME CHAR(31) en +35 (null bitmap de 4 B)
            if len(rec) < 66:
                continue
            fname = rec[4:35].decode('latin-1').strip()
            rname = rec[35:66].decode('latin-1').strip()
            if not re.fullmatch(r'[A-Z][A-Z0-9_$]*', fname or '-') or not re.fullmatch(r'[A-Z][A-Z0-9_$]*', rname or '-'):
                continue
            out[rname][fname] = rec
        return out

    def field_order(self, tname, ncols):
        """Ordena los campos por RDB$FIELD_ID buscando el smallint que da una permutación 0..n-1."""
        recs = self.fields.get(tname, {})
        names = list(recs)
        if len(names) != ncols:
            return None
        minlen = min(len(r) for r in recs.values())
        # RDB$FIELD_ID está en +302 en las bases de PP2000 (comprobado con PROTOCOL, cuyos blobs
        # PROTFILEn corresponden a PROTFNAMEn); si no da una permutación, se busca otro desplazamiento
        for off in [302] + list(range(66, minlen - 1, 2)):
            ids = [struct.unpack_from('<H', recs[n], off)[0] for n in names]
            if sorted(ids) == list(range(ncols)):
                return [n for _, n in sorted(zip(ids, names))]
        return None

    def table(self, tname):
        rid = [k for k, v in self.rels.items() if v == tname]
        if not rid:
            raise SystemExit('tabla no encontrada: %s' % tname)
        return rid[0]

    def decode(self, rel, fmt, rec):
        descs = self.formats.get((rel, fmt))
        if descs is None:
            return None
        vals = []
        nb = len(descs)
        for i, (dt, sc, ln, st, off) in enumerate(descs):
            if dt == 0:
                vals.append(None); continue
            null = (rec[i // 8] >> (i % 8)) & 1 if i // 8 < len(rec) else 1
            if null or off + max(ln, 1) > len(rec):
                vals.append(None); continue
            if dt == 1:
                v = rec[off:off + ln].decode('latin-1').rstrip()
            elif dt == 3:
                n = struct.unpack_from('<H', rec, off)[0]
                v = rec[off + 2:off + 2 + n].decode('latin-1')
            elif dt == 8:
                v = struct.unpack_from('<h', rec, off)[0]
            elif dt == 9:
                v = struct.unpack_from('<i', rec, off)[0]
            elif dt == 19:
                v = struct.unpack_from('<q', rec, off)[0]
            elif dt == 11:
                v = struct.unpack_from('<f', rec, off)[0]
            elif dt == 12:
                v = struct.unpack_from('<d', rec, off)[0]
            elif dt == 17:
                v = ('BLOB', rec[off:off + 8])
            else:
                v = rec[off:off + ln].hex()
            if sc and isinstance(v, int):
                v = v * (10 ** sc)
            vals.append(v)
        return vals

    def rows(self, tname):
        rel = self.table(tname)
        cols = None
        for fmt, rec in self.records(rel):
            vals = self.decode(rel, fmt, rec)
            if vals is None:
                continue
            if cols is None or len(cols) != len(vals):
                cols = (None if self.raw else self.field_order(tname, len(vals))) or ['c%d' % i for i in range(len(vals))]
            yield dict(zip(cols, vals))


def show(v, full=False):
    if isinstance(v, tuple) and v[0] == 'BLOB':
        return '<blob>'
    return repr(v) if not isinstance(v, str) else v


def main():
    a = sys.argv[1:]
    db = FDB(a[0])
    if '--raw' in a:
        db.raw = True
        a.remove('--raw')
    if a[1] == '--format':
        rel = db.table(a[2])
        last = []
        for (r, f), descs in sorted(db.formats.items()):
            if r == rel:
                print('formato', f)
                for i, (dt, sc, ln, st, off) in enumerate(descs):
                    print('  %2d %-9s len=%-4d scale=%d sub=%d off=%d' % (i, DT.get(dt, dt), ln, sc, st, off))
                last = descs
        print('orden de campos:', db.field_order(a[2], len(last)))
        return
    where = None; cols = None; out = None
    if '--where' in a:
        k, v = a[a.index('--where') + 1].split('=', 1); where = (k, v)
    if '--cols' in a:
        cols = a[a.index('--cols') + 1].split(',')
    if '--out' in a:
        out = a[a.index('--out') + 1]
    if a[1] == '--rows':
        mx = int(a[3]) if len(a) > 3 and a[3].isdigit() else 50
        k = 0
        for r in db.rows(a[2]):
            if where and str(r.get(where[0])) != where[1]:
                continue
            items = [(c, r.get(c)) for c in (cols or r.keys())]
            parts = []
            for c, v in items:
                if isinstance(v, tuple) and v[0] == 'BLOB':
                    b = db.blob(v[1])
                    v = '<blob %s>' % ('?' if b is None else '%d B: %r' % (len(b), b[:24]))
                parts.append('%s=%s' % (c, v))
            print(' | '.join(parts))
            k += 1
            if k >= mx:
                break
    elif a[1] == '--blob':
        col = a[3]
        for r in db.rows(a[2]):
            if where and str(r.get(where[0])) != where[1]:
                continue
            b = db.blob(r[col][1]) if r.get(col) else None
            if b is None:
                print('sin blob'); return
            if out:
                open(out, 'wb').write(b)
                print('guardado %d B en %s' % (len(b), out))
            else:
                print('%d B: %r' % (len(b), b[:64]))
            return


if __name__ == '__main__':
    main()
