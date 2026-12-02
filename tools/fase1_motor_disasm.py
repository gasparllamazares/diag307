#!/usr/bin/env python3
"""Desensamblado anotado de una función de un PE32 (análisis estático, sin ejecutar nada).

Usa `objdump -d -M intel` y anota:
  - inmediatos y desplazamientos que apuntan a cadenas ASCII del propio PE,
  - destinos de `call` con el nombre de la función según un volcado TSV de Ghidra
    (`<prog>.functions.tsv` de tools/ghidra/Fase1MotorDump.java: dirección, nombre, tamaño, llamantes).
  - registros base cargados con `mov reg, imm` (patrón Borland: `mov edi, base; lea edx,[edi+off]`).

Uso:
  python3 -I tools/fase1_motor_disasm.py PE DIR_HEX [--funcs FUNCS.tsv] [--len N]
Si se da --funcs, el final de la función se toma del tamaño del volcado.
"""
import re
import struct
import subprocess
import sys


def load_pe(path):
    d = open(path, 'rb').read()
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    n = struct.unpack_from('<H', d, pe + 6)[0]
    osz = struct.unpack_from('<H', d, pe + 20)[0]
    ib = struct.unpack_from('<I', d, pe + 24 + 28)[0]
    so = pe + 24 + osz
    secs = []
    for i in range(n):
        vs, va, rs, raw = struct.unpack_from('<IIII', d, so + 40 * i + 8)
        secs.append((ib + va, max(vs, rs), raw, rs))
    return d, secs


def read_str(d, secs, va, maxlen=160):
    for sva, sz, raw, rs in secs:
        if sva <= va < sva + sz:
            off = va - sva
            if off >= rs:
                return None
            o = raw + off
            end = d.find(b'\0', o, o + maxlen + 1)
            if end < 0:
                end = o + maxlen
            s = d[o:end]
            if len(s) >= 2 and all(32 <= c < 127 or c in (9, 10, 13) or c >= 0xa0 for c in s):
                return s.decode('latin-1').replace('\n', '\\n')
            return None
    return None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    pe, start = argv[0], int(argv[1], 16)
    funcs, length = {}, 0x200
    if '--funcs' in argv:
        for line in open(argv[argv.index('--funcs') + 1], encoding='utf-8'):
            p = line.rstrip('\n').split('\t')
            if len(p) >= 3:
                funcs[int(p[0], 16)] = (p[1], int(p[2]))
    if '--len' in argv:
        length = int(argv[argv.index('--len') + 1], 0)
    elif start in funcs:
        length = funcs[start][1] + 16
    d, secs = load_pe(pe)
    out = subprocess.run(['objdump', '-d', '-M', 'intel', '--no-show-raw-insn',
                          '--start-address=%#x' % start, '--stop-address=%#x' % (start + length), pe],
                         capture_output=True, text=True).stdout
    regs = {}
    for line in out.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\s+(.*)', line)
        if not m:
            continue
        addr, ins = int(m.group(1), 16), m.group(2)
        notes = []
        mm = re.match(r'mov\s+(e[a-z]{2}),0x([0-9a-f]+)$', ins)
        if mm:
            regs[mm.group(1)] = int(mm.group(2), 16)
        for h in re.findall(r'0x([0-9a-f]{6,8})', ins):
            v = int(h, 16)
            if ins.startswith('call') or ins.startswith('j'):
                if v in funcs:
                    notes.append(funcs[v][0])
                continue
            s = read_str(d, secs, v)
            if s:
                notes.append('"%s"' % s[:120])
        for r, off in re.findall(r'\[(e[a-z]{2})\+0x([0-9a-f]+)\]', ins):
            if r in regs and ins.startswith(('lea', 'push', 'mov')):
                s = read_str(d, secs, regs[r] + int(off, 16))
                if s:
                    notes.append('"%s"' % s[:120])
        cm = re.match(r'call\s+DWORD PTR ds:0x([0-9a-f]+)', ins)
        if cm:
            notes.append('[iat %s]' % cm.group(1))
        print('%08x  %-50s %s' % (addr, ins, ('; ' + ' | '.join(notes)) if notes else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
