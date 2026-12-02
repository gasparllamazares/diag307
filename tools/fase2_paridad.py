#!/usr/bin/env python3
"""Fase 2: genera docs/paridad.csv (matriz de paridad del 307) a partir de los datos de PP2000.

Solo LEE ficheros extraídos de la VM (re_work/fs/APP/OUTILREP); no ejecuta nada de ellos.
Ejecutar desde cualquier sitio con:  python3 -I tools/fase2_paridad.py [opciones]

Qué hace
  1. Indexa los árboles <arbdiag> de menu/, more/ y Doc/ (nombre lógico -> fichero, con las reglas de
     Tree_ResolveFilePath de WINCAD: MENUxxyy -> MENU/xx/, MENU__A__B__X -> MENU/A/B/, MORE* -> more/).
  2. Lee cada árbol con un lector SGML tolerante (una etiqueta por línea, como WINCAD) y monta las celdas
     de la cuadrícula (<debut>, <act>, <result>, <test>, <lien>, <sarbre>, <mlien>) con su <partdiag>/<appl>.
  3. Recorre celda a celda desde la raíz de PP2000 (menu0000) y desde las tablas de averías de
     PP2000V1.FDB MENU_DEF, con un contexto fijo por vehículo:
       - descriptores ciertos: el vehículo (307 VAN: «307»; 307 CAN: «307» y «T5_CAN») y los de la
         herramienta (ACTIA, PP2000, V4, WINCAD);
       - descriptores falsos: los demás vehículos y nombres internos (BUR_VEH, INTNAME, CODEPRJT,
         VEHICULE de GPC, carpetas de menu/CALCULATEUR y menu/navigationVEH, <listetype> de MENU0009);
       - descriptores de flujo (…_ARRET, …_ERREUR, …_INCONNU, …_SUITE, VIDE, LANGUE_*): se ignoran;
       - el resto (centralita, versión, motor, opciones…): desconocidos. Se acumulan en la condición
         del camino y forman la aplicabilidad de cada función.
     Sigue <lien>, <sarbre>, <mitem>, <mitemcell>, <tgfamille>, <touchediagsys>, <aide> y los
     destinos de cada celda (destc/destl, destoui*/destnon*). Una alternativa <partdiag> cuya <appl>
     es falsa en el contexto se poda.
  4. Recoge las llamadas al motor (formato-arbdiag.md §5.2) de las celdas alcanzadas y las asigna a
     tipos de centralita (ECUTYID) con GPC_PP2000.FDB: familia (<famille>) + vehículo -> ECU/ECUTYPE,
     filtrado por la función del CAL (FUNC/I_ECUFUN) y por los nombres de centralita del camino.
  5. Escribe docs/paridad.csv: una fila por función visible (granularidad en docs/02-mapa-funcional/README.md).
     Conserva las columnas de etapa (documentada, prototipo, producto, verificada) y las notas
     manuales (lo que va tras « || » en notas) de las filas que ya existían, por id.

Opciones
  --veh 307|T5_CAN|todos   vehículo(s) (por defecto: todos = 307 VAN y 307 CAN)
  --textos                  escribe además db/local/paridad_textos.csv (id,nombre_es,nombre_fr) con los
                            textos de THESAUSP.DBZ y THESAUFR.DBZ (fuera de git: textos de PSA)
  --informe                 imprime en la salida el resumen (tablas para el README, árboles no alcanzables)
  --json FICHERO            vuelca el detalle del recorrido (para depurar; fuera del repositorio)
  --sin-csv                 no escribe docs/paridad.csv

Formato de docs/paridad.csv (cabecera de tools/progress.py):
  id,centralita,variante,tipo,nombre,origen,encontrada,documentada,prototipo,producto,verificada,notas
El id es estable: <veh>-<ECUTYID>-<TIPO>-<NOMBRE> (veh = 307 o T5CAN; TIPO = ID, DEF, EFF, PAR, ACT,
TEL, PROC, DESC). Las filas sin ECUTYID resoluble usan la familia: 307-BMF-ACT-…
El nombre no lleva textos del diccionario: nombre interno de la función y código de frase (@P<n>).
"""

import bisect
import collections
import csv
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fase1_com_fdb as fdbmod  # noqa: E402  (lector Firebird tipado, solo lectura)
import pp2000_dbz as dbzmod  # noqa: E402  (diccionarios .DBZ)

ROOT = HERE.parent
PP = ROOT / "re_work" / "fs" / "APP" / "OUTILREP"
GPC_PATH = PP / "EXE" / "COM" / "DATA" / "GPC_PP2000.FDB"
V1_PATH = PP / "DATA" / "PP2000V1.FDB"
CSV_PATH = ROOT / "docs" / "paridad.csv"
TXT_PATH = ROOT / "db" / "local" / "paridad_textos.csv"

FIELDS = ["id", "centralita", "variante", "tipo", "nombre", "origen", "encontrada",
          "documentada", "prototipo", "producto", "verificada", "notas"]
KEEP = ["documentada", "prototipo", "producto", "verificada"]
NOTE_SEP = " || "  # en notas: «automático || manual»; lo manual se conserva al regenerar

VEHICLES = {  # nombre interno -> (código para el id, etiqueta de variante, descriptores ciertos)
    "307": ("307", "307 VAN", {"307"}),
    "T5_CAN": ("T5CAN", "307 CAN", {"307", "T5_CAN"}),
}
TOOL_TRUE = {"ACTIA", "PP2000", "V4", "WINCAD"}
FLOW_RE = re.compile(r"^(?:[A-Z0-9_]+_)?(?:ARRET|ERREUR|INCONNU|SUITE)$|^(?:VIDE|ARRET|ERREUR|INCONNU|SUITE)$"
                     r"|^LANGUE_|^MODE_|^TRAMED1(?:OK|KO)$|^TLCHGT_|^TLCDG_")

CELL_TAGS = {"debut", "act", "result", "test", "lien", "sarbre", "mlien", "titrearbre"}
TAG_RE = re.compile(r"<(/?)([A-Za-z_][A-Za-z0-9_]*)([^<>]*)>")
ATTR_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\"([^\"]*)\"|'([^']*)'|([^\s>]+))")

# Etiqueta de llamada -> tipo de la matriz (formato-arbdiag.md §5.2; tabla del encargo de la fase 2)
CALLS = {
    "lecturezi": "identificacion",
    "lecturedef": "lectura_averias",
    "lecturedefgpc": "lectura_averias",
    "effdef": "borrado_averias",
    "effacementdef": "borrado_averias",
    "mpm": "parametros",
    "lectureparam": "parametros",
    "testactionneur": "actuadores",
    "testactionneurs": "actuadores",
    "telecodagemanuel": "telecodificacion",
    "telecodageauto": "telecodificacion",
    "configtelecodageauto": "telecodificacion",
    "apprentissage": "procedimientos",
    "operationspecifique": "procedimientos",
    "pvn": "procedimientos",
    "surequipement": "procedimientos",
    "testglobal": "lectura_averias",
    "testglobalpvn": "procedimientos",
    "lectureziflash": "descargas",
    "tchgtcalcdistance": "descargas",
    "tchgtcalclocal": "descargas",
}
TIPO_CODE = {"identificacion": "ID", "lectura_averias": "DEF", "borrado_averias": "EFF", "parametros": "PAR",
             "actuadores": "ACT", "telecodificacion": "TEL", "procedimientos": "PROC", "descargas": "DESC"}
TIPO_ORDER = list(TIPO_CODE)
# Enlaces a otros árboles desde el cuerpo de una celda (atributo nomfichier)
BODY_LINKS = {"mitem", "tgfamille", "touchediagsys", "aide", "scopetalon"}

# Fuera de alcance (CLAUDE.md regla 7): inmovilizador, llaves, odómetro. Patrones sobre el nombre de
# la función (export del CAL) o el atributo fonction/type. HIPÓTESIS por nombre: se revisan a mano.
OUT_OF_SCOPE = [
    (re.compile(r"CODEACCES|CODE_ACCES|NOMBRECLE|CODEADC|ANTIDEM|TRANSPON|APPCLE|PROGCLE|IMMOBIL|"
                r"APPRENTISSAGECLE|CODECLE|AJOUTCLE|CLEF|CODEAPV|ECMVERROUILLE|DEVERROUADC|ADCVIERGE"),
     "inmovilizador/llaves: fuera de alcance (regla 7)"),
    (re.compile(r"KILOMETR|ODOMET|COMPTEURKM|KMTOTAL|RAZKM"), "odómetro: fuera de alcance (regla 7)"),
]


# ---------------------------------------------------------------- índice y lector de árboles

class El:
    __slots__ = ("name", "attrs", "children", "parts", "line")

    def __init__(self, name, attrs, line):
        self.name, self.attrs, self.children, self.parts, self.line = name, attrs, [], [], line

    @property
    def text(self):
        return "".join(self.parts).strip()

    def first(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def iter(self, name=None):
        for c in self.children:
            if name is None or c.name == name:
                yield c
            yield from c.iter(name)


def parse_attrs(rest):
    out = {}
    for m in ATTR_RE.finditer(rest):
        v = m.group(3) if m.group(3) is not None else (m.group(4) if m.group(4) is not None else m.group(5))
        out[m.group(1).lower()] = v
    return out


class Cell:
    __slots__ = ("idx", "kind", "col", "lig", "attrs", "el", "appl", "line")

    def __init__(self, idx, el, appl):
        self.idx, self.kind, self.el, self.appl, self.line = idx, el.name, el, appl, el.line
        self.attrs = el.attrs
        self.col, self.lig = to_int(el.attrs.get("poscol")), to_int(el.attrs.get("poslig"))


class Tree:
    def __init__(self, name, rel, root, repairs):
        self.name, self.rel, self.root, self.repairs = name, rel, root, repairs
        self.cells, self.grid, self.starts = [], collections.defaultdict(list), []
        arb = root.first("arbdiag") or root
        self.appl = arb.first("appl")
        cel = arb.first("cel")
        for ch in (cel.children if cel else []):
            if ch.name in CELL_TAGS:
                self._add(ch, None)
            elif ch.name == "partdiag":
                ap = ch.first("appl")
                for c2 in ch.children:
                    if c2.name in CELL_TAGS:
                        self._add(c2, ap)

    def _add(self, el, appl):
        c = Cell(len(self.cells), el, appl)
        self.cells.append(c)
        self.grid[(c.col, c.lig)].append(c)
        if c.kind == "debut":
            self.starts.append(c)


def to_int(v):
    try:
        return int(str(v).strip().strip('"'))
    except (TypeError, ValueError):
        return None


def parse_tree_text(txt):
    nl = [i for i, ch in enumerate(txt) if ch == "\n"]
    root = El("#doc", {}, 0)
    stack = [root]
    pos = 0
    repairs = 0
    for m in TAG_RE.finditer(txt):
        if m.start() > pos:
            stack[-1].parts.append(txt[pos:m.start()])
        pos = m.end()
        closing, name, rest = m.group(1), m.group(2).lower(), m.group(3)
        if closing:
            for i in range(len(stack) - 1, 0, -1):
                if stack[i].name == name:
                    del stack[i:]
                    break
            continue
        line = bisect.bisect_left(nl, m.start()) + 1
        el = El(name, parse_attrs(rest), line)
        if name in CELL_TAGS:
            # Una celda nunca va dentro de otra: si queda una abierta (falta su cierre), se cierra aquí.
            ci = next((i for i in range(len(stack) - 1, 0, -1) if stack[i].name in CELL_TAGS), None)
            if ci is not None:
                repairs += 1
                base = ci - 1 if stack[ci - 1].name == "partdiag" else ci
                parent = stack[base - 1]
                pd = next((stack[i] for i in range(len(stack) - 1, ci, -1) if stack[i].name == "partdiag"
                           and all(c.name == "appl" for c in stack[i].children)), None)
                if pd is not None:
                    for s in stack:
                        if pd in s.children:
                            s.children.remove(pd)
                            break
                    parent.children.append(pd)
                    stack = stack[:base] + [pd]
                else:
                    stack = stack[:base]
        stack[-1].children.append(el)
        stack.append(el)
    if pos < len(txt):
        stack[-1].parts.append(txt[pos:])
    return root, repairs


class Index:
    """Nombre lógico de árbol -> fichero (sin distinguir mayúsculas)."""

    def __init__(self, base):
        self.base = base
        self.by_path = {}
        self.by_stem = collections.defaultdict(list)
        for sub in ("menu", "more", "Doc", "MDTEP"):
            d = base / sub
            if not d.exists():
                continue
            for dp, dn, fn in os.walk(d):
                dn.sort()
                for f in sorted(fn):
                    if not f.lower().endswith(".s"):
                        continue
                    p = Path(dp) / f
                    rel = p.relative_to(base).as_posix()
                    self.by_path[rel.lower()] = rel
                    self.by_stem[f[:-2].lower()].append(rel)
        self.cache = {}

    def resolve(self, name):
        n = name.strip().strip('"')
        if n.lower().endswith(".s"):
            n = n[:-2]
        low = n.lower()
        cand = []
        if low.startswith("menu__"):
            parts = n.split("__")
            cand.append("menu/" + "/".join(parts[1:-1]) + "/" + n + ".s")
        elif low.startswith("menu") and len(n) == 8:
            cand.append("menu/" + n[4:6] + "/" + n + ".s")
        elif low.startswith("more"):
            cand.append("more/" + n + ".s")
        elif low.startswith("tep") and low[3:] in self.by_stem:
            return next((x for x in self.by_stem[low[3:]] if x.lower().startswith("mdtep/")), None)
        for c in cand:
            r = self.by_path.get(c.lower())
            if r:
                return r
        lst = self.by_stem.get(low)
        if not lst:
            return None
        pref = [x for x in lst if x.lower().startswith(("menu/", "more/"))] or \
               [x for x in lst if x.lower().startswith("doc/")] or lst
        return pref[0]

    def load(self, name):
        rel = self.resolve(name)
        if rel is None:
            return None
        if rel in self.cache:
            return self.cache[rel]
        if rel.lower().startswith("mdtep/"):
            self.cache[rel] = None  # cifrado (Decode32.DLL): no se lee
            return None
        txt = (self.base / rel).read_bytes().decode("latin-1")
        root, rep = parse_tree_text(txt)
        t = Tree(Path(rel).stem.lower(), rel, root, rep)
        self.cache[rel] = t
        return t


# ---------------------------------------------------------------- aplicabilidad (lógica de tres valores)

T, F, U, IGN = "T", "F", "U", "I"
TRUE_DNF = frozenset([frozenset()])
FALSE_DNF = frozenset()
MAX_TERMS = 12


class Context:
    def __init__(self, veh, true_set, false_set):
        self.veh = veh
        self.true = set(true_set) | TOOL_TRUE
        self.false = set(false_set) - self.true

    def cls(self, d):
        if d in self.true:
            return T
        if d in self.false:
            return F
        if not d or FLOW_RE.search(d):
            return IGN
        return U


def descr_list(el):
    return [d.text for d in el.children if d.name == "descr"]


def eval_appl(appl, ctx, memo):
    """<appl> -> DNF (frozenset de términos; término = frozenset de literales). Vacío = falso."""
    if appl is None:
        return TRUE_DNF
    key = id(appl)
    if key in memo:
        return memo[key]
    terms = set()
    for pour in appl.children:
        if pour.name != "pour":
            continue
        lits, ok = set(), True
        for d in descr_list(pour):
            c = ctx.cls(d)
            if c == F:
                ok = False
                break
            if c == U:
                lits.add(("+", d))
        if not ok:
            continue
        for s in pour.children:
            if s.name == "sauf":
                ds = descr_list(s)
                cs = [ctx.cls(d) for d in ds]
                if not ds or F in cs or IGN in cs:
                    continue
                if all(c == T for c in cs):
                    ok = False
                    break
                lits.add(("-", tuple(sorted(d for d, c in zip(ds, cs) if c == U))))
            elif s.name == "periode":
                deb, fin = s.first("deb"), s.first("fin")
                lits.add(("+", "PERIODE[%s..%s]" % (deb.text if deb else "", fin.text if fin else "")))
        if ok:
            t = frozenset(lits)
            if not contradictory(t):
                terms.add(t)
    res = simplify(terms)
    memo[key] = res
    return res


def contradictory(term):
    pos = {d for s, d in term if s == "+"}
    return any(s == "-" and all(x in pos for x in d) for s, d in term)


def simplify(terms):
    terms = sorted(set(terms), key=len)
    out = []
    for t in terms:
        if not any(o <= t for o in out):
            out.append(t)
    return frozenset(out)


def term_key(t):
    return tuple(sorted(t))


def and_term(term, dnf):
    # Orden fijo: el recorrido (y por tanto el ensanchado) no puede depender del orden de los conjuntos,
    # que cambia de una ejecución a otra con la aleatorización de hash de Python.
    res = []
    for t in sorted(dnf, key=term_key):
        u = term | t
        if not contradictory(u):
            res.append(u)
    return res


def term_fam(term):
    return next((d for s, d in term if s == "@"), "")


def with_fam(term, fam):
    return frozenset([x for x in term if x[0] != "@"] + [("@", fam)])


def fmt_term(term):
    term = [x for x in term if x[0] != "@"]
    if not term:
        return ""
    pos = sorted(d for s, d in term if s == "+")
    neg = sorted("!" + ("(" + "&".join(d) + ")" if len(d) > 1 else d[0]) for s, d in term if s == "-")
    return "&".join(pos + neg)


def minimize(terms, max_vars=16, max_qm=11):
    """Simplifica una DNF para mostrarla: tabla de verdad (variables independientes) + Quine-McCluskey.
    Devuelve TRUE_DNF si es una tautología (p. ej. «!CALC_T5LIGHT | CALC_T5LIGHT»)."""
    terms = [frozenset(x for x in t if x[0] != "@") for t in terms]
    vs = sorted({d for t in terms for s, d in t if s == "+"} | {x for t in terms for s, d in t if s == "-" for x in d})
    n = len(vs)
    if n == 0:
        return TRUE_DNF if terms else FALSE_DNF
    if n > max_vars:
        return simplify(terms)
    ix = {v: i for i, v in enumerate(vs)}
    comp = []
    for t in terms:
        pm, negs = 0, []
        for s, d in t:
            if s == "+":
                pm |= 1 << ix[d]
            elif s == "-":
                negs.append(sum(1 << ix[x] for x in d))
        comp.append((pm, negs))
    ones = [a for a in range(1 << n)
            if any((a & pm) == pm and all((a & nm) != nm for nm in negs) for pm, negs in comp)]
    if len(ones) == 1 << n:
        return TRUE_DNF
    if n > max_qm:
        return simplify(terms)
    groups, primes = {(m, 0) for m in ones}, set()
    while groups:
        new, used = set(), set()
        by = collections.defaultdict(set)
        for v, m in groups:
            by[m].add(v)
        for m, vals in by.items():
            for v in vals:
                for b in range(n):
                    bit = 1 << b
                    if not (m & bit) and not (v & bit) and (v | bit) in vals:
                        new.add((v, m | bit))
                        used.add((v, m))
                        used.add((v | bit, m))
        primes |= groups - used
        groups = new
    left, cover = set(ones), []
    while left:
        best = max(sorted(primes), key=lambda pm: sum(1 for o in left if (o & ~pm[1]) == pm[0]))
        cover.append(best)
        left = {o for o in left if (o & ~best[1]) != best[0]}
    out = []
    for v, m in cover:
        lits = []
        for i, name in enumerate(vs):
            bit = 1 << i
            if m & bit:
                continue
            lits.append(("+", name) if v & bit else ("-", (name,)))
        out.append(frozenset(lits))
    return simplify(out)


def fmt_dnf(terms, maxlen=160):
    terms = minimize(terms)
    ts = sorted({fmt_term(t) for t in terms})
    if "" in ts:
        return ""
    s = " | ".join(ts)
    return s if len(s) <= maxlen else s[:maxlen - 1] + "…"


# ---------------------------------------------------------------- recorrido

class Walker:
    """Recorrido celda a celda. Un término es la condición del camino (literales '+'/'-' sobre descriptores
    desconocidos) más un literal ('@', familia) con la familia de la última sesión abierta en el camino
    (<famille> de una llamada o <tgfamille nomfamille>): <effdef>, <lecturedef> y muchas <mpm> no la llevan."""

    def __init__(self, index, ctx, valid_fams, follow_doc=True):
        self.ix, self.ctx, self.follow_doc = index, ctx, follow_doc
        self.valid_fams = valid_fams
        self.memo = {}
        self.states = {}          # (rel, idx) -> list de términos
        self.work = collections.deque()
        self.tree_first = {}      # rel -> (desde rel, línea, cómo)
        self.missing = collections.defaultdict(set)   # nombre -> {(rel, línea)}
        self.encrypted = collections.defaultdict(set)  # MDTEP cifrados (no se leen)
        self.occ = collections.defaultdict(set)       # (rel, id(el)) -> términos
        self.occ_el = {}                              # (rel, id(el)) -> (Tree, Cell, El)
        self.widened = 0
        self.label_of = {}        # (rel, idx) -> código de frase de la última opción de menú del camino

    def enter(self, name, term, src, line, how, label=None):
        t = self.ix.load(name)
        if t is None:
            rel = self.ix.resolve(name)
            if rel is None:
                self.missing[name.strip().strip('"')].add((src, line))
            else:
                self.encrypted[rel].add((src, line))
            return
        if how == "doc" and not self.follow_doc:
            return
        if t.rel not in self.tree_first:
            self.tree_first[t.rel] = (src, line, how)
        for tt in and_term(term, eval_appl(t.appl, self.ctx, self.memo)):
            for c in t.starts:
                self.push(t, c, tt, label)

    def goto(self, t, col, lig, term, label=None):
        for c in t.grid.get((col, lig), []):
            self.push(t, c, term, label)

    def push(self, t, c, term, label=None):
        for tt in and_term(term, eval_appl(c.appl, self.ctx, self.memo)):
            key = (t.rel, c.idx)
            if label and key not in self.label_of:
                self.label_of[key] = label
            lst = self.states.setdefault(key, [])
            if any(s <= tt for s in lst):
                continue
            fam = term_fam(tt)
            same = [s for s in lst if term_fam(s) == fam]
            if len(same) >= MAX_TERMS:
                # Ensanchar: un único término con lo común (condición más débil, sigue siendo seguro)
                common = frozenset.intersection(*same, tt)
                self.widened += 1
                if any(s <= common for s in lst):
                    continue
                tt = common
            lst.append(tt)
            self.work.append((t, c, tt))

    def run(self, roots):
        # Raíz por raíz, para que tree_first diga si un árbol se alcanza ya desde menu0000
        for root in roots:
            name, how = root[0], root[1]
            fam = root[2] if len(root) > 2 else ""
            self.enter(name, frozenset([("@", fam)]), "#raiz", 0, how)
            while self.work:
                t, c, term = self.work.popleft()
                self.step(t, c, term)

    def harvest_orphans(self, rels):
        """Celdas «huérfanas»: aplicables en el contexto pero sin ningún camino que llegue a ellas (p. ej. el menú
        de actuadores de MENU__CALCULATEUR__T5_CAN__BMF__BSI__DIAG, celdas (73,16) y (73,12)). Solo se miran los
        árboles propios del vehículo; sus llamadas se recogen sin seguir enlaces."""
        self.orphan_keys = set()
        self.orphan_cells = collections.Counter()
        for rel in rels:
            t = self.ix.cache.get(rel)
            if t is None:
                continue
            m = re.match(r"menu/calculateur/[^/]+/([^/]+)/", rel.lower())
            fam = m.group(1).upper() if m and m.group(1).upper() in self.valid_fams else ""
            for c in t.cells:
                if (rel, c.idx) in self.states:
                    continue
                for tt in and_term(frozenset([("@", fam)]), eval_appl(c.appl, self.ctx, self.memo)):
                    n0 = len(self.orphan_keys)
                    self._collect(t, c, c.el, tt)
                    if len(self.orphan_keys) > n0:
                        self.orphan_cells[rel] += 1

    def _collect(self, t, c, el, term):
        for ch in el.children:
            if ch.name == "partdiag":
                for tt in and_term(term, eval_appl(ch.first("appl"), self.ctx, self.memo)):
                    self._collect(t, c, ch, tt)
                continue
            if ch.name in CALLS:
                key = (t.rel, id(ch))
                if key not in self.occ_el:
                    self.orphan_keys.add(key)
                    self.occ_el[key] = (t, c, ch)
                if key in self.orphan_keys and len(self.occ[key]) < MAX_TERMS:
                    self.occ[key].add(term)
            self._collect(t, c, ch, term)

    def cell_family(self, el):
        """Última familia válida que abre una llamada de la celda (<famille> de <lecturezi>, <mpm>…)."""
        fam = None
        for ch in el.iter():
            if ch.name in CALLS:
                f = child_text(ch, "famille").upper()
                if f in self.valid_fams:
                    fam = f
        return fam

    def step(self, t, c, term):
        a = c.attrs
        k = c.kind
        lab = self.label_of.get((t.rel, c.idx))
        f = self.cell_family(c.el)
        if f and f != term_fam(term):
            term = with_fam(term, f)
        if k in ("debut", "act"):
            self.goto(t, to_int(a.get("destc")), to_int(a.get("destl")), term, lab)
        elif k == "test":
            self.goto(t, to_int(a.get("destouic")), to_int(a.get("destouil")), term, lab)
            self.goto(t, to_int(a.get("destnonc")), to_int(a.get("destnonl")), term, lab)
        elif k == "lien":
            self.enter(a.get("nomfichier", ""), term, t.rel, c.line, "lien", lab)
        elif k == "sarbre":
            self.enter(a.get("nomfichier", ""), term, t.rel, c.line, "sarbre", lab)
            self.goto(t, to_int(a.get("destc")), to_int(a.get("destl")), term, lab)
        self.body(t, c, c.el, term)

    def body(self, t, c, el, term):
        for ch in el.children:
            n = ch.name
            if n == "partdiag":
                for tt in and_term(term, eval_appl(ch.first("appl"), self.ctx, self.memo)):
                    self.body(t, c, ch, tt)
                continue
            if n == "appl":
                continue
            if n in CALLS:
                key = (t.rel, id(ch))
                s = self.occ[key]
                if len(s) < MAX_TERMS and not any(x <= term for x in s):
                    s.add(term)
                self.occ_el[key] = (t, c, ch)
            if n == "mitemcell":
                self.goto(t, to_int(ch.attrs.get("destc")), to_int(ch.attrs.get("destl")), term,
                          first_phrase(ch) or self.label_of.get((t.rel, c.idx)))
            elif n in BODY_LINKS and ch.attrs.get("nomfichier"):
                tt = term
                if n == "tgfamille" and (ch.attrs.get("nomfamille") or "").upper() in self.valid_fams:
                    tt = with_fam(term, ch.attrs["nomfamille"].upper())
                self.enter(ch.attrs["nomfichier"], tt, t.rel, ch.line, n,
                           (first_phrase(ch) if n == "mitem" else None) or self.label_of.get((t.rel, c.idx)))
            elif n == "def" and ch.attrs.get("numfich"):
                self.enter(ch.attrs["numfich"], term, t.rel, ch.line, "doc")
            self.body(t, c, ch, term)


# ---------------------------------------------------------------- bases de datos

class Data:
    """Lo que hace falta de PP2000V1.FDB y GPC_PP2000.FDB (lector tipado tools/fase1_com_fdb.py)."""

    def __init__(self):
        v1 = fdbmod.FDB(str(V1_PATH))
        self.bur_veh = list(v1.rows("BUR_VEH"))
        self.intname = list(v1.rows("INTNAME"))
        self.codeprjt = list(v1.rows("CODEPRJT"))
        self.menu_def = list(v1.rows("MENU_DEF"))
        g = fdbmod.FDB(str(GPC_PATH))
        self.veh = {r["VEHID"]: r["VEHCOMTYPE"] for r in g.rows("VEHICULE")}
        self.famtype = {r["FAMTYID"]: r["FAMNAME"] for r in g.rows("FAMTYPE")}
        self.family = {r["FAMID"]: (r["VEHID"], r["FAMTYID"]) for r in g.rows("FAMILY")}
        self.ecutype = {r["ECUTYID"]: r for r in g.rows("ECUTYPE")}
        self.ecu = list(g.rows("ECU"))
        self.func = {r["FUNCID"]: (r["FUNCNAME"] or "").strip() for r in g.rows("FUNC")}
        self.ecufun = collections.defaultdict(set)   # ECUTYID -> {FUNCNAME}
        for r in g.rows("I_ECUFUN"):
            n = self.func.get(r["FUNCID"])
            if n:
                self.ecufun[r["ECUTYID"]].add(n.upper())
        self.screens = collections.defaultdict(dict)  # ECUID -> {SCRNAME: SCRID}
        for r in g.rows("SCREEN"):
            if r["SCRNAME"]:
                self.screens[r["ECUID"]][r["SCRNAME"].strip().upper()] = r["SCRID"]
        isp = list(g.rows("I_SCRPAR"))
        self.scr_npar = collections.Counter(r["SCRID"] for r in isp)
        parname = {r["PARID"]: (r["PARNAME"] or "").strip().upper() for r in g.rows("PARAM")}
        scr_ecu = {sid: ecuid for ecuid, d in self.screens.items() for sid in d.values()}
        self.ecu_params = collections.defaultdict(set)   # ECUID -> {PARNAME} (por SCREEN/I_SCRPAR)
        for r in isp:
            e = scr_ecu.get(r["SCRID"])
            if e is not None and parname.get(r["PARID"]):
                self.ecu_params[e].add(parname[r["PARID"]])
        self.ecu_nfault = collections.Counter(r["ECUID"] for r in g.rows("I_ECUFAU"))
        body = {ety for ety, r in self.ecutype.items() if (r.get("ECUNAME") or "").strip() == "ECU_BODYGENERIC"}
        self.body_ecuids = {r["ECUID"] for r in self.ecu if r["ECUTYID"] in body}
        self.body_nfault = sum(self.ecu_nfault.get(e, 0) for e in self.body_ecuids)

    def vehicle_ecus(self, veh):
        """[(famname, ECUTYID, ECUNAME, ECUID)] del vehículo en GPC."""
        out = []
        for r in self.ecu:
            vf = self.family.get(r["FAMID"])
            if not vf or self.veh.get(vf[0]) != veh:
                continue
            et = self.ecutype.get(r["ECUTYID"], {})
            out.append((self.famtype.get(vf[1], "?"), r["ECUTYID"], (et.get("ECUNAME") or "").strip(), r["ECUID"]))
        return sorted(out)

    def ecu_names(self, veh=None):
        """Nombres de centralita (GPC ECUTYPE.ECUNAME y PP2000V1 MENU_DEF.CALCULO); de un vehículo o de todos."""
        if veh is None:
            s = {(r.get("ECUNAME") or "").strip() for r in self.ecutype.values()}
            s |= {(r.get("CALCULO") or "").strip() for r in self.menu_def}
        else:
            s = {n for _, _, n, _ in self.vehicle_ecus(veh)}
            s |= {(r.get("CALCULO") or "").strip() for r in self.menu_def if r.get("NOMINTERNE") == veh}
        s.discard("")
        return s

    def engines(self, veh=None):
        """Códigos de motor de PP2000V1.FDB MENU_DEF.TYPEMOTEUR; de un vehículo o de todos."""
        return {(r.get("TYPEMOTEUR") or "").strip() for r in self.menu_def
                if r.get("TYPEMOTEUR") and (veh is None or r.get("NOMINTERNE") == veh)}

    def vehicle_names(self, index):
        """Todos los descriptores que nombran un vehículo (comercial, interno, proyecto, silueta)."""
        s = set()
        for r in self.bur_veh:
            s.update([r.get("NOMVEH"), r.get("NOMINTERNE")])
        for r in self.intname:
            s.update([r.get("TYPE_COM"), r.get("NOM_INT")])
        for r in self.codeprjt:
            s.update([r.get("PROJECT"), r.get("INTNAME"), r.get("OUTLINE")])
        for r in self.menu_def:
            s.add(r.get("NOMINTERNE"))
        s.update(self.veh.values())
        for sub in ("menu/CALCULATEUR", "menu/navigationVEH"):
            d = PP / sub
            if d.exists():
                s.update(x.name for x in d.iterdir() if x.is_dir())
                s.update(x.name.upper() for x in d.iterdir() if x.is_dir())
        t = index.load("MENU0009")
        if t:
            for el in t.root.iter("type"):
                s.add(el.text)
        for t0 in ("MENU0001", "MENU0100", "MENU0102"):
            t = index.load(t0)
            if t:
                for el in t.root.iter("vehinterne"):
                    s.add(el.attrs.get("veh"))
        s.discard(None)
        s.discard("")
        s -= {"GEN", "ADDITIF", "FAP"}  # carpetas de menu/CALCULATEUR que no son vehículos
        return {x.strip() for x in s if x and x.strip()}


# ---------------------------------------------------------------- llamadas -> funciones

def child_text(el, name):
    c = el.first(name)
    return c.text if c is not None else ""


def first_phrase(el):
    """Primer código de frase del <par> propio de la llamada (sin entrar en <def> ni en celdas)."""
    for par in el.children:
        if par.name == "par":
            for ph in par.iter("phrase"):
                if ph.attrs.get("code"):
                    return ph.attrs["code"].strip()
    return ""


def call_names(el):
    """Devuelve [(nombre_función, es_función_CAL)] de una etiqueta de llamada."""
    k = el.name
    if k in ("lecturezi",):
        return [("LECTUREZI", True)]
    if k == "lectureziflash":
        return [("LECTUREZIFLASH", True)]
    if k in ("lecturedef", "lecturedefgpc"):
        return [("LECTDEF", True)]
    if k in ("effdef", "effacementdef"):
        return [("EFFDEF", True)]
    if k in ("mpm", "lectureparam"):
        # <valeur classe="u"><unit>v</unit><mode>dc… = medida con multímetro en una ayuda, no es del CAL
        cl = [v.attrs.get("classe", "").strip() for v in el.iter("valeur")
              if v.attrs.get("classe") and v.first("unit") is None and v.first("mode") is None]
        return [(c, True) for c in dict.fromkeys(cl)]
    if k in ("testactionneur", "testactionneurs", "telecodagemanuel", "apprentissage"):
        return [(child_text(el, "type") or "?", True)]
    if k == "operationspecifique":
        f = (el.attrs.get("fonction") or "").strip()
        return [(f or ("TYPE_" + (el.attrs.get("type") or "?")), bool(f))]
    if k == "pvn":
        return [("PVN_" + (el.attrs.get("action") or "?").upper(), False)]
    if k == "surequipement":
        return [("SUREQUIPEMENT_" + (el.attrs.get("operation") or "?").upper(), False)]
    if k == "tchgtcalcdistance":
        return [("TCHGTCALCDISTANCE_" + (el.attrs.get("fonction") or "?").upper(), False)]
    return [(k.upper(), False)]


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def sanitize(s):
    return re.sub(r"[^A-Z0-9_.]+", "_", (s or "").upper()).strip("_") or "X"


class Builder:
    def __init__(self, data, index):
        self.D, self.ix = data, index
        self.rows = {}         # id -> dict
        self.discarded = collections.Counter()   # (veh, motivo) -> n
        self.discarded_ex = collections.defaultdict(list)

    # -- centralitas del vehículo
    def setup(self, veh):
        self.veh = veh
        self.valid_fams = {f.upper() for f in self.D.famtype.values() if f}
        self.vcode, self.vlabel, _ = VEHICLES[veh]
        self.ecus = self.D.vehicle_ecus(veh)
        self.by_fam = collections.defaultdict(list)
        for fam, ety, name, ecuid in self.ecus:
            self.by_fam[fam.upper()].append((ety, name, ecuid))
        self.ecu_names = {norm(n) for _, _, n, _ in self.ecus}
        self.menu_def_tables = {(r.get("MENU") or "").strip().upper() for r in self.D.menu_def
                                if r.get("NOMINTERNE") == veh and r.get("MENU")}
        self.generic_tables = collections.defaultdict(set)
        self.menu_def_pairs = {(norm(r.get("CALCULO")), (r.get("MENU") or "").strip().upper())
                               for r in self.D.menu_def if r.get("NOMINTERNE") == veh and r.get("MENU")}

    def has_func(self, ety, ecuid, fname, tipo):
        """¿Existe la función en el CAL (GPC FUNC/I_ECUFUN) o, para <mpm>, como pantalla o parámetro de GPC?"""
        f = fname.upper()
        if f in self.D.ecufun.get(ety, ()):
            return True
        if tipo == "parametros":
            return f in self.D.screens.get(ecuid, {}) or f in self.D.ecu_params.get(ecuid, ())
        return False

    def ecu_label(self, fam, ety, name):
        fam = fam[5:] if fam.startswith("TELE_") else fam
        short = {"BMF": "BSI", "ABRASR": "ABS"}.get(fam, fam)
        lab = name if (norm(name).startswith(norm(short)) or short == "") else f"{short} {name}"
        return f"{self.vlabel.split()[1]} {lab} {ety}"

    def candidates(self, fam, fname, is_cal, term, rel, tipo):
        fam = (fam or "").strip().upper()
        if tipo == "descargas":
            lst = self.by_fam.get(fam if fam.startswith("TELE_") else "TELE_" + fam, [])
        else:
            lst = self.by_fam.get(fam, [])
        if not lst:
            return [], "familia sin centralita en el %s" % self.vlabel
        if is_cal and tipo != "descargas":
            l2 = [x for x in lst if self.has_func(x[0], x[2], fname, tipo)]
            if not l2:
                return [], "función ausente en los CAL de la familia"
            lst = l2
        # nombres de centralita en la condición del camino o en la carpeta del árbol
        pos = {norm(d) for s, d in term if s == "+"}
        neg = {norm(d[0]) for s, d in term if s == "-" and len(d) == 1}
        names = {norm(n) for _, n, _ in lst}
        want = pos & names
        m = re.match(r"menu/calculateur/[^/]+/[^/]+/([^/]+)/", rel.lower())
        if m and norm(m.group(1)) in names:
            want |= {norm(m.group(1))}
        if want:
            l2 = [x for x in lst if norm(x[1]) in want]
            lst = l2 or lst
        l2 = [x for x in lst if norm(x[1]) not in neg]
        return (l2 or lst), ""

    def add(self, rid, **kw):
        r = self.rows.get(rid)
        if r is None:
            r = {"id": rid, "occ": [], "terms": set(), "phr": collections.Counter(), "notes": [],
                 "doc_only": True, "labels": collections.Counter()}
            r.update(kw)
            self.rows[rid] = r
        return r

    def add_occ(self, r, rel, line, terms, phrase, label=None):
        r["occ"].append((rel, line))
        if label:
            r["labels"][label] += 1
        for t in terms:
            r["terms"].add(t)
        if phrase:
            r["phr"][phrase] += 1
        if not rel.lower().startswith("doc/"):
            r["doc_only"] = False

    # -- de las ocurrencias del recorrido a filas
    def from_walk(self, w):
        for key, (t, c, el) in sorted(w.occ_el.items(), key=lambda kv: (kv[1][0].rel, kv[1][2].line)):
            terms = w.occ[key]
            tipo = CALLS[el.name]
            fam_el = child_text(el, "famille").upper()
            m = re.match(r"menu/calculateur/[^/]+/([^/]+)/", t.rel.lower())
            fam_dir = m.group(1).upper() if m and m.group(1).upper() in self.valid_fams else ""
            phrase = first_phrase(el) or first_phrase(c.el)
            label = w.label_of.get((t.rel, c.idx))
            orphan = key in getattr(w, "orphan_keys", ())
            names = call_names(el)
            if not names:
                self.discarded[(self.veh, "medida con multímetro (no es del CAL)")] += 1
                continue
            for fname, is_cal in names:
                if el.name in ("testglobal", "testglobalpvn"):
                    rid = f"{self.vcode}-VEH-{TIPO_CODE[tipo]}-{sanitize(fname)}"
                    r = self.add(rid, centralita=f"{self.vlabel.split()[1]} Vehículo", tipo=tipo, nombre=fname,
                                 fam="", ety=None, ecuid=None)
                    nf = len({g.attrs.get("nomfamille") for g in el.iter("tgfamille")})
                    r["nfam"] = max(r.get("nfam", 0), nf)
                    self.add_occ(r, t.rel, el.line, terms, phrase, label)
                    continue
                for term in sorted(terms, key=term_key) or [frozenset()]:
                    fam = fam_el if fam_el in self.valid_fams else (fam_dir or term_fam(term))
                    if not fam and not is_cal:
                        # función del vehículo, no de una centralita (PVN, sobreequipamiento, telecodificación
                        # automática por base): fila de «Vehículo»
                        rid = f"{self.vcode}-VEH-{TIPO_CODE[tipo]}-{sanitize(fname)}"
                        r = self.add(rid, centralita=f"{self.vlabel.split()[1]} Vehículo", tipo=tipo,
                                     nombre=fname, fam="", ety=None, ecuid=None)
                        self.add_occ(r, t.rel, el.line, [frozenset(x for x in term if x[0] != "@")], phrase, label)
                        continue
                    if not fam:
                        why = "sin familia (ni <famille>, ni carpeta, ni sesión abierta en el camino)"
                        self.discarded[(self.veh, why)] += 1
                        if len(self.discarded_ex[(self.veh, why)]) < 400:
                            self.discarded_ex[(self.veh, why)].append((fam_el, fname, tipo, t.rel, el.line))
                        continue
                    cands, why = self.candidates(fam, fname, is_cal, term, t.rel, tipo)
                    if not cands:
                        k = (self.veh, why)
                        self.discarded[k] += 1
                        if len(self.discarded_ex[k]) < 400:
                            self.discarded_ex[k].append((fam, fname, tipo, t.rel, el.line))
                        continue
                    for ety, ename, ecuid in cands:
                        self.add_call(tipo, fam, ety, ename, ecuid, fname, el, t, term, phrase, label, orphan)

    def add_call(self, tipo, fam, ety, ename, ecuid, fname, el, t, term, phrase, label, orphan=False):
        fam = fam.strip().upper()
        if tipo == "lectura_averias":
            key = t.name.upper()          # la tabla es el árbol que contiene <lecturedef>
            # Solo cuentan las tablas de MENU_DEF del vehículo y las de su carpeta menu/CALCULATEUR/<veh>/;
            # el resto se alcanza por despachadores genéricos (p. ej. MENUA000) y se lista aparte.
            own = t.rel.lower().startswith(f"menu/calculateur/{self.veh.lower()}/")
            if key in self.menu_def_tables:
                if (norm(ename), key) not in self.menu_def_pairs:
                    return                # tabla de MENU_DEF de otra centralita de la misma familia
            elif not own:
                self.generic_tables[(ety, ename)].add(t.rel)
                return
        elif tipo == "parametros" and fname.upper() not in self.D.ecufun.get(ety, ()) \
                and fname.upper() not in self.D.screens.get(ecuid, {}):
            key = "PARAMETROS_SUELTOS"    # <mpm> de un solo parámetro de GPC (sobre todo en ayudas)
        elif tipo in ("identificacion", "borrado_averias"):
            key = fname
        elif tipo == "descargas":
            key = "TELECHARGEMENT"
        else:
            key = fname
        rid = f"{self.vcode}-{ety}-{TIPO_CODE[tipo]}-{sanitize(key)}"
        r = self.add(rid, centralita=self.ecu_label(fam, ety, ename), tipo=tipo,
                     nombre="TELECHARGEMENT" if tipo == "descargas" else fname, fam=fam,
                     ety=ety, ecuid=ecuid, ename=ename)
        if tipo == "descargas":
            r.setdefault("tele_calls", set()).add(fname)
        if fam.startswith("TELE_") and tipo != "descargas":
            r["tele"] = True
        # la condición sin el propio nombre de la centralita (redundante)
        term = frozenset(x for x in term if x[0] != "@" and not (x[0] == "+" and norm(x[1]) == norm(ename)))
        if orphan:
            r.setdefault("orphan", set()).add(t.rel)
            if r["occ"] or r.get("orphan_seen"):
                return
            r["orphan_seen"] = True
            r["orphan_occ"] = (t.rel, el.line)
            r["terms"].add(term)
            if phrase:
                r["phr"][phrase] += 1
            return
        self.add_occ(r, t.rel, el.line, [term], phrase, label)
        if tipo == "lectura_averias":
            r["table"] = t.rel
            ld = [x for x in t.root.iter() if x.name in ("lecturedef", "lecturedefgpc")]
            r["ndef"] = sum(1 for x in ld for _ in x.iter("def"))
            r["nld"] = len(ld)
            r["gpc"] = el.name == "lecturedefgpc"
        if el.name == "operationspecifique":
            r["optype"] = el.attrs.get("type", "")
        if key == "PARAMETROS_SUELTOS":
            r.setdefault("sueltos", set()).add(fname.upper())
            r["nombre"] = "PARAMETROS_SUELTOS"

    # -- tablas de averías de PP2000V1.FDB MENU_DEF (WINCAD las usa para los textos: motor.md §4.4)
    def from_menu_def(self):
        groups = collections.defaultdict(set)
        for r in self.D.menu_def:
            if r.get("NOMINTERNE") != self.veh:
                continue
            groups[((r.get("CALCULO") or "").strip(), (r.get("MENU") or "").strip())].add(
                (r.get("TYPEMOTEUR") or "").strip())
        for (calc, menu), motors in sorted(groups.items()):
            ecus = [(fam, ety, n, ecuid) for fam, ety, n, ecuid in self.ecus
                    if norm(n) == norm(calc) and not fam.upper().startswith(("TELE_", "PVN_"))]
            if not ecus:
                self.discarded[(self.veh, "MENU_DEF sin centralita en GPC")] += 1
                self.discarded_ex[(self.veh, "MENU_DEF sin centralita en GPC")].append(("", calc, "", menu, 0))
                continue
            for fam, ety, ename, ecuid in ecus:
                key = menu.upper() if menu else "SIN_TABLA"
                rid = f"{self.vcode}-{ety}-DEF-{sanitize(key)}"
                r = self.add(rid, centralita=self.ecu_label(fam.upper(), ety, ename), tipo="lectura_averias",
                             nombre="LECTDEF", fam=fam.upper(), ety=ety, ecuid=ecuid, ename=ename)
                r["menu_def"] = True
                r["motors"] = sorted(m for m in motors if m)
                r["menu_any_motor"] = "" in motors
                if not menu:
                    r["notes"].append("MENU_DEF sin tabla (columna MENU vacía)")
                    continue
                r.setdefault("table_name", menu)
                rel = self.ix.resolve(menu)
                if rel and "table" not in r:
                    t = self.ix.load(menu)
                    ld = [el for el in t.root.iter() if el.name in ("lecturedef", "lecturedefgpc")] if t else []
                    r["table"] = rel
                    r["ndef"] = sum(1 for el in ld for _ in el.iter("def"))
                    r["nld"] = len(ld)
                    r["gpc"] = any(el.name == "lecturedefgpc" for el in ld)
                elif not rel:
                    r["notes"].append(f"tabla {menu} no existe")

    # -- pantallas de GPC SCREEN que ningún <mpm> alcanzado pide (las IDENTIFICATION* van con la identificación)
    def unreached_screens(self):
        for fam, ety, ename, ecuid in self.ecus:
            if fam.upper().startswith(("TELE_", "PVN_")):
                continue
            for name in sorted(self.D.screens.get(ecuid, {})):
                if name.startswith("IDENTIFICATION"):
                    continue
                rid = f"{self.vcode}-{ety}-PAR-{sanitize(name)}"
                if rid in self.rows:
                    continue
                r = self.add(rid, centralita=self.ecu_label(fam.upper(), ety, ename), tipo="parametros",
                             nombre=name, fam=fam.upper(), ety=ety, ecuid=ecuid, ename=ename)
                r["unreached_screen"] = True

    # -- descargas: una fila por tipo de centralita de telecarga (familias TELE_* de GPC)
    def descargas(self):
        for fam, ety, ename, ecuid in self.ecus:
            if not fam.upper().startswith("TELE_"):
                continue
            base = fam.upper()[5:]
            rid = f"{self.vcode}-{ety}-DESC-TELECHARGEMENT"
            r = self.add(rid, centralita=self.ecu_label(base, ety, ename), tipo="descargas",
                         nombre="TELECHARGEMENT", fam=fam.upper(), ety=ety, ecuid=ecuid, ename=ename)
            r["gpc_tele"] = True

    # -- filas finales
    def finalize(self, walks):
        out = []
        for rid, r in sorted(self.rows.items()):
            w = walks[rid.split("-")[0]]
            tipo = r["tipo"]
            notes = []
            fname = r["nombre"]
            # frase: la de la opción de menú que lleva a la llamada; si no hay, la del <par> de la llamada
            src = r["labels"] if r["labels"] else r["phr"]
            phr = min(src.items(), key=lambda kv: (-kv[1], kv[0]))[0] if src else ""
            r["phrase"] = phr
            nombre = fname + (f" · @P{phr}" if phr else "")
            if tipo == "procedimientos" and r.get("optype"):
                nombre = f"{fname} ({r['optype']})" + (f" · @P{phr}" if phr else "")
            # origen
            occ = sorted(set(r["occ"]), key=lambda x: (x[0].lower().startswith("doc/"), x[0], x[1]))
            trees = sorted({o[0] for o in occ})
            if tipo == "lectura_averias" and r.get("table"):
                origen = r["table"]
                if r.get("menu_def"):
                    origen += " (MENU_DEF)"
            elif occ:
                origen = f"{occ[0][0]}:{occ[0][1]}"
            elif r.get("orphan_occ"):
                origen = "%s:%d" % r["orphan_occ"]
            elif r.get("gpc_tele"):
                origen = f"GPC_PP2000.FDB ECU/ECUTYPE (familia {r['fam']})"
            elif r.get("unreached_screen"):
                origen = f"GPC_PP2000.FDB SCREEN (ECUID {r.get('ecuid')})"
            else:
                origen = "PP2000V1.FDB MENU_DEF"
            if len(trees) > 1:
                origen += f" (+{len(trees) - 1} árboles)"
            # notas automáticas
            if tipo == "lectura_averias":
                if r.get("gpc"):
                    n = self.D.ecu_nfault.get(r.get("ecuid"), 0)
                    notes.append(f"averías GPC (FAULT/I_ECUFAU ECUID {r.get('ecuid')}): {n}")
                    if "HABITACLE" in (r.get("table") or "").upper():
                        notes.append(f"más el catálogo genérico de habitáculo ECU_BODYGENERIC ({self.D.body_nfault} averías)")
                elif "ndef" in r:
                    notes.append(f"{r['ndef']} averías <def> en {Path(r.get('table', '')).name}"
                                 + (f" ({r['nld']} celdas <lecturedef> alternativas)" if r.get("nld", 1) > 1 else ""))
                if r.get("ety") and not any(f.startswith("LECTDEF") for f in self.D.ecufun.get(r["ety"], ())):
                    notes.append(f"CAL{r['ety']}.dll no exporta LECTDEF")
                how = w.tree_first.get(r.get("table"), ("", 0, ""))[2]
                if r.get("menu_def") and how == "menu_def":
                    notes.append("tabla de MENU_DEF que no se alcanza desde menu0000")
            if tipo == "parametros":
                scr = self.D.screens.get(r.get("ecuid"), {}).get(fname.upper())
                if scr:
                    notes.append(f"{self.D.scr_npar.get(scr, 0)} parámetros (GPC SCREEN {fname})")
                elif r.get("sueltos"):
                    notes.append(f"{len(r['sueltos'])} parámetros sueltos de GPC PARAM llamados uno a uno")
                else:
                    notes.append("1 medida: función del CAL")
                if r.get("unreached_screen"):
                    notes.append("pantalla de GPC SCREEN sin <mpm> alcanzada desde los menús")
            if r.get("nfam"):
                notes.append(f"{r['nfam']} familias <tgfamille>")
            if occ and tipo != "lectura_averias":
                notes.append(f"{len(occ)} llamadas en {len(trees)} árboles")
            if r["occ"] and r["doc_only"]:
                notes.append("solo en árboles de ayuda (Doc)")
            if r.get("orphan") and not r["occ"]:
                notes.append("solo en celdas sin camino desde el inicio del árbol (huérfanas): "
                             + ", ".join(Path(x).name for x in sorted(r["orphan"])))
            notes += r["notes"]
            oos = out_of_scope(r)
            txt_oos = self.oos_by_text(phr)
            if txt_oos and tipo in ("telecodificacion", "procedimientos"):
                oos = oos or txt_oos
            elif txt_oos:
                # lectura o prueba relacionada (estado del antiarranque, aguja del odómetro): se deja dentro
                notes.append("relacionada con antiarranque/odómetro según el texto del menú, pero no escribe: "
                             "se deja dentro (revisar)")
            if r.get("tele"):
                oos = "dentro de una telecarga: fuera de alcance (regla 7)"
            stages = {"encontrada": "x", "documentada": "", "prototipo": "", "producto": "", "verificada": ""}
            if tipo == "descargas":
                oos = "fuera de alcance (regla 7)"
            if oos:
                stages = {k: "na" for k in stages}
                notes.insert(0, oos)
            # variante
            # en las tablas de MENU_DEF la aplicabilidad es la de MENU_DEF (motor); el camino por los
            # despachadores genéricos no aporta
            appl = fmt_dnf(r["terms"]) if r["terms"] and not r.get("menu_def") else ""
            var = self.vlabel_for(rid)
            if r.get("motors") and not r.get("menu_any_motor"):
                var += " · mot. " + "/".join(r["motors"])
            if appl:
                var += " · " + appl
            out.append({"id": rid, "centralita": r["centralita"], "variante": var, "tipo": tipo,
                        "nombre": nombre, "origen": origen, **stages, "notas": "; ".join(notes),
                        "_phrase": phr, "_fname": fname})
        return out

    def oos_by_text(self, code):
        """Fuera de alcance según el texto francés de la opción de menú (diccionario local; el texto no se
        escribe en el CSV). Solo añade marcas; se revisa a mano."""
        if not code:
            return ""
        if not hasattr(self, "_dico"):
            p = next((x for x in (PP / "Dico").iterdir() if x.name.lower() == "thesaufr.dbz"), None)
            self._dico = dbzmod.load(str(p)) if p else None
        if self._dico is None:
            return ""
        try:
            t = (dbzmod.phrase(*self._dico, int(code)) or "").lower()
        except ValueError:
            return ""
        if re.search(r"\bcl[ée]s?\b|antid[ée]marrage|anti-d[ée]marrage|transpondeur|code d'acc[èe]s|antivol", t):
            return "inmovilizador/llaves según el texto de la opción de menú: fuera de alcance (regla 7)"
        if re.search(r"odom[èe]tre|kilom[ée]trage (total|totalisateur)|correction (du )?kilom", t):
            return "odómetro según el texto de la opción de menú: fuera de alcance (regla 7)"
        return ""

    def vlabel_for(self, rid):
        return {v[0]: v[1] for v in VEHICLES.values()}[rid.split("-")[0]]


def out_of_scope(r):
    fam = (r.get("fam") or "").upper()
    name = (r.get("nombre") or "").upper()
    if fam in ("ADC", "TRANSPON", "ANTIDEMARRAGE"):
        return "inmovilizador/llaves: fuera de alcance (regla 7)"
    for rx, why in OUT_OF_SCOPE:
        if rx.search(name):
            if "odómetro" in why and r["tipo"] not in ("telecodificacion", "procedimientos"):
                continue
            return why
    return ""


# ---------------------------------------------------------------- CSV, textos, informe

def merge_existing(rows):
    """Conserva etapas y notas manuales (tras « || ») de las filas que ya existían, por id."""
    old = {}
    if CSV_PATH.exists():
        with CSV_PATH.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("id"):
                    old[r["id"]] = r
    kept = 0
    for r in rows:
        o = old.get(r["id"])
        if not o:
            continue
        kept += 1
        man = (o.get("notas") or "").split(NOTE_SEP, 1)
        manual = len(man) == 2 and man[1].strip()
        for k in KEEP:
            v = (o.get(k) or "").strip()
            if v == "x" and r.get(k) != "na":
                r[k] = v
            elif v == "na" and manual:
                r[k] = "na"   # «no aplica» puesto a mano: solo se conserva si lleva su motivo tras « || »
        if (o.get("encontrada") or "").strip() == "na" and manual:
            r["encontrada"] = "na"
        if len(man) == 2 and man[1].strip():
            r["notas"] = r["notas"] + NOTE_SEP + man[1].strip()
    gone = sorted(set(old) - {r["id"] for r in rows})
    return kept, gone, old


def write_csv(rows, gone, old):
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
        # Filas que ya no salen de los datos pero tenían trabajo hecho: se conservan, marcadas.
        for rid in gone:
            o = dict(old[rid])
            if any((o.get(k) or "").strip() not in ("", "na") for k in KEEP) or NOTE_SEP in (o.get("notas") or ""):
                if "ya no sale de los datos" not in (o.get("notas") or ""):
                    o["notas"] = "ya no sale de los datos; " + (o.get("notas") or "")
                w.writerow({k: o.get(k, "") for k in FIELDS})


def write_textos(rows):
    sp = PP / "Dico" / "THESAUSP.DBZ"
    fr = PP / "Dico" / "THESAUFR.DBZ"
    dicos = {}
    for k, p in (("es", sp), ("fr", fr)):
        cand = [x for x in p.parent.iterdir() if x.name.lower() == p.name.lower()] if p.parent.exists() else []
        dicos[k] = dbzmod.load(str(cand[0])) if cand else None

    def txt(k, code):
        if not code or dicos.get(k) is None:
            return ""
        try:
            t = dbzmod.phrase(*dicos[k], int(code))
        except ValueError:
            return ""
        return (t or "").replace("\n", " ").strip()

    TXT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TXT_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "nombre_es", "nombre_fr"])
        for r in rows:
            c = r.get("_phrase")
            w.writerow([r["id"], txt("es", c), txt("fr", c)])
    return TXT_PATH


def tipo_rank(t):
    return TIPO_ORDER.index(t) if t in TIPO_ORDER else 99


def summary(rows, walks, builders, index, data):
    """Tablas en Markdown para docs/02-mapa-funcional/README.md."""
    out = []
    P = out.append
    for veh, (vcode, vlabel, _) in VEHICLES.items():
        if vcode not in walks:
            continue
        w = walks[vcode]
        vr = [r for r in rows if r["id"].startswith(vcode + "-")]
        P(f"\n### {vlabel} (`{veh}`)\n")
        P(f"- Árboles alcanzados: {len(w.tree_first)} (menu: {sum(1 for x in w.tree_first if x.lower().startswith('menu/'))}, "
          f"more: {sum(1 for x in w.tree_first if x.lower().startswith('more/'))}, "
          f"Doc: {sum(1 for x in w.tree_first if x.lower().startswith('doc/'))}); estados (árbol, celda): {len(w.states)}; "
          f"ensanchados: {w.widened}")
        P(f"- Enlaces a árboles que no existen: {len(w.missing)}; a árboles cifrados (MDTEP): {len(w.encrypted)}")
        P(f"- Filas: {len(vr)} (fuera de alcance, todo `na`: {sum(1 for r in vr if r['encontrada'] == 'na')})")
        P(f"- Descriptores falsos: {len(w.ctx.false)} (vehículos, {len(w.ctx.other_ecus)} nombres de centralita y "
          f"{len(w.ctx.other_eng)} motores de otros vehículos); motores propios: {', '.join(sorted(w.ctx.own_eng))}\n")
        P("| Tipo | Filas | Fuera de alcance |")
        P("|---|---:|---:|")
        for t in TIPO_ORDER:
            g = [r for r in vr if r["tipo"] == t]
            P(f"| {t} | {len(g)} | {sum(1 for r in g if r['encontrada'] == 'na')} |")
        P("")
        P("| Centralita | ID | DEF | EFF | PAR | ACT | TEL | PROC | DESC | Averías | Parámetros |")
        P("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        by = collections.defaultdict(list)
        for r in vr:
            by[r["centralita"]].append(r)
        for ecu in sorted(by):
            g = by[ecu]
            cnt = [sum(1 for r in g if r["tipo"] == t) for t in TIPO_ORDER]
            nd = 0
            for r in g:
                m = re.search(r"(\d+) averías <def>|averías GPC \([^)]*\): (\d+)", r["notas"])
                if r["tipo"] == "lectura_averias" and m:
                    nd += int(m.group(1) or m.group(2))
            npar = 0
            for r in g:
                m = re.search(r"(\d+) parámetros", r["notas"])
                if r["tipo"] == "parametros":
                    npar += int(m.group(1)) if m else 1
            P(f"| {ecu} | " + " | ".join(str(c) if c else "·" for c in cnt) + f" | {nd or '·'} | {npar or '·'} |")
        b = builders[vcode]
        P("")
        P("Llamadas descartadas (no se pueden ejecutar en este vehículo):\n")
        for (v, why), n in sorted(b.discarded.items()):
            if v == veh:
                ex = collections.Counter((fam, fn) for fam, fn, *_ in b.discarded_ex[(v, why)])
                exs = ", ".join(f"{fam or '—'}/{fn}" for (fam, fn), _ in ex.most_common(6))
                P(f"- {why}: {n} (p. ej. {exs})")
        # árboles propios del vehículo no alcanzados
        own = [rel for rel in index.by_path.values()
               if re.match(r"menu/(calculateur|navigationveh)/%s/" % re.escape(veh.lower()), rel.lower())]
        unr = sorted(x for x in own if w.tree_first.get(x, ("", 0, "portal"))[2] == "portal")
        P(f"\nÁrboles de `menu/CALCULATEUR/{veh}` y `menu/navigationVEH/{veh}` que no se alcanzan desde menu0000 "
          f"(solo como raíz «portal»): {len(unr)} de {len(own)}\n")
        for x in unr:
            P(f"- `{x}`")
        orph = w.orphan_cells
        P(f"\nÁrboles propios con celdas huérfanas que llaman al motor: {len(orph)} "
          f"({sum(orph.values())} celdas)\n")
        for rel, n in sorted(orph.items()):
            P(f"- `{rel}`: {n}")
        md = sorted({(r.get('CALCULO'), r.get('MENU')) for r in data.menu_def if r.get('NOMINTERNE') == veh})
        P("\nTablas de MENU_DEF:\n")
        for calc, menu in md:
            rel = index.resolve(menu) if menu else None
            how = w.tree_first.get(rel, ("", 0, ""))[2] if rel else ""
            st = "no existe" if menu and not rel else ("sin tabla" if not menu else
                                                      ("solo como raíz MENU_DEF" if how == "menu_def"
                                                       else "alcanzada desde menu0000"))
            P(f"- {calc} → `{menu or '—'}`: {st}")
        miss = collections.Counter()
        for name in w.missing:
            miss[re.sub(r"[0-9A-Z]{4}$", "", name.upper())[:4] or name[:4]] += 1
        P("\nEnlaces rotos por prefijo: " + ", ".join(f"{k}… {v}" for k, v in miss.most_common(12)))
    return "\n".join(out)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--veh", default="todos", choices=["307", "T5_CAN", "todos"])
    ap.add_argument("--textos", action="store_true")
    ap.add_argument("--informe", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--sin-csv", action="store_true")
    ap.add_argument("--sin-ayudas", action="store_true", help="no seguir los árboles de ayuda <def numfich>")
    ap.add_argument("--sin-poda-ecu", action="store_true",
                    help="no dar por falsos los nombres de centralita de otros vehículos")
    ap.add_argument("--sin-poda-motor", action="store_true",
                    help="no dar por falsos los códigos de motor de otros vehículos")
    a = ap.parse_args(argv)
    if not PP.exists():
        print(f"no existe {PP}: extraer antes los ficheros de la VM (CLAUDE.md)", file=sys.stderr)
        return 2
    index = Index(PP)
    data = Data()
    vnames = data.vehicle_names(index)
    vehs = ["307", "T5_CAN"] if a.veh == "todos" else [a.veh]
    # Descriptores propios de cada vehículo que no se pueden dar por falsos: el proyecto T5 y la
    # silueta T56 del 307 (CODEPRJT; ECUTYPE «Toit Escamotable 307 (T56)», «BSI generique sur T5»).
    own = {"307": {"T5", "T56"}, "T5_CAN": {"T5", "T56"}}
    fam_names = {f.upper() for f in data.famtype.values() if f}
    rows, walks, builders = [], {}, {}
    for veh in vehs:
        vcode, vlabel, true_set = VEHICLES[veh]
        # Nombres de centralita de otros vehículos (no de familia): falsos. COMMVEH solo carga los tipos de
        # centralita de GPC del vehículo abierto (motor.md §4.4), así que su descriptor no puede estar.
        other_ecus = set() if a.sin_poda_ecu else (data.ecu_names() - data.ecu_names(veh) - fam_names)
        # Motores de otros vehículos (MENU_DEF.TYPEMOTEUR): falsos, salvo --sin-poda-motor. HIPÓTESIS: la lista
        # de motores de MENU_DEF del vehículo es la que PP2000 conoce para él.
        # Motores propios: los de MENU_DEF más los que dan nombre a los árboles propios del vehículo
        # (p. ej. MENU__CALCULATEUR__307__inj__hdi_sid803__RHL__ZIDIAG, MENU__CALCULATEUR__T5_CAN__INJ__EDC16C3__9HY__…)
        own_eng = data.engines(veh) | {seg.upper() for rel in index.by_path.values()
                                       if re.match(r"menu/(calculateur|navigationveh)/%s/" % re.escape(veh.lower()),
                                                   rel.lower())
                                       for seg in Path(rel).stem.split("__") if seg.upper() in data.engines()}
        other_eng = set() if a.sin_poda_motor else (data.engines() - own_eng)
        ctx = Context(veh, true_set, (vnames - own.get(veh, set())) | other_ecus | other_eng)
        ctx.other_ecus, ctx.other_eng, ctx.own_eng = other_ecus, other_eng, own_eng
        w = Walker(index, ctx, {f.upper() for f in data.famtype.values() if f}, follow_doc=not a.sin_ayudas)
        # Raíces: 1) menu0000 (arranque de WINCAD); 2) tablas de MENU_DEF (WINCAD las abre por nombre para los
        # textos de averías); 3) «portal»: todos los árboles de menu/CALCULATEUR/<veh>/ y menu/navigationVEH/<veh>/.
        # En modo portal (Diagbox) WINCAD abre MENU__CALCULATEUR__<veh>__<familia>__<$PT$>__DIAG calculado tras
        # la identificación (DbgOut.txt_2018-03-27_18h49.txt 3045-3121: $PT$DCM35 -> …__T8__INJ__DCM35__DIAG).
        portal = sorted(rel for rel in index.by_path.values()
                        if re.match(r"menu/(calculateur|navigationveh)/%s/" % re.escape(veh.lower()), rel.lower()))
        menu_def = [r["MENU"] for r in data.menu_def if r.get("NOMINTERNE") == veh and r.get("MENU")]
        # familia de partida de cada raíz: la de la centralita de MENU_DEF o la de la carpeta
        fam_of = {}
        for fam, ety, n, ecuid in data.vehicle_ecus(veh):
            fam_of.setdefault(norm(n), fam.upper())
        md_fam = {r["MENU"]: fam_of.get(norm(r.get("CALCULO")), "") for r in data.menu_def
                  if r.get("NOMINTERNE") == veh and r.get("MENU")}

        def dir_fam(rel):
            m = re.match(r"menu/calculateur/[^/]+/([^/]+)/", rel.lower())
            return m.group(1).upper() if m and m.group(1).upper() in fam_names else ""
        w.run([("MENU0000", "raiz")] + [(m, "menu_def", md_fam.get(m, "")) for m in menu_def]
              + [(Path(rel).stem, "portal", dir_fam(rel)) for rel in portal])
        w.harvest_orphans(portal + [index.resolve(m) for m in menu_def if index.resolve(m)])
        b = Builder(data, index)
        b.setup(veh)
        b.from_walk(w)
        b.from_menu_def()
        b.unreached_screens()
        b.descargas()
        walks[vcode], builders[vcode] = w, b
        rows += b.finalize(walks)
    rows.sort(key=lambda r: (r["id"].split("-")[0] != "307", r["centralita"], tipo_rank(r["tipo"]), r["id"]))
    kept, gone, old = merge_existing(rows)
    if not a.sin_csv:
        write_csv(rows, gone, old)
        print(f"{CSV_PATH.relative_to(ROOT)}: {len(rows)} filas ({kept} ya existían; {len(gone)} desaparecidas)")
    if a.textos:
        p = write_textos(rows)
        print(f"{p.relative_to(ROOT)}: textos de {len(rows)} filas (fuera de git)")
    if a.informe:
        print(summary(rows, walks, builders, index, data))
    if a.json:
        dump = {}
        for vcode, w in walks.items():
            dump[vcode] = {
                "arboles": {k: list(v) for k, v in sorted(w.tree_first.items())},
                "rotos": {k: sorted(v) for k, v in sorted(w.missing.items())},
                "cifrados": {k: sorted(v) for k, v in sorted(w.encrypted.items())},
                "descartadas": {f"{v}|{why}": ex for (v, why), ex in builders[vcode].discarded_ex.items()},
            }
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(dump, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
