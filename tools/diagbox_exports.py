"""Extrae exportaciones e importaciones (DLL) de un conjunto de PE usando `objdump -p`.
Uso: python3 -I tools/diagbox_exports.py <salida.tsv> <pe> [<pe>...]
Salida TSV: fichero, n_exports, exports (|), dlls importadas (|). Solo lectura."""
import subprocess, sys, re

def info(path):
    out = subprocess.run(['objdump', '-p', path], capture_output=True, text=True, errors='replace').stdout
    exps, dlls, in_names = [], [], False
    for line in out.splitlines():
        if line.startswith('[Ordinal/Name Pointer] Table'):
            in_names = True; continue
        if in_names:
            m = re.match(r'\s*\[\s*\d+\]\s+(\S+)', line)
            if m: exps.append(m.group(1)); continue
            if line.strip() == '' : in_names = False
        m = re.match(r'\s*DLL Name:\s*(\S+)', line)
        if m: dlls.append(m.group(1))
    return exps, dlls

with open(sys.argv[1], 'w') as o:
    for p in sys.argv[2:]:
        e, d = info(p)
        o.write(f"{p}\t{len(e)}\t{'|'.join(e)}\t{'|'.join(d)}\n")
