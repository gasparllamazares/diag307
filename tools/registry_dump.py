#!/usr/bin/env python3
"""Lector mínimo de colmenas de registro de Windows (formato regf), sin dependencias.

Pensado para analizar de forma estática las colmenas extraídas de la VM
(re_work/fs/Windows/System32/config/{SOFTWARE,SYSTEM}, Users/DIAG/NTUSER.DAT,
UsrClass.dat). Nunca escribe en la colmena. Ejecutar con `python3 -I`.

Subcomandos:
  dump COLMENA [--prefijo HKLM\\SOFTWARE] [--grep REGEX] [--maxbin N]
      Una línea TSV por valor: clave, última_escritura, nombre, tipo, datos.
      Las claves sin valores salen con nombre vacío.
  com COLMENA_SOFTWARE [--grep REGEX]
      Servidores COM (CLSID nativa y Wow6432Node): clsid, vista, progid, nombre,
      servidor, tipo, threading, typelib. Sin --grep lista solo los que no están
      en rutas de sistema.
  usb COLMENA_SYSTEM
      Dispositivos de Enum\\USB del ControlSet activo (Select\\Current):
      instancia, última_escritura, servicio, driver, descripción, hardware_ids.

Ejemplos:
  python3 -I tools/registry_dump.py usb re_work/fs/Windows/System32/config/SYSTEM
  python3 -I tools/registry_dump.py dump re_work/fs/Windows/System32/config/SOFTWARE \\
      --prefijo 'HKLM\\SOFTWARE' --grep '(?i)actia|awroot'
"""
import argparse
import datetime
import re
import struct
import sys

TIPOS = {0: "NONE", 1: "SZ", 2: "EXPAND_SZ", 3: "BINARY", 4: "DWORD", 5: "DWORD_BE",
         6: "LINK", 7: "MULTI_SZ", 8: "RES_LIST", 9: "FULL_RES", 10: "RES_REQ", 11: "QWORD"}
HBIN = 0x1000


def filetime(v):
    if not v:
        return ""
    try:
        return (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=v // 10)).strftime("%Y-%m-%d %H:%M:%S")
    except OverflowError:
        return ""


class Colmena:
    def __init__(self, ruta):
        with open(ruta, "rb") as f:
            self.d = f.read()
        if self.d[:4] != b"regf":
            raise ValueError("no es una colmena regf: %s" % ruta)
        s1, s2 = struct.unpack_from("<II", self.d, 4)
        self.sucia = s1 != s2
        self.raiz_off = struct.unpack_from("<I", self.d, 0x24)[0]

    def celda(self, off):
        p = HBIN + off
        tam = struct.unpack_from("<i", self.d, p)[0]
        return self.d[p + 4:p + abs(tam)]

    def raiz(self):
        return Clave(self, self.raiz_off)


class Clave:
    def __init__(self, h, off):
        self.h = h
        c = h.celda(off)
        if c[:2] != b"nk":
            raise ValueError("celda nk esperada en 0x%x" % off)
        flags, ts = struct.unpack_from("<HQ", c, 2)
        self.ts = ts
        self.n_sub, = struct.unpack_from("<I", c, 20)
        self.off_sub, = struct.unpack_from("<I", c, 28)
        self.n_val, self.off_val = struct.unpack_from("<II", c, 36)
        nlen, = struct.unpack_from("<H", c, 72)
        raw = c[76:76 + nlen]
        self.nombre = raw.decode("latin-1") if flags & 0x20 else raw.decode("utf-16-le", "replace")

    def subclaves(self):
        if not self.n_sub or self.off_sub in (0, 0xFFFFFFFF):
            return []
        res = []
        self._lista(self.off_sub, res)
        return [Clave(self.h, o) for o in res]

    def _lista(self, off, res):
        c = self.h.celda(off)
        sig, n = c[:2], struct.unpack_from("<H", c, 2)[0]
        if sig in (b"lf", b"lh"):
            res.extend(struct.unpack_from("<I", c, 4 + 8 * i)[0] for i in range(n))
        elif sig == b"li":
            res.extend(struct.unpack_from("<I", c, 4 + 4 * i)[0] for i in range(n))
        elif sig == b"ri":
            for i in range(n):
                self._lista(struct.unpack_from("<I", c, 4 + 4 * i)[0], res)

    def subclave(self, nombre):
        for s in self.subclaves():
            if s.nombre.lower() == nombre.lower():
                return s
        return None

    def valores(self):
        if not self.n_val or self.off_val in (0, 0xFFFFFFFF):
            return []
        lst = self.h.celda(self.off_val)
        return [Valor(self.h, struct.unpack_from("<I", lst, 4 * i)[0]) for i in range(self.n_val)]

    def valor(self, nombre=""):
        for v in self.valores():
            if v.nombre.lower() == nombre.lower():
                return v.dato()
        return None


class Valor:
    def __init__(self, h, off):
        self.h = h
        c = h.celda(off)
        nlen, self.tam, self.off_dat, self.tipo, flags = struct.unpack_from("<HIIIH", c, 2)
        raw = c[20:20 + nlen]
        self.nombre = raw.decode("latin-1") if flags & 1 else raw.decode("utf-16-le", "replace")

    def crudo(self):
        tam = self.tam & 0x7FFFFFFF
        if self.tam & 0x80000000:  # dato residente en el propio campo de offset
            return struct.pack("<I", self.off_dat)[:tam]
        if tam == 0:
            return b""
        c = self.h.celda(self.off_dat)
        if tam > 16344 and c[:2] == b"db":  # big data: lista de segmentos
            n, lst = struct.unpack_from("<HI", c, 2)
            segs = self.h.celda(lst)
            out = b"".join(self.h.celda(struct.unpack_from("<I", segs, 4 * i)[0])[:16344] for i in range(n))
            return out[:tam]
        return c[:tam]

    def dato(self):
        d = self.crudo()
        t = self.tipo
        if t in (1, 2, 6):
            if len(d) % 2:
                d = d[:-1]
            return d.decode("utf-16-le", "replace").split("\x00")[0]
        if t == 7:
            if len(d) % 2:
                d = d[:-1]
            lst = d.decode("utf-16-le", "replace").split("\x00")
            while lst and not lst[-1]:
                lst.pop()
            return lst
        if t == 4 and len(d) >= 4:
            return struct.unpack_from("<I", d)[0]
        if t == 5 and len(d) >= 4:
            return struct.unpack_from(">I", d)[0]
        if t == 11 and len(d) >= 8:
            return struct.unpack_from("<Q", d)[0]
        return d


def limpia(s):
    return str(s).replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n")


def formatea(v, maxbin):
    d = v.dato()
    if isinstance(d, list):
        return " | ".join(limpia(x) for x in d)
    if isinstance(d, (bytes, bytearray)):
        h = d[:maxbin].hex()
        return h + ("...(%d B)" % len(d) if len(d) > maxbin else "")
    if isinstance(d, int):
        return "0x%x (%d)" % (d, d)
    return limpia(d)


def recorre(clave, ruta):
    yield clave, ruta
    for s in clave.subclaves():
        yield from recorre(s, ruta + "\\" + s.nombre)


def cmd_dump(a):
    h = Colmena(a.colmena)
    if h.sucia:
        print("# AVISO: colmena sucia (secuencias distintas); faltan los .LOG", file=sys.stderr)
    pat = re.compile(a.grep) if a.grep else None
    out = sys.stdout
    for k, ruta in recorre(h.raiz(), a.prefijo):
        ts = filetime(k.ts)
        vals = k.valores()
        lineas = ["%s\t%s\t\t\t" % (limpia(ruta), ts)] if not vals else [
            "%s\t%s\t%s\t%s\t%s" % (limpia(ruta), ts, limpia(v.nombre or "(default)"),
                                    TIPOS.get(v.tipo, str(v.tipo)), formatea(v, a.maxbin)) for v in vals]
        for ln in lineas:
            if pat is None or pat.search(ln):
                out.write(ln + "\n")


STD = re.compile(r'^"?(%systemroot%|%windir%|c:\\windows|%programfiles|c:\\program files|'
                 r'%commonprogramfiles|\\systemroot|system32|mscoree\.dll|c:\\progra~|'
                 r'%systemdrive%\\program files)', re.I)


def cmd_com(a):
    h = Colmena(a.colmena)
    pat = re.compile(a.grep) if a.grep else None
    print("clsid\tvista\tprogid\tnombre\tservidor\ttipo\tthreading\ttypelib")
    raiz = h.raiz()
    cls = raiz.subclave("Classes")
    vistas = [("nativa", cls), ("wow64", cls.subclave("Wow6432Node") if cls else None)]
    for vista, base in vistas:
        clsid = base.subclave("CLSID") if base else None
        if clsid is None:
            continue
        for c in clsid.subclaves():
            nombre = c.valor("") or ""
            progid = (c.subclave("ProgID").valor("") if c.subclave("ProgID") else "") or ""
            tl = (c.subclave("TypeLib").valor("") if c.subclave("TypeLib") else "") or ""
            for sk, tipo in (("InprocServer32", "inproc"), ("LocalServer32", "local")):
                s = c.subclave(sk)
                if s is None:
                    continue
                srv = s.valor("") or s.valor("CodeBase") or ""
                tm = s.valor("ThreadingModel") or ""
                fila = "\t".join(limpia(x) for x in (c.nombre, vista, progid, nombre, srv, tipo, tm, tl))
                if (pat and pat.search(fila)) or (not pat and srv and not STD.match(srv.strip())):
                    print(fila)


def cmd_usb(a):
    h = Colmena(a.colmena)
    raiz = h.raiz()
    cur = raiz.subclave("Select").valor("Current")
    cs = raiz.subclave("ControlSet%03d" % cur)
    print("# ControlSet%03d (Select\\Current)" % cur)
    print("instancia\tultima_escritura\tservicio\tdriver\tdescripcion\thardware_ids")
    usb = cs.subclave("Enum").subclave("USB")
    for dev in usb.subclaves():
        for inst in dev.subclaves():
            hw = inst.valor("HardwareID") or []
            print("\t".join(limpia(x) for x in (
                dev.nombre + "\\" + inst.nombre, filetime(inst.ts), inst.valor("Service") or "",
                inst.valor("Driver") or "", (inst.valor("DeviceDesc") or "").split(";")[-1],
                " | ".join(x for x in hw if x))))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    d = sp.add_parser("dump")
    d.add_argument("colmena")
    d.add_argument("--prefijo", default="")
    d.add_argument("--grep")
    d.add_argument("--maxbin", type=int, default=256)
    c = sp.add_parser("com")
    c.add_argument("colmena")
    c.add_argument("--grep")
    u = sp.add_parser("usb")
    u.add_argument("colmena")
    a = p.parse_args()
    sys.setrecursionlimit(20000)
    {"dump": cmd_dump, "com": cmd_com, "usb": cmd_usb}[a.cmd](a)


if __name__ == "__main__":
    main()
