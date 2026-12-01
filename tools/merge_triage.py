#!/usr/bin/env python3
"""Vuelca los ficheros de triaje (docs/00-inventario/triage_*.csv) en binarios.csv.

Cada triage_*.csv tiene la cabecera: ruta,nivel,notas
- nivel A/B/C se copia a binarios.csv y, si el estado era 'pendiente', pasa a 'clasificado'.
- notas se antepone a las notas existentes (que guardan las pistas técnicas del inventario).
- Rutas que no existan en binarios.csv o niveles no válidos se informan y se ignoran.

Uso: python3 -I tools/merge_triage.py
"""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INV = ROOT / "docs" / "00-inventario"
BIN = INV / "binarios.csv"


def main():
    with BIN.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)
    by_path = {r["ruta"]: r for r in rows}

    total, unknown, bad = 0, [], []
    for tri in sorted(INV.glob("triage_*.csv")):
        n = 0
        with tri.open(newline="", encoding="utf-8") as f:
            for t in csv.DictReader(f):
                ruta = (t.get("ruta") or "").strip()
                nivel = (t.get("nivel") or "").strip().upper()
                if ruta not in by_path:
                    unknown.append((tri.name, ruta))
                    continue
                if nivel not in ("A", "B", "C"):
                    bad.append((tri.name, ruta, nivel))
                    continue
                r = by_path[ruta]
                r["nivel"] = nivel
                if r.get("estado", "pendiente") in ("", "pendiente"):
                    r["estado"] = "clasificado"
                nota = (t.get("notas") or "").strip()
                if nota and nota not in r.get("notas", ""):  # idempotente aunque varios triajes toquen la misma fila
                    r["notas"] = f"{nota} | {r['notas']}" if r.get("notas") else nota
                n += 1
        print(f"{tri.name}: {n} filas aplicadas")
        total += n

    with BIN.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    levels = {lv: sum(1 for r in rows if r.get("nivel") == lv) for lv in ("A", "B", "C", "")}
    print(f"total aplicadas: {total}; A={levels['A']} B={levels['B']} C={levels['C']} sin clasificar={levels['']}")
    for name, ruta in unknown[:20]:
        print(f"  ruta desconocida en {name}: {ruta}")
    if len(unknown) > 20:
        print(f"  ... y {len(unknown) - 20} rutas desconocidas más")
    for name, ruta, nivel in bad[:20]:
        print(f"  nivel no válido '{nivel}' en {name}: {ruta}")


if __name__ == "__main__":
    main()
