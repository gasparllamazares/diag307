#!/usr/bin/env python3
"""Genera progress.html (panel de progreso) a partir de los ficheros de seguimiento.

Uso (desde la raíz del proyecto):
    python3 -I tools/progress.py
    python3 -I tools/progress.py --root /ruta/al/proyecto

Lee:
  PLAN.md                          fases (## Fase N: ...) con casillas [ ] [~] [x] y la tabla "## Registro"
  docs/00-inventario/binarios.csv  una fila por binario
  docs/paridad.csv                 una fila por función que PP2000/Diagbox ofrece para el 307

binarios.csv
  ruta,sha256,tamano,tipo,componente,nivel,estado,funciones_camino,funciones_documentadas,doc,notas
  nivel  = A | B | C | vacío (sin clasificar)
  estado = pendiente | clasificado | analizado | documentado | verificado
  Objetivo por nivel: A -> verificado, B -> documentado, C -> clasificado.

paridad.csv
  id,centralita,variante,tipo,nombre,origen,encontrada,documentada,prototipo,producto,verificada,notas
  tipo   = identificacion | lectura_averias | borrado_averias | parametros | actuadores |
           telecodificacion | procedimientos | descargas
  etapas = "x" hecha, "na" no aplica, vacío pendiente. Una fila con todas las etapas en "na" no cuenta.
"""

import argparse
import csv
import html
import re
from datetime import datetime
from pathlib import Path

BIN_STAGES = ["clasificado", "analizado", "documentado", "verificado"]
LEVEL_TARGET = {"A": "verificado", "B": "documentado", "C": "clasificado"}
LEVELS = [
    ("A", "Nivel A", "a fondo, función por función"),
    ("B", "Nivel B", "API y comportamiento"),
    ("C", "Nivel C", "solo catálogo"),
    ("", "Sin clasificar", "pendiente de triaje"),
]
PAR_STAGES = ["encontrada", "documentada", "prototipo", "producto", "verificada"]
PAR_STAGE_LABEL = {
    "encontrada": "Encontrada",
    "documentada": "Documentada",
    "prototipo": "En prototipo",
    "producto": "En el producto",
    "verificada": "Verificada en el coche",
}
PAR_TYPES = [
    ("identificacion", "Identificación"),
    ("lectura_averias", "Leer averías"),
    ("borrado_averias", "Borrar averías"),
    ("parametros", "Parámetros"),
    ("actuadores", "Actuadores"),
    ("telecodificacion", "Telecodificación"),
    ("procedimientos", "Procedimientos"),
    ("descargas", "Descargas"),
]

e = html.escape


def read_csv(path):
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as f:
        return [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]


def parse_plan(path):
    phases, log = [], []
    if not path.exists():
        return phases, log
    current, in_log = None, False
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^##\s+(Fase\s+\d+)\s*[:\-–]\s*(.+)$", line)
        if m:
            current = {"id": m.group(1), "title": m.group(2).strip(), "done": 0, "doing": 0, "todo": 0}
            phases.append(current)
            in_log = False
            continue
        if re.match(r"^##\s+Registro", line):
            current, in_log = None, True
            continue
        if line.startswith("## "):
            current, in_log = None, False
            continue
        box = re.match(r"^\s*-\s+\[( |x|X|~)\]", line)
        if box and current is not None:
            mark = box.group(1).lower()
            current["done" if mark == "x" else "doing" if mark == "~" else "todo"] += 1
        if in_log and line.startswith("|") and not re.match(r"^\|\s*-", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0].lower() != "fecha":
                log.append(cells)
    return phases, log


def bin_stage(row):
    est = row.get("estado", "").lower()
    return BIN_STAGES.index(est) + 1 if est in BIN_STAGES else 0


def bin_at_target(row):
    lvl = row.get("nivel", "").upper()
    if lvl not in LEVEL_TARGET:
        return False
    return bin_stage(row) >= BIN_STAGES.index(LEVEL_TARGET[lvl]) + 1


def par_stage(row):
    """Furthest stage marked 'x' (1..5), 0 if none, None if every stage is 'na'."""
    vals = [row.get(s, "").lower() for s in PAR_STAGES]
    if all(v == "na" for v in vals):
        return None
    best = 0
    for i, v in enumerate(vals, start=1):
        if v == "x":
            best = i
    return best


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def pct(n, d):
    return 0 if d == 0 else round(100 * n / d)


def stacked(parts, total, label=""):
    """parts: [(name, count, css_var)]; the remainder up to total is drawn as the neutral track."""
    if total == 0:
        return '<div class="bar empty" aria-hidden="true"></div>'
    segs = []
    used = 0
    for name, n, var in parts:
        if n <= 0:
            continue
        used += n
        tip = f"{label}{name}: {n} de {total} ({pct(n, total)} %)"
        segs.append(
            f'<span class="seg" style="flex-grow:{n};background:var({var})" data-tip="{e(tip)}"></span>'
        )
    rest = total - used
    if rest > 0:
        tip = f"{label}Pendiente: {rest} de {total} ({pct(rest, total)} %)"
        segs.append(f'<span class="seg rest" style="flex-grow:{rest}" data-tip="{e(tip)}"></span>')
    return f'<div class="bar" role="img" aria-label="{e(label)}">{"".join(segs)}</div>'


def legend(items):
    return '<div class="legend">' + "".join(
        f'<span class="key"><i style="background:var({var})"></i>{e(name)}</span>' for name, var in items
    ) + "</div>"


def tile(value, unit, caption, sub=""):
    return (
        f'<div class="tile"><div class="tile-cap">{e(caption)}</div>'
        f'<div class="tile-val">{e(str(value))}<span class="tile-unit">{e(unit)}</span></div>'
        f'<div class="tile-sub">{e(sub)}</div></div>'
    )


def build(root):
    phases, log = parse_plan(root / "PLAN.md")
    bins = read_csv(root / "docs/00-inventario/binarios.csv")
    par = read_csv(root / "docs/paridad.csv")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ---- tiles
    ph_total = len(phases)
    ph_done = sum(1 for p in phases if p["done"] and not p["doing"] and not p["todo"])
    items_total = sum(p["done"] + p["doing"] + p["todo"] for p in phases)
    items_done = sum(p["done"] for p in phases)

    bins = bins or []
    lvl_a = [b for b in bins if b.get("nivel", "").upper() == "A"]
    a_done = sum(1 for b in lvl_a if bin_at_target(b))
    funcs_doc = sum(to_int(b.get("funciones_documentadas")) for b in bins)
    funcs_path = sum(to_int(b.get("funciones_camino")) for b in bins)

    par_rows = [(r, par_stage(r)) for r in (par or [])]
    par_rows = [(r, s) for r, s in par_rows if s is not None]
    par_total = len(par_rows)
    par_verified = sum(1 for _, s in par_rows if s == len(PAR_STAGES))

    tiles = "".join([
        tile(f"{ph_done}/{ph_total}", " fases", "Fases terminadas",
             f"{items_done} de {items_total} tareas hechas ({pct(items_done, items_total)} %)"),
        tile(f"{a_done}/{len(lvl_a)}", "", "Binarios críticos verificados",
             "nivel A: los que hay que entender a fondo" if lvl_a else "aún sin triaje"),
        tile(funcs_doc, f" / {funcs_path}" if funcs_path else "", "Funciones documentadas",
             "en el camino de los binarios A y B"),
        tile(f"{par_verified}/{par_total}", "", "Funciones de PP2000 verificadas",
             f"{pct(par_verified, par_total)} % de la matriz de paridad" if par_total else "matriz aún vacía"),
    ])

    # ---- phases
    ph_rows = []
    for p in phases:
        tot = p["done"] + p["doing"] + p["todo"]
        bar = stacked([("Hecho", p["done"], "--ph-done"), ("En curso", p["doing"], "--ph-doing")], tot,
                      f'{p["id"]}: ')
        ph_rows.append(
            f'<div class="row"><div class="row-label"><b>{e(p["id"])}</b> {e(p["title"])}</div>'
            f'{bar}<div class="row-num">{p["done"]}/{tot}</div></div>'
        )
    ph_html = (legend([("Hecho", "--ph-done"), ("En curso", "--ph-doing"), ("Pendiente", "--track")])
               + "".join(ph_rows)) if phases else '<p class="empty-note">No se encontró PLAN.md.</p>'

    # ---- binaries by level
    if bins:
        rows = []
        for code, name, desc in LEVELS:
            group = [b for b in bins if b.get("nivel", "").upper() == code]
            if not group:
                continue
            counts = [sum(1 for b in group if bin_stage(b) == i + 1) for i in range(len(BIN_STAGES))]
            parts = [(s.capitalize(), counts[i], f"--b{i + 1}") for i, s in enumerate(BIN_STAGES)]
            target = LEVEL_TARGET.get(code)
            at = sum(1 for b in group if bin_at_target(b))
            goal = f'<span class="muted"> · objetivo: {e(target)}</span>' if target else ""
            rows.append(
                f'<div class="row"><div class="row-label"><b>{e(name)}</b> {e(desc)}'
                f'{goal}</div>{stacked(parts, len(group), name + " · ")}'
                f'<div class="row-num">{at}/{len(group)}</div></div>'
            )
        bin_legend = legend([(s.capitalize(), f"--b{i + 1}") for i, s in enumerate(BIN_STAGES)]
                            + [("Pendiente", "--track")])
        table_rows = "".join(
            f'<tr data-level="{e(b.get("nivel", "").upper())}" data-stage="{e(b.get("estado", "").lower() or "pendiente")}">'
            f'<td class="path">{e(b.get("ruta", ""))}</td><td>{e(b.get("componente", ""))}</td>'
            f'<td>{e(b.get("tipo", ""))}</td><td>{e(b.get("nivel", "") or "—")}</td>'
            f'<td>{e(b.get("estado", "") or "pendiente")}</td>'
            f'<td class="num">{e(b.get("funciones_documentadas", "") or "")}'
            f'{"/" + e(b.get("funciones_camino")) if b.get("funciones_camino") else ""}</td>'
            f'<td>{e(b.get("doc", ""))}</td></tr>'
            for b in sorted(bins, key=lambda b: ("ABC".find(b.get("nivel", "").upper()) % 4, b.get("ruta", "")))
        )
        stage_opts = "".join(f'<option value="{s}">{s}</option>' for s in ["pendiente"] + BIN_STAGES)
        bin_html = f"""{bin_legend}{''.join(rows)}
<details class="tbl"><summary>Ver todos los binarios ({len(bins)})</summary>
<div class="filters">
  <input id="f-text" type="search" placeholder="Buscar ruta o componente">
  <select id="f-level"><option value="">Todos los niveles</option><option>A</option><option>B</option><option>C</option><option value="-">Sin clasificar</option></select>
  <select id="f-stage"><option value="">Todos los estados</option>{stage_opts}</select>
</div>
<div class="scroll"><table id="bin-table"><thead><tr><th>Ruta</th><th>Componente</th><th>Tipo</th><th>Nivel</th><th>Estado</th><th class="num">Funciones</th><th>Doc</th></tr></thead>
<tbody>{table_rows}</tbody></table></div></details>"""
    else:
        bin_html = '<p class="empty-note">Todavía no hay <code>docs/00-inventario/binarios.csv</code>. Se rellena en la fase 0.</p>'

    # ---- parity grid
    if par_rows:
        ecus = sorted({r.get("centralita", "?") for r, _ in par_rows})
        head = "".join(f"<th>{e(lbl)}</th>" for _, lbl in PAR_TYPES)
        body = []
        for ecu in ecus:
            cells = []
            for code, lbl in PAR_TYPES:
                group = [s for r, s in par_rows if r.get("centralita", "?") == ecu and r.get("tipo", "") == code]
                if not group:
                    cells.append('<td class="cell none">—</td>')
                    continue
                counts = [sum(1 for s in group if s == i + 1) for i in range(len(PAR_STAGES))]
                parts = [(PAR_STAGE_LABEL[s], counts[i], f"--p{i + 1}") for i, s in enumerate(PAR_STAGES)]
                done = counts[-1]
                cells.append(
                    f'<td class="cell"><div class="cell-num">{done}<span class="muted">/{len(group)}</span></div>'
                    f'{stacked(parts, len(group), f"{ecu} · {lbl} · ")}</td>'
                )
            body.append(f'<tr><th scope="row">{e(ecu)}</th>{"".join(cells)}</tr>')
        par_legend = legend([(PAR_STAGE_LABEL[s], f"--p{i + 1}") for i, s in enumerate(PAR_STAGES)]
                            + [("Pendiente", "--track")])
        type_counts = "".join(
            f"<tr><td>{e(lbl)}</td><td class='num'>{sum(1 for r, s in par_rows if r.get('tipo') == code)}</td>"
            f"<td class='num'>{sum(1 for r, s in par_rows if r.get('tipo') == code and s == len(PAR_STAGES))}</td></tr>"
            for code, lbl in PAR_TYPES
        )
        par_html = f"""{par_legend}<p class="muted small">Cada celda: funciones verificadas en el coche / funciones totales de ese tipo en esa centralita.</p>
<div class="scroll"><table class="grid"><thead><tr><th></th>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>
<details class="tbl"><summary>Ver como tabla por tipo</summary><div class="scroll"><table><thead><tr><th>Tipo</th><th class="num">Funciones</th><th class="num">Verificadas</th></tr></thead><tbody>{type_counts}</tbody></table></div></details>"""
    else:
        par_html = ('<p class="empty-note">La matriz de paridad (<code>docs/paridad.csv</code>) aún está vacía. '
                    'Se rellena en la fase 2 (mapa funcional) y en la fase 5 (datos).</p>')

    # ---- log
    log_html = ""
    if log:
        def md_cell(c):
            # `codigo` -> <code>codigo</code>; el resto, escapado
            parts = e(c).split("`")
            return "".join(f"<code>{s}</code>" if i % 2 else s for i, s in enumerate(parts))
        log_rows = "".join("<tr>" + "".join(f"<td>{md_cell(c)}</td>" for c in r) + "</tr>" for r in log[-12:][::-1])
        log_html = f"""<section><h2>Últimos avances</h2><div class="scroll"><table class="log"><thead><tr><th>Fecha</th><th>Fase</th><th>Qué se hizo</th><th>Dónde</th></tr></thead><tbody>{log_rows}</tbody></table></div></section>"""

    return PAGE.format(now=e(now), tiles=tiles, phases=ph_html, bins=bin_html, parity=par_html, log=log_html)


PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Progreso Diagbox 307</title>
<style>
:root {{
  color-scheme: light;
  --page: #f9f9f9; --surface: #ffffff; --ink: #191919; --ink-2: #666666;
  --hair: #e7e7e7; --border: rgba(11,11,11,0.10); --track: #efefef;
  --ph-done: #1b64be; --ph-doing: #84b9f3;
  --b1: #84b9f3; --b2: #338ced; --b3: #1b64be; --b4: #0e3d7e;
  --p1: #84b9f3; --p2: #519ced; --p3: #257de0; --p4: #1b64be; --p5: #0e3d7e;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    color-scheme: dark;
    --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink-2: #9c9c9c;
    --hair: #303030; --border: rgba(255,255,255,0.10); --track: #383838;
    --ph-done: #6aabf1; --ph-doing: #1757ac;
    --b1: #1757ac; --b2: #257de0; --b3: #6aabf1; --b4: #b6d5f8;
    --p1: #1757ac; --p2: #257de0; --p3: #519ced; --p4: #84b9f3; --p5: #cce3fd;
  }}
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink-2: #9c9c9c;
  --hair: #303030; --border: rgba(255,255,255,0.10); --track: #383838;
  --ph-done: #6aabf1; --ph-doing: #1757ac;
  --b1: #1757ac; --b2: #257de0; --b3: #6aabf1; --b4: #b6d5f8;
  --p1: #1757ac; --p2: #257de0; --p3: #519ced; --p4: #84b9f3; --p5: #cce3fd;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--page); color: var(--ink);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width: 1100px; margin: 0 auto; padding: 24px 16px 48px; }}
header h1 {{ font-size: 22px; margin: 0 0 4px; }}
header p {{ margin: 0; color: var(--ink-2); }}
section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 18px 18px 14px; margin-top: 16px; }}
h2 {{ font-size: 16px; margin: 0 0 12px; }}
.muted {{ color: var(--ink-2); font-weight: 400; }}
.small {{ font-size: 13px; margin: 0 0 10px; }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 16px; }}
.tile {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
.tile-cap {{ color: var(--ink-2); font-size: 13px; }}
.tile-val {{ font-size: 30px; font-weight: 650; margin: 2px 0; }}
.tile-unit {{ font-size: 15px; font-weight: 500; color: var(--ink-2); }}
.tile-sub {{ color: var(--ink-2); font-size: 12.5px; }}
.legend {{ display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 13px; color: var(--ink-2); margin-bottom: 12px; }}
.key {{ display: inline-flex; align-items: center; gap: 6px; }}
.key i {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
.row {{ display: grid; grid-template-columns: minmax(180px, 38%) 1fr 80px; gap: 12px; align-items: center; padding: 6px 0; }}
.row-label {{ font-size: 14px; }}
.row-num {{ text-align: right; font-variant-numeric: tabular-nums; color: var(--ink-2); font-size: 13px; }}
.bar {{ display: flex; gap: 2px; height: 12px; min-width: 40px; }}
.bar.empty {{ background: var(--track); border-radius: 4px; }}
.seg {{ flex-basis: 0; min-width: 3px; }}
.seg:first-child {{ border-top-left-radius: 4px; border-bottom-left-radius: 4px; }}
.seg:last-child {{ border-top-right-radius: 4px; border-bottom-right-radius: 4px; }}
.seg.rest {{ background: var(--track); }}
table {{ border-collapse: collapse; width: 100%; font-size: 13.5px; }}
th, td {{ text-align: left; padding: 7px 8px; border-bottom: 1px solid var(--hair); vertical-align: top; }}
th {{ color: var(--ink-2); font-weight: 600; font-size: 12.5px; }}
.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.log td:first-child {{ white-space: nowrap; }}
.path {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; word-break: break-all; }}
.grid th[scope=row] {{ color: var(--ink); white-space: nowrap; }}
.grid td.cell {{ min-width: 92px; }}
.grid td.none {{ color: var(--ink-2); text-align: center; }}
.cell-num {{ font-variant-numeric: tabular-nums; font-size: 13px; margin-bottom: 4px; }}
.cell .bar {{ height: 6px; }}
.scroll {{ overflow-x: auto; }}
details.tbl {{ margin-top: 12px; }}
details.tbl summary {{ cursor: pointer; color: var(--ink-2); font-size: 13.5px; }}
.filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }}
.filters input, .filters select {{ font: inherit; font-size: 13.5px; padding: 6px 8px; border-radius: 6px;
  border: 1px solid var(--border); background: var(--page); color: var(--ink); }}
.filters input {{ flex: 1 1 220px; }}
.empty-note {{ color: var(--ink-2); margin: 0; }}
code {{ font-size: 12.5px; }}
#tip {{ position: fixed; pointer-events: none; z-index: 10; background: var(--ink); color: var(--surface);
  font-size: 12.5px; padding: 5px 8px; border-radius: 6px; display: none; max-width: 320px; }}
footer {{ color: var(--ink-2); font-size: 12.5px; margin-top: 18px; }}
@media (max-width: 640px) {{
  .row {{ grid-template-columns: 1fr 72px; }}
  .row-label {{ grid-column: 1 / -1; }}
}}
</style>
</head>
<body>
<main>
<header>
  <h1>Progreso: ingeniería inversa de Diagbox/PP2000 para el Peugeot 307</h1>
  <p>Actualizado {now} · se recarga sola cada 30 s</p>
</header>
<div class="tiles">{tiles}</div>
<section><h2>Fases del plan</h2>{phases}</section>
<section><h2>Librerías y binarios</h2>{bins}</section>
<section><h2>Paridad con PP2000: funciones por centralita</h2>{parity}</section>
{log}
<footer>Generado por <code>tools/progress.py</code> a partir de PLAN.md, docs/00-inventario/binarios.csv y docs/paridad.csv.</footer>
</main>
<div id="tip" role="tooltip"></div>
<script>
(function () {{
  var tip = document.getElementById('tip');
  document.addEventListener('mousemove', function (ev) {{
    var t = ev.target.closest && ev.target.closest('[data-tip]');
    if (!t) {{ tip.style.display = 'none'; return; }}
    tip.textContent = t.getAttribute('data-tip');
    tip.style.display = 'block';
    var x = Math.min(ev.clientX + 12, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = x + 'px'; tip.style.top = (ev.clientY + 14) + 'px';
  }});
  var store = {{
    get: function (k) {{ try {{ return sessionStorage.getItem(k); }} catch (e) {{ return null; }} }},
    set: function (k, v) {{ try {{ sessionStorage.setItem(k, v); }} catch (e) {{}} }}
  }};
  var text = document.getElementById('f-text'), level = document.getElementById('f-level'),
      stage = document.getElementById('f-stage'), table = document.getElementById('bin-table');
  function apply() {{
    if (!table) return;
    var q = (text.value || '').toLowerCase(), l = level.value, s = stage.value;
    table.querySelectorAll('tbody tr').forEach(function (tr) {{
      var okL = !l || (l === '-' ? tr.dataset.level === '' : tr.dataset.level === l);
      var okS = !s || tr.dataset.stage === s;
      var okQ = !q || tr.textContent.toLowerCase().indexOf(q) !== -1;
      tr.style.display = okL && okS && okQ ? '' : 'none';
    }});
    store.set('f', JSON.stringify([text.value, l, s]));
  }}
  if (table) {{
    try {{ var f = JSON.parse(store.get('f') || 'null'); if (f) {{ text.value = f[0]; level.value = f[1]; stage.value = f[2]; }} }} catch (e) {{}}
    [text, level, stage].forEach(function (el) {{ el.addEventListener('input', apply); }});
    apply();
  }}
  document.querySelectorAll('details').forEach(function (d, i) {{
    if (store.get('d' + i) === '1') d.open = true;
    d.addEventListener('toggle', function () {{ store.set('d' + i, d.open ? '1' : '0'); }});
  }});
  var y = store.get('y'); if (y) window.scrollTo(0, +y);
  setInterval(function () {{
    var a = document.activeElement;
    if (a && (a.tagName === 'INPUT' || a.tagName === 'SELECT')) return;
    store.set('y', String(window.scrollY));
    location.reload();
  }}, 30000);
}})();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--out", default=None, help="por defecto <root>/progress.html")
    args = ap.parse_args()
    root = Path(args.root)
    out = Path(args.out) if args.out else root / "progress.html"
    out.write_text(build(root), encoding="utf-8")
    print(f"escrito {out}")


if __name__ == "__main__":
    main()
