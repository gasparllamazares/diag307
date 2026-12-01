"""Resumen por carpeta (nº ficheros, tamaño, extensiones, firmas, entropía) para el triaje de Diagbox.
Uso: python3 -I tools/diagbox_dirsummary.py <raíz> <profundidad> [excluir...]
Solo lectura."""
import os, sys, math, collections

def entropy(b):
    if not b: return 0.0
    c = collections.Counter(b); n = len(b)
    return -sum(v/n*math.log2(v/n) for v in c.values())

root, depth = sys.argv[1], int(sys.argv[2])
excl = [os.path.join(root, e) for e in sys.argv[3:]]
groups = collections.defaultdict(lambda: {'n':0,'size':0,'ext':collections.Counter(),'magic':collections.Counter(),'ent':[]})
for dp, dn, fn in os.walk(root):
    if any(dp == e or dp.startswith(e + os.sep) for e in excl):
        dn[:] = []; continue
    rel = os.path.relpath(dp, root)
    parts = [] if rel == '.' else rel.split(os.sep)
    key = '/'.join(parts[:depth]) or '.'
    g = groups[key]
    for f in fn:
        p = os.path.join(dp, f)
        try:
            st = os.lstat(p)
        except OSError: continue
        g['n'] += 1; g['size'] += st.st_size
        ext = os.path.splitext(f)[1].lower() or '(sin)'
        g['ext'][ext] += 1
        if g['n'] <= 400 or g['n'] % 50 == 0:
            with open(p, 'rb') as fh: b = fh.read(4096)
            g['magic'][b[:6].hex(' ')] += 1
            g['ent'].append(entropy(b))
for k in sorted(groups):
    g = groups[k]
    ent = sum(g['ent'])/len(g['ent']) if g['ent'] else 0
    print(f"{k}\t{g['n']}\t{g['size']/1048576:.1f} MiB\tent={ent:.1f}\text={dict(g['ext'].most_common(5))}\tmagic={[m for m,_ in g['magic'].most_common(3)]}")
