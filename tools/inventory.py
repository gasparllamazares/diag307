#!/usr/bin/env python3
"""Inventario inicial de re_work/fs/: binarios.csv (ejecutables) y datos.md (resto de ficheros).

Solo LEE bytes; no ejecuta nada de lo extraído. Ejecutar con: python3 -I tools/inventory.py

- docs/00-inventario/binarios.csv: una fila por fichero PE (MZ + PE), con hash, tipo y pistas
  de runtime/empaquetado. 'nivel' y 'estado' se dejan para el triaje (fase 0), salvo que el
  fichero ya exista: entonces se conservan nivel, estado, contadores, doc y notas de cada ruta.
- docs/00-inventario/datos.md: ficheros no PE agrupados por carpeta de componente y extensión,
  con tamaño, firma más frecuente y entropía media de los primeros 4 KiB.
"""

import collections
import csv
import hashlib
import math
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FS = ROOT / "re_work" / "fs"
OUT_DIR = ROOT / "docs" / "00-inventario"
FIELDS = ["ruta", "sha256", "tamano", "tipo", "componente", "nivel", "estado",
          "funciones_camino", "funciones_documentadas", "doc", "notas"]
KEEP = ["nivel", "estado", "funciones_camino", "funciones_documentadas", "doc", "notas"]

COMPONENTS = [  # (prefijo de ruta, componente), el primero que coincida
    ("APP/OUTILREP/", "pp2000"),
    ("APP/LEXIA/", "lexia"),
    ("APP/ddc/", "ddc"),
    ("APP/IDAPI/", "bde"),
    ("APP/firebird/", "firebird"),
    ("APP/COMMON/", "app-common"),
    ("APPLIC/DRIVER/", "actia-driver"),
    ("APPLIC/", "applic"),
    ("AWRoot/drv/", "actia-driver"),
    ("AWRoot/extra/Drivers/", "actia-driver"),
    ("AWRoot/bin/fi/", "diagbox-fi"),
    ("AWRoot/bin/", "diagbox"),
    ("AWRoot/dtrd/", "diagbox-datos"),
    ("AWRoot/", "diagbox"),
    ("oud/", "actia-trace"),
    ("Windows/", "windows"),
    ("Users/", "usuario"),
]


def component(rel):
    for prefix, name in COMPONENTS:
        if rel.startswith(prefix):
            return name
    return "otro"


def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def pe_info(data):
    """Return (tipo, notas) for a PE image, or None if not PE."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if e_lfanew + 24 > len(data) or data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        return None
    machine, nsec, timestamp = struct.unpack_from("<HHI", data, e_lfanew + 4)
    opt_size, chars = struct.unpack_from("<HH", data, e_lfanew + 20)
    opt = e_lfanew + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    pe64 = magic == 0x20B
    dd_off = opt + (112 if pe64 else 96)
    ndd = struct.unpack_from("<I", data, dd_off - 4)[0] if dd_off <= len(data) else 0
    dirs = []
    for i in range(min(ndd, 16)):
        if dd_off + 8 * i + 8 <= len(data):
            dirs.append(struct.unpack_from("<II", data, dd_off + 8 * i))
    sec_off = opt + opt_size
    sections = []
    for i in range(nsec):
        o = sec_off + 40 * i
        if o + 40 > len(data):
            break
        name = data[o:o + 8].rstrip(b"\0").decode("latin-1")
        vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, o + 8)
        sections.append((name, vaddr, vsize, raddr, rsize))

    def rva2off(rva):
        for _, va, vs, ra, rs in sections:
            if va <= rva < va + max(vs, rs):
                return rva - va + ra
        return None

    imports = []
    if len(dirs) > 1 and dirs[1][0]:
        off = rva2off(dirs[1][0])
        while off is not None and off + 20 <= len(data) and len(imports) < 200:
            name_rva = struct.unpack_from("<I", data, off + 12)[0]
            if name_rva == 0:
                break
            no = rva2off(name_rva)
            if no is None:
                break
            end = data.find(b"\0", no, no + 256)
            imports.append(data[no:end].decode("latin-1").lower())
            off += 20
    is_net = len(dirs) > 14 and dirs[14][0] != 0
    is_dll = bool(chars & 0x2000)
    arch = {0x14C: "x86", 0x8664: "x64", 0x1C0: "ARM", 0xAA64: "ARM64"}.get(machine, hex(machine))
    is_sys = any(i in ("ntoskrnl.exe", "hal.dll", "usbd.sys", "wdfldr.sys") for i in imports)

    kind = "PE32+" if pe64 else "PE32"
    kind += " .NET" if is_net else ""
    kind += " driver" if is_sys else (" DLL" if is_dll else " EXE")
    hints = [arch]
    names = {s[0] for s in sections}
    if "msvbvm60.dll" in imports or "msvbvm50.dll" in imports:
        hints.append("VB6")
    if {"CODE", "DATA"} <= names or ".itext" in names or any(i.startswith(("rtl", "vcl", "borlndmm")) for i in imports):
        hints.append("Delphi/C++Builder")
    if any(i.startswith("mfc") for i in imports):
        hints.append("MFC")
    if any(i.startswith(("msvcr", "msvcp", "vcruntime")) for i in imports):
        hints.append("MSVC")
    if any(n.upper().startswith("UPX") for n in names):
        hints.append("UPX")
    if ".aspack" in names or ".adata" in names:
        hints.append("ASPack")
    code = [s for s in sections if s[4] > 0 and s[0] in (".text", "CODE", "UPX1", ".code")]
    if code:
        _, _, _, ra, rs = code[0]
        if entropy(data[ra:ra + min(rs, 1 << 20)]) > 7.4:
            hints.append("código de alta entropía (¿empaquetado?)")
    interesting = [i for i in imports if any(k in i for k in ("winusb", "setupapi", "hid", "ftd", "usb", "ws2_32", "wsock32", "ole32", "oleaut32", "idapi", "fbclient", "gds32"))]
    if interesting:
        hints.append("importa " + " ".join(sorted(set(interesting))))
    hints.append(f"ts={timestamp:#x}")
    return kind, "; ".join(hints)


def main():
    if not FS.is_dir():
        raise SystemExit(f"no existe {FS}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / "binarios.csv"
    previous = {}
    if csv_path.exists():
        with csv_path.open(newline="", encoding="utf-8") as f:
            previous = {r["ruta"]: r for r in csv.DictReader(f)}

    rows = []
    data_groups = collections.defaultdict(lambda: {"n": 0, "size": 0, "magic": collections.Counter(), "ent": []})
    for p in sorted(FS.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(FS).as_posix()
        size = p.stat().st_size
        with p.open("rb") as f:
            head = f.read(4096)
        info = None
        if head[:2] == b"MZ":
            data = p.read_bytes()
            info = pe_info(data)
            if info is None and len(data) >= 0x40:
                # 16-bit NE (Windows 3.x) and LE/LX (VxD/OS2) executables
                off = struct.unpack_from("<I", data, 0x3C)[0]
                sig = data[off:off + 2]
                if sig == b"NE" and off + 0x10 <= len(data):
                    is_lib = struct.unpack_from("<H", data, off + 0x0C)[0] & 0x8000  # NE flags: library module
                    info = ("NE16 " + ("DLL" if is_lib else "EXE"), "16 bits (Windows 3.x)")
                elif sig in (b"LE", b"LX"):
                    info = (sig.decode() + " VxD/OS2", "formato antiguo")
        if info:
            kind, notes = info
            row = {k: "" for k in FIELDS}
            row.update(ruta=rel, sha256=hashlib.sha256(data).hexdigest(), tamano=str(size),
                       tipo=kind, componente=component(rel), estado="pendiente", notas=notes)
            old = previous.get(rel)
            if old:
                for k in KEEP:
                    if old.get(k):
                        row[k] = old[k]
            rows.append(row)
        else:
            ext = p.suffix.lower() or "(sin ext.)"
            g = data_groups[(component(rel), ext)]
            g["n"] += 1
            g["size"] += size
            g["magic"][head[:8].hex(" ")] += 1
            if len(g["ent"]) < 50:
                g["ent"].append(entropy(head))

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    lines = [
        "# Inventario de ficheros de datos (no ejecutables)",
        "",
        "Generado por `tools/inventory.py`. Entropía media de los primeros 4 KiB: < 5 suele ser texto o tablas; ~8 indica compresión o cifrado.",
        "",
        "| Componente | Extensión | Ficheros | Tamaño | Firma más frecuente (8 bytes) | Entropía |",
        "|---|---|---:|---:|---|---:|",
    ]
    for (comp, ext), g in sorted(data_groups.items(), key=lambda kv: (kv[0][0], -kv[1]["size"])):
        magic, _ = g["magic"].most_common(1)[0]
        ent = sum(g["ent"]) / len(g["ent"]) if g["ent"] else 0
        lines.append(f"| {comp} | `{ext}` | {g['n']} | {g['size'] / 2**20:.1f} MiB | `{magic}` | {ent:.1f} |")
    (OUT_DIR / "datos.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    by = collections.Counter((r["componente"], r["tipo"]) for r in rows)
    print(f"{len(rows)} binarios PE -> {csv_path}")
    for (comp, kind), n in sorted(by.items()):
        print(f"  {n:5d}  {comp:14s} {kind}")
    print(f"{sum(g['n'] for g in data_groups.values())} ficheros de datos en {len(data_groups)} grupos -> {OUT_DIR / 'datos.md'}")


if __name__ == "__main__":
    main()
