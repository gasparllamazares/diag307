#!/usr/bin/env python3
"""Vuelca los ficheros de seguimiento de cada fase (docs/*/seguimiento_*.csv) en binarios.csv.

Cada seguimiento_*.csv tiene la cabecera:
    ruta,nivel,estado,funciones_camino,funciones_documentadas,doc,notas
- estado: solo avanza (pendiente < clasificado < analizado < documentado < verificado).
- funciones_camino / funciones_documentadas / doc: se copian si vienen rellenos.
- nivel: si viene relleno (A/B/C), cambia el nivel del binario (el motivo va en notas).
- notas: se anteponen a las existentes si no estaban ya.
Rutas que no existan en binarios.csv se informan y se ignoran.

Uso: python3 -I tools/merge_seguimiento.py
"""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "docs" / "00-inventario" / "binarios.csv"
ORDER = ["pendiente", "clasificado", "analizado", "documentado", "verificado"]


def main():
    with BIN.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)
    by_path = {r["ruta"]: r for r in rows}

    unknown, bad = [], []
    for seg in sorted((ROOT / "docs").glob("*/seguimiento_*.csv")):
        n = 0
        with seg.open(newline="", encoding="utf-8") as f:
            for s in csv.DictReader(f):
                ruta = (s.get("ruta") or "").strip()
                r = by_path.get(ruta)
                if r is None:
                    unknown.append((seg.name, ruta))
                    continue
                estado = (s.get("estado") or "").strip().lower()
                if estado:
                    if estado not in ORDER:
                        bad.append((seg.name, ruta, f"estado '{estado}'"))
                    elif ORDER.index(estado) > ORDER.index(r.get("estado") or "pendiente"):
                        r["estado"] = estado
                nivel = (s.get("nivel") or "").strip().upper()
                if nivel:
                    if nivel in ("A", "B", "C"):
                        r["nivel"] = nivel
                    else:
                        bad.append((seg.name, ruta, f"nivel '{nivel}'"))
                for k in ("funciones_camino", "funciones_documentadas", "doc"):
                    v = (s.get(k) or "").strip()
                    if v:
                        r[k] = v
                nota = (s.get("notas") or "").strip()
                if nota and nota not in r.get("notas", ""):
                    r["notas"] = f"{nota} | {r['notas']}" if r.get("notas") else nota
                n += 1
        print(f"{seg.relative_to(ROOT)}: {n} filas aplicadas")

    with BIN.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    for name, ruta in unknown[:20]:
        print(f"  ruta desconocida en {name}: {ruta}")
    for name, ruta, what in bad[:20]:
        print(f"  valor no válido ({what}) en {name}: {ruta}")


if __name__ == "__main__":
    main()
