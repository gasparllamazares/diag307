"""Volcado heurístico de registros de una base Firebird (ODS 11, Firebird 2.x) sin servidor.
Recorre las páginas de datos (tipo 5), descomprime cada registro (RLE de Firebird) y
imprime: id de relación, nº de página/línea y las cadenas imprimibles del registro.
No interpreta formatos de tabla (eso es trabajo de la fase 1); sirve para triaje.
Uso: python3 -I tools/diagbox_fdb_strings.py <fichero.fdb> [--rel N] [--grep TEXTO] [--min 2]
Solo lectura."""
import struct, sys, re, argparse

def rle_decompress(data):
    out = bytearray(); i = 0; n = len(data)
    while i < n:
        c = struct.unpack_from('b', data, i)[0]; i += 1
        if c > 0:
            out += data[i:i+c]; i += c
        elif c < 0:
            if i >= n: break
            out += bytes([data[i]]) * (-c); i += 1
    return bytes(out)

def records(path):
    with open(path, 'rb') as f:
        hdr = f.read(64)
        page_size = struct.unpack_from('<H', hdr, 0x10)[0]
        f.seek(0)
        pno = 0
        while True:
            pg = f.read(page_size)
            if len(pg) < page_size: break
            if pg[0] == 5:  # data page
                seq, rel, cnt = struct.unpack_from('<IHH', pg, 16)
                for k in range(cnt):
                    off, ln = struct.unpack_from('<HH', pg, 24 + 4*k)
                    if off == 0 or ln < 13 or off + ln > page_size: continue
                    rec = pg[off:off+ln]
                    flags = struct.unpack_from('<H', rec, 10)[0]
                    body = rec[22:] if flags & 0x80 else rec[13:]  # rhd_incomplete -> cabecera rhdf
                    if flags & 0x1:  # borrado
                        continue
                    yield rel, pno, k, rle_decompress(body)
            pno += 1

def strings_of(b, minlen):
    return [m.group().decode('latin-1') for m in re.finditer(rb'[\x20-\x7e\xa0-\xff]{%d,}' % minlen, b)]

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('fdb'); ap.add_argument('--rel', type=int); ap.add_argument('--grep'); ap.add_argument('--min', type=int, default=2)
    a = ap.parse_args()
    for rel, pno, k, data in records(a.fdb):
        if a.rel is not None and rel != a.rel: continue
        s = strings_of(data, a.min)
        line = ' | '.join(s)
        if a.grep and a.grep not in line: continue
        print(f'{rel}\t{pno}:{k}\t{line}')
