# Fase 0 · Driver y capa USB de la Lexia 3

Área: driver de la Lexia 3 (Actia XS Evolution) y capa USB/interfaz.
Alcance: filas de `binarios.csv` con `componente` ∈ {actia-driver, applic, actia-trace, diagbox-fi} (108 binarios; `actia-trace` no tiene ninguno), más `Windows/inf/oem*.inf` y los ficheros no PE relacionados (firmware, `.pc`, `.pro`, `.68K`, trazas).
Triaje: `docs/00-inventario/triage_drivers-usb.csv` (3 A, 12 B, 93 C).
Método: solo análisis estático (cadenas, tablas de import/export, `objdump`, Ghidra 12.2 vía REA en modo efímero sobre copias en el *scratchpad*). No se ha ejecutado nada de `re_work/`.
Herramienta nueva: `tools/drivers_usb_pe.py` (exports/imports de un PE, solo stdlib).

Las direcciones `FUN_xxxxxxxx` son las que asigna Ghidra (base de imagen por defecto del PE). Lo que no está comprobado se marca **HIPÓTESIS**.

---

## 0. Resumen

| Pregunta | Respuesta corta |
|---|---|
| USB VID/PID | **VID 0x103A (Actia)**. La interfaz de la VM aparece como **PID 0xF008, REV 0x0100** ("USB Com Board Evolution", la XS Evolution). El INF admite también F000 (PSA XS), F001 (placa de medida), F002 (BBP), F007 (PassThru+XS) y FF08 (Evolution de pruebas). |
| Tipo de driver en la VM (Win7 x64) | **Driver UMDF 1.9 propio de Actia (`VCommUsb.dll`) encima de WinUSB** (WinUSB.sys como *LowerFilter*, WUDFRd.sys como reflector). No es FTDI, ni COM virtual, ni libusb. |
| Driver antiguo (XP) | `VCommUSB.sys`, driver WDM de kernel x86 (DriverWorks), solo para Win2k/XP. |
| Interfaz del dispositivo | GUID de interfaz **{75A835F4-D77D-4402-8585-C42247F25B76}**, referencia `vcommusb<n>`. IOCTL **0x22200C** (enviar), **0x222010** (leer resultado), **0x222014** (versión del driver). |
| DLL que abre el dispositivo | **`AWRoot/drv/GestComm.dll`** (SetupDi + CreateFileA + DeviceIoControl). PP2000 llega a ella a través de `APP/OUTILREP/EXE/CommCAL.dll`. Nadie más abre la Lexia 3. |
| Hallazgo clave | `VCommUsb.dll` **no es un simple paso a WinUSB**: implementa un protocolo de enlace propio (paquetes de ≤251 B de carga, cabecera con indicadores primero/último y secuencia, *checksum* = complemento de la suma, ACK 0x06 / NAK 0x15). Ese protocolo y la cabecera de comandos de GestComm son lo que hay que reimplementar. |
| Consecuencia para Windows 10/11 | Como la pila real ya es WinUSB, la herramienta propia puede ligar WinUSB (o libusb) a `VID_103A&PID_F008` y hablar desde modo usuario (`nusb`), sin ningún driver de Actia. Hay que reimplementar dos capas: enlace (`VCommUsb.dll`) y comandos VCI (`GestComm.dll`). |

---

## 1. Ficheros `.inf` / `.sys` / `.cat` de la Lexia 3

### 1.1 Inventario de los INF

| Fichero | Qué es |
|---|---|
| `Windows/inf/oem0.inf`, `oem1.inf` | Microsoft XPS Document Writer (impresora). Irrelevantes. |
| `Windows/inf/oem2.inf` | **Driver de Actia instalado en la VM.** Idéntico byte a byte a `AWRoot/extra/Drivers/Vista_7_8_10_x86_x64/dp/VCommUsb.inf` (`cmp`). |
| `Windows/inf/oem3.inf` | VMware SVGA 3D (vm3d). Irrelevante. |
| `APPLIC/DRIVER/ACTIAUSB.inf` | INF antiguo (v4.0.0.0, 2006) para Win2k/XP con el driver de kernel `VCommUSB.sys`. |

### 1.2 `oem2.inf` = `VCommUsb.inf` (Vista/7, x86 y x64)

Evidencia: `re_work/fs/Windows/inf/oem2.inf`, número de línea entre paréntesis.

- `Class=WdmUSB`, `ClassGUID={189d690b-ae78-47d0-9a31-aa1b2afbda55}` ("ACTIA USB Devices"), `DriverVer=06/16/2010,1.00.00`, proveedor "ACTIA Automotive".
- Identificadores de hardware (l. 20–33), iguales para `NTx86` y `NTamd64`:

| PID | Cadena del INF | Equipo |
|---|---|---|
| F000 | USB Com Board Driver | PSA XS (Lexia 3 "clásica") |
| F001 | USB Mesure Board Driver | placa de medida CMES |
| F002 | USB BBP Driver | BBP |
| F007 | USB PassThru Driver | PassThru+ XS |
| **F008** | **USB Com Board Evolution Driver** | **XS Evolution (la de la VM)** |
| FF08 | USB Com Board Evolution test Driver | variante de pruebas |

- Servicios (l. 62–107): `AddService=WUDFRd` (servicio del dispositivo, flag 0x2) y `AddService=WinUsb` (filtro); `KmdfService=WINUSB` (KMDF 1.9), `UmdfService=VCommUsb`, `UmdfLibraryVersion=1.9.0` (l. 86), `DriverCLSID={A67E3996-7BE3-4997-B6A9-2C7BDA745561}` (l. 87), `ServiceBinary=%12%\UMDF\VCommUsb.dll` (l. 88), `HKR,,"LowerFilters",...,"WinUsb"` (l. 91).
- Coinstaladores: `WudfUpdate_01009.dll`, `WdfCoInstaller01009.dll`, `WinUsbCoinstaller2.dll` (redistribuibles de Microsoft, en `dp/x86` y `dp/AMD64`).
- Catálogos (l. 13–14): `VCommUsbx86.cat`, `VCommUsbamd64.cat`.

Conclusión: **driver de función UMDF (modo usuario) sobre WinUSB**. Toda la E/S USB real la hace `WinUSB.sys`; `VCommUsb.dll` corre en `WUDFHost.exe`.

### 1.3 Variantes x86 / x64 y copia instalada

| Fichero | Arquitectura | Tamaño | Nota |
|---|---|---|---|
| `AWRoot/extra/Drivers/Vista_7_8_10_x86_x64/dp/AMD64/VCommUsb.dll` | x64 | 31 656 | `FileDescription` "WDF:UMDF ACTIA 1st Gen. USB Devices User-Mode 64 bits Driver", 1.00.00, PDB `e:\projets\vcommusb\vcommusb_v1.00.00_umdf\...\VCommUsb.pdb` |
| `.../dp/x86/VCommUsb.dll` | x86 | 29 608 | Misma lógica (ver §3) |
| `Windows/System32/drivers/UMDF/VCommUsb.dll` (en la imagen de disco, no en `fs/`) | x64 | 31 656 | **SHA-256 idéntico** al de `dp/AMD64` (extraído con `7z` al *scratchpad*). Es el driver que se carga en la VM. |
| `APPLIC/DRIVER/VCommUSB.sys` | x86 kernel | 40 576 | WDM, "VCommUSB driver" 4.0.0.0 (2006), DriverWorks (Compuware), PDB `E:\Projets\USB\VCOMMU~1.0\sys\objfre_wxp_x86\...`. Importa `USBD.SYS`. Solo XP; no hay versión x64. |

Exports de `VCommUsb.dll`: `DllGetClassObject`, `Microsoft_WDF_UMDF_Version` (lo normal en UMDF; la lógica se alcanza por interfaces COM).

### 1.4 Firma

- `vcommusbamd64.cat` / `vcommusbx86.cat`: firmados por **"ACTIA Automotive"** con un certificado de *GlobalSign ObjectSign CA* válido de 2009-02-23 a 2012-02-23 (cadenas `090223164326Z`/`120223164326Z` en el `.cat`). Atributo `OSAttr` = `2:5.1,2:5.2,2:6.0,2:6.1` (XP a Windows 7). Los catálogos incluyen también los coinstaladores.
- `VCommUsb.dll` lleva además una firma Authenticode embebida con **`TestCertforWDK`** (cadena en el propio DLL, offset ~0x5ad8 en x64).
- **HIPÓTESIS:** en Windows 10/11 este paquete se puede instalar con advertencias (UMDF 1.x sigue soportado y la firma por catálogo es de antes de 2015), pero no lo necesitamos: la herramienta nueva usará WinUSB directamente (§8).

### 1.5 Estado en el registro de la VM

En `Windows/System32/config/SYSTEM` (UTF-16, offsets en el fichero de la colmena):

- `USB\VID_103A&PID_F008&REV_0100` (0xae694c).
- `oem2.inf:Actia.NTamd64:VCommUsb_Install:1.0.0.0:usb\vid_103a&pid_f008` (0xb0ee14).
- Ruta de interfaz: `\\?\USB#VID_103A&PID_F008#7&25c389c1&0&2#{75a835f4-d77d-4402-8585-c42247f25b76}\vcommusb0` (0xb17d6c).
- Nombre de dispositivo: `USB Com Board Evolution Driver ( UMDF )` (0xb11b9c).
- El ID de instancia `7&25c389c1&0&2` lo genera Windows: **HIPÓTESIS** el dispositivo no publica número de serie USB (`iSerialNumber` = 0).
- **Ojo:** la VM viene de terceros. Estas entradas, `Majcom.log` y las trazas de `oud/` pueden ser de la interfaz del creador de la VM, no de la del usuario. Hay que confirmar el PID de la Lexia 3 propia con `lsusb -v -d 103a:` en el Linux anfitrión (solo lectura, sin software de Actia).

---

## 2. Interfaz del dispositivo (GUID, nombres, IOCTL)

### 2.1 GUID y nombres simbólicos

| Elemento | Valor | Evidencia |
|---|---|---|
| GUID de interfaz del driver UMDF | `{75A835F4-D77D-4402-8585-C42247F25B76}` | `dp/x86/VCommUsb.dll` @0x4cc, `dp/AMD64/VCommUsb.dll` @0x5e0, `AWRoot/drv/GestComm.dll` @0x371c8 (VA 0x100371c8), `APPLIC/COMMON/GestComm.dll` @0x2d088, `GestBBP.dll` @0xa444, `GestMes.dll` @0x15408. Ningún otro fichero de `APP/`, `APPLIC/`, `AWRoot/` ni `Users/` lo contiene (búsqueda binaria y de texto). |
| Cadena de referencia | `vcommusb%u` (UTF-16 en `VCommUsb.dll`), `vcommusb` / `vcommusb%lu` en GestComm (0x100377cc/0x100377d8) | Coincide con el `\vcommusb0` del registro |
| Clase de instalación | `{189d690b-ae78-47d0-9a31-aa1b2afbda55}` | `oem2.inf` y `ACTIAUSB.inf` |
| Driver XP | `\DosDevices\` + `VCommUSBDevice` + unidad; tabla `VCommUSBUnitsTable` en el registro | Cadenas UTF-16 de `VCommUSB.sys` (0x68f4, 0x177c, 0x4bc); GestComm abre `\\.\VCommUSBDevice` (0x376b8) y lee `System\CurrentControlSet\Control\VCommUSBUnitsTableX` (0x376f8) |
| Otros drivers que GestComm sabe abrir | `\\.\VComUSB2%d` (driver "VComUSB2", 0x37594), `\\?\usb#vid_103a&pid_0003` (PassThru XS) | Cadenas de `AWRoot/drv/GestComm.dll` |
| GUID genérico | `{A5DCBF10-6530-11D2-901F-00C04FB951ED}` (GUID_DEVINTERFACE_USB_DEVICE) | Construido en la pila en GestComm 0x100122f7; lo usa `CPassManager::GetImeNbInterfacesList` para la PassThru XS, no para la Lexia 3 |

Enumeración en GestComm: `push 0x100371c8` (GUID) + flags `0x12` (DIGCF_PRESENT | DIGCF_DEVICEINTERFACE) → `call [SetupDiGetClassDevsA]` en 0x1002f16d. La misma función usa las cadenas `vcommusb`/`vcommusb%lu`. GestComm filtra las rutas por `vid_103a&pid_f000/f001/f002/f007/f008` y `ff00/ff01/ff02/ff07/ff08` (cadenas 0x34988–0x34a30).

### 2.2 Códigos IOCTL

Todos son `CTL_CODE(FILE_DEVICE_UNKNOWN=0x22, función, METHOD_BUFFERED, FILE_ANY_ACCESS)`.

| IOCTL | Función | Uso | Evidencia |
|---|---|---|---|
| **0x22200C** | 0x803 | **Enviar comando** (GestComm lo llama `IOCTL_SEND_COMMAND`) | UMDF x86 `FUN_10002ab0` → `FUN_10002802`; x64 `sub r9d,0x22200c` en 0x180002e14; GestComm: `push 0x22200c` en 0x100075ca, 0x10007f47, 0x100090fa, 0x10013b9c, 0x10029e5e, 0x1002e264; cadena `DeviceIoControl IOCTL_SEND_COMMAND, ret = %d ...` (0x37438) |
| **0x222010** | 0x804 | **Leer resultado** (`IOCTL_GET_RESULT`) | UMDF `FUN_100028f8`; cadena `DeviceIoControl IOCTL_GET_RESULT, RL_StatusFirm = %d` (0x374fc) |
| 0x222014 | 0x805 | Versión del driver: devuelve `"VCommUSB UMDF Driver V1.00.00"` (x86) | UMDF `FUN_10002ab0`; en el `.sys`, `sprintf("VCommUSB Driver %s")` |
| 0x222004, 0x222008 | 0x801, 0x802 | Solo en el driver de kernel XP (mismo manejador). **HIPÓTESIS:** reset/estado | `VCommUSB.sys` 0x122e7 (`sub eax,0x222004` y restas de 4) |
| 0x222402, 0x222406, 0x22240E | 0x900, 0x901, 0x903 (METHOD_OUT_DIRECT) | Usados por GestComm en otros enlaces. **HIPÓTESIS:** VComUSB2 o Bluetooth | GestComm 0x100261aa, 0x100265f8, 0x1002d06b, 0x1002d425, 0x1002d934 |
| 0x220003 | — | `IOCTL_INTERNAL_USB_SUBMIT_URB` estándar (el `.sys` habla con `usbd`) | `VCommUSB.sys` 0x12bf5 |

GestComm no importa `ReadFile` ni `WriteFile`: toda la comunicación con la Lexia 3 pasa por estos dos IOCTL.

### 2.3 Buffer del IOCTL 0x22200C (cabecera de comando VCI)

De `FUN_10002802`/`FUN_10003a43` (UMDF x86) y de GestComm `FUN_10013630` (envío por Bluetooth, mismo formato) y `FUN_1002e1a0` (lectura del número de serie por USB):

```
offset  tamaño  campo (nombre según los logs de GestComm)
0       1       "Code cal": canal/ECU de destino; 0x00 = la propia VCI (comando de sistema)
1       1       "Code Com": código de comando (ver SUPER.PC, §6.2)
2       1       indicador de bloque: 0xAA = último bloque, 0x55 = siguen más (HIPÓTESIS sobre los nombres; 0x55 está en FUN_10013630, 0xAA en FUN_1002e1a0)
3       1       relleno (FUN_1002e1a0 no lo inicializa)
4       4 (LE)  timeout en ms (si Code cal = 0, GestComm lo toma de la columna 3 de SUPER.PC)
8       4 (LE)  longitud de datos (máx. 8012 = 0x1F4C; el driver rechaza ≥ 0x1F4D con estado 0x39)
12      n       datos
```

Ejemplo real (GestComm `FUN_1002e1a0`, "m_GetIDAssociatedWith XS_USB"): `00 09 AA xx | 88 13 00 00 | 02 00 00 00 | 16 06` es decir, Code cal 0, comando 0x09 ("LECTURE EEPROM" en SUPER.PC), timeout 5000 ms y 2 bytes de datos (0x16, 0x06). A continuación, IOCTL 0x222010; si la respuesta mide 26 bytes, GestComm hace `atoi()` en el offset 0x14 (número de serie en ASCII tras una cabecera de respuesta de 20 bytes).

Salida de 0x22200C: 8 bytes de estado (`u16` estado de comunicación, `u16` estado del firmware = byte 0x0E de la cabecera de respuesta, `u32` tamaño de la respuesta). La entrada de 0x222010 es ese tamaño (4 bytes); la salida es la respuesta completa con su cabecera de 20 bytes.

---

## 3. Protocolo de enlace dentro de `VCommUsb.dll` (camino crítico)

`VCommUsb.dll` trocea y confirma los bloques él mismo. Decompilación (Ghidra, x86) de las funciones del camino de envío:

| Función (x86) | Qué hace |
|---|---|
| `FUN_10002ab0` | Despacho de IOCTL (0x22200C / 0x222010 / 0x222014; otro → `0x80070001`) |
| `FUN_10002802` | Valida el buffer (≥12 B de cabecera, longitud < 0x1F4D) y llama a `FUN_10003360` |
| `FUN_10003a43` | Construye la **trama USB**: cabecera de 20 bytes = `[0]=Code cal, [1]=Code Com, [2..3]=longitud (u16 LE), [4]=indicador de bloque, [5..19]=0` + datos (búfer de 0x1F60 = 8032 B) |
| `FUN_100031e2` | Transacción: envía con la operación **0x40**; sondea con **0x41** hasta recibir `'B'` (0x42) sin indicador pendiente; pide el resultado con **0x43** y lo recibe con `FUN_10002fd9` |
| `FUN_10002bef` | Número de paquetes = `ceil(longitud / 0xFB)`: **251 bytes de carga por paquete** |
| `FUN_10002c33` | Byte de control: `0x80` en el primer paquete, `0x40` en el último, `\|` contador de secuencia de 6 bits (`& 0x3F`) |
| `FUN_10002c57` | Bucle de envío por paquetes: `[op][param][len+1][ctrl] + carga`, reintentos y control de *timeout* |
| `FUN_10002ba0` + `FUN_10003b16` | Añade el *checksum*: **complemento a uno de la suma de 8 bits** de los bytes del paquete |
| `FUN_10003761` | Lee la respuesta (`FUN_10003b61`, lectura de 0x40 = 64 bytes) y la clasifica: **0x06 ACK**, **0x15 NAK**, **0x42 'B'**, **0x44 'D'**; otra → error 0xE9/0xFA |
| `FUN_10002fd9` | Recepción por trozos de la respuesta, hasta 0x1F60 B, con ACK/NAK y hasta 3 reintentos |
| `FUN_10003ab5` / `FUN_10003b61` | Escritura/lectura en tubería con *timeout* (`FUN_100020ed` / `FUN_10002244`, llamadas COM a WUDF). **HIPÓTESIS:** tuberías *bulk* IN/OUT de 64 B (USB full speed) |
| `FUN_10003360` | Traduce los errores de enlace a códigos de estado: 0x01→0x98, 0x02→0x99, 0x0B→0x9D, 0xE7→0x97, 0xE8→0x9A, 0xE9→0x9B, 0xFA→0x9C, 0xFD→0x66; además 0x33 (sin búfer), 0x35 (error de escritura), 0x37 (error de lectura), 0x38 (fallo general), 0x96 (*timeout*/cancelado), 0x64 `'d'` |

El x64 tiene la misma lógica: `imul eax,eax,0xfb` (0x18000331a), `cmp edx,0x1f60` (0x180003993), etc. El driver de kernel XP también: `mov esi,0xfb` (0x10753), `push 0x1f60` (0x10a33), `cmp [ebx+8],0x1f4c` (0x11c60), comparaciones con 0x06/0x15/0x44 (0x10fec–0x11000). **Hay dos implementaciones independientes del mismo protocolo para contrastar.**

**HIPÓTESIS** sobre el formato exacto de cada paquete (orden de campos, significado del segundo byte, endpoints): el código lo sugiere, pero se fija con la primera captura USB (§9).

---

## 4. DLL de usuario que abren el dispositivo

### 4.1 Cadena de llamadas (PP2000 → Lexia 3)

```
APP/OUTILREP/EXE (PP2000)
  └─ APP/OUTILREP/EXE/CommCAL.dll         (componente pp2000; commCAL.ini: Gestcomm_Path=\AWRoot\drv)
       └─ AWRoot/drv/GestComm.dll          (Gestcomm.ini: [USBComm] LinkType=USB, DriverType=KLCAN,
            │                               ToolName=XS, SysCmdFile=super.pc, MaxBlockSize=8012, PingTime=1000)
            ├─ SetupDiGetClassDevsA({75A835F4-...}) → CreateFileA(\\?\usb#vid_103a&pid_f008#...\vcommusb0)
            └─ DeviceIoControl(0x22200C / 0x222010)
                 └─ WUDFRd.sys → WUDFHost: VCommUsb.dll (UMDF) → WinUSB.sys → USB → Lexia 3
```

Evidencia: `APP/OUTILREP/EXE/commCAL.ini` (`Gestcomm_Path=\AWRoot\drv`), cadena `\gestcomm.dll` en `APP/OUTILREP/EXE/CommCAL.dll` y los nombres de exports de GestComm que importa por cadena. Diagbox usa la misma DLL: `AWRoot/bin/common/commCAL.ini` (`[DriverManager] Name=Gestcomm.dll`, `Path=\AWRoot\drv\`).

Quién más carga GestComm (búsqueda de la cadena `gestcomm`): `APP/LEXIA/EXE/CommCAL.dll` y `winlex.exe` (Lexia), `AWRoot/bin/common/CommCAL.dll` y `CommVEH32.dll`, `AWRoot/bin/launcher/LctPOLUX.exe`, `AWRoot/drv/{BTPair,MajDevice,PCMToJ2534,VCIAccess}.dll` y `APPLIC/LEXIA/MajAppCom/{MajAppCom.exe,majcom.dll}` (con `APPLIC/COMMON/GestComm.dll`).

### 4.2 `AWRoot/drv/GestComm.dll` (v410.9, 2019; PDB `d:\Sources\Gestcomm\NoDebug\XP\GestComm.pdb`)

Exports (64): `_BoardGetInfo[MVCI]`, `_ChargeOneProtocolFile[MVCI]`, `_ChargeProtocolFile[MVCI]`, `_Clean[MVCI]`, `_CleanupXS`, `_CloseCommSession[MVCI]`, `_CreateRouter[_Exp]`, `_DeleteCmdID`, `_EnumCommDrivers[Exp]`, `_GetCmdBlockResult`, `_GetCmdBlockStatus`, `_GetCmdID`, `_GetCommSessions`, `_GetDevices`, `_GetLastStatus`, `_GetProgress[MVCI]`, `_GetResult[MVCI]`, `_GetStateCurrentVCI`, `_InitDevice`, `_InitialiseCommBoard[_Exp][MVCI]`, `_InitialiseDevice`, `_IsDeviceResetted`, `_LoadCommDrivers[_Exp]`, `_LockDevice`, `_MesureTension[MVCI]`, `_OpenCommSession[MVCI]`, `_RemoveECU[MVCI]`, `_ResetCommBoard[_Exp][MVCI]`, `_ResetDevice`, `_RouteECU[MVCI]`, `_SendCmdBlock`, `_SendCommand[MVCI]`, `_SendECUDataBlock`, `_SetBoardInfo[MVCI]`, `_SetCallBack`, `_SetCurrentVCI`, `_SetDeviceInfo`, `_SetPlusVBat[MVCI]`, `_Test_Communication[MVCI]`, `_UnlockDevice`.

**Subconjunto que usa PP2000** (cadenas de `APP/OUTILREP/EXE/CommCAL.dll`): `_CreateRouter`, `_InitialiseCommBoard`, `_ResetCommBoard`, `_CleanupXS`, `_OpenCommSession`, `_CloseCommSession`, `_GetCommSessions`, `_SetPlusVBat`, `_Test_Communication`, `_MesureTension`, `_BoardGetInfo`, `_RouteECU`, `_RemoveECU`, `_ChargeProtocolFile`, `_ChargeOneProtocolFile`, `_SendCommand`, `_GetResult`. **Esta es la API que hay que reproducir con exactitud.**

Imports relevantes: `SETUPAPI!SetupDiGetClassDevsA/EnumDeviceInterfaces/GetDeviceInterfaceDetailA/DestroyDeviceInfoList`, `KERNEL32!CreateFileA/DeviceIoControl/CreateFileMappingA/MapViewOfFile` (memoria compartida entre procesos: `SHAREDMEM_GestCOM`, `ACTIA_CommSessions_FileMapping`, `SHAREDMEM_VCIState%s%ld`), `GetPrivateProfileStringA` (ini).

Clases internas ("drivers" de comunicación) según las cadenas: `CUSBCommDriver` (`\\.\VCommUSBDevice`, XP), `CUSBGenDriver` (UMDF por GUID; **HIPÓTESIS:** es la que se usa en la VM), `CUSB2CommDriver` (`\\.\VComUSB2%d`), `CASCommDriver` (`VCommAS.dll`: `AS_Init/AS_DeviceIoControl/AS_Close`), `CBTCommDriver` (`VCommBT.dll`), `CRS232CommDriver` (`VPassRS2.dll`), `CPThrCommDriver` (J2534 `PassThru*` + `GestProt.dll`), `CRFCommDriver` (`Routeur.dll`), `CISACommDriver` (`_DRV_Gest_Cmd`…, placa ISA antigua) y `CSimuCommDriver` (`SpyAndSim.dll`, clave `Software\Actia\SpyAndSim`, funciones `_SAS_*`). `CProtocolV2::BuildFrame` registra los campos `id`, `blockInd`, `canalID`, `cmdCode`, `dataLength` y `timeout`. Además, un hilo `ThreadPingVCI` envía un comando cada `PingTime` ms (1000), así que **aparecerá tráfico periódico en las capturas**.

### 4.3 Otras DLL que abren dispositivos Actia (no la Lexia 3)

| DLL | Dispositivo | Nota |
|---|---|---|
| `AWRoot/bin/fi/GestBBP.dll` (+`Drv_BB32.dll`) | BBP (PID F002) | Mismo GUID e IOCTL 0x22200C/0x222010; también 0x222004/08/1C/20. `GestBBP.ini`: `MaxBlockSize=984`, `SysCmdFile=superbbp.pc` |
| `AWRoot/bin/fi/GestMes.dll` (+`Mesure32.dll`) | Placa de medida CMES (PID F001) | Mismo GUID e IOCTL; `MaxBlockSize=2570`, `supermes.pc` |
| `AWRoot/bin/fi/UsbDrv.dll` | `\\.\DiagCom0`, `\\.\DiagMes0` (ASDE/MMC, otro driver) | Exports `Ouvrir/Fermer/Ecrire/Lire/LireVersion/LireConfiguration/ModificationConfiguration/DetectionCarte`; IOCTL 0x222000/04/08. No es la Lexia 3 |

---

## 5. `AWRoot/bin/fi`: mapa por familias

**`fi` no significa "firmware/fonctions interface".** Es el directorio del *Flowchart Interpreter* de Diagbox: el log dice `Initializing subsystem: FlowchartInterpretor` y el ejecutable es `AWFInterpreter_vc80.exe`. Las DLL de `cache/` salen de los paquetes `bndl/*.bndl` (108) que carga un cargador OSP (`osp.core.BundleLoader ... Same or newer version of library found in cache`).

| Familia | Ficheros | Papel | Nivel |
|---|---|---|---|
| Núcleo AWF | `AWFInterpreter_vc80.exe`, `AWCore`, `AWCtxt`, `AWMMIMngr`, `AWNotif`, `AWSssPrx`, `Stream`, `ExpressionInterpreter`, `FncXML`, `GUI_DescrLibU`, `VDA`, `fr.actia.AWF.tags.core` | Motor de diagramas de Diagbox | C |
| Trazas | `AWTraceMngr_vc80.dll`, `XMLTraceGenU_vc80.dll`, `cache/ECUCommTraceU_vc80.dll` (+`LogConfigFile.xml`) | Generan y **cifran** las trazas `traceTool` (§7) | B |
| Tags (plugins) | `cache/fr.actia.AWF.tags.*` (ECUComm, DiagObjECUComm, DiagScreen, GuiPSA, MMI, MathAndLogic, Measure, Modernisation, Supervisor ×2, VehMaintenance, WebSocketSrv, Xpert), `TagMngr`, `services.FAC` | Funciones de Diagbox | C, salvo `PortailPSA` (B: lanza PP2000/Lexia con `C_Tag_LaunchPSAData` y contiene `CheckVCIPresence`/`DBX_UpdateVCI`) |
| Librerías de diagnóstico de Diagbox | `cache/ATProcessor`, `AWECUFrames`, `AWVehDataLibU`, `DTC32`, `DTCDataLibU`, `DTCProcessor`, `FncCom`, `FncMPM`, `GreenLibLibU`, `IdentificationDataLibU`, `MpmXmlLogger`, `ACReportLibU`, `FaultLogReportLibU`, `NvpReportLibU` | Pila ECU propia de Diagbox (sobre `actbd32fbvc.dll`); PP2000 no la usa | C (revisar si la fase 1 demuestra que el 307 pasa por aquí) |
| Hardware Actia que no es la Lexia | `GestBBP`, `Drv_BB32`, `GestMes`, `Mesure32`, `UsbDrv`, `IrMid32`, `BTEnum.exe`; tablas `SUPERBBP.PC`, `SUPERMES.PC` | Otras placas | C |
| Licencias, actualizaciones, red y terceros | `actialc` (exports ofuscados), `cache/KeyMgt`, `UpdInter`, `adn/*` (libadn + Qt5), `EDiagServices`, `SeravAccess`, `cache/POLUX_OA`, `stdsoap2`, `libeay32`/`ssleay32`, `cache/wkhtmltox`, `TurboDiag.exe` (herramienta .NET de licencia de terceros: **no ejecutar**) | — | C |

`AWRoot/bin/fi/APPDIAG.SYS` **no existe**, ni en `re_work/fs` ni en la imagen de disco (`7z l /var/tmp/can-re/disk_C.ntfs | grep -i appdiag` no devuelve nada). Los únicos `.sys` extraídos son `APPLIC/DRIVER/VCommUSB.sys` y `AWRoot/dtwr/cfg/config.sys`, que no es un driver: es un XML cifrado (XML-Enc AES-256-CBC) de configuración de Diagbox.

---

## 6. Firmware de la interfaz y juego de comandos de la VCI

### 6.1 Imágenes de firmware (no PE; no figuran en `binarios.csv`)

| Fichero | Cabecera / contenido | Nota |
|---|---|---|
| `AWRoot/dtrd/firmware/appli.com` (200 358 B) | `APPLI_XS_Fuji_` `P106138A` `V4.4.0` `@ACTIA` `17.09.20` | **Idéntico** (SHA-256 `711475681d7e…`) a `APPLIC/LEXIA/MajAppCom/APPLI software/FIRMWARE Diagbox 9.91 - 4.4.0.com`. Entropía de ~6,7 bits/byte: **HIPÓTESIS** código sin cifrar o con poca compresión. "Fuji" sugiere un micro Fujitsu (**HIPÓTESIS**) |
| `APPLI software/FIRMWARE Diagbox 9.68 - 4.3.7.com`, `... 7.57 - 4.3.2.com` | Mismo formato, versiones 4.3.7 y 4.3.2 | Firmware de otras versiones de Diagbox |
| `APPLI software/firmware_nlc_pour flash serial B to C.com` | `VCI updater V1.0.3 @NLC 13.04.13` | Herramienta de clones para cambiar el número de serie de "B" a "C" (`tuto.txt`). **No usar nunca** (regla 8) |
| `AWRoot/dtrd/firmware/fw_Add_ON_BT-lpc2468-FLASH.bin` + `.ver` (`crc=2218`, `version=1.2.5`) | Tabla de vectores ARM (`18 F0 9F E5`…) | Firmware del Add-On Bluetooth (NXP LPC2468). Irrelevante |
| `MCB2300-lpc2378-FLASH.rst` (92 B) | Binario | Asociado al flasheo LPC (`LpcFlash.dll`). Irrelevante |

Las herramientas que leen o escriben el firmware son `majcom.dll` (`_GetVersionComposant_COM`, `_GetReferenceBoard_COM`, `_TelechargeComposant_COM`, `_UpdateFirmwareAB`, `_MAJ_FPGA`), `MajDevice.dll` (`StartFwFlash`, `DownloadDevice`, `GetFwVersion`; la carga `AWRoot/bin/common/VCIManager_vc80.dll` según `VCIManager.xml`) y el tag `PortailPSA` (`DBX_UpdateVCI`). **Riesgo (regla 8):** la última sesión de `Majcom.log` (2021-03-02) lee `APPLI_XS_Fuji_ P106138A V4.3.7` y la referencia de placa `921815 C/`, mientras que Diagbox 9.91 trae la 4.4.0. **HIPÓTESIS:** al conectar, Diagbox puede proponer actualizar el firmware; hay que rechazarlo.

### 6.2 `SUPER.PC`: tabla de comandos de sistema (Code cal = 0x00)

`AWRoot/dtrd/comm/data/SUPER.PC` (CP437; Gestcomm.ini `SysCmdFile=super.pc`). Columnas: Code cal | Code Com | timeout (ms, **HIPÓTESIS** por cómo lo usa GestComm `FUN_1000e5f0`) | descripción. Selección:

| Com | Timeout | Descripción |
|---|---|---|
| 00 | 20 | BOOT - AUTOTEST RAM / DEVERROU. EEPROM |
| 01 | 4000 | BOOT/APPLI - ECHO |
| 03 | 100 | APPLI - SAUT APPL n |
| **04** | 100 | **APPLI - DESCRIPTEUR PROTOCOLE P_\*.68K** |
| **05** | 100 | **APPLI - DESCRIPTEUR DE CONFIG. C_\*.68K** |
| 06 | 100 | APPLI - DESCRIPTEUR PROTOCOLE FLASHCODE |
| 07 | 150 | APPLI - RETOUR AU BOOT (RESET) |
| 08 / 09 | 100 | APPLI - ECRITURE / LECTURE EEPROM |
| 0A | 40 | APPLI - IN/OUT NUMERIQUE |
| 0B | 40 | APPLI - VOLTMETRE |
| 0E / 0F / 10 | 100 | APPLI - DESCRIPTEUR BLOC / TEMPO / COMMUNI. BOSCH (\*.BLC, \*.TPS, \*.CMM) |
| 11 | 100 | APPLI - VITESSE DE COMMUNICATION |
| 16 | 100 | APPLI - DECRIPTEUR PROTOCOLE BIN |
| FA/FB/FC/FF | 100–4000 | Versiones (appli FLASH2-RAM, FLASH1-FLASH, boot, appli en curso) |
| FD / FE | 100 | DEBUGGER CAUSE RESET / STATUS DE COMMUNICATION |
| 30 / 70 | 500 / 10000 | DOWNLOAD - TELECHARGEMENT \*.COM XS / BOOT2 (**flasheo: no usar**) |
| 77 | 300 | APPLI - RESET SPECIAL |
| 58–62 | 300 | PIC (banner, voltímetro, relé, borrar, flashear) |
| BB | 100 | APPLI - ATAL COMMAND |
| AB | 100 | COMMANDE PASSERELLE |

`APPLIC/LEXIA/DATA/SUPER.PC` solo cambia el timeout de 00/30 (10000). `AWRoot/drv/CANTOY.pc` usa Code cal `FF` (`<GENERIQUE_HN>`, `<GENERIC_NO_REP>`, `<TELECHARGEMENT>`, `<STATUS>`, `<MODE_CMD_GEN>`).

**HIPÓTESIS de trabajo:** la Lexia 3 lleva un intérprete de protocolos. El PC le carga un descriptor de protocolo (comando 04, ficheros `P_*.68K`/`.pro`) y uno de configuración (05, `C_*.68K`); después, cada `RouteECU`/`SendCommand` lleva "Code cal" = ECU/canal enrutado. Encaja con los exports de GestComm (`ChargeProtocolFile`, `RouteECU`, `SendCommand`, `GetResult`).

---

## 7. Trazas: qué hay y qué se puede usar en la fase 3

| Fuente | Qué es | ¿Registra tráfico de la interfaz? |
|---|---|---|
| `oud/traceActia/traceFI/AWFInterpreter_vc80.log.*` (2 ficheros) | Log de arranque de Diagbox (POCO): carga de *bundles* y servicios (`fr.actia.AWF.ECUCommService`) | No. Solo sirven para ver qué módulos se cargan |
| `oud/traceActia/traceTool/Trace_2021-02-21-*.xml` (2 ficheros, uno de 172 k líneas) | `RTExecLog` de Diagbox 09.91 con bloques `<EncryptedData>` **XML-Enc AES-256-CBC** | **HIPÓTESIS:** sí, a nivel ECU (`LogConfigFile.xml` pone el *logger* `Content.ECUCOM` en `debug`; `ECUCommTraceU` define `CECUFrame`). Hace falta la clave, que debería estar en `AWTraceMngr_vc80.dll` (`C_TraceManager::CipherData`) o en `DataCrypt_vc80.dll` (fuera de este alcance). Solo cubre flujos de Diagbox, no de PP2000 |
| Resto de `oud/traceActia/*` (`traceCOM`, `traceMMI`, `PartialTrace`, …), `oud/traces`, `oud/portfolio` | Directorios vacíos | No. **HIPÓTESIS:** `traceCOM` es el destino de las trazas de comunicación cuando se activan |
| Log propio de GestComm | Claves `MaxBytesToLog`, `LogMinLevel`, `LogMaxNbFiles` y `LogMaxFileSize` leídas del ini (0x1001d972…); ficheros `TraceDriverManager%ld_%hd-%02hd-%02hd_.log` y `Log_Gestcomm.txt`; mensajes `Log received data from firmware including header:` y `Data to send` | **Sí, a nivel de comando VCI**, con cabecera. **HIPÓTESIS:** se activa en `Gestcomm.ini [COMMBOARD]` con `LogMinLevel=TRACE` (niveles `UNDEFINED,NO,FATAL,ERROR,WARN,INFO,DEBUG,TRACE`, como en `VPassRS2.ini`) |
| `AWRoot/drv/vci1417.exe` (VCi.exe de Actia) | CLI de prueba de la VCI sobre `VCIAccess.dll`: `/l` (log de comunicación), `/L` (log de acceso a la DLL), `/h:x` (protocolo), `/p:x` (pin de la toma OBD), `/k:x` (tipo de apertura de sesión), `/u` (Vbat, +APC, VIN) | Genera tráfico controlado y su propio log. **Solo opciones de lectura** (`/u`, `/c` lectura de averías, `/j`); `/i`, `/r`, `/t`, `/tc` y `/s` escriben (regla 6) |
| Gancho `SpyAndSim` de GestComm | Si existe `HKLM\Software\Actia\SpyAndSim\ApplicationPath`, GestComm carga `SpyAndSim.dll` (`_SAS_GetMode`, `_SAS_SendCommand`, `_SAS_GetResult`, …) | **HIPÓTESIS:** una DLL propia con esas funciones, dentro de la VM, registraría todas las llamadas de alto nivel. No está en la instalación |
| Captura USB | `usbmon` + Wireshark en el Linux anfitrión mientras VMware pasa la Lexia 3 a la VM, o USBPcap dentro de la VM | Sí, a nivel de paquete. Es la vía principal |

---

## 8. Pistas sobre formato de trama y protocolos

- **Cabecera de comando VCI** (12 B, §2.3) y **trama USB** (cabecera de 20 B, §3): ver arriba. *Checksum* = `~Σbytes`. ACK 0x06 / NAK 0x15.
- **Protocolos que conoce la VCI** (`vci1417.exe`, ayuda de `/h:x`): 1 KWP 2000 PSA (línea K), 2 PSA2 9600 baudios (línea K), 3 DIAGonCAN PSA, 4 KWP2000 Toyota, 5 ISO9141-2, 6 KWP2000 Fiat, 7 KWPonCAN Fiat, 8 KWPonCAN MMC, 9/10 UDSonCAN MCV HS/LS, 11 UDS PSA, 12 LIN 2.1, 13 KWP on K MMC, 14–16 Toyota, 17 FULL UDS PSA. Aperturas de sesión (`/k:x`): fast init, init a 5 baudios, **"Fast/Slow init BSI + 2180 (pour UCE VAN des véhicules PSA)"** (relevante para el 307 con BSI VAN), trama libre y sin apertura. Temporizaciones configurables: W5, P2max, P3min, P4, STmin y N_Br. Velocidades de la línea K: 9600, 10400, …, 62500. Vías de la toma OBD según protocolo: `2, 6, 7, 9 a 14` (línea K), `17=CANDIAG`, `18=CANIS`, `47/48` (CAN baja velocidad); medida de tensión en el pin 1 (+APC) y el 16 (Vbat). Cadenas: `Architecture vehicule : Bi VAN/CAN PSA`, `Full CAN PSA`, `Inconnue (Pas de reponse BSI sur les lignes K et CAN)`.
- **Descriptores de protocolo** en `AWRoot/drv/`: `P_*.68K` en ASCII (`P_PSA2.68K`, `P_5B*.68K` = init a 5 baudios, `P_FAST*.68K` = fast init; registros `WDD011`, `PDD011`…), `.pro` binarios (`P_CAN.pro`, `P_KWPOnCAN.pro`, `P_CanUds.pro`, `P_UDSCQCA.pro`, …) y configuración `C_*.68K` (`DD0104K--+1KL--NXX...`). `pt4xsev.dll` los interpreta en el PC para J2534 (`ProtocolDescriptor.cpp`, `initKWP200_PSA`, `initISO15765`), así que es la mejor fuente para su semántica.
- **Comparams CAN** en `GestProt.dll`: `CP_CanPhysReqId`, `CP_CanRespUSDTId`, `CP_CanFillerByte`, `CAN_DIAG`, `CAN_IS`, …; `AWRoot/dtrd/comm/data/PDUDescriptor_File_CAN_CORE_XS.xml` (`ISO_14230_3_on_ISO_15765_2`, *tester present* `0x3E`).
- **Códigos de estado de GestComm**: `sg` (general) / `sc` (comunicación). Ejemplos de `Majcom.log`: `_OpenCommSession NOK Report com = 30 - Report general = 1`, `CompteRendu com = 37/51/3 … général = 104`. Los códigos del driver están en §3.
- Fuera de este alcance pero relacionado: `AWRoot/dtrd/comm/Cal*.dll` (532 DLL "calculateur", componente `diagbox-datos`), `CodesDIAG.xml` (familias de ECU por tipo de protocolo `KL`…), `BSI.INI`, `LISTEINI.INI` (familias de LID `C0,B0,D0,A0,83`).

---

## 9. Implicaciones para la herramienta propia (Windows 10/11 x64)

1. **Sin driver de Actia.** El dispositivo es USB de clase de fabricante y en la VM ya funciona sobre WinUSB. Basta un INF de WinUSB propio para `USB\VID_103A&PID_F008` (o Zadig/libwdi en pruebas) y `nusb`/WinUSB en modo usuario. **HIPÓTESIS:** hay un par de *endpoints bulk* IN/OUT; se confirma con `lsusb -v -d 103a:f008` en el anfitrión Linux.
2. **Capa de enlace** (`transport-lexia3`): reimplementar desde la especificación de §3 (troceo en 251 B, control 0x80/0x40/secuencia, `~Σ`, operaciones 0x40/0x41/0x43, ACK/NAK/'B'/'D', reintentos y *timeouts*).
3. **Capa de comandos VCI**: cabecera de 12 B → trama de 20 B; comandos de sistema de `SUPER.PC`; carga de descriptores (04/05); enrutado (`RouteECU`) y `SendCommand`/`GetResult` como los usa PP2000.
4. **Firmware:** no tocarlo (comandos 0x02, 0x30, 0x70 y 0x80; `majcom`, `MajDevice`, `DBX_UpdateVCI`). Leer la versión con 0xFF/0xFA–0xFC es seguro (**HIPÓTESIS**).

---

## 10. Pistas para la fase 1 y la fase 3

Ficheros que conviene analizar después, por orden de prioridad:

1. **`AWRoot/extra/Drivers/Vista_7_8_10_x86_x64/dp/x86/VCommUsb.dll`** (A) y su gemelo x64. Es el protocolo de enlace USB completo en unas 30 funciones. Falta documentar `FUN_100034a8/3502/3568/35bc` (respuestas ACK/NAK/B/D), `FUN_10003642`, `FUN_10003839/38d7` (recepción) y la preparación de tuberías (`OnPrepareHardware`: endpoints, tamaños). Es la base de `transport-lexia3`.
2. **`AWRoot/drv/GestComm.dll`** (A). La API usada por PP2000 (17 exports), la construcción de la cabecera de 12 B (`FUN_10013630`, `FUN_1002e1a0`, `CProtocolV2::BuildFrame`), el uso de `SUPER.PC` (`FUN_1000e5f0`), `ChargeProtocolFile`/`RouteECU`, el hilo de *ping* y los códigos de estado. Hay que renombrar en Ghidra (`re_work/ghidra/drivers-usb/`).
3. **Captura USB de referencia** (fase 3): `usbmon` en el anfitrión con la VM arrancada. Primero solo conectar la interfaz y abrir Diagbox (*ping*, versión, número de serie); después PP2000 → 307 (BSI). Contrastar con §2.3/§3.
4. **`AWRoot/drv/vci1417.exe` + `VCIAccess.dll`** (B). Dentro de la VM, `VCi.exe /u` y `/h:1 /k:2` (KWP2000 PSA con BSI VAN, solo lectura) dan tráfico mínimo y controlado y un log propio (`/l`). `VCIAccess` muestra la secuencia `_openSession → _bindProtocol → _changeComParam → _writeAndRead`.
5. **`APP/OUTILREP/EXE/CommCAL.dll`** (componente pp2000, fuera de este alcance). Es el punto exacto donde PP2000 llama a GestComm: qué protocolo carga, qué `RouteECU` y qué `SendCommand` hace para cada centralita del 307.
6. **`AWRoot/drv/pt4xsev.dll`** (B) + `AWRoot/drv/P_*.68K`/`*.pro` + `GestProt.dll`. Semántica de los descriptores de protocolo (KWP2000 PSA, ISO 15765, temporizaciones), necesaria para saber qué cargar en la VCI.
7. **Log de GestComm** (`Gestcomm.ini`: `LogMinLevel`, `MaxBytesToLog`). Activarlo en la VM antes de capturar da a la vez la vista de comando VCI y la de USB. Confirmar las claves leyendo `FUN_1000ba00` y la función que llama en 0x1001d950.
8. **`APPLIC/DRIVER/VCommUSB.sys`** (B). Segunda implementación del mismo enlace, útil para resolver dudas del UMDF.
9. **`AWRoot/bin/fi/AWTraceMngr_vc80.dll`** (B, + `DataCrypt_vc80.dll`). Si la clave AES es estática, las trazas `traceTool` cifradas pasan a ser una fuente de tramas ECU (solo flujos de Diagbox).
10. **`AWRoot/drv/MajDevice.dll`, `APPLIC/LEXIA/MajAppCom/majcom.dll`, tag `PortailPSA`** (B). Solo para saber qué comandos son de flasheo y no enviarlos nunca, y cuándo propone Diagbox actualizar la VCI (regla 8).
