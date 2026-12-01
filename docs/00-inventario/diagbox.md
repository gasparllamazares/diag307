# Diagbox 9.91 (AWRoot) y DDC: inventario y triaje (fase 0)

Alcance: `re_work/fs/AWRoot/` salvo `bin/fi`, `drv` y `extra/Drivers` (los cubre el inventario de drivers/USB), más `re_work/fs/APP/ddc` y los accesos directos de `Users/DIAG/Desktop`. Análisis **estático**; nada se ha ejecutado. Las rutas de evidencia son relativas a `re_work/fs/`.

Triaje por binario: [`triage_diagbox.csv`](triage_diagbox.csv) (1225 filas: componentes `diagbox`, `diagbox-datos` y `ddc`).

Scripts nuevos (todos de solo lectura, `python3 -I`):

| Script | Qué hace |
|---|---|
| `tools/diagbox_lnk.py` | Analiza accesos directos `.lnk` (destino, argumentos, directorio de trabajo) |
| `tools/diagbox_dirsummary.py` | Resumen por carpeta: nº de ficheros, tamaño, extensiones, firmas y entropía |
| `tools/diagbox_exports.py` | Exportaciones e importaciones de PE con `objdump -p` |
| `tools/diagbox_du8.py` | Lector de diccionarios `.DU8` (resuelve etiquetas `@P<n>-<DICO>`) |
| `tools/diagbox_fdb_strings.py` | Volcado heurístico de registros de bases Firebird (`.FDB`) sin servidor |
| `tools/diagbox_triage.py` | Genera `triage_diagbox.csv` con reglas por familia |

---

## 1. Resumen

- **Cadena de arranque:** `Diagbox 9.91.lnk` → `AWRoot/bin/launcher/LctPOLUX.exe` (sin argumentos) → servicios previos (AWRSrv, MCComm, PartialTrace, etc.) → `AWRoot/bin/fi/AWFInterpreter_vc80.exe` (intérprete de árboles `.s`) → GUI HTML5 en Firefox Portable 52 (`http://127.0.0.1:62010/accueil`).
- **PP2000 no lo lanza el lanzador**, sino el intérprete: el árbol `dtrd/tree/script_choiceappli.s` ejecuta la etiqueta `DynaLaunchApp/LaunchPSAData` del bundle `fr.actia.AWF.tags.PortailPSA_vc80.dll`, que hace `CreateProcessW` sobre `\APP\OUTILREP\EXE\Wincad.exe` con **un único argumento entre comillas** `"shtLangue=…, shtNoVehicule=…, ppsVehArchi=…, shtNoVin=…, ppsSil=…, ppsMot=…, ppsNch=…, ppsDAM=…"`. Qué aplicación corresponde a cada vehículo y qué claves se pasan está en `dtrd/database/PORTAL.FDB`.
- **Hallazgo clave para el 307:** en `PORTAL.FDB` el **307 VAN** (arquitectura `1PT5`/`VAN_PSA`) solo tiene asociado PP2000 (y DIAGTOOL). En cambio, el **307 CAN** (arquitectura `T6`/`1PT5`/`CAN_PSA`) tiene asociados **Diagbox (EXPERT) y PP2000**. Diagbox trae descripciones propias de **49 centralitas del T6**: árboles `dtrd/tree/Vehicle/T6` (900 ficheros), 49 `CalNNN.dll`, telecodificación `dtrd/comm/XMLTLCD/T6_*.xml` (30 ficheros) y filas en `GPC.FDB`/`DSD.FDB`.
- **`dtrd/comm`:** 532 `CalNNN.dll`. Cada una es un **módulo de funciones de una centralita o variante** (`INITDIAG`, `LECTUREZI`, `LECTDEF`, `EFFDEF`, `APPGEN`, `GET_SEED`/`SEND_KEY`, `TELECODAGE_GEN`, etc.). Todas usan `DLL_PGP.dll` y `CommVEH32.dll`, con los datos de `dtrd/comm/data/GPC.FDB` (514 MB) y `DSD.FDB` (404 MB).
- **`dtrd/tree`:** 54 990 scripts `.s` en un SGML de Actia (`IPSA.dtd`), que son los **diagramas de flujo de diagnóstico**: menús por vehículo y centralita, identificación, lectura y borrado de averías, parámetros, actuadores, telecodificación y procedimientos.
- **Trazas:** hay registros de sesiones de 2021, pero **sin comunicación con ninguna centralita**. `traceCOM` solo contiene sondeos de la VCI. Las trazas de ejecución (`traceTool`, `PartialTrace`) están cifradas con XML-Enc AES-256-CBC (**HIPÓTESIS:** la clave está en el código de bin/fi o en `DataCrypt_vc80.dll`).

---

## 2. Accesos directos del usuario

Analizados con `tools/diagbox_lnk.py` (bloques LinkInfo y StringData de MS-SHLLINK). Ninguno lleva argumentos.

| Acceso directo | Destino | Directorio de trabajo | Notas |
|---|---|---|---|
| `Users/DIAG/Desktop/Diagbox 9.91.lnk` | `C:\AWRoot\bin\launcher\LctPOLUX.exe` | `C:\AWRoot\bin\launcher` | Icono `C:\Windows\System32\icons\diagbox.ico`; máquina de origen: la de quien preparó la VM (nombre omitido) |
| `Users/DIAG/Desktop/PSA Interface Checker.lnk` | `C:\APPLIC\LEXIA\MajAppCom\MajAppCom.exe` | `C:\APPLIC\LEXIA\MajAppCom\` | Comprobador y actualizador de la interfaz (componente `applic`). Junto a él hay `fw_Add_ON_BT-lpc2468-FLASH.bin` y `majcom*.rar`. **Riesgo de firmware (regla 8)**: no usar para actualizar |
| `Users/DIAG/Desktop/Gestionnaire de Périphériques.lnk` | `C:\Windows\System32\devmgmt.msc` | `C:\Windows\system32` | Administrador de dispositivos |
| `AWRoot/DiagBox.lnk` | `C:\AWRoot\bin\launcher\LctPOLUX.exe` | `C:\AWRoot\bin\launcher` | Copia del anterior (máquina `sim`) |

**TurboDiag.** `AWRoot/TurboDiag.bak.exe` y `AWRoot/bin/fi/TurboDiag.exe` (.NET, 633 KB; `AssemblyTitle` = "Turbo Diag HWIDTool") son una herramienta de licencia de terceros, ajena a Actia y a PSA. **No se analiza ni se ejecuta** (nivel C).

---

## 3. Cadena de arranque

Evidencia: `AWRoot/bin/launcher/ap.ini`, `AWRoot/dtwr/trace/traceLauncher/TraceLauncher_*.log`, `AWRoot/bin/fi/AWFInterpreter_vc80.ini` y los árboles de `dtrd/tree`.

```mermaid
sequenceDiagram
    participant U as Usuario
    participant L as LctPOLUX.exe (bin/launcher)
    participant S as Servicios previos
    participant FI as AWFInterpreter_vc80.exe (bin/fi)
    participant FF as Firefox Portable 52 (bin/guimmi/browser)
    participant T as Árboles .s (dtrd/tree)
    participant P as PortailPSA_vc80.dll (bin/fi/cache)
    participant MCC as MCComm.exe (bin/common/mcc)
    participant PP as Wincad.exe (APP/OUTILREP/EXE)
    U->>L: Diagbox 9.91.lnk (sin argumentos)
    L->>L: prereq.ini: UnlockSecureFolder.bat; comprueba fbserver/fbguard (APP/firebird); MAJ@
    L->>S: PRE_LCT: ManageSPS.bat, AWRSrv.exe, DdcAppCleaner.exe, AWRCmd.exe -ping 2 200, MCComm.exe, PartialTrace.exe -p / -b
    L->>FI: NOM_EXE=AWFInterpreter_vc80.exe (PATH=/AWRoot/bin/fi/)
    FI->>FF: BrowserPath=..\..\bin\guimmi\browser\FirefoxPortableESR_52_2_0\FirefoxPortable.exe, StartPage=http://127.0.0.1:62010/accueil
    FI->>T: tree_startPortal.s → selección de marca/modelo (PORTAL.FDB)
    T->>P: script_choiceappli.s: SetApplication (OLD_APP?) → MenuApplicationQuery
    alt aplicación antigua (PP2000/Lexia)
        P->>PP: DynaLaunchApp/LaunchPSAData → CreateProcessW("…Wincad.exe \"shtLangue=…, …\"")
    else Diagbox (EXPERT)
        T->>T: tree_loadingpolux.s → Vehicle/T6/… (menús por centralita)
        T->>MCC: ECUComm/ECUFunctionCall (IPC, AwfiPort=55300)
        MCC->>MCC: FncCom → CommVEH32.dll → CalNNN.dll + DLL_PGP.dll + GPC/DSD.FDB → CommCAL.dll → AWRoot/drv (GestComm/PCMToJ2534)
    end
```

Extracto de `AWRoot/dtwr/trace/traceLauncher/TraceLauncher_2021-08-06.log` (última sesión registrada):

```
06.08.21_18.37.02 : ----Managing Pre Lct Apps----
06.08.21_18.37.02 : C:\AWRoot\usr\SPS\ManageSPS.bat \AWRoot\usr\SPS\logSPS.txt
06.08.21_18.37.02 : C:\AWRoot\bin\common\rsvr\AWRSrv.exe
06.08.21_18.37.02 : C:\APP\ddc\bin\DdcAppCleaner.exe
06.08.21_18.37.02 : C:\AWRoot\bin\common\rcmd\AWRCmd.exe -ping 2 200
06.08.21_18.37.04 : C:\AWRoot\bin\common\mcc\MCComm.exe
06.08.21_18.37.04 : C:\AWRoot\usr\PartialTrace\PartialTrace.exe -p
06.08.21_18.37.04 : C:\AWRoot\usr\PartialTrace\PartialTrace.exe -b
06.08.21_18.37.04 : ----Launching final App----
```

Notas:
- `LctPOLUX.exe` (Qt5) **no lanza PP2000**. Solo usa `\APP\OUTILREP\EXE\wincad.exe` y `\APP\LEXIA\EXE\winlex.exe` para saber si están instalados y purgar actualizaciones (`ap.ini`, secciones `[MAJ@_PURGE_PP2000]` y `[MAJ@_PURGE_LEXIA]`; cadenas "PP2000 not installed : Purge PP2000 parts from MAJ@" en `LctPOLUX.exe`).
- La GUI es HTML5 (`bin/guimmi/HTML5/onglets/{accueil,diagnostic,mesures,xpert,traces,documentation}` + jQuery, Kendo UI y Bootstrap; `guimmi.ini` v1.23.2.0). La sirve el bundle `fr.actia.AWF.tags.WebSocketSrv` del intérprete. `bin/guimmi/browser` contiene dos copias de Firefox Portable ESR 52.2.0 (`…_52_2_0` y `….original`; 294 PE).
- El intérprete y sus bundles (`bin/fi`, `bin/fi/cache/fr.actia.AWF.tags.*.dll`) quedan fuera de este inventario. Aquí solo se han leído para seguir la cadena hasta PP2000.

---

## 4. Cómo se invoca PP2000 (y Lexia)

### 4.1 Datos: `dtrd/database/PORTAL.FDB`

Base Firebird (ODS 11). Se ha leído con `tools/diagbox_fdb_strings.py`, que descomprime los registros de las páginas de datos. La correspondencia entre id de relación y tabla sale del orden de `RDB$RELATIONS` (MAKE=128 … APPLICATION=134, CONTEXT=135, ARCHITECTURE=136, APP_CTX=137, ARC_APP=138). Los datos la confirman, pero sigue siendo **HIPÓTESIS** hasta abrir la base con Firebird.

Tabla **APPLICATION** (relación 134):

| APPID | Código | Etiqueta | Ejecutable | Directorio |
|---:|---|---|---|---|
| 1 | EXPERT | @P12-POLUXVEH "Expert" | *(interno: Diagbox)* | |
| 2 | LEXIA | @P15 "Diagnostic and repair" | `\APP\LEXIA\EXE\winlex.exe` | `\APP\LEXIA\EXE` |
| 3 | SCANTOOL | @P21 "Scantool" | `\APP\LEXIA\EXE\winlex.exe` | `\APP\LEXIA\EXE` |
| 4 | PP2000 | @P20 "Diagnostic" | `\APP\OUTILREP\EXE\Wincad.exe` | `\APP\OUTILREP\EXE` |
| 5 | DIAGTOOL | @P11 "Diagtool" | `\APP\OUTILREP\EXE\Wincad.exe` | `\APP\OUTILREP\EXE` |

Tabla **ARCHITECTURE** (136) + **ARC_APP** (138) para el 307:

| ARCID | Árbol | Familia | Protocolo | Aplicaciones (ARC_APP) |
|---:|---|---|---|---|
| 129 | *(ninguno)* | 1PT5 | VAN_PSA | PP2000, DIAGTOOL |
| 130 | **T6** | 1PT5 | CAN_PSA | **EXPERT (Diagbox)**, PP2000 |

Modelos (tabla 130): `307_` → "@O307 VAN" (`307_VAN.png`), `307_CAN_` → "@O307 CAN" (`307_CAN.png`), y otra entrada `307`. En total, ARC_APP enlaza 37 arquitecturas con PP2000 (sobre todo las VAN y las anteriores a 2004) y 158 con EXPERT.

Tabla **APP_CTX** (137): claves de línea de órdenes por aplicación. Los valores salen de la tabla CONTEXT (135) del vehículo elegido.

| Contexto (CONTEXT) | Campo | Clave para PP2000 (APPID 4) | Clave para Lexia (APPID 2) |
|---|---|---|---|
| veh | VEHICLENAME | `shtNoVehicule` | `Nom` |
| vin | CODEVIN | `shtNoVin` | `Vin` |
| veha | MODELNAME | `ppsVehArchi` | `Variante` |
| dam | DAM | `ppsDAM` | – |
| lang | LANG | `shtLangue` | `Lang` |
| lcdv | LCDV | – | `LCDV` |
| mot | MOT | `ppsMot` | – |
| nch | FRAME | `ppsNch` | – |
| opr | OPR | – | `OPR` |
| sil | SHAPE | `ppsSil` | – |

### 4.2 Código: `bin/fi/cache/fr.actia.AWF.tags.PortailPSA_vc80.dll`

Decompilado con REA/Ghidra (base 0x10000000; offset de fichero = RVA):

- `FUN_1001d2b0` = `C_Tag_LaunchPSAData::Load` (cadenas de log `.\src\C_Tag_LaunchPSAData.cpp`). Lee los datos comunes (`l_sExe`, `l_sWorkingDirectory`, `l_sAppId`, `l_sArcId`, `l_sVehicle_name`, `l_sVin`, `l_sLcdv_name`, `l_sOPR`, `l_sLanguage`, `l_sDAM`, `l_sShape`, `l_sMotor`, `l_sSpecialNumber`, `l_sModelName`). Después construye los argumentos según la aplicación:
  - **PP2000 con vehículo:** un mapa clave→valor (`shtLangue=` en 0x100ea874, referenciado en 0x1001de8a; `shtNoVehicule=`, `ppsVehArchi=`, `shtNoVin=`, `ppsSil=`, `ppsMot=`, `ppsDAM=`, `ppsNch=`), con cada clave solo si el contexto existe. Se serializa como `"` + `k1=v1, k2=v2, …` + `"`.
  - **Lexia con vehículo:** `MODE=DIAG`, `Lang=`, `LCDV=`, `OPR=`, `Nom=`, `Variante=`, `Vin=`, con el mismo formato.
  - **SCANTOOL** (Lexia sin vehículo): `"MODE=SCAN" "Lang=<idioma>"` (0x1001ebc0).
  - **DIAGTOOL** (PP2000 sin vehículo): `"shtLangue=<idioma>, ppsVehArchi=DIAGTOOL, shtNoVehicule=DIAGTOOL"` (0x1001ed37).
  - Registra `Application`, `Arguments`, `Command Line`, `WorkingDirectory`, `16bits` (OUI/NON) y `Wait` (OUI/NON).
- `FUN_1001c130` = `Process` de la etiqueta. Comprueba el perfil (InfoPDS/WRS) y llama a `CreateProcessW` en **0x1001cb52** (IAT 0x100da28c) con línea de órdenes = `exe + " " + argumentos` y directorio de trabajo. Si la aplicación es de 16 bits, usa `dwCreationFlags` = `CREATE_SEPARATE_WOW_VDM` (0x800, en 0x1001cb20), salvo que exista el fichero `LegacySoftWare.SwitchFile = \APP\COMMON\CommonInfo.ini` (`AWFInterpreter_vc80.ini`, sección `[fr.actia.AWF.tags.PortailPSA]`; este fichero declara `Generation=32BITS`). Con `Wait` activo espera con `WaitForSingleObject(…, INFINITE)` en 0x1001cd41.

Por tanto, para un 307 la orden queda así (**HIPÓTESIS** en el orden de las claves y en los valores exactos; los confirmará el análisis de `Wincad.exe` o un registro de `C_Tag_LaunchPSAData` en la VM):

```
"\APP\OUTILREP\EXE\Wincad.exe" "shtLangue=<fr_FR|es_ES…>, shtNoVehicule=<VEHICLENAME>, ppsVehArchi=<MODELNAME, p. ej. 307_ o 307_CAN_>, shtNoVin=<VIN>, ppsSil=<SHAPE>, ppsMot=<MOT>, ppsNch=<FRAME>, ppsDAM=<DAM>"
   (directorio de trabajo \APP\OUTILREP\EXE)
```

Otras referencias a PP2000 en mi área: `bin/common/COMMVEH.INI` (`CommDBQuickDefName=GPC_QUICKDEF_PP2000.FDB`, fichero ausente), `dtrd/comm/ConfPgp.ini` (`DICO=DIAGBOX`; valores posibles Lexia, PP2000, MultiDiag…), `APP/ddc/config/ppsDtCfg_ReppsPluginEx.xml` (lee `\OUTILREP\Applic.ini` → `VSOFT=800.25`, versión de PP2000 enviada en informes) y `APP/ddc/config/psaAgent/psaAgentDefault.ini` (borra `ddc\temp\ePP2000*`: **HIPÓTESIS**, PP2000 deja trazas temporales ahí).

---

## 5. Mapa de carpetas de AWRoot

Recuento con `tools/diagbox_dirsummary.py`. Entropía media de los primeros 4 KiB.

| Carpeta | Ficheros | Tamaño | Contenido | Formato / firma | Entropía |
|---|---:|---:|---|---|---:|
| `bin/launcher` | 31 | 23 MiB | `LctPOLUX.exe` (Qt5), runtime Qt5/ICU/MinGW (UPX), `ap.ini`, `prereq.ini`, `lctreq.ini`, `Compst/*.bat` (SecureFolder, actualizador DDC, copia de Firefox) | PE32, INI | 5.3 |
| `bin/common` (con `mcc`, `rsvr`, `rcmd`) | 104 | 13 MiB | Capa de comunicación (`CommVEH32`, `CommCAL`, `MCCClientInterface`, `EcuVariantReco`, librerías XML de averías/actuadores/escritura), diccionarios (`DicoSys`, `SM32`), contexto compartido, servicios PSA (SOAP PPO, Telediag, DDC) y `COMMVEH.INI`/`commCAL.ini` | PE32 MSVC 8, INI, XML | 3.2 |
| `bin/common/mcc` | 27 | 5 MiB | `MCComm.exe` (servidor de comunicación) + `FncCom`, `FncMPM`, `DTCProcessor`, `ATProcessor`, trazas (`ECUCommTrace`, `AWECUFrames`) y `MCCOMM.ini` (`AwfiPort=55300`, `NomCBd=GPC.FDB`) | PE32, INI | — |
| `bin/common/rsvr`, `rcmd` | 9 | — | `AWRSrv.exe` (servidor del contexto compartido), `AWRCmd.exe` | PE32, XML | — |
| `bin/guimmi` | 598 | 39 MiB | GUI HTML5 (`HTML5/onglets`, `toolkit`) | HTML/JS/CSS/PNG | 6.0 |
| `bin/guimmi/browser` | 2618 | 563 MiB | Firefox Portable ESR 52.2.0 ×2 | PE32 + datos de Mozilla | — |
| `bin/lib` | 74 | 57 MiB | Terceros (Poco, libxml2/xslt/xmlsec, OpenSSL, ICU 4.4, log4cxx, LtXml, 7z, unrar, zlib, iconv), Firebird 2.5 cliente (`firebird250/`), STCAPI (`stcapi_v9`, `sCom`, `sTools`…), `ScriptDecode.dll`, `vin2pin.dll` | PE32 | 2.7 |
| `dtrd/comm` | 1020 | 986 MiB | 532 `CalNNN.dll`, `DLL_PGP.dll`, `ConvertGenericLib_vc80.dll`, `EPD_vc80.dll`, `Walt_vc80.dll`, `xerces-c_2_8_PGP.dll`, `ConfPgp.ini`, `XMLTLCD/` (471 XML de telecodificación), `data/` (`GPC.FDB`, `DSD.FDB`, `BSI.INI`, `LISTEINI.INI`, `CodesDIAG.xml`, `EURO5_CLL_Type.xml`) | PE32; Firebird ODS 11 (`01 00 39 30`, página 4096); XML (`TPM.xsd`) | 1.0 |
| `dtrd/tree` | 54 990 | 424 MiB | Diagramas de flujo de diagnóstico `.s` (§7) | SGML de texto `<!DOCTYPE Tree SYSTEM "IPSA.dtd">`, CRLF | 5.4 |
| `dtrd/database` | 20 | 61 MiB | 14 bases Firebird de aplicación (§5.1) + `ADEE.xml`, `Made_In.xml`, `xml/` | Firebird ODS 11; XML | 1.5 |
| `dtrd/trans` | 290 | 90 MiB | Diccionarios `.DU8` × 26 idiomas: AWMMI, DBMMI, ENGINE, LAUNCHER, POLUXDATA (3,4 MB/idioma, textos de diagnóstico), POLUXMES, POLUXPORT, POLUXSPV, POLUXVEH, POLUXXPERT, VEHMNT; `Language.ini` | Binario propio, magic `14 23 14 23` (§5.2) | 4.9 |
| `dtrd/asc` | 1036 | 19 MiB | Curvas de referencia de osciloscopio (`.asc`, `.crv`: pares de flotantes en texto) | Texto CSV | 3.4 |
| `dtrd/img` | 421 | 57 MiB | Imágenes de vehículos y logotipos | PNG/JPG/GIF/BMP | 7.5 |
| `dtrd/svg` | 539 | 1.4 MiB | `jpeg/` = iconos de estado por centralita (`AAS_MISSING.jpg`…), `p2jO.xml` (filtro del test global) | JPG, XML | 7.7 |
| `dtrd/template` | 13 | <0.1 MiB | Plantillas de etiquetas `SPPBox_Labels` (ZPL, `^FX`), `infopds.xml` | Texto | 4.9 |
| `dtrd/xml`, `dtrd/xsl` | 18 | 1 MiB | Campañas; XSLT de informes (PVN, DCU, batería, telecodificación, averías CSV/HTML) | XML/XSLT | 5.3 |
| `dtrd/firmware` | 4 | 0.3 MiB | `appli.com` = **firmware de VCI "APPLI_XS_Fuji" V4.4.0** (Actia XS, 17.09.20); `fw_Add_ON_BT-lpc2468-FLASH.bin` (ARM, módulo Bluetooth); `MCB2300-lpc2378-FLASH.rst` | Binario | 4.4 |
| `dtrd/sounds` | 1 | 0.1 MiB | `conti.wav` | RIFF | 7.6 |
| `dtrd/*.ini`, `About.txt` | 5 | — | `DataVersion.ini` (2012.04 b2648), `DataActiaVersion.ini` (2012.06 b1196), `RTVersion.ini` (06.41.03), `campaignversion.ini` (Rev_56), "DIAGBOX v9.91 - FEVRIER 2021" | Texto | — |
| `dtwr/trace` | 348 | 15 MiB | Trazas de sesión (§9) | log4cxx en texto; XML-Enc | 3.0 |
| `dtwr/cfg` | 9 | — | `settings.ini` (`VciCheck=0`), `AOBT_Settings.ini`, `ProfileReferences.ini`, `wifi_parameters.ini`, `saveandrestore.xml`; `config.sys` e `infopds.xml` (cifrados XML-Enc) | INI/XML | 5.2 |
| `dtwr/stcapi` | 6 | — | Configuración, caché y registro de STCAPI (2021-08-06) | XML/texto | 5.3 |
| `dtwr/{CheckUpClim,ECUDataSessions,SpareTrace,tmp,updt/Appli}` | 0 | — | Vacías: no hay sesiones de datos de centralita guardadas | — | — |
| `usr/*` | 51 | 78 MiB | `DbxDownloader` (actualizaciones), `ctxviewer` (`SharedContextTreeView.exe`), `KillerMMI`, `PartialTrace`, `SPS`, `SecureFolder`, `wkhtmltox` (HTML→PDF) | PE32 | 2.5–3.7 |

**Firmware (regla 8).** `dtrd/firmware/appli.com` es el firmware que Diagbox puede cargar en la VCI (cadena "Updating PSA XS firmware from" y etiqueta `C_Tag_DBX_UpdateVCI` en PortailPSA). `dtwr/cfg/settings.ini` tiene `VciCheck=0`. No se debe forzar.

### 5.1 Bases de `dtrd/database` (Firebird)

| Base | Para qué (por cadenas y tablas) | Interés |
|---|---|---|
| `PORTAL.FDB` | Portal de vehículos: marcas, modelos, arquitecturas, aplicaciones y contexto de la línea de órdenes (§4) | **A**: decide Diagbox o PP2000 |
| `REF_FAM_VEH.FDB` | Familias de vehículo y filtros del test global (`Breakdown_research`, `Pvn`, …, incluye T6) | B |
| `BASEMOTR.FDB` | Motores (`GETJAVAFROMJAVACODE`, tipos de motor) | B (identificación) |
| `DLPR.FDB` | Telecodificación de pieza de recambio (función `TLCD_DLPR` de las Cal) | B |
| `TELEXX.FDB` | Telecodificación y telecarga (árboles `TeleXX*`) | B |
| `EOBD.FDB`, `RTODX.FDB` | EOBD genérico; ODX del runtime (sin confirmar) | B |
| `DIAGOBJECT_CONTEXT.FDB`, `FLOWCHART_CONTEXT.FDB` | Contexto de objetos de diagnóstico y de diagramas | B |
| `CAMPAIGN.FDB`, `AC_CHARTS.FDB`, `JDD.FDB`, `MEASURE.FDB`, `MEASURESVEHICULE.FDB` | Campañas, climatización, medidas (osciloscopio/multímetro) | C |

### 5.2 Diccionarios `.DU8` (`dtrd/trans`)

Formato **verificado** con `tools/diagbox_du8.py`: `u32 magic 0x23142314 | u32 tamaño de cabecera (100) | u32 offset de la zona de textos | u32 n` + `u32 offset[n]` en 0x64 + textos UTF-8 concatenados, sin terminador. Una etiqueta `@P<n>-<DICO>` de los árboles es la entrada **n-1**. Ejemplo: en `MENU__T6__BMF__BSI.s`, `@P15579-POLUXDATA` = "lectura defectos" y `@P8454-POLUXDATA` = "mediciones parámetros estándar" (es_ES). `@T…` es texto literal y `@O…` un nombre propio.

### 5.3 Quién usa qué (importaciones e INI)

- `MCComm.exe` importa `FncCom`, `FncMPM`, `DTCProcessor`, `DTC32`, `ATProcessor`, `MCCTraceLib`, `ECUCommTrace`, `AWECUFrames`, `AWFIClient`, `SharedContextLib` y `LtXmlLib5A`. Carga `CommVEH32.dll` por `MCCOMM.ini` (`NomDllCom=commveh32.dll`) y usa `GPC.FDB` (`[CTXFNCX] NomCBd=GPC.FDB`).
- `CommVEH32.dll` importa `actbd32fbvc`, `ECUDataWriteContextLib` y `LtXmlLib5A`. Carga `CommCAL.dll`, `EcuVariantReco.dll`, `VCIManager_vc80.dll` y las funciones `cal%ld.dll` de `..\..\dtrd\comm\` (`COMMVEH.INI [COMMFC] FuncDLLName=cal`). Lee `CodesDIAG.xml`, `COMCDF.xml` y `Bsi.ini`.
- `CommCAL.dll` (`commCAL.ini`): `Path=\AWRoot\drv\`, `[DriverManager] Name=Gestcomm.dll`, `[PCMToJ2534] Name=PCMToJ2534.dll`, `DSDBDName=..\..\..\dtrd\comm\data\DSD.FDB` y servicios de lectura `RDBLID`, `RECUID`, `MODE01`, `MODEA4`, `RDBI`, `SRBLID`. Su lado inferior pertenece al inventario de drivers.
- `CalNNN.dll` importa `COMMVEH32.dll`, `DLL_PGP.dll` y el runtime MSVC 8. `DLL_PGP.dll` importa `COMMVEH32`, `xerces-c_2_8_PGP`, `ECUDataWriteContextLib`, `ECUActuatorCommunicationLib`, `DTCDataLib` y `LtXmlLib5A`, y exporta `init_CommVEH`/`destroy_CommVEH`, `C_Download`, `Cmd_Mess`…
- `DBInterface.dll` (SQL sobre Firebird) lo usan los bundles PortailPSA, GuiPSA, Supervisor, Measure y Xpert (`bin/fi/cache`).
- `MCCClientInterface.dll` exporta la API del cliente MCC: `_COM_CalcOpen[Ex]`, `_COM_CalcExecFunc[Ex]`, `_COM_CalcClose`, `_COM_CloseSession`…; "Calc" significa *calculateur*.

---

## 6. `dtrd/comm`: módulos por centralita

- **Nombres:** `Cal<N>.dll`, con N entre 2 y 999 (532 ficheros). N es el número de descripción de centralita/variante que usa `GPC.FDB`. La tabla 169 de GPC contiene nombres `<GRUPO>_<ECU>_<N>_<VEHÍCULO>.xml`, por ejemplo `INJ_EDC15C2_212_T6.xml` → `Cal212.dll` o `BMF_BSI_216_T6.xml` → `Cal216.dll`. Una misma Cal sirve a varios vehículos (`Cal184` = MM6LP en B5 y T6). 440 números aparecen referenciados; 94 ficheros no se referencian por nombre (Cal8–27, 294–316…) y quedan como B "sin confirmar".
- **Exportaciones** (las 537 tablas con `tools/diagbox_exports.py`): nombres `<FUNCIÓN><ID>`, donde **ID es el identificador global de la función** (**HIPÓTESIS**: el de la tabla FUNC de GPC.FDB). Entre 5 y 125 exportaciones por Cal. Las más comunes, con número de DLL que las tienen: `CHECK_SERVICE162` (532), `INITDIAG<n>` (532), `FINDIAG<n>` (532), `GET_PARAM_TYPE239` (531), `OPEN_COMM214`/`CLOSE_COMM215` (520), `APPGEN61/219` (509), `LECTUREZI<n>` (507), `APPGEN_RAW152` (489), `LECTDEF<n>` (463), `GET_SEED<n>`/`SEND_KEY<n>` (461), `FINDMEMZONE77` (457), `DATAWRITE143` (449), `EFFDEFGLOBAL`, `TA_GEN142/144`, `EFFDEF<n>`, `TRAMEGEN<n>`, `SPEC_TRAME_MESS<n>` (258 variantes), `ECU_DESCRIPTOR125`, `APPGEN_ROUTINE`, `TELECODAGE_GEN127`, `TLCD_DLPR`, `VARCONTEXTE`, `APPGEN_ECURESET64`… Además hay funciones específicas: `CALCULFAP`/`ADDITIF_CALCUL` (FAP), `APPRENTISSAGE`, `CDPM`, `DEVERROUILLAGE`, `MEDAILLON_MOTEUR`, `STOP_START`, etc.
- **Funcionamiento** (cadenas de `Cal10.dll`): las funciones genéricas (`INITDIAG`, `TRAMEGEN`…) consultan la "messagerie" de la centralita en la base y llaman a ganchos específicos (`SPEC_PRE_INITDIAG_MESS`, `SPEC_INITDIAG_MESS`, `SPEC_FINDIAG_MESS`, `SPEC_TRAME_MESS`). `ConfPgp.ini` define `MDD=MDDODX` (modelo de datos ODX), `TRAMEGENSERVICE=RECUID;RDBLID;RDBI;SRBLID;RDBBO;RCDBO;RCDBI` y `CONVERTGENERICLIB=\AWRoot\dtrd\comm\`.
- **Son, por tanto, módulos de comunicación y descripción por centralita.** Los árboles `.s` los llaman por nombre de función (`<ECUFunctionCall name="APPGEN">`, `TELECODAGE_GEN`, `ECU_DESCRIPTOR`, `EFFDEF_ZAPV`, `CODAGE_INJ`…) después de `<OpenECU><ECUId GroupName="INJ" ECU="EDC15C2">`.
- **`data/GPC.FDB`** (514 MB) es la **base de descripción de centralitas** de Diagbox. Tablas, por `RDB$RELATIONS`: ECU, ECUTYPE, PROTOCOL, PLUG, PIN, CONNECTOR, PHYSICALLINK, COMPARAM, MNEMO, FAMILY, VEHICULE, FAULT, DTC, DTCPROPERTY, DTCFILTER, PARAM, PARAMTPM, TPMSCREEN, TAM* (actuadores: TAMSCR, TAMSCN, TAMSTEP, TAMCTRL, TAMSERV, TAMPARAM), TLCHENTRY/TLCDENTRY/TELEENTRY (telecarga/telecodificación), FUNC, FILES, INCLUDE, SCREEN, RECO, COMMAND, ASKIDENT, FLOWCHART_ROLE, DOCUMENTLINK… En la tabla 168 (**HIPÓTESIS**: ECU) están, por ejemplo: `EDC15C2 | P_EDCZ9.equ`, `ME749 | TEVES | CANMESS_STMIN10.EQU`, `BVA_AL4 | Siemens | CANMESS.EQU`, `MM6LP`, `HDI_SID803`, `BSI_B5 | CANMESS2_STMIN10.EQU`, y para telecarga `ISO_14230_3_on_ISO_14230_2` (KWP2000 por K-line) o `ISO_14230_3_on_ISO_15765_2` (KWP2000 por CAN). La tabla 167 (**HIPÓTESIS**: PROTOCOL, la "messagerie") contiene órdenes `<INIT>`, `<FIN_DIAG>`, `<TP>` y referencias a programas de la VCI `.pc`/`C_*.pro`/`P_*.pro` (los mismos nombres que en `AWRoot/drv`).
- **`data/DSD.FDB`** (404 MB), usada por `CommCAL.dll`: descripción de datos (HEXA/ENUM/FLOAT, `DTCSnapShotDIDContent`, `RecordDataIdentifier`, `CP_P3Phys`, `ISO_14230_3_on_ISO_15765_2`, `PASSTHRU_XS_2G`…). Es el modelo ODX/D-PDU de servicios y parámetros.
- **`XMLTLCD/`** (471): pantallas de telecodificación por `<vehículo>_<centralita>.xml` (esquema `TPM.xsd`). Cada una lleva la lectura (`RDBLID` SubService=B4…), la escritura (`WDBLID`…) y los parámetros `CFG_*`. Hay **30 del T6**: AAS, ABS81, ABS8_BOSCH, ADDGO3, ALARME, AUTORADIO, BLVV, BOITIER_TELEMATIQUE, BSI, BVA_AM6, COMBINE, DCM34, DSG, EDC15C2, EDC16C3, EDPC, EDPP, EMF_A, EMF_C, ESP81, ESP8_BOSCH, GEP, HDI_SID803, HDI_SID803A, ME749, MM6KP, MM6LP, MM6LPB, PROJECTEURG y RASTREADOR.

---

## 7. `dtrd/tree`: diagramas de flujo

- **Formato:** texto SGML (`<!DOCTYPE Tree SYSTEM "IPSA.dtd">`) generado por el editor de Actia `ime2` (`<ITool name="ime2" revision="7.5.0.1">`), con suma de control `chk=` en `<Tree>`. Es una rejilla de celdas (`posc`/`posl`, destinos `destc`/`destl`) con nodos `Start`, `Act`, `Test`, `MenuScreen`, `MsgScreen`, `DiagScreen`, `ReadECUDataScr`, `ActuatorTestScr`, `SubTree`/`FunctionSubTree` (llamadas a otros `.s`), `MathAndLogic` (asignaciones y comparaciones), `ECUCommunication` (`OpenECU`, `ECUFunctionCall`) y `PSADiagTools`. Los textos son referencias `@P…` a los `.DU8`. **El intérprete es `AWFInterpreter_vc80.exe` y sus bundles** (inventario de bin/fi).
- **Estructura:** `tree_*.s` y `script_*.s` en la raíz (arranque, portal, VCI, detección automática del vehículo, elección de aplicación, telecodificación automática…). `Vehicle/` tiene 51 970 ficheros en 71 entradas (una carpeta por código de proyecto, como A7, B5, D2, T6, T7, X7…, y `gen/` con 660 genéricos como `IDENTIFICATION_GEN.s` o `interface_ADEE.s`). `Family/` (2720) contiene los árboles por familia de centralita. Además hay `TeleXX*` (telecodificación/telecarga), `Campaign`, `Measure`, `Maintenance`, `PVN`, `DiagPR`, `CheckUpClim`, `Mechanic` y `util`.
- **Por centralita:** `Vehicle/<proy>/<GRUPO>/<ECU>/` contiene `MENU__<proy>__<GRUPO>__<ECU>.s` (menú), `REPA__…s` (reparación) y un `.s` por función: identificación, lectura de averías, medidas estándar y personalizadas, prueba de actuadores, telecodificación, aprendizajes, procedimientos, telecarga… Por ejemplo, `Vehicle/T6/BOITEVIT/BVA_AL4/` tiene 21 ficheros: `T6_BVA_AL4_Lecture_defauts.s`, `T6_bva_al4_apprentissage_pedale.s`, `T6_initialisation_des_auto-adaptatifs.s`, `T6_Compteur_dusure_dhuile.s`, `T6_TELECODAGE_*.s`…
- Llamadas `ECUFunctionCall` en todo `Vehicle/T6`: APPGEN 509, TELECODAGE_GEN 246, APPGEN_ROUTINE 94, APPGEN_ECURESET 89, ECU_DESCRIPTOR 48, EFFDEF_ZAPV 28, CODAGE_INJ 24…

---

## 8. El 307 dentro de Diagbox

**Códigos.** En `PORTAL.FDB`, la familia `1PT5` = 307. La arquitectura VAN no tiene árbol propio (307 VAN, fase 1). La arquitectura CAN usa el árbol **T6** (307 CAN). **HIPÓTESIS:** "T5" es el código de proyecto del 307 VAN y no aparece como árbol (solo como texto suelto en PORTAL, en `T5_CAN` y en `T5_BTEL_ATT_DG_VITESSE_LIMIT_000_` de GPC). Para saber qué rama aplica al coche del usuario, hay que mirar si su 307 es VAN o CAN (BSI 2004 en adelante, **HIPÓTESIS**). Diagbox lo distingue con la detección automática (`script_automatic_vehicle_detection.s`, `script_vinandprotocol.s`).

**Centralitas del T6** (49, sacadas de la tabla 169 de GPC.FDB). Las 49 `CalNNN.dll` existen y en todas hay `GET_SEED`/`SEND_KEY` y funciones de telecodificación. Las carpetas de `tree/Vehicle/T6` coinciden una a una:

| Cal | Centralita (grupo_ECU) | Exp. | Funciones específicas destacadas |
|---|---|---:|---|
| Cal102 | CPL_PLUIE_LUMINOSITE | 23 | |
| Cal103 | CLIM_CLIM_REGULEE | 31 | TA_MOTEUR_MIXAGE… |
| Cal104 | AUTORADIO_AUTORADIO | 39 | CONFIGIDENTIQUE, TAFREQRADBANDE… |
| Cal105 | CHANGEURCD_CHANGEUR_CD | 28 | |
| Cal106 | ALARMES_ALARME | 27 | |
| Cal107 | HDC_HDC | 23 | |
| Cal108 | INJ_ME745 | 36 | COUPER_CONTACT, READZONEHISTO |
| Cal109 | INJ_EDC16C3 | 59 | CALCULFAP, DESCRIPTOREDC… |
| Cal110 / Cal111 | AFFICHEUR_EMF_A / EMF_C | 27 / 29 | |
| Cal112 | AAS_AAS | 30 | |
| Cal114 | DSG_DSG | 34 | STOPSTART |
| Cal115 / Cal116 | ABRASR_ABS81 / ESP81 | 36 / 39 | DEVERROUILLAGE, INHIBFSE… |
| Cal117 | AIRBAG_SAC_AUTOLIV | 23 | |
| Cal118 | COMBINE_COMBINE | 29 | |
| Cal119 | KML_KML | 25 | |
| Cal120 | PADDITIVATION_PADDGO | 30 | TLCD_PADDGO |
| Cal128 / Cal173 | INJ_HDI_SID803 / SID803A | 50 / 50 | ADD_HDI_SID, ENDORMISSEMENT… |
| Cal129 / Cal170 / Cal184 | INJ_MM6LPB / MM6LPC / MM6LP | 36 | MEDAILLON_MOTEUR |
| Cal130 | INJ_DCM34 | 54 | ADDITIF_CALCUL… |
| Cal132 | INJ_MM6KP | 39 | |
| Cal137 / Cal138 | PORTEC_EDPC / PORTEP_EDPP | 31 | |
| Cal139 | ADDITIVATION_ADDGO3 | 35 | AMORCAGE |
| Cal140 | DIRECTN_GEP | 29 | |
| Cal147 / Cal148 | CORPROD_PROJECTEURD / CORPROG_PROJECTEURG | 27 / 31 | |
| Cal152 | TOUV_TOUV | 27 | |
| Cal156 | RHF_RHF | 26 | |
| Cal159 | BOITEVIT_BVA_AL4 | 42 | MODEDEGRADE… |
| Cal168 | KML_BOITIER_NOMADE | 29 | |
| Cal174 | ECOLE_MAE | 24 | |
| Cal175 / Cal177 | ABRASR_ABS8_BOSCH / ESP8_BOSCH | 35 / 36 | |
| Cal176 | TELEMAT_BOITIER_TELEMATIQUE | 59 | |
| Cal186 | INJ_ME749 | 41 | VIN_BSICMM |
| Cal193 / Cal194 | BSM_BSM / BSR_BSR | 26 / 24 | |
| Cal212 / Cal462 | INJ_EDC15C2 (dos variantes) | 39 / 39 | |
| Cal216 | BMF_BSI | 107 | APPRENTISSAGE, CDPM, CODEDIAG… |
| Cal218 | TOITESC_BTE | 30 | |
| Cal317 | BOITEVIT_BVA_AM6 | 39 | STOP_START |
| Cal324 | MDS_BLVV | 25 | |
| Cal459 | INJ_ME745_EC5 | 37 | |

Otras apariciones del 307: modelos `307`, `307 R`, `307 (CHINE)`, `307 R (CHINE)` en `MEASURESVEHICULE.FDB` (módulo de medidas, C); `307.png`, `307_CAN.png` y `307_VAN.png` en `dtrd/img`; `REF_FAM_VEH.FDB` (filtros `Breakdown_research`/`Pvn` del T6). No hay ficheros con "307" en el nombre dentro de `dtrd/tree` ni de `dtrd/comm` (la búsqueda se hizo por nombre y por texto).

**Implicación:** para el 307 **CAN**, Diagbox es una segunda fuente completa (árboles + Cal + GPC/DSD + XMLTLCD) frente a PP2000, que sirve para contrastar la matriz de paridad. Para el 307 **VAN** la única fuente es PP2000.

---

## 9. Trazas y configuración de sesiones anteriores (`dtwr`)

| Carpeta | Contenido | ¿Comunicación real con el coche? |
|---|---|---|
| `trace/traceCOM` | 41 `TraceComm_2021-03-01…2021-08-06.log` (log4cxx en texto) | **No.** Solo `ns__MCCConnect`, `ns__MCCGetMvciList`/`COM_GetMvciList` y `ns__MCCGetStatusMvciMger` (valor 3), en bucle, más `COM_Reset`. Ninguna llamada `Calc*` |
| `trace/traceTool` | 60 `Trace_2021-02-21…08-06.xml` (`RTExecLog`, SwVersion 09.91), dos grandes del 22-02-2021 (723 y 836 KB) | Contenido **cifrado** (XML-Enc AES-256-CBC, 1832 bloques `EncryptedData` en el mayor). **HIPÓTESIS:** es el registro de ejecución de los árboles; no hay forma de saber si hubo coche sin descifrarlo |
| `trace/PartialTrace` | 21 sesiones `PartTrace_*/EngineLog_{Header,Content,Wrapper}.xml` (hasta 6,9 MB) | Igual: cifrado |
| `trace/traceFI`, `traceLauncher`, `traceAWMMIStub`, `traceWebSocketSrv`, `traceDDCServices*`, `traceKillerMMI` | Registros de arranque de bundles, lanzador y servicios | No |
| `trace/traceMMI` | 142 carpetas `Trace_*/JSConsole.txt`, casi todas vacías | No |
| `cfg` | `settings.ini` (`TraceLevel=1`, `VciCheck=0`, `LastWrsRrdi=TURBODIAG`), `AOBT_Settings.ini` (umbrales Bluetooth), `config.sys` e `infopds.xml` (cifrados) | No |
| `ECUDataSessions`, `SpareTrace`, `CheckUpClim` | Vacías | No |

Extracto (`dtwr/trace/traceCOM/TraceComm_2021-08-06-18.37.04.log`):

```
2021-08-06 18:37:13,860	API  	COMM.MCC       	0x00000900	_IN_API_ ns__MCCConnect (Login=superviseur)
2021-08-06 18:38:38,696	API  	COMM.COMMVEH   	0x00000808	    ModuleFileName: C:\AWRoot\bin\common\CommVEH32.dll
2021-08-06 18:38:38,696	API  	COMM.COMMVEH   	0x00000808	    ModuleVersion : V48.0.2.0
2021-08-06 18:38:38,774	API  	COMM.MCC       	0x00000808	_OUT_API_ ns__MCCGetStatusMvciMger Returned Value=3    time_execution = 3.771 ms
```

Conclusión: **no hay capturas útiles de comunicación con el vehículo.** Para las fases 3 y 4 hará falta capturar. Aun así, el formato `TraceComm` muestra que, con `Trace=ON` en `COMMVEH.INI` y `MCCOMM.ini`, Diagbox registra las llamadas de API con tiempos. `PartialTrace.ini` copia las trazas a `\oud\traceActia\`; esa carpeta (`re_work/fs/oud`, componente `actia-trace`) está fuera de mi inventario.

---

## 10. `APP/ddc`

**DDC** es el subsistema de conectividad y servicios PSA de Diagbox (versión 6.10.04, `APP/ddc/VERSION`, `ppsCard.xml`). **No participa en el diagnóstico.**

- `bin/` (80 PE): `psaAgent.exe` (tareas programadas: limpieza, borrado de `temp\ePP2000*` y `temp\eLEXIA*`), `psaLance.exe` (activa/desactiva el contexto DDC con `-start`/`-stop` al abrir y cerrar Diagbox, según su log), `psaDDCUpdater.exe` y `AgentInstall*` (actualizaciones; `maj/deltaDDC-6.10.0x.zip`), `psaSingleSignOn*`, `psaEnrollmentManager`, `psaSign*.exe` (.NET: firma y enrolamiento), `EmailDiag*` (informe por correo), `psaRefresh*`, `DdcFirewall`, `psaWifiProperties2011`, `DDCPortfolioManager`, `DdcECUReader.exe` (lee datos de centralitas vía MCC y los sube a `INFOQUA_RETEX`), plugins `DDC*Plugin.dll` y bibliotecas `DDC*Foundationu.dll`/`Dcc*.dll`, más terceros (curl, OpenSSL, Xerces/Xalan, sqlite, libssh2, nircmd).
- `opt/`: Apache (129 PE) + PHP (20 PE) + Smarty + PEAR, que forman un **portal web local** (`web/html`: 945 `.php`; `DCC.ini` → `https://127.0.0.1:42443/proxy/repps/…`). `opt/tftpd32` es un servidor TFTP.
- `config/`, `log/` (logs del 06-08-2021), `temp/` (`ppsCard.xml`: inventario del puesto con `PP2000Version=800.25`, `LEXIAVersion=Lexia (700.24)`, `STCAPIVersion=9.7.45`, `ProfilOutil=POI_PEUG_AP_EDIAG_MECA_DIAG_ENTR_PVN_EURO5`), `GEN/`, `maj/`, `data/AIContext.xml`.
- Triaje: todo **C**, salvo `DdcECUReader.exe` y `DDCMccWSClientu.dll` (**B**), que son clientes del servicio web del MCC y sirven de referencia de su API.

---

## 11. Triaje: recuento

| Nivel | Filas | Qué incluye |
|---|---:|---|
| A | 66 | MCC (`MCComm.exe`, `FncCom`, `FncMPM`, `DTCProcessor`, `DTC32`, `DTCDataLibU`, `ATProcessor`), `CommVEH32`, `CommCAL`, `MCCClientInterface`, `EcuVariantReco`, librerías de datos de averías/actuadores/escritura (4), `DLL_PGP`, `ConvertGenericLib` y **las 49 `CalNNN.dll` del T6** |
| B | 130 | Contexto compartido y sesión, trazas, diccionarios, acceso a Firebird, VCIManager, SimVehicle, DataCrypt, lanzador, PartialTrace, visor de contexto, `ScriptDecode`, `EPD_vc80`, `Cal2`/`Cal3` (BSI genérico) y 94 `CalNNN.dll` no referenciadas por nombre (sin confirmar) |
| C | 1029 | Firefox, runtimes, terceros, actualizaciones, licencia, informes, DDC/Apache/PHP, STCAPI, `vin2pin` (inmovilizador) y 387 `CalNNN.dll` solo de otros vehículos |

---

## 12. Pistas para las fases 1 y 5

Los ficheros más importantes para seguir, por orden:

1. **`AWRoot/dtrd/comm/data/GPC.FDB`** (+ `DSD.FDB`): es la descripción de las centralitas del 307 CAN en Diagbox. Abrirlas con Firebird 2.5 (o `isql` dentro de la VM; `AWRoot/bin/lib/firebird250/` y `APP/firebird`) y volcar el esquema completo. Interesan ECU, PROTOCOL, COMPARAM, PARAM, DTC/FAULT, TAM*, TLCD*, FUNC y la tabla 169 (ECU ↔ Cal ↔ vehículo). `tools/diagbox_fdb_strings.py` ya demuestra que se pueden leer sin servidor. Es el mejor punto de partida para `db/`.
2. **`AWRoot/dtrd/comm/DLL_PGP.dll`** + **`AWRoot/bin/common/CommVEH32.dll`**: el motor que interpreta la "messagerie" y los servicios (`TRAMEGEN`, `RDBLID`…). Es el equivalente en Diagbox del motor genérico que GUIA.md supone para PP2000. Nivel A.
3. **`AWRoot/dtrd/comm/Cal216.dll` (BSI), `Cal212.dll`/`Cal462.dll` (EDC15C2), `Cal184.dll` (MM6LP), `Cal186.dll` (ME749)**: las centralitas del 307 más probables. Interesa el patrón de las funciones genéricas y los ganchos `SPEC_*`, y `GET_SEED`/`SEND_KEY` (**seed/key**, solo para acceso de telecodificación; el inmovilizador queda fuera).
4. **`AWRoot/dtrd/tree/Vehicle/T6/**` (900 `.s`) + `dtrd/trans/POLUXDATA*.DU8`**: inventario de funciones por centralita del 307 CAN (menús, averías, parámetros, actuadores, telecodificación, procedimientos). Basta con un parser del SGML `IPSA.dtd` para rellenar **`docs/paridad.csv`** de forma automática (vía 2 de GUIA.md §4). Etiquetas con `tools/diagbox_du8.py`.
5. **`AWRoot/dtrd/database/PORTAL.FDB`**: confirmar con Firebird ARC_APP/APP_CTX (§4) y los valores reales de `MODELNAME`/`VEHICLENAME` del 307. Dicen con qué argumentos llega un 307 a PP2000. Útil para el agente de PP2000 (`Wincad.exe` debe leer `shtNoVehicule`, `ppsVehArchi`…).
6. **`AWRoot/bin/common/mcc/MCComm.exe` + `MCCClientInterface.dll`** (API `_COM_CalcOpen`/`_COM_CalcExecFunc`, servidor en `AwfiPort=55300`): frontera limpia entre el intérprete y la comunicación. Si se activa `Trace=ON`/`ESPION=On` (`ConfPgp.ini`) dentro de la VM, se pueden registrar las llamadas por función de centralita junto a la captura USB. Clave para la fase 3.
7. **`AWRoot/bin/common/CommCAL.dll`** (+ `commCAL.ini`): unión con `AWRoot/drv` (`Gestcomm.dll`, `PCMToJ2534.dll`, `GestProt.dll`). Hay que coordinarlo con el inventario de drivers para la especificación USB de la Lexia 3.
8. **`AWRoot/dtrd/comm/XMLTLCD/T6_*.xml`** (30): telecodificación declarativa (servicio de lectura/escritura, LID y parámetros `CFG_*`). Se puede convertir casi directamente a `db/` (fase 5).
9. **`AWRoot/bin/common/DataCrypt_vc80.dll`** (`openDataCrypt`/`decryptXMLFile`) + el llamador en bin/fi (`XMLTraceGenU_vc80.dll`): localizar la clave AES de XML-Enc. Permitiría leer `traceTool`/`PartialTrace` (registros de ejecución de diagramas) y saber si alguna sesión de 2021 tuvo coche. Prioridad media.
10. **`AWRoot/bin/fi/cache/fr.actia.AWF.tags.PortailPSA_vc80.dll`** (`FUN_1001d2b0` Load, `FUN_1001c130` Process): ya documentado en §4. Solo hace falta volver a él si PP2000 no arranca bien con argumentos propios.

**Riesgos anotados:** `dtrd/firmware/appli.com` (firmware de la VCI XS) y el acceso directo "PSA Interface Checker" (`MajAppCom.exe`) pueden actualizar la interfaz (regla 8). `vin2pin.dll` y las funciones de llaves/inmovilizador de la BSI (`T6_BSI_apprentissage_des_cles.s`) están fuera de alcance (regla 7).
