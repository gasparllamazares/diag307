"""Lector de diccionarios .DU8 de Diagbox (AWRoot/dtrd/trans).
Formato observado (HIPÓTESIS, verificada con POLUXVEH/POLUXDATA es_ES):
  u32 magic 0x23142314 | u32 tamaño cabecera (100) | u32 offset zona de textos | u32 n_entradas
  relleno hasta 0x64 | u32 offsets[n] (absolutos) | textos UTF-8 concatenados (longitud = offset siguiente - offset).
La referencia @P<n>-<DICO> de los scripts .s es la entrada n-1 (numeración desde 1; verificado:
@P15579-POLUXDATA -> 'lectura defectos' en el menú BSI del T6).
Uso: python3 -I tools/diagbox_du8.py <fichero.DU8> [n ...]   (n = índice desde 0; sin n: imprime todas)"""
import struct, sys

def load(path):
    b = open(path, 'rb').read()
    magic, hdr, text_off, n = struct.unpack_from('<4I', b, 0)
    assert magic == 0x23142314, hex(magic)
    offs = list(struct.unpack_from(f'<{n}I', b, hdr))
    offs.append(len(b))
    return [b[offs[i]:offs[i+1]].decode('utf-8', 'replace') for i in range(n)]

if __name__ == '__main__':
    t = load(sys.argv[1])
    idx = [int(x) for x in sys.argv[2:]] or range(len(t))
    for i in idx:
        print(i, repr(t[i]) if i < len(t) else '<fuera de rango>')
