#!/usr/bin/env python3
"""Fase 1 (CAL): extractor de prueba de las tablas compiladas de los CAL VAN (patrones de máquina).

Busca en la sección CODE dos patrones que genera Borland para las tablas de CAL224
(ver docs/binarios/CAL224.dll.md §2.3):

  lids   - Cal_GetLidParamTable: secuencias  3C <lid> 75 0C..10 C7 01 <ptr32> BA <n32> (E9|EB|…)
           (cmp al,lid / jne / mov [ecx],tabla / mov edx,n / jmp largo o corto). Cada tabla son n registros
           de 37 bytes: [0] índice en BSI.ini, [1..3] posición, [4] tamaño, [5..34] NOMBRE,
           [35] tipo, [36] id de conversión.
  faults - Cal_LoadFaultCodeMap: secuencias '[lea reg,[ebx+d]] push reg' precedidas de tres
           'push imm32' (perm, fug, marca; códigos de 3 caracteres [0-9A-Z]{3} o en blanco) y
           seguidas de 'call rel32' al mismo destino (Cal_SetFaultMapEntry).

Uso (solo lectura; la salida es dato de PSA: no se guarda en el repositorio):
    python3 -I tools/fase1_cal_tables.py summary DIR_COM [ECUTYID ...]   # recuentos por CAL
    python3 -I tools/fase1_cal_tables.py lids FICHERO [--dump]
    python3 -I tools/fase1_cal_tables.py faults FICHERO
"""
import collections
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fase1_cal_pe as pe  # noqa: E402

LID_RX = re.compile(rb'\x3c(.)\x75[\x0c-\x10]\xc7\x01(.{4})\xba(.{4})(?:\xe9|\xeb|[\x5d\xc3\x8b])', re.S)
CODE_RX = re.compile(r'^[0-9A-Z]{3}$')  # typedef (2) + caracterización (Z, L, C, B…)


class Img:
    def __init__(self, path):
        self.d, self.ib, _dirs, self.secs = pe.load(path)
        self.code = [s for s in self.secs if s[0] == 'CODE']

    def off(self, va):
        return pe.rva2off(self.secs, va - self.ib)

    def cstr(self, va, mx=40):
        o = self.off(va)
        if o is None:
            return None
        e = self.d.find(b'\0', o, o + mx)
        if e < 0:
            return None
        s = self.d[o:e]
        return s.decode('latin-1') if all(0x20 <= c < 0x7f for c in s) else None

    def code_bytes(self):
        for n, va, vs, raw, rs in self.code:
            yield self.ib + va, self.d[raw:raw + rs]


def lids(img):
    out = []
    for base, c in img.code_bytes():
        for m in LID_RX.finditer(c):
            lid = m.group(1)[0]
            ptr = struct.unpack('<I', m.group(2))[0]
            n = struct.unpack('<I', m.group(3))[0]
            o = img.off(ptr)
            if o is None or n == 0 or n > 2000:
                continue
            nm = img.d[o + 5:o + 35].split(b'\0')[0]
            if not re.fullmatch(rb'[A-Z0-9_]{2,30}', nm):
                continue
            out.append((lid, ptr, n, base + m.start()))
    return out


def lid_records(img, ptr, n):
    o = img.off(ptr)
    for i in range(n):
        r = img.d[o + 37 * i:o + 37 * (i + 1)]
        yield r[0], r[1:4], r[4], r[5:35].split(b'\0')[0].decode('latin-1'), r[35], r[36]


def faults(img):
    """Devuelve {destino_call: [(perm, fug, marca, va_call)]} para el destino más frecuente."""
    calls = collections.defaultdict(list)
    for base, c in img.code_bytes():
        i = 0
        while True:
            i = c.find(b'\xe8', i)
            if i < 0:
                break
            tgt = base + i + 5 + struct.unpack_from('<i', c, i + 1)[0]
            # retroceder por la estructura: [lea reg,[ebx+disp]] push reg ; push imm32 ×3 ; call
            j = i
            if j >= 1 and 0x50 <= c[j - 1] <= 0x57:
                j -= 1
                if j >= 6 and c[j - 6] == 0x8d and (c[j - 5] >> 6) == 2:
                    j -= 6
                elif j >= 3 and c[j - 3] == 0x8d and (c[j - 2] >> 6) == 1:
                    j -= 3
            pushes = []
            while len(pushes) < 3 and j >= 5 and c[j - 5] == 0x68:
                pushes.append(struct.unpack_from('<I', c, j - 4)[0])
                j -= 5
            if len(pushes) == 3:
                a, b, m = pushes[0], pushes[1], pushes[2]  # el más cercano al call es perm (1.er argumento)
                pa, pb, pm = img.cstr(a, 6), img.cstr(b, 6), img.cstr(m, 6)
                if pa is not None and pb is not None and (CODE_RX.match(pa) or pa.strip() == '') and \
                        (CODE_RX.match(pb) or pb.strip() == ''):
                    calls[tgt].append((pa, pb, pm, base + i))
            i += 1
    if not calls:
        return None, []
    tgt = max(calls, key=lambda k: len(calls[k]))
    return tgt, calls[tgt]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == 'summary':
        d = Path(sys.argv[2])
        want = set(sys.argv[3:])
        print('cal,lid_tablas,lid_parametros,averias_destino,averias_entradas')
        for p in sorted(d.glob('[Cc][Aa][Ll]*.dll'), key=lambda x: int(re.sub(r'\D', '', x.stem) or 0)):
            num = re.sub(r'\D', '', p.stem)
            if want and num not in want:
                continue
            img = Img(str(p))
            ls = lids(img)
            tgt, fl = faults(img)
            print('%s,%d,%d,%s,%d' % (p.name, len(ls), sum(x[2] for x in ls), ('%08x' % tgt) if tgt else '-', len(fl)))
    elif cmd == 'lids':
        img = Img(sys.argv[2])
        for lid, ptr, n, va in lids(img):
            print('LID %02X tabla=%08x n=%d (cmp en %08x)' % (lid, ptr, n, va))
            if '--dump' in sys.argv:
                for idx, pos, tam, nm, typ, conv in lid_records(img, ptr, n):
                    print('   %3d %s %d %-30s tipo=%d conv=%d' % (idx, pos.hex(), tam, nm, typ, conv))
    elif cmd == 'faults':
        img = Img(sys.argv[2])
        tgt, fl = faults(img)
        print('# destino %s, %d entradas' % (('%08x' % tgt) if tgt else '-', len(fl)))
        for pa, pb, pm, va in fl:
            print('%08x perm=%s fug=%s marca=%s' % (va, pa, pb, pm))


if __name__ == '__main__':
    main()
