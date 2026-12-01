"""Genera docs/00-inventario/triage_diagbox.csv (ruta,nivel,notas) para los componentes
diagbox, diagbox-datos y ddc de binarios.csv, con reglas por familia.
Entradas: binarios.csv y un fichero con las líneas '<GRUPO>_<ECU>_<NNN>_<VEH>.xml' de GPC.FDB
(generado con tools/diagbox_fdb_strings.py, tabla 169) para saber qué CalNNN.dll usa el T6 (307 CAN).
Uso: python3 -I tools/diagbox_triage.py <binarios.csv> <gpc_rows.tsv> <salida.csv>"""
import csv, re, sys

bin_csv, gpc_rows, out_csv = sys.argv[1:4]

# --- Mapa CalNNN -> lista de (vehículo, ECU) a partir de la tabla 169 de GPC.FDB
cal_veh = {}
for line in open(gpc_rows, encoding='latin-1'):
    if not line.startswith('169\t'):
        continue
    for m in re.finditer(r'([A-Za-z0-9_]+)_0*(\d{1,3})_([A-Za-z0-9]+)\.xml', line):
        cal_veh.setdefault(int(m.group(2)), set()).add((m.group(3), m.group(1)))

def cal_rule(n):
    vs = cal_veh.get(n)
    if not vs:
        return 'B', 'módulo de centralita no referenciado por nombre en GPC.FDB; sin confirmar'
    t6 = sorted(e for v, e in vs if v == 'T6')
    if t6:
        return 'A', 'módulo de centralita usado por el 307 CAN (T6): ' + '/'.join(t6)
    if n in (2, 3):
        return 'B', 'BSI genérico (%s); posible uso en la detección del vehículo; sin confirmar' % ('K-line' if n == 2 else 'CAN')
    vehs = sorted({v for v, e in vs})
    return 'C', 'módulo de centralita solo de otros vehículos (%s)' % ','.join(vehs[:6]) + ('…' if len(vehs) > 6 else '')

exact = {
    # raíz y lanzador
    'AWRoot/TurboDiag.bak.exe': ('C', 'herramienta de licencia de terceros (TurboDiag HWIDTool, .NET); no se analiza'),
    'AWRoot/bin/launcher/LctPOLUX.exe': ('B', 'lanzador de Diagbox: lee ap.ini, arranca Firebird/AWRSrv/MCComm y AWFInterpreter; no lanza PP2000'),
    'AWRoot/bin/launcher/DicoUpdater.dll': ('C', 'actualización de diccionarios'),
    # MCC (servidor de comunicación)
    'AWRoot/bin/common/mcc/MCComm.exe': ('A', 'servidor de comunicación MCC: recibe llamadas a funciones de centralita y usa CommVEH32'),
    'AWRoot/bin/common/mcc/FncCom_vc80.dll': ('A', 'funciones de comunicación del MCC (sesión, ejecución de funciones Cal)'),
    'AWRoot/bin/common/mcc/FncMPM_vc80.dll': ('A', 'lectura de parámetros/medidas (MPM) del MCC'),
    'AWRoot/bin/common/mcc/DTCProcessor_vc80.dll': ('A', 'procesado de averías (DTC) en el MCC'),
    'AWRoot/bin/common/mcc/DTC32_vc80.dll': ('A', 'decodificación de averías'),
    'AWRoot/bin/common/mcc/DTCDataLibU_vc80.dll': ('A', 'modelo de datos de averías (XML)'),
    'AWRoot/bin/common/mcc/ATProcessor_vc80.dll': ('A', 'secuencias de pruebas de actuadores (TAM)'),
    'AWRoot/bin/common/mcc/AWECUFrames_vc80.dll': ('B', 'traza de tramas de centralita (TraceDLLName en COMMVEH.INI)'),
    'AWRoot/bin/common/mcc/ECUCommTrace_vc80.dll': ('B', 'traza de comunicación con centralitas'),
    'AWRoot/bin/common/mcc/MCCTraceLib_vc80.dll': ('B', 'traza del MCC'),
    'AWRoot/bin/common/mcc/AWFIClient.dll': ('B', 'IPC intérprete<->MCC (puerto 55300); fontanería del camino'),
    'AWRoot/bin/common/mcc/GUI_DescrLibU_vc80.dll': ('B', 'descripción de pantallas de diagnóstico (modelo XML)'),
    'AWRoot/bin/common/mcc/MMIClient.dll': ('B', 'cliente MMI del MCC (pantallas)'),
    'AWRoot/bin/common/mcc/ListenerClientInterface.dll': ('B', 'notificaciones del MCC a clientes'),
    'AWRoot/bin/common/mcc/Stream_vc80.dll': ('B', 'utilidad de flujos usada por FncCom; sin confirmar'),
    'AWRoot/bin/common/mcc/AWMMIStub_vc80.dll': ('C', 'puente MMI/WebSocket hacia la UI'),
    'AWRoot/bin/common/mcc/AWRCli.dll': ('B', 'cliente del contexto compartido (sesión)'),
    # common
    'AWRoot/bin/common/CommVEH32.dll': ('A', 'capa de comunicación con el vehículo: carga CalNNN.dll y CommCAL'),
    'AWRoot/bin/common/CommCAL.dll': ('A', 'capa entre CommVEH32 y los drivers de AWRoot/drv (GestComm/PCMToJ2534)'),
    'AWRoot/bin/common/MCCClientInterface.dll': ('A', 'API cliente del MCC (_COM_CalcOpen/_COM_CalcExecFunc)'),
    'AWRoot/bin/common/EcuVariantReco.dll': ('A', 'reconocimiento de variante de centralita (UseRecoDLL=1)'),
    'AWRoot/bin/common/ECUActuatorCommunicationLib_vc80.dll': ('A', 'modelo de datos de pruebas de actuadores'),
    'AWRoot/bin/common/ECUDataWriteContextLib_vc80.dll': ('A', 'modelo de datos de escritura/telecodificación'),
    'AWRoot/bin/common/ECUDataWriteContextLibU_vc80.dll': ('A', 'modelo de datos de escritura/telecodificación (Unicode)'),
    'AWRoot/bin/common/DTCDataLib_vc80.dll': ('A', 'modelo de datos de averías (XML)'),
    'AWRoot/bin/common/DBInterface.dll': ('B', 'acceso SQL a Firebird usado por PortailPSA/GuiPSA/Xpert (PORTAL.FDB)'),
    'AWRoot/bin/common/actbd32fb.dll': ('B', 'envoltorio de acceso a Firebird (GPC/DSD.FDB)'),
    'AWRoot/bin/common/actbd32fbvc.dll': ('B', 'envoltorio de acceso a Firebird usado por CommVEH32/CommCAL'),
    'AWRoot/bin/common/actbd32fbvcc.dll': ('B', 'envoltorio de acceso a Firebird (variante); sin confirmar'),
    'AWRoot/bin/common/SharedContextLib_vc80.dll': ('B', 'contexto compartido de sesión'),
    'AWRoot/bin/common/SharedContextLibU_vc80.dll': ('B', 'contexto compartido de sesión (Unicode)'),
    'AWRoot/bin/common/AWRCli.dll': ('B', 'cliente del contexto compartido (sesión)'),
    'AWRoot/bin/common/DicoSys.dll': ('B', 'diccionarios .DU8 (textos de etiquetas @P)'),
    'AWRoot/bin/common/DicoInterface.dll': ('B', 'interfaz de diccionarios .DU8'),
    'AWRoot/bin/common/SM32.dll': ('B', 'carga de diccionarios (PATH_SM en ap.ini)'),
    'AWRoot/bin/common/DicoSys.dll.BAK': ('C', 'copia de seguridad antigua de DicoSys'),
    'AWRoot/bin/common/UTF8Converter.dll': ('C', 'conversión de texto'),
    'AWRoot/bin/common/InfoPDS.dll': ('C', 'perfil/derechos del puesto (licencia)'),
    'AWRoot/bin/common/InfoPdsLibU_vc80.dll': ('C', 'modelo XML de perfil del puesto (licencia)'),
    'AWRoot/bin/common/DataCrypt_vc80.dll': ('B', 'cifrado XML-Enc AES-256 de trazas y config; clave necesaria para leer trazas'),
    'AWRoot/bin/common/DDCSInterface.dll': ('C', 'interfaz con servicios DDC'),
    'AWRoot/bin/common/DDCServices.dll': ('C', 'servicios DDC (red, PSA)'),
    'AWRoot/bin/common/DBXFormattingAPI.dll': ('B', 'API de formateo (FunctionCall/GetFunctionIDList); sin confirmar'),
    'AWRoot/bin/common/FileManager.dll': ('C', 'gestión de actualizaciones (UPDATE_EVOL)'),
    'AWRoot/bin/common/log4comm.dll': ('B', 'registro de la capa de comunicación'),
    'AWRoot/bin/common/SimVehicle.dll': ('B', 'simulador de tramas por PassThru J2534 (CAN/LIN/KWP); sin confirmar'),
    'AWRoot/bin/common/SoapClientPpo.dll': ('C', 'cliente SOAP PPO (servicios PSA)'),
    'AWRoot/bin/common/SoapServerPPO.dll': ('C', 'servidor SOAP PPO (servicios PSA)'),
    'AWRoot/bin/common/TelediagServer.dll': ('C', 'telediagnóstico remoto'),
    'AWRoot/bin/common/TelediagServicesClient.dll': ('C', 'telediagnóstico remoto'),
    'AWRoot/bin/common/UlpConv.dll': ('C', 'conversión de ficheros ULP de flasheo (fuera de alcance)'),
    'AWRoot/bin/common/VCIManager_vc80.dll': ('B', 'detección y gestión de VCI (lista, apertura, emparejado)'),
    'AWRoot/bin/common/AWMMIStub_vc80.dll': ('C', 'puente MMI/WebSocket hacia la UI'),
    'AWRoot/bin/common/rcmd/AWRCmd.exe': ('B', 'control del servidor de contexto (-ping/-stop)'),
    'AWRoot/bin/common/rsvr/AWRSrv.exe': ('B', 'servidor del contexto compartido de sesión'),
    'AWRoot/bin/common/rsvr/AWRXMLBackEndU_vc80.dll': ('B', 'almacenamiento XML del contexto compartido'),
    # lib
    'AWRoot/bin/lib/ScriptDecode.dll': ('B', 'scripts de flasheo (FBL) con LevelOneKeyArith; flasheo fuera de alcance; sin confirmar'),
    'AWRoot/bin/lib/vin2pin.dll': ('C', 'cálculo de PIN desde VIN (inmovilizador, fuera de alcance)'),
    'AWRoot/bin/lib/stcapi_v9.dll': ('C', 'STCAPI: pedidos/descargas en línea de calibraciones (flasheo)'),
    'AWRoot/bin/lib/firebird250/fbclient.dll': ('C', 'cliente Firebird 2.5 (runtime; necesario para leer .FDB)'),
    # usr
    'AWRoot/usr/PartialTrace/PartialTrace.exe': ('B', 'gestión y copia de trazas (dtwr/trace -> \\oud\\traceActia)'),
    'AWRoot/usr/ctxviewer/SharedContextTreeView.exe': ('B', 'visor del contexto compartido; útil para depurar en la VM'),
    'AWRoot/usr/KillerMMI/KillerMMI.exe': ('C', 'cierre de la UI'),
    'AWRoot/usr/SPS/SPSCmd.exe': ('C', 'utilidad de servicio del sistema'),
    'AWRoot/usr/SecureFolder/SecureFolder.exe': ('C', 'bloqueo de carpetas (licencia/integridad)'),
    'AWRoot/usr/wkhtmltox/wkhtmltopdf.exe': ('C', 'informes HTML a PDF'),
    'AWRoot/usr/DbxDownloader/DbxDownloader.exe': ('C', 'descarga de actualizaciones'),
    # dtrd/comm (no Cal)
    'AWRoot/dtrd/comm/DLL_PGP.dll': ('A', 'núcleo de descripción de centralitas (PGP/MDD ODX) usado por todas las CalNNN.dll'),
    'AWRoot/dtrd/comm/ConvertGenericLib_vc80.dll': ('A', 'conversión bruto<->físico de parámetros (fórmulas)'),
    'AWRoot/dtrd/comm/xerces-c_2_8_PGP.dll': ('C', 'runtime Xerces-C 2.8'),
    'AWRoot/dtrd/comm/EPD_vc80.dll': ('B', 'códigos para pruebas EPD de inyección; sin confirmar'),
    'AWRoot/dtrd/comm/Walt_vc80.dll': ('C', 'códigos para motores DV6C/DV6D/Euro6 (no 307)'),
    # ddc
    'APP/ddc/bin/DdcECUReader.exe': ('B', 'lee datos de centralitas vía MCC para subirlos a PSA; ejemplo de cliente MCC'),
    'APP/ddc/bin/DDCMccWSClientu.dll': ('B', 'cliente del servicio web del MCC; documenta su API'),
    'APP/ddc/bin/DDCReppsPlugin.dll': ('C', 'lee versiones de PP2000/Lexia (Applic.ini) para informes'),
    'APP/ddc/bin/psaLance.exe': ('C', 'activa/desactiva el contexto DDC al arrancar/cerrar Diagbox (-start/-stop)'),
    'APP/ddc/bin/psaSign.exe': ('C', 'firma/enrolamiento (.NET)'),
    'APP/ddc/bin/psaSignApp.exe': ('C', 'firma/enrolamiento (.NET)'),
}

def rule(path):
    if path in exact:
        return exact[path]
    m = re.match(r'AWRoot/dtrd/comm/Cal(\d+)\.dll$', path)
    if m:
        return cal_rule(int(m.group(1)))
    if '/bin/guimmi/browser/' in path:
        return 'C', 'Firefox Portable ESR 52 (navegador de la GUI HTML5)'
    if path.startswith('AWRoot/bin/launcher/'):
        return 'C', 'runtime Qt5/ICU/MinGW del lanzador'
    if path.startswith('AWRoot/bin/lib/firebird250/'):
        return 'C', 'runtime Firebird 2.5'
    if path.startswith('AWRoot/bin/lib/'):
        return 'C', 'biblioteca de terceros o de soporte (XML, ICU, OpenSSL, Poco, log4cxx, compresión)'
    if path.startswith('AWRoot/usr/ctxviewer/'):
        return 'C', 'copia de biblioteca para el visor de contexto'
    if path.startswith('AWRoot/usr/DbxDownloader/'):
        return 'C', 'biblioteca del descargador de actualizaciones'
    if path.startswith('APP/ddc/opt/apache/'):
        return 'C', 'Apache del portal web local DDC'
    if path.startswith('APP/ddc/opt/php/'):
        return 'C', 'PHP del portal web local DDC'
    if path.startswith('APP/ddc/opt/'):
        return 'C', 'utilidad de red de terceros'
    if path.startswith('APP/ddc/bin/'):
        low = path.lower()
        if any(k in low for k in ('email', 'sendemail')):
            return 'C', 'envío de informes por correo a PSA'
        if any(k in low for k in ('singlesignon', 'enroll', 'sign')):
            return 'C', 'autenticación/enrolamiento PSA'
        if any(k in low for k in ('updater', 'install', 'refresh', 'portfolio', 'cleaner', 'firewall', 'wifi', 'recwifi', 'agent', 'start', 'repps', 'svpps', 'divd')):
            return 'C', 'servicio DDC: actualización, agente, conectividad o informes'
        if any(k in low for k in ('curl', 'libcurl', 'ssh', 'eay', 'ssleay', 'crypto', 'xerces', 'xalan', 'iconv', 'zlib', 'sqlite', 'stdsoap', 'certmgr', 'nircmd', 'xmlgui')):
            return 'C', 'biblioteca o utilidad de terceros'
        return 'C', 'plugin/fundación del subsistema DDC (servicios PSA, informes, GUI)'
    return 'B', 'sin confirmar'

rows = [r for r in csv.DictReader(open(bin_csv, encoding='utf-8')) if r['componente'] in ('diagbox', 'diagbox-datos', 'ddc')]
with open(out_csv, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f, lineterminator='\n')
    w.writerow(['ruta', 'nivel', 'notas'])
    for r in rows:
        lvl, note = rule(r['ruta'])
        w.writerow([r['ruta'], lvl, note])
print(len(rows), 'filas')
