"""Parser mínimo de accesos directos .lnk de Windows (MS-SHLLINK).
Uso: python3 -I tools/diagbox_lnk.py <fichero.lnk> [...]
Imprime destino (LinkInfo / IDList), argumentos, directorio de trabajo e icono.
Solo lee; no ejecuta nada."""
import struct, sys

def u16str(b, off):
    n = struct.unpack_from('<H', b, off)[0]
    s = b[off+2:off+2+n*2].decode('utf-16le', 'replace')
    return s, off+2+n*2

def cstr(b, off):
    e = b.index(b'\0', off)
    return b[off:e].decode('cp1252', 'replace')

def parse(path):
    b = open(path, 'rb').read()
    assert struct.unpack_from('<I', b, 0)[0] == 0x4C, 'no es .lnk'
    flags = struct.unpack_from('<I', b, 0x14)[0]
    attrs = struct.unpack_from('<I', b, 0x18)[0]
    out = {'flags': hex(flags)}
    off = 0x4C
    idlist_names = []
    if flags & 1:  # HasLinkTargetIDList
        n = struct.unpack_from('<H', b, off)[0]
        idl = b[off+2:off+2+n]
        p = 0
        while p < len(idl):
            sz = struct.unpack_from('<H', idl, p)[0]
            if sz == 0: break
            item = idl[p:p+sz]
            # nombre corto ASCII en items de fichero (tipo 0x3x)
            if len(item) > 14 and item[2] & 0x70 == 0x30:
                try: idlist_names.append(cstr(item, 14))
                except ValueError: pass
            elif len(item) > 3 and item[2] == 0x2f:
                idlist_names.append(item[3:].split(b'\0')[0].decode('cp1252','replace'))
            p += sz
        off += 2 + n
        out['idlist'] = '\\'.join(idlist_names)
    if flags & 2:  # HasLinkInfo
        li_size, li_hdr, li_flags, vid_off, lbp_off, cnrl_off, cps_off = struct.unpack_from('<7I', b, off)
        if li_flags & 1:
            out['local_base_path'] = cstr(b, off+lbp_off)
        out['common_path_suffix'] = cstr(b, off+cps_off)
        if li_hdr >= 0x24:
            lbpu = struct.unpack_from('<I', b, off+0x1C)[0]
            if lbpu: 
                e = off+lbpu
                s = b[e:]
                out['local_base_path_u'] = s[:s.find(b'\0\0\0')+1].decode('utf-16le','replace')
        off += li_size
    unicode = bool(flags & 0x80)
    for bit, name in ((4, 'name'), (8, 'relative_path'), (0x10, 'working_dir'), (0x20, 'arguments'), (0x40, 'icon_location')):
        if flags & bit:
            if unicode:
                s, off = u16str(b, off)
            else:
                n = struct.unpack_from('<H', b, off)[0]
                s = b[off+2:off+2+n].decode('cp1252', 'replace'); off += 2+n
            out[name] = s
    # bloques extra: buscar EnvironmentVariableDataBlock (0xA0000001)
    while off + 8 <= len(b):
        sz, sig = struct.unpack_from('<II', b, off)
        if sz < 4: break
        if sig == 0xA0000001:
            out['env_target'] = b[off+8:off+8+260].split(b'\0')[0].decode('cp1252','replace')
        if sig == 0xA0000003 and sz >= 0x60:
            out['tracker_machine'] = b[off+16:off+32].split(b'\0')[0].decode('cp1252','replace')
        off += sz
    return out

if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('==', p)
        for k, v in parse(p).items():
            print(f'  {k}: {v}')
