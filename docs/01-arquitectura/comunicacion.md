# Fase 1 · Cadena de comunicación de PP2000 (COMMVEH → CommCAL → GestComm → driver)

Área: desde la capa «vehículo» de PP2000 (`APP/OUTILREP/EXE/COMMVEH.DLL`) hasta la frontera con el driver USB de la Lexia 3 (`DeviceIoControl` sobre `VCommUsb.dll`).
Prioridad: **307 VAN** (vehículo interno `307`, `VEHID=24` en `GPC_PP2000.FDB`).
Método: solo estático (Ghidra 12.2 headless, proyecto `re_work/ghidra/fase1-comunicacion/`) más las trazas reales de PP2000 que trae la VM (`APP/OUTILREP/EXE/DbgOut*.txt`). No se ha ejecutado nada de la VM.

Convenciones:
- Direcciones = VA de Ghidra con la base por defecto de cada PE (`GestComm.dll` 0x10000000, `CommCAL.dll` y `COMMVEH.DLL` 0x00400000). Los nombres en `código` son los que se han puesto en el proyecto de Ghidra (detalle en `docs/binarios/*.md`).
- «fichero +0x…» = desplazamiento en el fichero (cadenas). «DbgOut L…» = línea de la traza.
- **HIPÓTESIS** = deducido pero no comprobado con una captura o en ejecución.

Detalle por función: [GestComm.dll](../binarios/GestComm.dll.md), [CommCAL.dll](../binarios/CommCAL.dll.md), [COMMVEH.DLL](../binarios/COMMVEH.DLL.md). Seguimiento: [seguimiento_comunicacion.csv](seguimiento_comunicacion.csv).

---

## 0. Resumen

| # | Pregunta | Respuesta corta |
|---|---|---|
| 1 | COMMVEH | Capa «vehículo/centralita». Lee GPC (`CBDCOM.CPP`), carga `CommCAL.dll` y `com\CAL<ECUTYID>.dll`, abre la comunicación de cada centralita (`RouteECU` + `ChargeProtocolFile`) y ofrece a los CAL la clase `Buf` (enviar un comando por su mnemónico, `Buf::com`), `TableLID`, decodificación de averías PSA2/PSA2000 e intérprete TEP. |
| 2 | CommCAL (DSD) | Dos papeles: (a) envoltorio fino de los 17 exports de GestComm (`C_DriverManager`), (b) intérprete de `DSD.FDB` (servicio → unidad → trama → parámetros → conversión/estados/CRC) con el SQL en claro. Construye la petición, la manda con `_SendCommand` y decodifica la respuesta. |
| 3 | GestComm | API C con estado `{general, com}`. Para la Lexia 3 por USB usa **`CUSBCommDriver`** (no `CUSBGenDriver`): trocea en bloques de `MaxBlockSize`, pone la cabecera VCI de 12 B y llama a `DeviceIoControl(0x22200C)` y enseguida a `0x222010`. |
| 4 | Módulos de protocolo | Salen de `GPC_PP2000.FDB` (`PROTOCOL.PROTFILE1..5` + `PROTTYPE.PROTCMD1..5`). Por centralita: `<x>.PC` (tabla de comandos, **se queda en el PC**), `C_<x>.68k` (configuración, 28 B ASCII, comando VCI 0x05) y `P_<x>.68K` (guion del protocolo, ASCII, comando VCI 0x04; en CAN `P_*.PRO` con 0x16). **No son código 68000**: son descriptores de texto que interpreta el firmware de la Lexia. **La interfaz hace el enlace** (init rápida/5 baudios, cabecera KWP, direcciones, checksum, temporizaciones P1–P4, *tester present* periódico, pasarela BSI); **el PC** solo elige el comando (`Code cal` + `Code Com`) y pasa los bytes de servicio. Ver §4: para hablar con una centralita a través de la Lexia 3 hay que cargarle un `C_` y un `P_` (comandos 0x05/0x04), pero **no tienen por qué ser los de Actia/PSA**: el formato es texto simple y se pueden escribir descriptores propios desde la especificación (o leerlos de la instalación del usuario sin redistribuirlos). Con otra interfaz (ELM327, J2534) el producto hará él mismo ese enlace. |
| 5 | Secuencia | §5 (diagrama mermaid) y trazas reales `DbgOut.txt_2018-03-27_18h49.txt` L2497–2830 (CAN) y `DbgOut.txt` L6432–6450 (K-line). |
| 6 | BSI + 2180 | Confirmado en los datos: las centralitas VAN del 307 (`FAMMUX=1`) se abren por **línea K a 10 400 baudios con la BSI (dirección KWP 0xD0) como pasarela**; los comandos `*_PAS` («passerelle») van a 0xD0 y el resto a la dirección propia de la centralita VAN (p. ej. 0xB5 para la pantalla AMF). «2180» = `21 80` (ReadDataByLocalIdentifier 0x80, identificación) dirigido a la centralita VAN. §6. |
| 7 | Configuración y trazas | `COMMVEH.INI`, `commCAL.ini`, `Gestcomm.ini`, `FncCom.ini`, `Stream32.ini`. Trazas activables: `DbgOut.txt` (ya activa: `Stream32.ini FileOutput=yes`), log de GestComm (`[CommBOARD] Trace=1`), `XMLTrace.dll`, gancho `SpyAndSim` (HKCU). §7. |

---

## 1. Diagrama de componentes

```mermaid
flowchart TD
  subgraph PP2000["PP2000 (Borland C++Builder)"]
    WINCAD["WINCAD.EXE<br/>intérprete de árboles menu/*.S<br/>(otro agente)"]
    FNCCOM["FNCCOM.DLL<br/>COM_Manager / AnalyseurTrame<br/>(otro agente)"]
    CV["COMMVEH.DLL<br/>C_Cal, CBDCom (GPC), Buf, TableLID,<br/>C_DefautPSA2000, ObjetTep, C_CommCal"]
    CAL["com\CAL&lt;ECUTYID&gt;.dll<br/>INITDIAG / LECTDEF / ...<br/>(otro agente)"]
    CC["CommCAL.dll<br/>C_DriverManager (17 exports GestComm)<br/>+ intérprete DSD"]
  end
  GPC[("COM/DATA/GPC_PP2000.FDB<br/>FAMILY · ECU · ECUTYPE ·<br/>PROTOCOL · PROTTYPE")]
  DSD[("EXE/DSD.FDB<br/>SERVICE · SERVUNIT ·<br/>SERVUNITFRAME · I_SERPAR ·<br/>PARAM · CONVFORM · STATES")]
  subgraph Actia["Diagbox / Actia (MSVC)"]
    GC["AWRoot/drv/GestComm.dll<br/>CRouter → CUSBCommDriver → UUM"]
    SUPER["AWRoot/dtrd/comm/data/SUPER.PC<br/>(timeouts de comandos de sistema)"]
  end
  DRV["VCommUsb.dll (UMDF) → WinUSB<br/>(fase 3, drivers-usb.md)"]
  LX["Lexia 3: firmware APPLI_XS 4.x<br/>intérprete de descriptores P_/C_"]
  WINCAD --> FNCCOM -->|"FncCom.ini NomDllCom=CommVeh.dll"| CV
  WINCAD -.-> CV
  CV -->|"LoadLibrary %ld.dll<br/>(COMMVEH.INI [COMMFC])"| CAL
  CAL -->|"imports: Buf::com, TableLID,<br/>Defaut_PSA2, ObjetTep…"| CV
  CV -->|"LoadLibraryEx + 61 GetProcAddress<br/>(C_CommCal)"| CC
  CV -->|"SQL vía ActBD48F"| GPC
  CC -->|"SQL vía ACTBD32FB"| DSD
  CC -->|"LoadLibrary &lt;unidad&gt;\AWRoot\drv\gestcomm.dll<br/>(commCAL.ini Gestcomm_Path)"| GC
  GC --> SUPER
  GC -->|"DeviceIoControl 0x22200C / 0x222010"| DRV --> LX
```

Evidencias del diagrama: `FncCom.ini` (`NomDllCom=CommVeh.dll`); `COMMVEH.INI [COMMFC] FuncDLLName=cal, FuncDLLPath=com` y cadena `%ld.dll` (COMMVEH +0x5fc09) en `C_DAP_DLLAppContext_LoadAppFuncDLL` (0x00427bc9); `C_CommCal_LoadFuncCommCAL` (0x004300f8, cadena COMMVEH +0x61d90); `C_DriverManager_LoadGestComm` (CommCAL 0x00418e90); imports de `CAL224.dll` (`@Buf@com$qpcp3Buf`, `@TableLID@…`, `@Sort_Faults$qr3Buf`…); IOCTL en `UUM_DeviceIoControl` (GestComm 0x1002df00).

---

## 2. GestComm.dll (pregunta 3)

### 2.1 Estructura interna

- Todas las funciones públicas son envoltorios de una versión `…MVCI(vciIndex, …)`; el índice de VCI lo da `GestComm_GetCurrentVciIndex` (0x100011a0). Si no hay VCI, devuelven `general=1, com=0x1E` (p. ej. `_OpenCommSession` 0x10002c10).
- `CRouter` es un *singleton* (`CRouter_GetInstance` 0x1001d4c0, objeto de 0xC40 B). `CRouter_BuildDrivers` (0x1001d870, cadena `Entree CRouter :: BuildDrivers`) lee `Gestcomm.ini`: `[COMMBOARD] NB_Drivers, 1=USBComm…` y, por cada sección, `ToolName`, `DriverType`, `LinkType`, `PingTime`, `BlockDevice`, `InRegistry`, `USBReconnectionTimeout`…
- **Corrección a la fase 0:** con `LinkType=USB` el driver que se instancia es **`CUSBCommDriver`** (vtable 0x100372cc; `CRouter_CreateUsbDrivers` 0x10020e60 escribe `CUSBCommDriver::vftable`). Abre el dispositivo por el GUID `{75A835F4-…}` (`UUM_EnumByInterfaceGuid` 0x1002f140 → `SetupDiGetClassDevsA(&GUID, …, 0x12)`). `CUSBGenDriver`/`CUSB2CommDriver` (vtables 0x100375b4/0x1003715c) son para `LinkType=USB2` (`\\.\VComUSB2%d`) y usan otra cabecera (`CProtocolV2_BuildFrame` 0x100155e0, 10 B: id, longitud+4, timeout/100, canal, comando, bloque). No es la de la Lexia 3 de la VM.
- `CUSBCommDriver_SendCmd` (0x10029780):
  1. Trocea los datos en bloques de `MaxBlockSize` (campo +0xE8; `Gestcomm.ini` da 8012; por defecto 0x3EA).
  2. Para cada bloque arma la **cabecera VCI de 12 B** ya descrita en `drivers-usb.md` §2.3: `[0]=Code cal`, `[1]=Code Com`, `[2]=0x55` si quedan bloques o el valor del llamante (0xAA) en el último, `[4..7]=timeout`, `[8..11]=longitud`, datos detrás.
  3. Si `Code cal == 0` (comando de sistema), el timeout sale de `SUPER.PC` (`CDriver_GetSysCmdTimeout` 0x1000e5f0); si no, lo da el llamante.
  4. Llama a `UUM_DeviceIoControl` (0x1002df00).
- `UUM_DeviceIoControl` (0x1002df00): abre el dispositivo en cada transacción (`UUM_OpenDevice` 0x1002de10), hace `DeviceIoControl(0x22200C, buf, len, out, 8)`, y si la respuesta anuncia datos (`out+4 != 0`) hace **en seguida** `DeviceIoControl(0x222010, &size, 4, …)` y guarda la respuesta en memoria. El `GetResult` posterior (`CUSBCommDriver_GetResult` 0x1002a830) la sirve de esa caché. Estados 0x65 y 0x34–0x37 → «UUM: Cable disconnected». Reintenta hasta el timeout.

### 2.2 Los 17 exports que usa PP2000

Tipos (deducidos de GestComm y de cómo los llama CommCAL):
- `T_Status` = `{ u32 general; u32 com; }` («sg»/«sc» en los logs). Éxito: `general=0`, `com=3` o `com=1`.
- `T_SendStatus` = `{ u16 general; u16 com; u32 resultSize; }` (CommCAL `C_Comm_SendCommand` 0x00412e8c: `local_40/local_3e/local_3c`).
- `T_VciCmd` (en memoria, 16 B) = `{ u8 codeCal; u8 codeCom; u8 block (0xAA último); u8 pad; u32 timeoutMs; u32 dataLen; u8 *data; }` (GestComm `_ChargeProtocolFileMVCI` 0x100061a0 arma esta estructura en la pila; CommCAL `C_Comm_ExecuteServiceUnit` copia 8 B de cabecera desde el llamante).

| Export (RVA) | Prototipo (cdecl) | Qué hace | Comando VCI que genera |
|---|---|---|---|
| `_CreateRouter` (0x1690) | `void (void)` | Crea `CRouter`, lee `Gestcomm.ini` y construye los drivers (`CRouter_LoadCommDrivers` 0x1001c7b0) | — |
| `_InitialiseCommBoard` (0x1820) | `void (T_Status*)` | Inicializa la VCI actual (`_InitialiseCommBoardMVCI`) | **HIPÓTESIS:** eco/versión |
| `_ResetCommBoard` (0x19a0) | `void (T_Status*)` | Reinicia la VCI | **HIPÓTESIS:** 0x07/0x77 |
| `_CleanupXS` (0x2dc0) | `void (void)` | Libera recursos | — |
| `_OpenCommSession` (0x2c10) | `bool (T_Status*)` | Abre sesión con la VCI (memoria compartida `ACTIA_CommSessions_FileMapping`) | — |
| `_CloseCommSession` (0x2c70) | `bool (T_Status*)` | Cierra la sesión; si no hay ninguna, `com=0x36` | — |
| `_GetCommSessions` (0x2d50) | `bool (void *buf, u32 size, u32 *nb)` | Lista sesiones abiertas | — |
| `_SetPlusVBat` (0x2210) | `void (char on, T_Status*)` | Conmuta +VBAT de la toma | sistema `0x0A` (IN/OUT NUMERIQUE), 2 B, 1000 ms |
| `_Test_Communication` (0x2300) | `void (T_Status*)` | Estado de la comunicación | sistema `0xFE` (STATUS DE COMMUNICATION) |
| `_MesureTension` (0x2400) | `void (int canal, float *voltios, T_Status*)` | Mide tensión (PP2000 usa el canal 3 → 12,5 V en DbgOut) | sistema `0x0B` (VOLTMETRE), 1 B |
| `_BoardGetInfo` (0x2520) | `void (u16 ecuId, int infoType, char *o1, char *o2, T_Status*)` | Información de la VCI (tipos 1, 5, 7 en DbgOut) | varios (versiones 0xFA–0xFF, **HIPÓTESIS**) |
| `_RouteECU` (0x1c50) | `void (int driverType, u16 ecuId, T_Status*)` | Asocia `ecuId` (= `ECU.ECUID` de GPC) a la VCI. `driverType` 1 = CAN, 2 = K/L. Si la VCI tiene dos aplicaciones y cambia el tipo, la conmuta | sistema `0x03` (SAUT APPL n) con dato 1 (K/L) o 2 (CAN), 1000 ms |
| `_RemoveECU` (0x2200) | `void (u16 ecuId, T_Status*)` | Quita la asociación | — |
| `_ChargeProtocolFile` (0x2900) | `void (u16 ecuId, u8 c1, u8 *d1, u32 n1, u8 c2, u8 *d2, u32 n2, u8 c3, u8 *d3, u32 n3, u8 c4, u8 *d4, u32 n4, s16 nbDescr, T_Status*)` | Envía hasta 4 descriptores a la VCI, cada uno como comando de sistema | `Code cal=0`, `Code Com=cN`, bloque 0xAA, **5000 ms**, datos = fichero tal cual |
| `_ChargeOneProtocolFile` (0x2ab0) | `void (u16 ecuId, u8 c, u8 *d, u32 n, T_Status*)` | Igual, un solo descriptor | ídem |
| `_SendCommand` (0x2630) | `void (u16 ecuId, T_VciCmd*, T_SendStatus*)` | Envía un comando a la VCI y deja la respuesta preparada | `Code cal`/`Code Com` del llamante |
| `_GetResult` (0x27a0) | `void (u16 ecuId, u32 size, u8 *buf, T_Status*)` | Copia la respuesta (cabecera de 20 B + datos, ver `drivers-usb.md`) | — (0x222010 ya hecho) |

Evidencia de prototipos: GestComm, funciones homónimas `…MVCI` (0x5180–0x6ba0) y los envoltorios de CommCAL (`C_DriverManager_*`, 0x00419248–0x0041968c), que pasan los argumentos sin tocarlos. Los códigos de sistema se leen en `_SetPlusVBatMVCI` (0x10005590: `codeCom=10`), `_MesureTensionMVCI` (0x100058a0: `0xb`), `_Test_CommunicationMVCI` (0x100056e0: `0xfe`), `_RouteECUMVCI` (0x10006750: `3`, cadena `SwitchFirmware ----- Data =%02x`) y se cruzan con `SUPER.PC` (`drivers-usb.md` §6.2).

### 2.3 Apertura de una centralita por línea K en el 307 VAN: parámetros y origen

| Parámetro | Valor en el 307 VAN | De dónde sale | Evidencia |
|---|---|---|---|
| Tipo de enlace | `driverType=2` (K/L) | COMMVEH: 1 si el protocolo es de la familia DIAGONCAN, 2 en otro caso (`C_Cal_OpenComm` 0x00416d79, campo +0x5f) | DbgOut.txt L6436 `RouteECU(DriverType: 2, EcuID: 1880)` (EDC15C2); DbgOut 2018-03-27 L2502 `DriverType: 1` (GENERIC_CAN) |
| Protocolo | `PSA2000` (KWP2000 PSA) para casi todas; `PSA2` para ABR5.3; `DIAGONCAN` para la BSI 871 | `ECUTYPE.PROTID` → `PROTOCOL.PROTTYID` → `PROTTYPE.PROTNAME` | `tools/fase1_com_gpc_chain.py … 307` |
| Velocidad y formato | 10 400 baudios, 8N1 | registros del `P_*.68K` (`…181N10400…`) | P_BSIGEN.68K, P_EDC163.68K |
| Init | rápida (*fast init*): registros `C<cal>01` con dos tiempos (24 ms, 47 ms) y luego la trama de inicio que pasa el PC. Esa trama está en GPC `COMMAND.COMDATA` del comando `INIT`: BSI y todas las VAN `81 D0 F1 81 C3` (StartCommunication a la BSI, con checksum); EDC16C3 (206) `81 10 F1 81 03`; AL4 (229) sin datos | `P_*.68K` comando 01 `<INIT>` + `COMMAND` (`ECUTYID`, `COMNAME=INIT`); los `P_5B*.68K` son la variante 5 baudios | **HIPÓTESIS** sobre el significado exacto de `24M0`/`47MW` (TiniL ≈ 25 ms, TWuP ≈ 50 ms) |
| Dirección destino | BSI 0xD0, inyección 0x10, centralitas VAN su propia dirección (p. ej. AMF 0xB5) | registros `T` del `P_*.68K`; para la inyección coincide con `FAMILY.FAMCODETARGET=10` | §4.3 |
| Dirección origen | 0xF1 (equipo de diagnóstico) | registros `S` (`EF1`) | todos los `P_*.68K` mirados |
| P1…P4 | BSI (P_BSIGEN): P1 0–10 ms, P2 1–250 ms, P3 1 ms–5 s, P4 0–10 ms (juego «N» normal; hay otro «E»). Cada `P_*.68K` trae los suyos | registros `P<cal>01<n>` del `P_*.68K` (n = 1..4; `Mm`=mín. ms, `MM`=máx. ms, `SM`=máx. s) | P_BSIGEN.68K, P_EDC163.68K. Cita corta: `P7A012  250MM-N` |
| Sobrescritura por centralita | `ECU.ECUP2TIMEOUT`, `ECUP3TIMEOUT`, `ECUSTMIN`, `ECUKLINVERT`, `ECUTYPE.ECUTYPEINIT` | GPC; **vacías (0) en todas las del 307 VAN** | `C_Cal::Charger : … inv_KL=0 ecuP2Timeout=0 …` (DbgOut); `fase1_com_gpc_chain.py`. **HIPÓTESIS:** solo se aplican si no son nulas |
| STmin | «tiempo de pasarela BSI» | `ECU.ECUSTMIN` (vacío en el 307 VAN) | `vci1417.exe` +0x259b5 `STmin (Temps de passerelle BSI)` |
| *Tester present* | lo genera la VCI: 3E cada 3 s (inyección) o cada 250 ms a la BSI en las VAN | registros `C…  3S … <cal>03` / `250M … <cal>04` del `P_*.68K` | §4.3 |
| Timeout de cada comando | 300 ms `<INIT>`, 150 ms el resto (BSI) | **HIPÓTESIS:** 3.ª columna del `<x>.PC` (no se ha visto el código que la lee) | P_BSIGEN.PC |

---

## 3. CommCAL.dll (pregunta 2)

### 3.1 Enrutado a GestComm

`C_DriverManager_LoadGestComm` (0x00418e90):
1. Toma la ruta de `commCAL.dll` (`GetModuleFileNameA`) y lee `CommCAL.ini [PATH] Gestcomm_Path` (por defecto vacío).
2. Construye `<unidad de CommCAL>` + `Gestcomm_Path` + `\gestcomm.dll` → `C:\AWRoot\drv\gestcomm.dll`.
3. `LoadLibraryA` y 17 `GetProcAddress` (`_CreateRouter`… `_CleanupXS`, cadenas CommCAL +0x36e76…+0x36f73) en una tabla de punteros (+4…+0x44). Si falta alguno salvo `_CleanupXS`, falla.

Los exports `_COM_createRouter`… `_COM_GetResult` de CommCAL son pasarelas 1:1 (tabla en `CommCAL.dll.md`). El estado por defecto si GestComm no está cargada es `general=0x194 (404), com=3`.

### 3.2 Intérprete DSD

- **Base:** `DSD.FDB` vía `ACTBD32FB.DLL` (imports por ordinal), usuario `sysdba`/`masterkey` (CommCAL +0x334d6), prefijo `DSDprefix=127.0.0.1:` (servidor Firebird local). Hay un resto `DBMESS_V0.4.FDB` (+0x33471) sin uso visto.
- **Modelo** (tablas pequeñas leídas con `tools/fase1_com_fdb.py`):
  - `ECUVER` (versión de centralita) —`I_ECUSER`→ `SERVICE` (`SERSNAME`: RDBLID, TP, IOCBLID, CLRDTC, SDS, SC, WDBLID, RDSDTC, ECURST, SRBLID…) → `SERVUNIT` (`SERUNSNAME`, p. ej. `80`) → `SERVUNITFRAME` (`SERUNFRTYID`: 0 REQUEST, 1 ANSWEROK, 2 ANSWERKO) → `I_SERPAR` (`ISPBYTEPOS`, `ISPVALUE`, `PARTYID`, `PARID`, `BLOID`, `CRCID`, `MAPID`).
  - `PARTYPE`: 0 SIMPLE (byte constante), 1 PARAMETER, 2 MAPPED, 3 BLOCK, 4 CRC. `ADDTYPE`: 0 BYTES, 1 BITS, 2 MAPPED. `DATATYPE`: 0 BINARY, 1 BOOLEAN, 2 NUMERIC. `STATESTYPE`: 0 NUMERICINTERVAL, 1 NUMERICFIXED, 2 BINARYINTERVAL, 3 BINARYFIXED, 4 BOOLEAN.
  - Posición y tamaño: `ADDDATA` (`ADDABSOLUTENUMBER`, `ADDBYTELENGTH`, `ADDBYTEORDER`, `ADDBITLENGTH`, `ADDBITMASK`); bloques repetidos: `BLOCK` (`BLOBYTEPOS`, `BLOMIN/MAXOCCURS`); `CRC` (`CRCFIRSTBYTE`, `CRCLASTBYTE`, `CRCPOLYNOM`, `CRCBYTELENGTH`); conversión: `CONVFORM` (`CONTYID`, `CONFACTOR`, `CONOFFSET`, `CONFORMULA`, `CONUNIT`); estados: `STATES`.
- **SQL en claro** (cadenas CommCAL +0x2e5a4…+0x318ac): selección de servicio por `SERSNAME`; de unidad por el byte 2 de la petición (`isp.ISPBYTEPOS = 2 and (isp.ISPVALUE = '%s' OR su.SERUNSNAME = '%s')`); lista de parámetros de una trama (consulta grande con `PARTYPE`/`PARAM`/`DATATYPE`/`ADDDATA`/`ADDTYPE`/`BLOCK`/`CRC`/`MAPPED`, +0x2f5ce); estados y conversión (`select * from CONVFORM where CONVFORM.parid=%d`, +0x315b1). Al abrir una versión crea vistas temporales `SERVVIEW`, `PARAMVIEW`, `STATEVIEW` (+0x30d74…) y las borra al cerrar.
- **Identificación de versión:** `_COM_identifyDSD` cruza los pares `IDEMNEMONAME/IDEMNEMOVALUE` de `IDENTIF` con lo leído de la centralita (consulta +0x2e6f0); si no encuentra, COMMVEH abre la «DSD por defecto/degradada» (`--- OpenDegradeDSD`, DbgOut 2018-03-27).
- **Petición:** `C_Comm_ExecuteServiceUnit` (0x00412f80) busca la unidad (`C_DiagService_GetServiceUnit` 0x0041e6a8), calcula el tamaño y rellena los bytes con los parámetros fijados por `_COM_setServiceUnitParamValue` (0x00418670/0x004186bc/0x004186ec, **HIPÓTESIS** sobre el reparto exacto), y llama a `_SendCommand(ecuId, T_VciCmd)` con la cabecera de 8 B que le da COMMVEH (`Code cal` y `Code Com` del comando de la centralita, GPC `COMMAND`/`.PC`, p. ej. `GENERIQUE_HN`). Traza real: `Sent: FF 06 00 00 3A 20 00 00 …` y luego `Sent: 21 80` (DbgOut 2018-03-27 L2760–2768).
- **Respuesta:** `_COM_getServiceUnitExecutionStatus` → `_GetResult`; la respuesta de la VCI trae un estado de 5 B (`4F 4B 00 00 00` = «OK») y los bytes de la centralita (`61 80 …`), que se reparten en parámetros (`getServiceUnitAllParamsValue`) y se convierten (`getServiceUnitParamConversionFormul`).
- **Alcance en el 307 VAN:** la DSD solo describe pocas centralitas del 307 VAN (p. ej. `HDI_SID803_T5VAN_V3_*`, `ECUVEID` 4702…); las demás VAN tiran de la lógica compilada del CAL + `Buf::com` (§5). En CAN (307 CAN) la DSD es la vía principal.

---

## 4. Módulos de protocolo `P_*.68K`, `C_*.68k`, `*.PC`, `*.EQU` (pregunta 4)

### 4.1 De dónde salen

- No están en disco (salvo unos genéricos en `AWRoot/drv`). Están en **`GPC_PP2000.FDB`**, tabla `PROTOCOL` (`PROTID`, `PROTTYID`, `PROTFNAME1..5`, `PROTFILE1..5` = blobs), y `PROTTYPE` (`PROTNAME`, `PROTNBFILES`, `PROTHEADEROFFSET`, `PROTCMD1..5` = blobs de 1 byte con el **código de comando VCI** para cada fichero). Leídos con el nuevo `tools/fase1_com_fdb.py` (formatos reales de `RDB$FORMATS` y blobs).
- COMMVEH los carga con `select * from protocol p, prottype pt where (p.prottyid = pt.prottyid) and (p.protid = %ld )` (COMMVEH +0x552d5) en `CBDCom_GetProtocol` (0x00408368, avisos `RF_nom_cmd_2..5 is null`) y el `PROTHEADEROFFSET` se registra como `Header Size %d` (DbgOut).
- **Selección por centralita:** `ECU.ECUTYID` → `ECUTYPE.PROTID` → `PROTOCOL`. Todas las versiones de una familia pueden compartir protocolo (p. ej. `P_INJFIG` para ME744, SID801, SID803, MM6LP, ME745, EDC16C3/757).
- `ECUTYPE.ECUEQUFNAME` (`P_BSIGEN.EQU`…) **no** es un blob de `PROTOCOL`: es solo un nombre. **HIPÓTESIS:** fichero de equivalencias que usaban versiones antiguas (hay `select distinct(eq.mnemoactia) from equi eq` en COMMVEH +0x55337, tabla `EQUI`); no aparece en el camino de envío a la VCI.

`PROTTYPE` (completa, 18 filas; `CMDn` en hex, «—» = no se envía):

| PROTNAME | NBFILES | HDROFF | CMD1 | CMD2 | CMD3 | CMD4 | CMD5 |
|---|---|---|---|---|---|---|---|
| BOSCH | 5 | 0 | — | 05 | 0E | 10 | 0F |
| PSA2 | 3 | 0 | — | 05 | 04 | — | — |
| FREERUNNING, QUESTIONREPONSE | 3 | 0 | — | 05 | 04 | — | — |
| FLASHCODE | 3 | 0 | — | 05 | 06 | — | — |
| **PSA2000** | 3 | 5 | — | 05 | 04 | — | — |
| **DIAGONCAN** (y KWPONCAN_FIAT, DIAGONCAN_RENAULT/MMC/FIAT, J1939, RS232) | 3 | 5 | — | 05 | 16 | — | — |
| ROVER_EP, BOSCH_NW, BMW_EP, ISO9141_FIAT | 3 | 5 | — | 05 | 04 | — | — |
| PassThru | 1 | 5 | — | 05 | — | — | — |

Consecuencia: en el 307 VAN, `PROTFILE1` = `<x>.PC` **no se envía** (CMD1 vacío); `PROTFILE2` = `C_<x>.68k` va con el comando de sistema **0x05** («DESCRIPTEUR DE CONFIG. C_*.68K») y `PROTFILE3` = `P_<x>.68K` con **0x04** («DESCRIPTEUR PROTOCOLE P_*.68K»); en CAN, `P_<x>.PRO` con **0x16** («DECRIPTEUR PROTOCOLE BIN»). Nombres de comando: `SUPER.PC`.

### 4.2 Cómo se envían

1. COMMVEH `C_Cal_OpenComm` (0x00416d79): lee el protocolo (`CBDCom_GetProtocol`), hace `C_Cal_RouteECU` (0x004196e6 → `C_CommCal_RouteECU` 0x004313e5 → `_COM_RouteECU`) y llama a `C_CommCal_ChargeProtocolFile` (0x004314ae, cadena `C_CommCal::ChargeProtocolFile(EcuID: %d, ...)` COMMVEH +0x64069) con los pares (código, fichero). En el «test global» evita recargar si el protocolo no cambia (cadenas `Avant ChargeProtocolFile Mode TestGlobal` / `Mode Non Optimisation Test par calculateur`, COMMVEH +0x5cd4e/+0x5cd8f).
2. CommCAL → GestComm `_ChargeProtocolFile(ecuId, c1,d1,n1, …, nbDescr)`.
3. GestComm `_ChargeProtocolFileMVCI` (0x100061a0) envía cada fichero **tal cual** como un comando de sistema: `Code cal=0x00`, `Code Com=código`, bloque 0xAA, timeout 5000 ms, datos = contenido del fichero (troceado en bloques de 8012 B por `CUSBCommDriver_SendCmd`).

### 4.3 Qué hay dentro y quién hace qué

**`C_<x>.68k`** (28 B ASCII). Ejemplos: BSI `7A0102K16UBKLK1NXX000000`, EDC16C3 `8C0102K10UBKLK1NXX000000`, BSI 871/CAN `FF0102C00UBKLC2NXX000000`. Los dos primeros caracteres coinciden con el **`Code cal`** de la centralita (0x7A BSI y VAN, 0x8C EDC16C3, 0x8E inyecciones «FIG», 0xFF CAN). **HIPÓTESIS:** el resto codifica línea (K/C), vía de la toma, velocidad y opciones; se interpreta en el firmware (y en `pt4xsev.dll` para J2534, fase 3).

**`<x>.PC`** (texto CP437, tabla con marcos): `Code cal | Code Com | timeout ms | <mnemónico>`. Es el **catálogo de comandos** que el PC puede pedir a la VCI para esa centralita. P_BSIGEN.PC (BSI 224/413): `7A 01 300 <INIT>`, `7A 02 150 <FIN_DIAG>`, `7A 03 <TP>`, `7A 04 <TP_PAS>`, `7A 05 <IDENTIFICATION>`, `7A 06 <GENERIQUE>`, … `7A 0D <LECTURE_DEFAUTS>`, `7A 0F <EFFACE_DEFAUTS>`, `7A 12 <GENERIQUE_HN>`… El mismo catálogo está en GPC, tabla **`COMMAND`** (`ECUTYID`, `COMNAME`, `COMECU` = `Code cal`, `COMCODE` = `Code Com`, `COMDATATYPE`, `COMDATANB`, `COMDATA`), que es lo que usa COMMVEH: consulta `select * from ecu e,ecutype et,command c where e.ecuid= %ld …` (COMMVEH +0x55212). `COMDATATYPE`: `D` = datos fijos de `COMDATA` (p. ej. la trama de `INIT`), `+` = datos que pasa el llamante (CAL), `P` = **HIPÓTESIS** parámetros DSD. El `.PC` no se envía a la VCI; **HIPÓTESIS:** de él sale el timeout de cada comando (3.ª columna). En el camino DSD, COMMVEH busca el comando por mnemónico (`recherche commande : %s`, `Buf_FindCommand` 0x00421e91).

**`P_<x>.68K`** (ASCII, registros de 45 caracteres; 240 en P_BSIGEN.68K). Es un **guion de enlace** que el firmware ejecuta para cada `Code Com`. Tipos de registro vistos (primer carácter):

| Tipo | Qué describe (HIPÓTESIS razonada por los valores) | Ejemplo corto |
|---|---|---|
| `P` | Temporizaciones P1–P4 mín./máx., juegos N y E | `P7A012  250MM-N` |
| `C` | Control: tiempos del *wake-up*, envío/recepción, comando encadenado periódico | `C7A01-   24M0`, `C7A01-  250M---1-…-7A04` |
| `H` | Byte de formato KWP2000 (0x80 \| longitud) | `H7A05 … E82` |
| `T` | Dirección destino (fija o «parámetro 1 del PC») | `T7A02 … ED0` |
| `S` | Dirección origen | `S7A02 … EF1` |
| `D` | Bytes de datos: fijos (`E21`, `E80`) o tomados de los parámetros del PC (`E--1  1+`) | `D7A05 … E21` + `D7A05 … E80` |
| `-` | Recepción / fin de trama | `-7A02---------1-R--------181N10400` |

Ejemplo (P_BSIGEN.68K): `<FIN_DIAG>` = `81 D0 F1 82`; `<TP>` = `81 D0 F1 3E`; `<IDENTIFICATION>` = `82 D0 F1 21 80`; `<GENERIQUE>` = formato 0x80 con destino y datos dados por el PC; `<TELECODAGE>` = `3B` + parámetro; `<ACTIVATION>` = `30` + parámetro; `<DEMARRE_ROUTINE>` = `31` + parámetro. El checksum KWP no aparece en el descriptor: lo pone la VCI (**HIPÓTESIS** coherente con KWP2000 sobre K), salvo en `<INIT>`, cuya trama de GPC `COMMAND` ya lo lleva (`81 D0 F1 81 C3`).

**Reparto del trabajo (conclusión):**

| Lo hace la Lexia 3 (firmware + descriptores) | Lo hace el PC (PP2000) |
|---|---|
| UART K-line 10 400 8N1, init rápida/5 baudios, *wake-up* | Elegir centralita, protocolo y descriptores (GPC) |
| Cabecera KWP2000 (formato, destino, origen), checksum | Elegir el comando (`Code cal` + `Code Com` del `.PC`) |
| P1–P4, timeouts de respuesta, reintentos | Bytes de servicio variables (LID, parámetros), trama de `INIT` (`COMMAND.COMDATA`) o trama libre (`GENERIQUE`) |
| *Tester present* periódico (BSI 250 ms, centralita 3 s) | Interpretar la respuesta (CAL, DSD, `TableLID`, `Defaut_PSA2`) |
| Pasarela: mantener viva la BSI mientras se habla con la VAN | Secuencias de diagnóstico (árboles, CAL) |
| En CAN: ISO-TP/segmentación (descriptor `.PRO`, comando 0x16) | — |

**¿Necesita el producto los módulos de Actia?**
- **No los de Actia en concreto:** los descriptores son texto con una semántica limitada (temporizaciones, plantillas de trama, encadenado periódico). El propio Actia los interpreta también en el PC: `GestProt.dll` (`_GestProtLoadProt`, `_GestProtLoadConf`, `_GestProtGetEntireReq`, `_GestProtPrepareResp`), que usa GestComm para las interfaces J2534 (`CPThrCommDriver`), y `pt4xsev.dll` (`ProtocolDescriptor.cpp`). Es decir, la lógica de enlace se puede especificar y llevar al PC cuando la interfaz no tiene ese firmware (ELM327, J2534); con la Lexia 3 la ejecuta su firmware.
- **Sí, en algún formato, si se usa el firmware de la Lexia 3 como motor de enlace:** el firmware solo sabe hablar con la centralita después de recibir un `C_*` (0x05) y un `P_*` (0x04/0x16). Opciones para el producto (decisión de la fase 3):
  1. **Descriptores propios** escritos desde la especificación de §4.3 (mínimos: init + `GENERIQUE` + `TP`), sin copiar los de PSA/Actia. Es la vía limpia; requiere confirmar el formato con capturas.
  2. Leer en tiempo de ejecución los blobs de la instalación del usuario (`GPC_PP2000.FDB`), sin redistribuirlos (regla 5).
  3. Comando genérico: `CANTOY.pc` (`AWRoot/drv`) usa `Code cal=FF` con `<GENERIQUE_HN>`/`<MODE_CMD_GEN>` y un descriptor mínimo (`P_CANTOY.pro`, 158 B). **HIPÓTESIS:** existe un modo de trama libre que reduciría el descriptor al mínimo.
- **Recomendación:** opción 1, con la 2 como respaldo de verificación (comparar respuesta a respuesta). El código del producto no necesita ningún binario de Actia.

---

## 5. Secuencia completa: lectura de averías de una centralita K-line del 307 VAN (pregunta 5)

Base: código citado + trazas reales (DbgOut.txt L6432–6450 para una EDC15C2 K-line; DbgOut 2018-03-27 L2497–2830 para el detalle de `Sent/Rcvd` en CAN). La parte del CAL (qué tramas arma `LECTDEF`) es del agente de CAL.

```mermaid
sequenceDiagram
  autonumber
  participant W as WINCAD / FNCCOM
  participant CV as COMMVEH
  participant CAL as com\CAL<n>.dll
  participant CC as CommCAL
  participant GC as GestComm
  participant DR as VCommUsb (UMDF) / WinUSB
  participant VCI as Lexia 3 (firmware)
  participant ECU as Centralita (K-line)

  W->>CV: _COM_CalcOpen(handle, "INJ", nombre)
  CV->>CV: C_Cal_Charger (GPC: ECU, ECUTYPE, P2/P3/STmin, KLinvert)
  CV->>CV: CBDCom_GetProtocol (PROTOCOL+PROTTYPE)
  CV->>CC: _COM_RouteECU(2 = K/L, ECUID)
  CC->>GC: _RouteECU(2, ECUID)
  opt la VCI tenía cargada la aplicación CAN
    GC->>DR: IOCTL 0x22200C [00 03 AA .. 1000 ms | 01]
  end
  CV->>CC: _COM_ChargeProtocolFile(ECUID, 05:C_x.68k, 04:P_x.68K, nb)
  CC->>GC: _ChargeProtocolFile(...)
  GC->>DR: IOCTL 0x22200C [00 05 AA .. 5000 ms | C_x.68k]
  GC->>DR: IOCTL 0x22200C [00 04 AA .. 5000 ms | P_x.68K]
  DR->>VCI: trama USB (enlace de drivers-usb.md §3)
  CV->>CAL: LoadLibrary com\cal<ECUTYID>.dll ; INITDIAG<id>
  CAL->>CV: Buf::com("INIT", params)
  CV->>CV: busca INIT en GPC COMMAND → Code cal, Code Com 01, datos 81 D0 F1 81 C3 (VAN)
  CV->>CC: _COM_SendCommand(ECUID, {cal,01,AA,timeout,len,data})
  CC->>GC: _SendCommand(...)
  GC->>DR: DeviceIoControl(0x22200C) → estado (8 B)
  GC->>DR: DeviceIoControl(0x222010) → respuesta (cabecera 20 B + datos)
  VCI->>ECU: fast init + StartCommunication (según P_x.68K)
  ECU-->>VCI: respuesta positiva
  VCI->>ECU: 3E periódico (TP) mientras dure la sesión
  CC->>GC: _GetResult(ECUID, size, buf)
  W->>CV: _COM_CalcExecFunc("LECTDEF")
  CV->>CAL: C_Cal_ExeFnc → _LECTDEF<id>
  CAL->>CV: Buf::com("LECTURE_DEFAUTS" o "GENERIQUE", params)
  CV->>CC: _COM_SendCommand(ECUID, {cal, 0D|06, ...})
  CC->>GC: _SendCommand → 0x22200C + 0x222010
  VCI->>ECU: 8x <dest> F1 <servicio de lectura> ... (cabecera y checksum por la VCI)
  ECU-->>VCI: respuesta
  CC->>GC: _GetResult(...)
  GC-->>CV: respuesta (estado "OK" + bytes ECU)
  CV->>CV: Defaut_PSA2 / C_TableDefautPSA2000 / TableLID::GetListDef (decodificación)
  CV-->>W: lista de averías
  W->>CV: _COM_CalcClose → FINDIAG<id> → Buf::com("FIN_DIAG") → _RemoveECU
```

Notas:
- El nombre exacto del servicio de lectura de averías por centralita lo dan el CAL y el `.PC` (p. ej. `<LECTURE_DEFAUTS>` = comando 0x0D en P_BSIGEN.PC). **HIPÓTESIS:** el CAL usa a veces `GENERIQUE`/`GENERIQUE_HN` con la trama completa.
- En CAN con DSD el paso «Buf::com» se sustituye por `Buf::executeServiceUnit` → `_COM_openDiagService(<servicio>)` (para averías, **HIPÓTESIS** `RDSDTC`) → `_COM_executeServiceUnit` (traza 2018-03-27: `OpenDiagService(pServiceName: 'RDBLID')`, `recherche commande : GENERIQUE_HN`, `Sent: FF 06 …`, `Sent: 21 80`, `Rcvd: 61 80 …`).

---

## 6. «BSI + 2180» en el 307 VAN (pregunta 6)

Evidencia:
1. `vci1417.exe` +0x240b1: `2 : Fast init BSI + 2180 (pour UCE VAN des vehicules PSA)` y +0x240f9 la variante 5 baudios. +0x259b5 `STmin (Temps de passerelle BSI)`; +0x28bb9 `Modification du temps de passerelle BSI (TRaj_STmin = %ims)`.
2. GPC, 307 VAN (`tools/fase1_com_gpc_chain.py … 307`): `FAMTYPE BMF` tiene `FAMGATEWAY=1` (es la única); las familias con `FAMMUX=1` (pantalla, autorradio, cuadro, CPL, AAS, airbag, clima, HDC, puertas, alarma, techo, aditivo) son las que cuelgan del VAN; inyección, ABS/ESP, caja, dirección y CCAD tienen `FAMMUX=0` (línea K directa).
3. Descriptor de la pantalla AMF del 307 (`P_EMFX4.68K`, `PROTID=1`, `ECUTYID=222`), resumen de registros `H/T/D` por comando:

| Cmd (`.PC`) | Destino | Datos |
|---|---|---|
| 01 `<INIT>` | (trama del PC) | init + encadena 04 cada 250 ms |
| 02 `<FIN_DIAG_PAS>` | **0xD0** (BSI) | 82 |
| 03 `<TP>` | 0xB5 (AMF) | 3E |
| 04 `<TP_PAS>` | **0xD0** (BSI) | 3E |
| 05 `<IDENTIFICATION>` | 0xB5 | **21 80**, y después 03 (TP a 0xB5) cada 3 s |
| 06 `<FIN_DIAG>` | 0xB5 | 82, y vuelve a 04 (TP a la BSI) |
| 07 `<GENERIQUE>` | parámetro 1 del PC | parámetros 2… |
| 08–0E | 0xB5 | 21 / 3B / 30 / 31 / 32 / 14 / 34 + parámetro |
| 0F `<GENERIQUE_HN>` | 0xB5 | parámetros del PC |

Interpretación: la VCI abre KWP2000 con la **BSI** por línea K (init rápida, 10 400 baudios), la mantiene con `3E` cada 250 ms («TP_PAS» = *tester present passerelle*) y envía las peticiones con la **dirección KWP de la centralita VAN** (0xB5) como destino; la BSI hace de pasarela K-line ↔ VAN. La primera petición es `21 80` (identificación); a partir de ahí el *tester present* va a la centralita VAN cada 3 s. Esto es exactamente «BSI + 2180».

4. GPC `COMMAND` confirma la apertura: en la AMF (222), el cuadro (218) y la BSI (224) el comando `INIT` (`COMECU=0x7A`, `COMCODE=01`, `COMDATATYPE=D`) lleva `COMDATA = 81 D0 F1 81 C3`, es decir **StartCommunication dirigido a la BSI (0xD0)**; `IDENTIFICATION` (05) no lleva datos porque el descriptor ya fija `21 80`.

**HIPÓTESIS pendientes:** (a) el firmware envía la trama de `INIT` tal cual (lleva ya el checksum `C3`) tras el *wake-up*; (b) `STmin` (= `ECU.ECUSTMIN`) es la espera entre tramas que necesita la pasarela; vacío en el 307 VAN, así que se usa el valor del descriptor/firmware. Se confirman con la primera captura (fase 3).

La **BSI 871** (BSI 2004 del 307 VAN) es distinta: protocolo `DIAGONCAN`, descriptores `C_Can2.PRO`/`P_Can2.PRO` y `FAMIDCANE=752`/`FAMIDCANR=652` en `FAMCANBUS=CAN_CONF`. **HIPÓTESIS:** según la BSI montada, el 307 VAN expone su BSI por CAN en la toma (pines 6/14) o por K. El coche del usuario decidirá cuál (identificación en la fase 2).

---

## 7. Configuración y trazas (pregunta 7)

### 7.1 Claves que gobiernan la cadena

| Fichero | Clave | Efecto | Quién la lee |
|---|---|---|---|
| `APP/OUTILREP/EXE/FncCom.ini` | `[General] ModeCommunication=Reel\|Simule` | modo real o simulado de FNCCOM | FNCCOM (otro agente) |
| ídem | `NomDllCom=CommVeh.dll` | DLL de comunicación | FNCCOM |
| `APP/OUTILREP/EXE/COMMVEH.INI` | `[COMMECU] Product=PP2000` | producto (LEXIA/DLPR/DIAG2000/MULTIDIAG/ODISSEE cambian comportamientos: `mIsPP2000`…) | `C_CTX_ComContext` (0x004254e0) |
| ídem | `CommDataFilePath= com\data`, `CommDBGPC2Name`, `CommDBQuickDefName` | dónde están GPC y QUICKDEF | `CBDCom` |
| ídem | `RTEPPath`, `RTEPThesaurPath` | programas TEP y textos | `ObjetTep` |
| ídem | `Trace=ON`, `TraceDLLName=XMLTrace`, `TraceDLLPath` | carga `XMLTrace.dll` y su función `Store` (`3 GetProcAddress('Store')` en DbgOut) | `C_CTX_ComContext_mLoadTraceDLL` (0x004261fb) |
| ídem | `TestEEPROM=0` | test de EEPROM de la VCI al iniciar | `mGetFlagTestEEPROM` |
| ídem | `[COMMFC] FuncDLLName=cal`, `FuncDLLPath=com` (+ `NbOfDLL`) | nombre y ruta de los CAL: `com\cal<ECUTYID>.dll` | `C_DAP_DLLAppContext` |
| ídem | `[CODESDIAG] FileName=CodesDIAG.xml`, `REQ_GetFam*` | XPath para el mapa de presencia del test global | COMMVEH |
| ídem | `[DEBUG] FILE, DBWin, Level, SECTION` (no presentes) | depuración de COMMVEH | COMMVEH (+0x5ef34…) |
| `APP/OUTILREP/EXE/commCAL.ini` | `[PATH] Gestcomm_Path=\AWRoot\drv` | ruta de `gestcomm.dll` (relativa a la unidad de CommCAL) | `C_DriverManager_LoadGestComm` |
| ídem | `[BD] DSDprefix=127.0.0.1:`, `DSDBDName=DSD.FDB` | conexión Firebird a la DSD | CommCAL |
| ídem | `[DBDataReadingSIDs] NbSIDs=5, LID1..5=RDBLID,RECUID,MODE01,MODEA4,RDBI` | servicios DSD que cuentan como «lectura de datos» (listas de LID para MPM) | `_COM_getLidList`/`_COM_getMPMLidList` (**HIPÓTESIS**) |
| `AWRoot/drv/Gestcomm.ini` | `[COMMBOARD] NB_Drivers=1`, `1=USBComm` | qué secciones de driver se cargan (la BT está desactivada) | `CRouter_BuildDrivers` |
| ídem | `SharedVciMemName=SharedMemDiagBox` | memoria compartida entre procesos (Diagbox y PP2000 comparten VCI) | GestComm 0x100228f0 |
| ídem | `[USBComm] DriverType=KLCAN, LinkType=USB, ToolName=XS` | driver `CUSBCommDriver` | `CRouter_BuildDrivers` |
| ídem | `FilePath=\AWRoot\dtrd\comm\data\`, `SysCmdFile=super.pc` | tabla de comandos de sistema y timeouts | `CDriver_GetSysCmdTimeout` |
| ídem | `MaxBlockSize=8012` | tamaño de bloque VCI | `CUSBCommDriver_SendCmd` |
| ídem | `PingTime=1000`, `USBReconnectionTimeout=150` | hilo de *ping* y reconexión | GestComm |
| ídem (opcionales) | `BlockDevice`, `InRegistry`, `UseDevicesDatasFile`, `StartFwBeforeInit`, `ImeDLLName` | otros modos | `CRouter_BuildDrivers` |
| `APP/OUTILREP/EXE/Stream32.ini` | `FileOutput=yes`, `AutoRenommage=oui` | **genera `DbgOut.txt`** (ya activo en la VM) | `Stream32.DLL` |

### 7.2 Trazas que se pueden activar dentro de la VM (fase 3)

1. **`DbgOut.txt` de PP2000** (ya activo): registra cada `_COM_*` de CommCAL con su estado, `RouteECU`, `ChargeProtocolFile`, la carga de CAL y, en los servicios DSD, `Sent:`/`Rcvd:` con la cabecera VCI y los bytes de la centralita. Es la referencia «PC» para alinear con la captura USB.
2. **Log de GestComm:** en `AWRoot/drv/Gestcomm.ini`, sección `[COMMBOARD]` (GestComm la busca como `CommBOARD`, `GetPrivateProfile*` no distingue mayúsculas), añadir `Trace=1`, `MaxBytesToLog=4096`, `LogMinLevel=1`, `LogMaxNbFiles=5`, `LogMaxFileSize=…`, `Dbwin=0` (`CRouter_BuildDrivers` 0x1001d870). Fichero `TraceDriverManager<pid>_<aaaa>-<mm>-<dd>_.log`; escribe la cabecera (`Code cal`, `Code Com`), los datos enviados y `Log received data from firmware including header`. **HIPÓTESIS:** directorio de GestComm o el de trabajo del proceso.
3. **`SpyAndSim`:** si existe `HKCU\Software\Actia\SpyAndSim\ApplicationPath`, GestComm carga `SpyAndSim.dll` y crea `CSpyAndSimCommDriver` (GestComm 0x10027d30). **Corrección:** es `HKEY_CURRENT_USER` (0x80000001), no HKLM.
4. **`AWECUFrames`** (`AWRoot/bin/fi/cache`) es la traza de tramas del modo experto de Diagbox, no de PP2000: no sirve para el 307 VAN.
5. `XMLTrace.dll` (COMMVEH `TraceDLLName`): traza XML de PP2000 (`Tracexml.ini`); fuera del camino crítico.

---

## 8. Binarios de referencia (nivel B, solo API)

### 8.1 `AWRoot/drv/VCIAccess.dll` (15 exports)

`_openSession`, `_closeSession`, `_bindProtocol`, `_changeComParam`, `_changeComLine`, `_performInit`, `_writeAndRead`, `_writeAndReadMultipleFrames`, `_broadcast`, `_performTransferData`, `_getOperationStatus`, `_getOperationResult`, `_getAnalogicData`, `_getFirmwareVersion`, `_getVersion`. API de alto nivel encima de GestComm (la importa por cadena `gestcomm`), con protocolos numerados como en `vci1417.exe /h:x`. Útil como **referencia de qué comparams existen** (W5, P2max, P3min, P4, STmin, N_Br). PP2000 no la usa.

### 8.2 `AWRoot/drv/GestProt.dll` (31 exports)

`_GestProtLoadProt`, `_GestProtLoadConf`, `_GestProtGetInfosProt[Exp]`, `_GestProtGetInfosConf`, `_GestProtGetEntireReq`, `_GestProtGetFollowMsg`, `_GestProtPrepareResp`, `_GestProtGetParamValue`, `GestProtGetComParamValue`, `GetTesterPresentValue`, `_GestProtGetBaudRate`, `_GestProtActivatePadding`, `GestProtGetLines`… (y variantes `_MCOM`). **Intérprete en el PC de los descriptores `P_*`/`C_*`** para interfaces que no tienen el firmware de Actia (J2534 `CPThrCommDriver` de GestComm). Fuente principal para fijar la semántica de §4.3 en la fase 3. Propuesta: subir a **A** cuando se especifique el formato de descriptores.

### 8.3 `AWRoot/drv/vci1417.exe`

CLI de prueba de Actia sobre `VCIAccess.dll`. Opciones de interés (+0x23a91…+0x2413d): `/h:x` protocolo, `/p:x` vía de la toma, `/k:x` apertura (0 fast init, 1 5 baudios, **2 fast init BSI + 2180**, **3 slow init BSI + 2180**, 4 trama libre), `/I` log «JCDE BSI», `/j` JDD BSI CAN. Sirve para generar tráfico controlado en la VM (solo opciones de lectura, regla 6).

---

## 9. Correcciones a la fase 0

| Fase 0 decía | Fase 1 encuentra | Evidencia |
|---|---|---|
| `CUSBGenDriver` es **HIPÓTESIS** del driver de la VM | Es **`CUSBCommDriver`** + capa UUM | GestComm 0x10020e60, 0x10029780, 0x1002df00 |
| `P_*.68K` «parecen código 68000» | Son **descriptores ASCII** (registros de 45 caracteres) | blobs de `PROTOCOL`; `AWRoot/drv/P_PSA2.68K` es texto |
| `GPC PROTOCOL` guarda `P_*.68K/.PC/.EQU` | Guarda `.PC` + `C_*.68k` + `P_*.68K` (o `.PRO`); `.EQU` es solo un nombre en `ECUTYPE` | `fase1_com_fdb.py --rows PROTOCOL` |
| `SpyAndSim` en `HKLM` | En `HKCU` | GestComm 0x10027d30 (`RegOpenKeyExA(0x80000001, …)`) |
| Log de GestComm con `LogMinLevel=TRACE` | Se activa con `Trace=1` en `[CommBOARD]`; `LogMinLevel` es numérico | GestComm 0x1001d870 |

---

## 10. Pendiente y dudas

- Formato exacto de `C_*.68k` y de los campos de `P_*.68K` (`M0`, `MW`, `Mm`, `MM`, `SM`, columnas `181N10400`, `+`): fase 3, con `GestProt.dll`/`pt4xsev.dll` y una captura.
- Origen del timeout de los comandos de centralita (`T_VciCmd.timeoutMs`): **HIPÓTESIS** 3.ª columna del `.PC`; en la traza DSD los bytes 4–7 de la cabecera (`3A 20`, `74 40`) no coinciden con el `.PC` (150/300 ms).
- `PROTHEADEROFFSET` (0 en PSA2/BOSCH, 5 en PSA2000/CAN): **HIPÓTESIS:** tamaño de la cabecera de estado que la VCI antepone a la respuesta (coincide con los 5 B `4F 4B 00 00 00` de la traza). Falta verlo en el código.
- Decodificación de averías `Defaut_PSA2`/`C_TableDefautPSA2000` y tablas LID: solo API (pregunta 1, prioridad baja); detalle en `COMMVEH.DLL.md`.
- No se ha visto la apertura VAN en una traza real (las trazas de la VM son de un 406 por línea K y de centralitas CAN de otro vehículo).

## 11. Herramientas nuevas

| Script | Qué hace |
|---|---|
| `tools/fase1_com_fdb.py` | Lector tipado de Firebird ODS 10 con formatos (`RDB$FORMATS`) y blobs. `--format`, `--rows`, `--blob … --out` (las salidas de blobs van fuera del repo) |
| `tools/fase1_com_gpc_chain.py` | Familia → ECU → ECUTYPE → PROTOCOL → PROTTYPE de un vehículo (307 / T5_CAN), con P2/P3/STmin, dirección K, IDs CAN y ficheros de protocolo (nombre, tamaño, comando VCI) |
| `tools/ghidra/Fase1ComExport.java` | Exporta el pseudocódigo de un programa a un fichero de trabajo (fuera del repo) |
| `tools/ghidra/Fase1ComVtables.java` | Lista las vtables RTTI con sus entradas |
| `tools/ghidra/Fase1ComRename.java` | Aplica los nombres de `tools/ghidra/fase1_com_nombres.csv` al proyecto de Ghidra |
