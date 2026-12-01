#!/usr/bin/env python3
"""Genera docs/00-inventario/triage_pp2000.csv (ruta,nivel,notas) para los componentes
pp2000, lexia, app-common, bde y firebird de binarios.csv.

Entrada adicional: TSV de tools/pp2000_gpc_ecus.py sobre APP/OUTILREP/EXE/COM/DATA/GPC_PP2000.FDB
(vehículos "307" = 307 VAN y "T5_CAN" = 307 CAN).
Uso: python3 -I pp2000_triage.py BINARIOS.csv GPC_ECUS.tsv SALIDA.csv
"""
import csv, os, re, sys, collections

A = {  # motor PP2000 en el camino
    'wincad.exe': 'ejecutable principal de PP2000 (lo lanza Diagbox con shtNoVehicule/ppsVehArchi/shtLangue)',
    'commveh.dll': 'capa vehículo: carga com\\CAL<n>.dll, intérprete TEP (ObjetTep), tablas LID y decodificación de averías PSA2/PSA2000',
    'commcal.dll': 'intérprete DSD (DSD.FDB: servicios/tramas/parámetros) y enrutado a \\AWRoot\\drv\\gestcomm.dll',
    'fnccom.dll': 'comandos de comunicación por familia/calculador y análisis de tramas (AnalyseurTrame, CmdCom*)',
    'fncgpc.dll': 'lector de GPC_PP2000.FDB: familias, IEA, textos de código de avería, filtrado de averías',
    'fncmpm.dll': 'motor de medidas de parámetros (pantallas MPM, BdParam/BdScreen/BdValDisc)',
    'sm32.dll': 'lector de diccionarios THESAUxx.DBZ (GetDicoPhrase) y expansión de frases',
}
B = {
    'actdial.dll': 'IHM de procedimientos y telecodificación (CDlgTele, CTeleCtrl) importada por los CAL',
    'bddmotr.dll': 'acceso a BASEMOTR/PP2000V1 (vehículo, familias, JDD, compatibilidad de lectura de averías)',
    'bd_fbd.dll': 'acceso a BASEMOTR.FDB (BD_Fbd.ini)',
    'actbd48f.dll': 'envoltorio Firebird (CDataBase/CTable) usado por COMMVEH, FNC* y WINCAD',
    'actbd32fb.dll': 'envoltorio Firebird usado por CommCAL.dll (DSD.FDB)',
    'actbd32ifb.dll': 'envoltorio Firebird (variante) sobre actbd32fb',
    'servpsa.dll': 'telecodificación por base (TelecodageBD, CTelecodagePsa/Edav, CalculatorDefinition)',
    'decode32.dll': 'descifrado de ficheros TEP (LigneTep: Dicortep/*.COD, MDTEP/*.s); sin confirmar si aplica al 307',
    'jdd.dll': 'creación de JDD; importada por los CAL de BSI del 307 (224, 413, 758)',
}
C_NOTES = [
    (r'^(cw32\d+|owl2?52f|bds52f|bids45f?|bids47|bc45\drtl|bwcc|sswin)\.dll$', 'runtime Borland C++/OWL'),
    (r'^(msvcp60|msvcrt|msvcirt)\.dll$', 'runtime MSVC'),
    (r'^(libeay32|ssleay32|zlib1?|xerces-c_2_7|libxml2|libxslt|libexslt|iconv)\.(dll|exe)$', 'biblioteca de terceros'),
    (r'^(xmlcatalog|xmllint|xsltproc|minigzip)\.exe$', 'utilidad libxml/zlib'),
    (r'^(accost32|accost48|keymgt|keymgt48)\.dll$', 'licencias/registro Diagbox'),
    (r'^(client|serveur|stcapi|stcapiid|stcapi_v8|scom|sconfig|slog|stools|see32|srvdist|rascon|ppupload|smapi32|mapi32|teleserv)\.dll$', 'red, servidor PSA, correo o actualizaciones'),
    (r'^certmgr\.exe$', 'gestor de certificados'),
    (r'^(distance)\.dll$', 'telecarga/telecodificación remota y asistencia (servidor PSA)'),
    (r'^(ulpconv|ulpco48)\.dll$', 'conversión de ficheros ULP/S19 para flasheo (fuera de alcance)'),
    (r'^(sa_48|x225_sa|x250_sa)\.dll$', 'nombre de protocolo para variantes Fiat (X250/X225); no 307'),
    (r'^(rttool32|rttool48|rtjdd)\.dll$', 'herramientas RT/telecarga I3_I4 (no 307)'),
    (r'^(html32|html48)\.dll$', 'visor HTML de ayuda'),
    (r'^(oldial|ihmbase|ihmdial|ihmfa|ihmmotor|ihmmoto2|toolsbox|toolbx48|file32|tools|solution)\.dll$', 'IHM/ventanas y utilidades'),
    (r'^(stream32|deflog48|mpmlog48|mpmxmllogger|xmltrace|xmldeflogger|xmljddlogger|tracemgt|spylexia)\.dll$', 'trazas y registro'),
    (r'^(fncxml48|fncxml_vc60|xml2txt|xml2txt48|xmljdd48|xmljddlibu_vc60|xmldefaultslibu_vc60|greenliblibu_vc60|ltxmllib5u_vc60|xmlparser)\.dll$', 'informes/trazas XML'),
    (r'^(gestcd|gestcd48)\.dll$', 'letra de unidad del CD (ActiaGetCDDriveLetter)'),
    (r'^(irmid32|irmid48)\.dll$', 'enlace serie con herramienta antigua (IrMid)'),
    (r'^(cr_pvn)\.dll$', 'informe PVN'),
    (r'^(vcmpcb32)\.dll$', 'utilidad Borland'),
    (r'^spl_pc\.exe$', 'spooler de impresión'),
    (r'^(dicosys|dbzmap|diczcl32|diczcl48)\.dll$', 'diccionarios Lexia/XML (DBZ/ZCL)'),
    (r'^fbclient\.dll$', 'cliente Firebird (runtime; las bases se leen fuera de línea)'),
    (r'^fbembed\.dll$', 'Firebird embebido (runtime)'),
]

def main():
    bins, gpc, out = sys.argv[1:4]
    cal307 = collections.defaultdict(set)
    for r in csv.DictReader(open(gpc), delimiter='\t'):
        if r['vehiculo'] in ('307', 'T5_CAN'):
            v = '307 VAN' if r['vehiculo'] == '307' else '307 CAN'
            cal307[int(r['ecutyid'])].add((v, r['famtype'], r['ecuname'] or r['equ']))
    rows = [x for x in csv.DictReader(open(bins)) if x['componente'] in ('pp2000', 'lexia', 'app-common', 'bde', 'firebird')]
    pp_hash = {x['sha256']: x['ruta'] for x in rows if x['componente'] == 'pp2000'}
    res = []
    for x in rows:
        ruta = x['ruta']; comp = x['componente']; base = os.path.basename(ruta).lower()
        m = re.fullmatch(r'cal(\d+)\.dll', base)
        if comp == 'pp2000' and m and '/EXE/COM/' in ruta:
            n = int(m.group(1))
            if n in cal307:
                info = sorted(cal307[n])
                fams = {f for _, f, _ in info}
                vs = '/'.join(sorted({v for v, _, _ in info}))
                desc = '; '.join(sorted({'%s %s' % (f, e) for _, f, e in info}))[:120]
                if all(f.startswith('TELE_') for f in fams):
                    res.append((ruta, 'C', 'CAL de telecarga/flasheo del %s (%s); fuera de alcance' % (vs, desc)))
                else:
                    res.append((ruta, 'B', 'módulo CAL (ECUTYID %d) del %s: %s' % (n, vs, desc)))
            else:
                res.append((ruta, 'C', 'módulo CAL no asociado a 307/T5_CAN en GPC_PP2000.FDB'))
            continue
        if comp == 'lexia':
            if m:
                res.append((ruta, 'C', 'módulo CAL de Lexia (Citroën); el 307 usa APP/OUTILREP/EXE/COM'))
                continue
            twin = pp_hash.get(x['sha256'])
            if base == 'winlex.exe':
                note = 'ejecutable principal de Lexia (Citroën), homólogo de WINCAD.EXE'
            elif base == 'usbdrv.dll':
                note = 'driver USB propio de Lexia (Ouvrir/Lire/Ecrire); no lo usa PP2000; mirar en fase 3'
            elif twin:
                note = 'idéntico a %s (Lexia/Citroën)' % twin
            elif base in A or base in B:
                note = 'versión Lexia de %s (Citroën); el 307 usa la de OUTILREP' % base
            else:
                note = next((n for p, n in C_NOTES if re.match(p, base)), 'componente de Lexia (Citroën)') + ' (Lexia)'
            res.append((ruta, 'C', note))
            continue
        if comp == 'firebird':
            res.append((ruta, 'C', 'servidor/herramientas Firebird 2.0 (runtime; las .FDB se leen sin él)'))
            continue
        if comp in ('app-common', 'bde'):
            note = next((n for p, n in C_NOTES if re.match(p, base)), 'componente común/BDE')
            res.append((ruta, 'C', note))
            continue
        # pp2000 motor y soporte
        if '/EXE/Xml/' in ruta:
            note = next((n for p, n in C_NOTES if re.match(p, base)), 'soporte XML/informes')
            res.append((ruta, 'C', note + ' (EXE/Xml)'))
        elif base in A and '/EXE/Xml/' not in ruta:
            res.append((ruta, 'A', A[base]))
        elif base in B:
            res.append((ruta, 'B', B[base]))
        elif base == 'actbd32fbvc.dll':
            res.append((ruta, 'C', 'envoltorio Firebird MSVC usado por RtTool32 (no 307)'))
        else:
            note = next((n for p, n in C_NOTES if re.match(p, base)), None)
            if note is None:
                note = 'sin clasificar: revisar'
            res.append((ruta, 'C', note))
    with open(out, 'w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['ruta', 'nivel', 'notas'])
        for r in res:
            w.writerow(r)
    c = collections.Counter(r[1] for r in res)
    print(len(res), dict(c))
    for r in res:
        if 'revisar' in r[2]:
            print('REVISAR', r[0])

if __name__ == '__main__':
    main()
