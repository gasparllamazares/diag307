#!/usr/bin/env python3
"""Lector estático de diccionarios .DBZ de PP2000/Lexia (THESAUxx.DBZ, REF_THESAUxx.DBZ).

Formato observado (fase 0, HIPÓTESIS verificada en ThesauFR.DBZ):
  0x00 u32 magic 0x13421342
  0x04 u32 tamaño de cabecera (0x64)
  0x08 u32 offset del bloque de cadenas (= 0x64 + 4*n)
  0x0C u32 n = número de entradas
  0x64 u32[n] offsets absolutos de cada cadena (Latin-1, terminada en NUL)
Numeración: el número de frase N (el que usan los .ini/.s, p. ej. fichqual.ini
PhraseIntitule=111792 -> "nom du point de service") es la entrada N-1 (base 1).
Uso: python3 -I pp2000_dbz.py FICHERO [num ...]   -> imprime las frases pedidas
     python3 -I pp2000_dbz.py FICHERO --grep TEXTO -> busca (sin mayúsculas)
     python3 -I pp2000_dbz.py FICHERO --dump        -> num<TAB>texto de todas
"""
import struct, sys

def load(path):
    d = open(path, 'rb').read()
    magic, hdr, data_off, n = struct.unpack_from('<4I', d, 0)
    assert magic == 0x13421342, hex(magic)
    offs = struct.unpack_from('<%dI' % n, d, hdr)
    return d, offs

def phrase(d, offs, num):
    i = num - 1
    if i < 0 or i >= len(offs):
        return None
    o = offs[i]
    if o == 0:
        return None
    e = d.index(b'\0', o)
    return d[o:e].decode('latin-1')

def main():
    path = sys.argv[1]
    d, offs = load(path)
    args = sys.argv[2:]
    if not args:
        print('entradas:', len(offs))
        return
    if args[0] == '--grep':
        pat = args[1].lower()
        for i in range(1, len(offs) + 1):
            t = phrase(d, offs, i)
            if t and pat in t.lower():
                print('%d\t%s' % (i, t))
    elif args[0] == '--dump':
        for i in range(1, len(offs) + 1):
            t = phrase(d, offs, i)
            if t is not None:
                print('%d\t%s' % (i, t))
    else:
        for a in args:
            print('%s\t%s' % (a, phrase(d, offs, int(a))))

if __name__ == '__main__':
    main()
