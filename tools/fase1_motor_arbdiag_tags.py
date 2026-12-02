#!/usr/bin/env python3
"""Inventario empírico del lenguaje <arbdiag> de PP2000 (árboles menu/*.S, Doc/*.S, more/*.S).

Recorre los ficheros (solo lectura, texto Latin-1), tokeniza las etiquetas SGML y cuenta:
  - etiquetas y en cuántos ficheros aparecen,
  - atributos por etiqueta (con hasta 5 valores de ejemplo, cortos),
  - relaciones padre -> hijo (pila de etiquetas abiertas; las etiquetas sin cierre se toleran).

Uso:
  python3 -I tools/fase1_motor_arbdiag_tags.py RAIZ [RAIZ...] [--json SALIDA] [--filtro SUBCADENA]
  RAIZ es un directorio (p. ej. re_work/fs/APP/OUTILREP/menu) o un fichero .S
No ejecuta nada de los datos; solo los lee.
"""
import collections
import json
import os
import re
import sys

TAG_RE = re.compile(r'<(/?)([A-Za-z_][A-Za-z0-9_]*)([^<>]*)>')
ATTR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*("([^"]*)"|\'([^\']*)\'|([^\s>]+))')
# Etiquetas que nunca llevan cierre en los datos (vacías). Se detectan además automáticamente.
VOID_HINT = set()


def iter_files(roots, filtro=None):
    for r in roots:
        if os.path.isfile(r):
            yield r
            continue
        for dp, dn, fn in os.walk(r):
            dn.sort()
            for f in sorted(fn):
                if f.lower().endswith('.s'):
                    p = os.path.join(dp, f)
                    if filtro and filtro.lower() not in p.lower():
                        continue
                    yield p


def main(argv):
    roots, out_json, filtro = [], None, None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--json':
            out_json = argv[i + 1]; i += 2; continue
        if a == '--filtro':
            filtro = argv[i + 1]; i += 2; continue
        roots.append(a); i += 1
    if not roots:
        print(__doc__); return 2

    tag_count = collections.Counter()
    tag_files = collections.Counter()
    close_count = collections.Counter()
    attrs = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    children = collections.defaultdict(collections.Counter)
    roots_seen = collections.Counter()
    nfiles = 0
    for p in iter_files(roots, filtro):
        try:
            txt = open(p, 'rb').read().decode('latin-1')
        except OSError:
            continue
        if '<arbdiag' not in txt[:2000].lower() and '<' not in txt[:50]:
            continue
        nfiles += 1
        seen = set()
        stack = []
        first = True
        for m in TAG_RE.finditer(txt):
            closing, name, rest = m.group(1), m.group(2).lower(), m.group(3)
            if closing:
                close_count[name] += 1
                # desapilar hasta la etiqueta correspondiente (tolerante)
                if name in stack:
                    while stack and stack[-1] != name:
                        stack.pop()
                    stack.pop()
                continue
            if first:
                roots_seen[name] += 1
                first = False
            tag_count[name] += 1
            seen.add(name)
            parent = stack[-1] if stack else '#raiz'
            children[parent][name] += 1
            for am in ATTR_RE.finditer(rest):
                an = am.group(1).lower()
                av = am.group(3) if am.group(3) is not None else (am.group(4) if am.group(4) is not None else am.group(5))
                c = attrs[name][an]
                if len(c) < 200 or av in c:
                    c[av[:40]] += 1
            stack.append(name)
        for t in seen:
            tag_files[t] += 1
    # etiquetas vacías: abiertas pero nunca cerradas
    result = {
        'ficheros': nfiles,
        'raices': dict(roots_seen),
        'etiquetas': {
            t: {
                'apariciones': tag_count[t],
                'cierres': close_count[t],
                'ficheros': tag_files[t],
                'atributos': {a: {'total': sum(v.values()), 'ejemplos': [k for k, _ in v.most_common(5)]}
                              for a, v in sorted(attrs[t].items())},
                'hijos': dict(children[t].most_common()),
            } for t in sorted(tag_count)
        },
    }
    if out_json:
        with open(out_json, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
    print(f'ficheros: {nfiles}  raíces: {dict(roots_seen)}')
    print(f'{"etiqueta":24} {"apar.":>8} {"cierres":>8} {"fich.":>6}  atributos')
    for t in sorted(tag_count, key=lambda x: -tag_count[x]):
        at = ','.join(sorted(attrs[t]))
        print(f'{t:24} {tag_count[t]:8} {close_count[t]:8} {tag_files[t]:6}  {at}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
