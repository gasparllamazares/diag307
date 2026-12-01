#!/usr/bin/env python3
"""Volcado estático mínimo de un PE (solo stdlib): arquitectura, exports e imports.

Área: drivers-usb (fase 0). No ejecuta nada; solo lee bytes.

Uso:
  python3 -I tools/drivers_usb_pe.py [-e] [-i] [-f FILTRO] fichero.dll [...]
    -e  lista exports (nombre, ordinal, RVA)
    -i  lista imports (dll!función)
    -f  solo imports cuyo nombre contenga alguna de las subcadenas (separadas por comas)
"""

import struct
import sys


def rva2off(secs, rva):
    for va, vs, rp, rs in secs:
        if va <= rva < va + max(vs, rs):
            return rva - va + rp
    return None


def cstr(b, off):
    if off is None or off >= len(b):
        return ""
    e = b.find(b"\0", off)
    return b[off:e].decode("latin-1")


def parse(path):
    b = open(path, "rb").read()
    if b[:2] != b"MZ":
        return None
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        return None
    machine, nsec = struct.unpack_from("<HH", b, pe + 4)
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    is64 = magic == 0x20B
    dd = opt + (112 if is64 else 96)
    dirs = [struct.unpack_from("<II", b, dd + 8 * i) for i in range(16)]
    secs = []
    so = opt + optsz
    for i in range(nsec):
        vs, va, rs, rp = struct.unpack_from("<IIII", b, so + 40 * i + 8)
        secs.append((va, vs, rp, rs))
    info = {"machine": hex(machine), "x64": is64, "exports": [], "imports": [], "dllname": ""}
    # exports
    erva, esz = dirs[0]
    if erva:
        eo = rva2off(secs, erva)
        if eo is not None:
            (nm, base, nfun, nnames, afun, anames, aords) = struct.unpack_from("<IIIIIII", b, eo + 12)
            info["dllname"] = cstr(b, rva2off(secs, nm))
            fo = rva2off(secs, afun)
            no = rva2off(secs, anames)
            oo = rva2off(secs, aords)
            named = {}
            for i in range(nnames):
                nrva = struct.unpack_from("<I", b, no + 4 * i)[0]
                ordi = struct.unpack_from("<H", b, oo + 2 * i)[0]
                named[ordi] = cstr(b, rva2off(secs, nrva))
            for i in range(nfun):
                frva = struct.unpack_from("<I", b, fo + 4 * i)[0]
                if frva == 0:
                    continue
                info["exports"].append((base + i, named.get(i, ""), frva))
    # imports
    irva, isz = dirs[1]
    if irva:
        io = rva2off(secs, irva)
        while io is not None and io + 20 <= len(b):
            oft, ts, fc, name, ft = struct.unpack_from("<IIIII", b, io)
            if not (oft or name or ft):
                break
            dll = cstr(b, rva2off(secs, name))
            th = rva2off(secs, oft or ft)
            step = 8 if is64 else 4
            while th is not None:
                v = struct.unpack_from("<Q" if is64 else "<I", b, th)[0]
                if not v:
                    break
                if v >> (63 if is64 else 31):
                    info["imports"].append((dll, "#%d" % (v & 0xFFFF)))
                else:
                    info["imports"].append((dll, cstr(b, rva2off(secs, v & 0x7FFFFFFF) + 2)))
                th += step
            io += 20
    return info


def main():
    args = sys.argv[1:]
    se = "-e" in args
    si = "-i" in args
    flt = None
    if "-f" in args:
        k = args.index("-f")
        flt = [s.lower() for s in args[k + 1].split(",")]
        del args[k:k + 2]
    files = [a for a in args if a not in ("-e", "-i")]
    for p in files:
        info = parse(p)
        if not info:
            print(f"== {p}: no es PE")
            continue
        print(f"== {p}: machine={info['machine']} x64={info['x64']} dllname={info['dllname']!r} "
              f"exports={len(info['exports'])} imports={len(info['imports'])}")
        if se:
            for o, n, r in info["exports"]:
                print(f"  E {o:4d} {n or '(sin nombre)'} rva=0x{r:x}")
        if si or flt:
            for d, f in info["imports"]:
                if flt and not any(s in f.lower() or s in d.lower() for s in flt):
                    continue
                print(f"  I {d}!{f}")


if __name__ == "__main__":
    main()
