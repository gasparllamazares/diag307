# Registro de Windows de la VM: cómo se conectan los componentes

Fase 0, inventario. Qué dejó escrito en el registro la instalación de Diagbox 9.91, PP2000 y los drivers de Actia, y qué deja ver del cableado entre componentes. Todo se ha obtenido de forma estática a partir de las colmenas, sin ejecutar nada de la VM.

## Fuentes y método

| Colmena | Origen | Estado |
|---|---|---|
| `HKLM\SYSTEM` | `re_work/fs/Windows/System32/config/SYSTEM` | limpia (secuencias 1984/1984), última escritura 2021-08-06 16:48 |
| `HKLM\SOFTWARE` | `re_work/fs/Windows/System32/config/SOFTWARE` | limpia (1427/1427) |
| `HKCU` (usuario `DIAG`) | `re_work/fs/Users/DIAG/NTUSER.DAT` | limpia (814/814) |
| `HKCU\Software\Classes` | `/Users/DIAG/AppData/Local/Microsoft/Windows/UsrClass.dat`, leída con `ntfscat` desde `/var/tmp/can-re/disk_C.ntfs` y guardada en el directorio temporal, fuera de `re_work/` | limpia (355/355) |

- `HKLM\SYSTEM\Select`: `Current=1`, es decir, `ControlSet001`. En este documento aparece como `CurrentControlSet`. Para todo lo relacionado con Actia y USB, `ControlSet002` es idéntico.
- Herramienta: `tools/registry_dump.py`, un lector de colmenas regf en Python puro, con los subcomandos `dump`, `com` y `usb`. Se ejecuta con `python3 -I`. Se contrastó con `python-registry` 1.3.1 sobre las cuatro colmenas: mismo número de líneas. Las únicas diferencias son de formato en `MULTI_SZ` vacíos y en dos `DWORD` de 8 bytes, que `python-registry` lee mal.
- Las rutas de esta nota son rutas de registro. Las rutas de fichero son relativas a `re_work/fs/`.
- Sistema: Windows 7 Professional SP1 (compilación 7601) x64, instalado el 2020-08-31, con configuración regional fr-FR (`HKCU\Control Panel\International\LocaleName`), `ACP=1252` y `OEMCP=850` (`HKLM\SYSTEM\CurrentControlSet\Control\Nls\CodePage`).

**En resumen:** el registro apenas interviene. Ni PP2000, ni Lexia, ni Diagbox registran servidores COM, DSN de ODBC, configuración de BDE ni preferencias de usuario. Solo dejan en el registro el driver USB, Firebird, el `PATH`, las reglas de cortafuegos y un único valor bajo `Actia`. Todo lo demás se conecta mediante ficheros `.ini`, exportaciones de DLL y sockets.

---

## 1. COM

Se recorrieron `CLSID`, `TypeLib`, `AppID`, `Interface` y los ProgID en las dos vistas (`HKLM\SOFTWARE\Classes` y `HKLM\SOFTWARE\Classes\Wow6432Node`) y en `HKCU\Software\Classes` (`UsrClass.dat`). Se buscaron rutas bajo `C:\APP`, `C:\APPLIC` o `C:\AWRoot` y nombres con Actia, PSA, Lexia, Diagbox, OutilRep o PP2000. Resultado completo en `com.csv`:

| CLSID | Qué es | Servidor | Evidencia |
|---|---|---|---|
| `{CFCCB454-80CF-481f-B50A-29112EBB0F85}` | «Psa DDC SingleSignOn BHO», un complemento de Internet Explorer del cliente DDC de PSA (inproc, `Apartment`, **solo en la vista Wow6432Node**) | `C:\APP\ddc\bin\DdcSingleSignOnBHOu.dll` | `HKLM\SOFTWARE\Classes\Wow6432Node\CLSID\{CFCCB454-…}\InProcServer32` y `HKLM\SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\explorer\Browser Helper Objects\{CFCCB454-…}` (`NoExplorer=1`), fecha 2020-11-01 |
| `{A67E3996-7BE3-4997-B6A9-2C7BDA745561}` | Clase COM del driver UMDF `VCommUsb`. No está en `Classes\CLSID`: la carga directamente `WUDFHost.exe` | `C:\Windows\system32\DRIVERS\UMDF\VCommUsb.dll` | `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\WUDF\Services\VCommUsb` (`ComCLSID`, `ImagePath`, WDF 1.9). El fichero instalado tiene el mismo SHA-256 (`6a9e4698…3c63f`) que `AWRoot/extra/Drivers/Vista_7_8_10_x86_x64/dp/AMD64/VCommUsb.dll` |

- **No hay ningún CLSID, ProgID, TypeLib, AppID ni Interface de PP2000, Lexia, APPLIC ni Diagbox**, ni en la vista nativa ni en Wow6432Node ni por usuario. La carpeta `APP/OUTILREP/EXE/COM/` contiene las DLL `CAL*.dll` de PP2000 (Delphi). Pese al nombre, no son servidores COM registrados.
- `IniFileMapping`, `AppInit_DLLs` (vacío en las dos vistas) e `Image File Execution Options` no contienen nada de estos programas.

## 2. Servicios, drivers y USB

### 2.1 La Lexia 3 en `Enum\USB`

`HKLM\SYSTEM\CurrentControlSet\Enum\USB\VID_103A&PID_F008\7&25c389c1&0&2`

| Valor | Dato |
|---|---|
| `HardwareID` | `USB\VID_103A&PID_F008&REV_0100`, `USB\VID_103A&PID_F008` |
| `CompatibleIDs` | `USB\Class_FF&SubClass_FF&Prot_00` (clase de fabricante) |
| `DeviceDesc` / `Mfg` | `@oem2.inf,%ppievol.devicedesc%;USB Com Board Evolution Driver ( UMDF )` / `ACTIA Automotive` |
| `Service` | `WUDFRd` (reflector UMDF) |
| `LowerFilters` | `WinUsb` |
| `Device Parameters\WUDF` | `DriverList=VCommUsb`, `UmdfDispatcher=WinUSB` |
| `ClassGUID` / `Driver` | `{189d690b-ae78-47d0-9a31-aa1b2afbda55}\0000` (clase «ACTIA USB Devices», `Class=WdmUSB`) |
| `LocationInformation` | `Port_#0002.Hub_#0003` |
| `ContainerID` | `{a2368784-1dc7-11eb-9baf-000c29655f5f}` |
| Instalación | `Properties\{83da6326-…}\0064` y `\0065`: 2020-11-03 11:46:21 |
| Paquete de driver | `Properties\{83da6326-…}\0003`: `oem2.inf:Actia.NTamd64:VCommUsb_Install:1.0.0.0:usb\vid_103a&pid_f008` |

Es el único dispositivo Actia que se ha conectado a esta VM. No hay entrada `Control\usbflags\103AF0080100`.

**Driver** (`HKLM\SYSTEM\CurrentControlSet\Control\Class\{189D690B-AE78-47D0-9A31-AA1B2AFBDA55}\0000`): `InfPath=oem2.inf`, `InfSection=VCommUsb_Install`, `DriverVersion=1.0.0.0`, `DriverDate=6-16-2010`, `ProviderName=ACTIA Automotive`, `MatchingDeviceId=usb\vid_103a&pid_f008`, `NTMPDriver=winusb.sys`, `CoInstallers32=WudfUpdate_01009.dll | WinUsbCoinstaller2.dll | WdfCoInstaller01009.dll`. `oem2.inf` (`Windows/inf/oem2.inf`) es `VCommUsb.inf` y asocia el mismo driver a seis PID de Actia:

| PID | Descripción (`[Strings]` de `oem2.inf`) |
|---|---|
| `F000` | USB Com Board Driver (`PSAXS`) |
| `F001` | USB Mesure Board Driver (`CMES`) |
| `F002` | USB BBP Driver |
| `F007` | USB PassThru Driver |
| **`F008`** | **USB Com Board Evolution Driver (`PPiEvol`): la interfaz que se conectó** |
| `FF08` | USB Com Board Evolution test Driver |

**Servicios de la pila** (`HKLM\SYSTEM\CurrentControlSet\services\…`):

| Servicio | ImagePath | Start | Type | Notas |
|---|---|---|---|---|
| `WUDFRd` | `system32\DRIVERS\WUDFRd.sys` | 3 (manual) | 1 (driver de kernel) | función del dispositivo; `Group=Base` |
| `WinUsb` | `system32\DRIVERS\WinUSB.sys` | 3 | 1 | filtro inferior; WDF 1.9; clave escrita 2020-11-03 11:46:21 |
| `wudfsvc` | `svchost.exe -k LocalSystemNetworkRestricted` | 3 | 0x20 | host de drivers UMDF (`WUDFHost.exe`, `WUDF\Services\{193a1820-…}\HostProcessImagePath`) |

- **No hay ningún driver de kernel propio de Actia instalado.** `APPLIC/DRIVER/VCommUSB.sys` y `APPLIC/DRIVER/ACTIAUSB.inf` están en disco, pero no aparecen como servicio en ninguno de los dos ControlSet.
- Paquete en el almacén de drivers: `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\06330AEC489EF74CA815EB51EB0BFB271730A066`. Corresponde a «Package de pilotes Windows - ACTIA Automotive ACTIA USB Devices Driver Installation Media (06/16/2010 1.00.00)», instalado con DPInst; el INF está en `DriverStore\FileRepository\vcommusb.inf_amd64_neutral_0cb1ee01f7e64ab9`. `VCommUsb.dll` figura en `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\PnpLockdownFiles`.
- Hay un certificado de editor de confianza con sujeto «ACTIA Automotive» en `HKLM\SOFTWARE\Microsoft\SystemCertificates\TrustedPublisher\Certificates\B941FBBB5E9B1A091858AB3E65BFDA81C6BA6F06`, con validez 2009-02-23 a 2012-02-23. Sirve para instalar el driver sin aviso.

### 2.2 Interfaces de dispositivo (`Control\DeviceClasses`)

| GUID de interfaz | Enlace simbólico | Significado |
|---|---|---|
| `{75a835f4-d77d-4402-8585-c42247f25b76}` | `\\?\USB#VID_103A&PID_F008#7&25c389c1&0&2#{75a835f4-d77d-4402-8585-c42247f25b76}\vcommusb0` | interfaz propia de Actia que publica `VCommUsb`, con cadena de referencia `vcommusb0` |
| `{a5dcbf10-6530-11d2-901f-00c04fb951ed}` | `\\?\USB#VID_103A&PID_F008#7&25c389c1&0&2#{a5dcbf10-…}` | `GUID_DEVINTERFACE_USB_DEVICE` (genérica) |

Una búsqueda de bytes en `re_work/fs` localiza el GUID `{75a835f4-…}` en formato binario (16 bytes) en estos ficheros: `AWRoot/drv/GestComm.dll`, `APPLIC/COMMON/GestComm.dll`, `AWRoot/bin/fi/GestBBP.dll`, `AWRoot/bin/fi/GestMes.dll` y los dos `VCommUsb.dll`. Las dos `GestComm.dll` importan `setupapi.dll` (`binarios.csv`). Que sean ellas las que abren la interfaz es una **HIPÓTESIS** pendiente de confirmar en Ghidra.

### 2.3 Otros servicios no Microsoft

| Servicio | ImagePath | Start | Type | Notas |
|---|---|---|---|---|
| `FirebirdGuardianDefaultInstance` | `C:\APP\firebird\bin\fbguard.exe -s` | **2 (automático)** | 0x110 | `WOW64=1`, `LocalSystem`; clave escrita 2021-03-01 22:12 |
| `FirebirdServerDefaultInstance` | `C:\APP\firebird\bin\fbserver.exe -s` | 3 (lo arranca el Guardian) | 0x110 | `WOW64=1` |
| `vmloader` | `\??\c:\vmloader.sys` | 1 (sistema) | 1 | driver de arranque en la raíz de `C:`, no relacionado con Actia y no extraído (ver §5) |
| `BrUsbSer`, `vm3dmp*` | drivers de Brother y VMware | | | sin relación |

No hay servicios de DDC/PSA (`psaAgent.exe` y similares no están registrados como servicio) ni de TeamViewer (solo quedan claves en `HKLM\SOFTWARE\Wow6432Node\TeamViewer`).

### 2.4 Resto de `Enum\USB`, puertos serie y Bluetooth

- `VID_0E0F` corresponde a dispositivos virtuales de VMware (hub, ratón HID y adaptador Bluetooth genérico conectado el 2021-08-06). Hay además varias memorias USB de almacenamiento masivo, un `VID_138A&PID_003F` sin driver y un `VID_0000&PID_0000` («Unknown Device»). Nada de ello es relevante.
- Puertos serie: COM1 y COM2 (`Enum\ACPI\PNP0501`, servicio `Serial`) de VMware. No hay puertos COM virtuales de Actia ni de FabulaTech.
- «Serial Port Splitter 4.4.9» (FabulaTech) se instaló desde `C:\AWRoot\extra\Drivers\AOBT\` el 2020-11-03 11:28 (`HKLM\SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{820EFDCE-C7E4-42F0-A3BC-B63F7B1AE597}`). No dejó ningún servicio ni dispositivo: es el soporte de la VCI Bluetooth (AOBT) y la Lexia 3 no lo usa.

## 3. Claves de software

### 3.1 Claves de los fabricantes que existen

| Clave | Valores | Quién la usa (cadenas encontradas en los binarios) |
|---|---|---|
| `HKLM\SOFTWARE\Wow6432Node\Actia` (2021-03-01 21:26) | `Retry` = DWORD 5 | `APP/{LEXIA,OUTILREP}/EXE/Client.dll` contienen `Software\Actia` y `Retry` en UTF-16. **HIPÓTESIS:** número de reintentos de la capa cliente de PP2000 |
| `HKLM\SOFTWARE\Wow6432Node\Firebird Project\Firebird Server\Instances` (2021-03-01 22:12) | `DefaultInstance` = `C:\APP\firebird\` | `fbclient.dll` de `APP/firebird/bin`, `APP/LEXIA/EXE` y `APP/OUTILREP/EXE`, y `instreg.exe` (que la crea) |

Como PP2000 y Diagbox son de 32 bits, cuando buscan `SOFTWARE\ACTIA` Windows los redirige a `Wow6432Node\Actia`. Las mayúsculas no importan en el registro.

### 3.2 Claves que los binarios consultan pero no existen en la VM

En todos estos casos el programa funciona con sus valores por defecto:

| Clave buscada | Binarios que la contienen | Comentario |
|---|---|---|
| `SOFTWARE\ACTIA\Devices` (valor `CurrentVCI`) | `AWRoot/drv/GestComm.dll`, `APPLIC/COMMON/GestComm.dll`, `AWRoot/drv/BTPair.dll`, `AWRoot/drv/VPassRS2.dll` | `AWRoot/extra/Drivers/AOBT/UpdateRegistryAOBT.reg` la crearía con `CurrentVCI="XSUSB"`, pero no llegó a importarse |
| `Software\Actia\SpyAndSim` (`ApplicationPath`, `SpyAndSim.dll`, `CSimuCommDriver`) | las dos `GestComm.dll`, `AWRoot/drv/PCManager.dll`, `AWRoot/drv/PCMToJ2534.dll` | **HIPÓTESIS:** gancho de espía o simulador de la capa de comunicación (ver Pistas) |
| `SOFTWARE\ACTIA\Libraries\BTPair` | `AWRoot/drv/BTPair.dll` y el `.reg` de AOBT | Bluetooth (AOBT) |
| `Software\ACTIA` (con `Devcon.exe rescan`) | `APP/{LEXIA,OUTILREP}/EXE/GESTCD.dll` | |
| `SOFTWARE\ACTIA` | `APP/{LEXIA,OUTILREP}/EXE/RtTool32.dll` | |
| `SOFTWARE\ACTIA\OUTILREP_PC`, `SOFTWARE\ACTIA\LEXIA3X0CAA` | `APPLIC/DRIVER/razCodeRRDI.exe`, `APP/ddc/bin/AgentInstallServiceRunner.exe` | ver §5 |
| `SOFTWARE\ACTIA\PlatformORUS` | `APPLIC/DRIVER/PatchFirewallORUS.exe` | |
| `SOFTWARE\PSA\TelediagClient`, `SOFTWARE\PassThruSupport.04.04\DUNASYS-Device1` | `AWRoot/bin/fi/AWFInterpreter_vc80.ini` (`RegPluginPath32/64`, `RegVVCIPath32/64`) | telediagnóstico y VCI PassThru; no instalados |
| `Software\Borland\Delphi\RTL`, `…\Delphi\Locales`, `Software\Borland\Locales` | `APP/*/EXE/ToolsBox.dll`, `MajAppCom.exe` y otros | lecturas estándar del runtime de Delphi |
| `Software\Borland\Database Engine` | ninguno | **No hay configuración de BDE en el registro.** `APP/IDAPI/` contiene BDE de 16 bits (`IDAPI01.DLL` es NE para Windows 3.x) que no puede ejecutarse en Windows de 64 bits |

### 3.3 ODBC, desinstalación, App Paths y arranque automático

- **ODBC:** `HKLM\SOFTWARE\ODBC\ODBC.INI` y `HKLM\SOFTWARE\Wow6432Node\ODBC\ODBC.INI` están vacías, y tampoco hay DSN de usuario. Solo están los drivers de serie de Microsoft (Access, dBase, Excel, Paradox, Text, FoxPro, Oracle y SQL Server). No hay driver ODBC de Firebird.
- **Desinstalación** (`…\CurrentVersion\Uninstall`, en las dos vistas): el paquete de driver de Actia (§2.1), Serial Port Splitter 4.4.9, 7-PDF Printer 12.0.0.2873, WinRAR 5.90, Adobe Acrobat 5.0, .NET 4.7.2 y VC++ 2015 x86/x64 14.0.23026. **Diagbox, PP2000, Lexia y Firebird no tienen entrada de desinstalación**: se copiaron tal cual y Firebird se registró con `instsvc.exe` e `instreg.exe`, que aparecen en la ShimCache.
- **App Paths:** ninguna entrada para estos programas.
- **Run/RunOnce** (`HKLM` nativo y Wow6432Node, `HKCU`): vacíos. `Winlogon\Shell=explorer.exe`. Diagbox no arranca solo: se lanza desde el acceso directo.

### 3.4 Variables de entorno

| Ámbito | Clave | Valor relevante |
|---|---|---|
| Sistema | `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment\Path` (2021-03-01 20:27) | `%SystemRoot%\system32;%SystemRoot%;…\WindowsPowerShell\v1.0\;`**`C:\AWRoot\bin\common;C:\AWRoot\bin\lib;C:\APP\DDC\bin`** |
| Usuario | `HKCU\Environment` | solo `TEMP` y `TMP` (`%USERPROFILE%\AppData\Local\Temp`) |

Esos tres directorios forman parte de la búsqueda de DLL de cualquier proceso. **HIPÓTESIS:** los añadió `C:\AWRoot\extra\EnvVars\SetVar.exe`, que aparece en la ShimCache pero no está extraído.

### 3.5 Reglas del cortafuegos

En `HKLM\SYSTEM\CurrentControlSet\services\SharedAccess\Parameters\FirewallPolicy\FirewallRules`, cada uno de estos ejecutables tiene una regla de entrada TCP y otra UDP permitidas en el perfil público:

| Programa | Nombre de la regla |
|---|---|
| `C:\awroot\bin\common\mcc\mccomm.exe` | MCComm Application |
| `C:\awroot\bin\common\rsvr\awrsrv.exe` | AWRSrv |
| `C:\awroot\bin\common\rcmd\awrcmd.exe` | AWRCmd |
| `C:\awroot\bin\fi\awfinterpreter_vc80.exe` | Application AWFInterpreter |

Son reglas del tipo «Query User», que Windows crea cuando un proceso abre un socket de escucha. Indican que **estos cuatro procesos escuchan en red**; el registro no dice en qué puertos. No hay reglas para PP2000 ni para Firebird.

## 4. Usuario `DIAG` (NTUSER.DAT y UsrClass.dat)

- No hay claves de Actia, PSA, Diagbox ni PP2000 en `HKCU\Software`. Idioma, último vehículo y rutas se guardan en ficheros, no en el registro. Las ramas que existen son 7-PDF, Adobe, InterTrust, Microsoft, Mozilla, Netscape, Sysinternals y WinRAR.
- Directivas de usuario (`HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\…`): `Wallpaper=C:\APP\COMMON\fond991.bmp`, `NoLogoff=1` y `NoDriveTypeAutoRun=0x91`. Son retoques de presentación de la VM.

**Programas usados** (solo nombres; contador de UserAssist y última ejecución):

| Programa | Usos | Último | Clave |
|---|---:|---|---|
| `C:\AWRoot\bin\launcher\LctPOLUX.exe` (lanzador de Diagbox) | 64 | 2021-08-06 16:36 | `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist\{CEBFF5CD-…}\Count` |
| Acceso directo `Diagbox 9.91.lnk` → `LctPOLUX.exe` | 40 | 2021-08-06 16:36 | `UserAssist\{F4E57C4B-…}\Count` |
| Acceso directo `Diagbox 9.68.lnk` (versión anterior) | 21 | 2020-11-03 | ídem |
| `C:\APPLIC\LEXIA\MajAppCom\MajAppCom.exe` (acceso directo «PSA Interface Checker») | 6 | 2021-03-02 00:22 | ídem |
| `ACTIAPnPInstaller.exe`, `AWRCmd.exe`, `SPSCmd.exe`, `KillerMMI.exe`, `wkhtmltopdf.exe` | 1 cada uno | 2020-11 / 2021-03 | ídem |

- PP2000 (`APP/OUTILREP/EXE/WINCAD.EXE`, `APP/LEXIA/EXE/winlex.exe`) **no aparece** ni en UserAssist ni en la ShimCache. Lo esperado es que no esté en UserAssist, porque lo lanza Diagbox y no el Explorador. Que tampoco esté en la ShimCache sugiere que no se ha ejecutado en esta VM desde la última vez que se vació la caché (**HIPÓTESIS**).
- `MuiCache` (`HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache`): `LctPOLUX.exe`, `LctPOLUX.bak.exe`, `LctPOLUX9.68.exe`, `MajAppCom.exe` («Outil de downloading de l'appli.com»), `APPLIC\LEXIA\MajAppCom\APPLI software\appli.com` y `…\firmware 4.3.7 DB_9.68.com`, y el navegador de Diagbox `AWRoot\bin\guimmi\browser\FirefoxPortableESR_52_2_0\App\Firefox64\diagnostic.exe`. Junto con `ComDlg32\OpenSavePidlMRU\com`, que guarda archivos `.com` elegidos en `C:\APPLIC\LEXIA\MajAppCom`, indica que **se usó la herramienta de firmware de la interfaz desde esta VM** (relevante para la regla 8).
- `Applets\Wordpad\Recent File List`: se editaron a mano los guiones de Diagbox `C:\AWRoot\dtrd\tree\{tree_startPortal, tree_loadingpolux, script_testinternet, script_personalizePortal, script_commonStartup, Menu0000, script_automatic_vehicle_detection, script_openvehicle}.s`, y existe una copia `dtrd\tree.bak\` que no está extraída. `Applets\Paint` muestra que también se retocaron gráficos del lanzador (`AWRoot\bin\launcher\BMP\page_fon.bmp`).
- **ShimCache** (`HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCompatCache`, 966 entradas): incluye los ejecutables de `AWRoot\bin\{launcher,fi,common\mcc,common\rsvr,common\rcmd}`, `AWRoot\usr\{SPS,KillerMMI,PartialTrace,SecureFolder,DbxDownloader,ctxviewer}`, `AWRoot\drv\vci1400.exe` y `vci1417.exe`, `APP\DDC\bin\psa*.exe` y `Ddc*.exe`, `APP\ddc\opt\apache\bin\httpd_ddc.exe`, `APP\firebird\bin\{fbserver,fbguard,instsvc,instreg}.exe`, `APPLIC\DRIVER\*.exe`, `APPLIC\LEXIA\MajAppCom\MajAppCom.exe` y, de PP2000, solo `APP\OUTILREP\EXE\GZIP.EXE`. Estar en la ShimCache prueba que el sistema vio el fichero, no que llegara a ejecutarse.

## 5. Licencias y activación (solo dónde están)

No se copian valores ni se analizan.

- **No hay datos de licencia de Diagbox, PP2000 ni Actia en el registro.** El único valor bajo `Actia` es `Retry`. Las claves `SOFTWARE\ACTIA\OUTILREP_PC` y `SOFTWARE\ACTIA\LEXIA3X0CAA`, que consultan `razCodeRRDI.exe` y `AgentInstallServiceRunner.exe`, no existen.
- En los registros de ejecución aparecen ejecutables con nombres de herramientas de licencia o de identificador de hardware. Están en `MuiCache`, `UserAssist` y `AppCompatCache` (rutas en §4): `C:\AWRoot\TurboDiag.exe` («Turbo Diag HWIDTool»), `TurboDiag.bak.exe`, `C:\AWRoot\bin\launcher\Compst\del_valid.bak.bat`, `AWRoot\usr\SecureFolder\SecureFolder.exe` y `AWRoot\bin\launcher\COMPST\UnlockSecureFolder.bat`. Quedan fuera del alcance (GUIA.md, nivel C) y no se analizan.
- `HKLM\SYSTEM\CurrentControlSet\services\vmloader` es un driver de arranque no Microsoft (`\??\c:\vmloader.sys`), ajeno a la cadena de diagnóstico. No se analiza.
- `HKLM\SOFTWARE\Wow6432Node\TeamViewer` tiene valores de identidad y claves de TeamViewer. Es ajeno al proyecto.

## 6. Diagrama: quién registra qué

Las flechas continuas son registros que existen en el registro. Las discontinuas son conexiones que no pasan por el registro (`.ini` o cadenas en binarios); se incluyen para completar el cuadro.

```mermaid
flowchart LR
  subgraph REG["Registro"]
    ENV["Session Manager\Environment\Path<br/>+AWRoot\bin\common; AWRoot\bin\lib; APP\DDC\bin"]
    FW["FirewallRules<br/>MCComm, AWRSrv, AWRCmd, AWFInterpreter (TCP+UDP de entrada)"]
    ACTIA["HKLM\SOFTWARE\Wow6432Node\Actia<br/>Retry=5"]
    FBREG["Wow6432Node\Firebird Project\...\Instances<br/>DefaultInstance=C:\APP\firebird"]
    SVCFB["services\FirebirdGuardianDefaultInstance (auto)<br/>services\FirebirdServerDefaultInstance"]
    WUDF["WUDF\Services\VCommUsb<br/>ComCLSID {A67E3996-...}"]
    ENUM["Enum\USB\VID_103A&PID_F008<br/>Service=WUDFRd, LowerFilters=WinUsb"]
    DEVIF["DeviceClasses\{75a835f4-...}<br/>ref. vcommusb0"]
    BHO["Classes\Wow6432Node\CLSID\{CFCCB454-...}<br/>Psa DDC SingleSignOn BHO"]
  end

  LNK["Diagbox 9.91.lnk"] --> LCT["AWRoot\bin\launcher\LctPOLUX.exe"]
  LCT -.-> AWF["AWRoot\bin\fi\AWFInterpreter_vc80.exe"]
  AWF --- FW
  MCC["AWRoot\bin\common\mcc\MCComm.exe"] --- FW
  AWF -. "LegacySoftWare.SwitchFile = \APP\COMMON\CommonInfo.ini" .-> PP["PP2000<br/>APP\OUTILREP\EXE"]
  PP -. "Client.dll" .-> ACTIA
  PP -. "commCAL.ini: Gestcomm_Path=\AWRoot\drv" .-> GC["AWRoot\drv\GestComm.dll"]
  PP -. "fbclient.dll; DSD.FDB en 127.0.0.1" .-> FBREG
  FBREG --> SVCFB
  GC -. "GUID de interfaz" .-> DEVIF
  DEVIF --> ENUM
  ENUM --> WUDF
  WUDF --> HOST["WUDFHost.exe + VCommUsb.dll (UMDF)"]
  HOST --> USB["WinUSB.sys → Lexia 3 (103A:F008)"]
  ENV -. "búsqueda de DLL" .-> LCT
  DDC["APP\ddc (PSA DDC)"] --> BHO
```

## 7. Pistas para la fase 1

1. **La Lexia 3 es `USB\VID_103A&PID_F008&REV_0100`, de clase de fabricante (FF/FF/00), y en Windows ya funciona sobre WinUSB.** El driver de Actia es un driver UMDF de 31 KB (`VCommUsb.dll`, CLSID `{A67E3996-…}`) que despacha a `WinUSB.sys` (`UmdfDispatcher=WinUSB`). Para `transport-lexia3` con `nusb` basta con asociar WinUSB al dispositivo y hablar con los mismos endpoints. Hay que extraer de `VCommUsb.dll` (nivel A, binario pequeño) los IOCTL que expone y cómo los traduce a transferencias de los endpoints.
2. **La entrada en modo usuario hacia la interfaz es `GestComm.dll`.** Contiene el GUID `{75a835f4-d77d-4402-8585-c42247f25b76}` y la cadena `vcommusb`, e importa `setupapi`. El `commCAL.ini` de PP2000 (`APP/OUTILREP/EXE/commCAL.ini` y `APP/LEXIA/EXE/commCAL.ini`) dice `Gestcomm_Path=\AWRoot\drv`, con la alternativa `\APP\COMMON` comentada. Por tanto, **PP2000 usa `AWRoot/drv/GestComm.dll`** (SHA-256 `7b297761…`) y no `APPLIC/COMMON/GestComm.dll`. Cadena que hay que documentar: `CommCAL.dll` → `GestComm.dll` → IOCTL → `VCommUsb`.
3. **Posible modo espía o simulador integrado:** `GestComm.dll`, `PCManager.dll` y `PCMToJ2534.dll` consultan `Software\Actia\SpyAndSim` (`ApplicationPath`, `SpyAndSim.dll`, `CSimuCommDriver`), una clave que no existe en la VM. Si Ghidra confirma que carga una DLL de comunicación alternativa, se podrían registrar las tramas dentro de la VM sin sniffer USB y probar PP2000 contra un simulador propio. **HIPÓTESIS.**
4. **No hay COM en la cadena.** La interoperabilidad entre componentes pasa por exportaciones de DLL, `.ini` y sockets. Conviene priorizar las exportaciones de `CommCAL.dll`, `GestComm.dll` y `COMMVEH.DLL`/`CommVEH32.dll`, y, en la VM, apuntar con `netstat -ano` los puertos de MCComm, AWRSrv, AWRCmd y AWFInterpreter, que tienen reglas de cortafuegos de entrada.
5. **Firebird es un servicio de la VM** (`fbguard`, arranque automático, `C:\APP\firebird`). La capa de comunicación de PP2000 lee `DSD.FDB` por `127.0.0.1` (`DSDprefix` en `commCAL.ini`); la de Diagbox usa `dtrd\comm\data\DSD.FDB` con «MDD CADDIE» (`AWRoot/bin/common/commCAL.ini`). Para el producto, esos `.FDB` se leen sin conexión.
6. **El paso de Diagbox a PP2000 se hace mediante ficheros**: `LegacySoftWare.SwitchFile = \APP\COMMON\CommonInfo.ini` (`AWRoot/bin/fi/AWFInterpreter_vc80.ini`, línea 239). No hay COM ni registro de por medio. El sistema `PATH` (`AWRoot\bin\common`, `AWRoot\bin\lib`, `APP\DDC\bin`) decide qué DLL se cargan, así que hay que resolver las importaciones en ese orden.
7. **Firmware:** `MajAppCom.exe` («PSA Interface Checker») se usó 6 veces y en esta VM se abrieron `firmware 4.3.7 DB_9.68.com` y `appli.com`. Antes de capturar, hay que anotar qué versión de firmware tiene la Lexia del usuario (regla 8). `GESTCD.dll` contiene `Devcon.exe rescan`, que probablemente sirve para volver a enumerar el dispositivo tras actualizarlo.
8. **Codificación:** fr-FR, ANSI 1252 y OEM 850. Los textos y `.ini` de PP2000 deben decodificarse con cp1252, como el `commCAL.ini`.
9. **Procedencia:** los guiones de arranque `AWRoot\dtrd\tree\*.s` y el lanzador se retocaron a mano en esta VM (§4). Antes de basarse en el flujo de arranque de Diagbox, conviene compararlos con una copia limpia o con `tree.bak`, que habría que extraer de la imagen.
