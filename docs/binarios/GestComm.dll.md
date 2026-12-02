# `AWRoot/drv/GestComm.dll` (nivel A)

- **Qué es:** gestor de comunicación de Actia (MSVC 8, x86, v410.9, 2019; PDB `d:\Sources\Gestcomm\NoDebug\XP\GestComm.pdb`). Única DLL que abre la Lexia 3. PP2000 la carga desde `CommCAL.dll` (`commCAL.ini Gestcomm_Path=\AWRoot\drv`).
- **Configuración:** `AWRoot/drv/Gestcomm.ini` (ver `docs/01-arquitectura/comunicacion.md` §7) y `AWRoot/dtrd/comm/data/SUPER.PC`.
- **Proyecto de Ghidra:** `re_work/ghidra/fase1-comunicacion/` (programa `GestComm.dll`, base 0x10000000). Nombres aplicados con `tools/ghidra/Fase1ComRename.java` + `tools/ghidra/fase1_com_nombres.csv`.
- **Frontera inferior:** `DeviceIoControl` 0x22200C/0x222010 sobre `VCommUsb.dll` (UMDF). El enlace USB está en `docs/00-inventario/drivers-usb.md` §2–3 (fase 3).

## Tipos

| Tipo | Disposición | Evidencia |
|---|---|---|
| `T_Status` | `u32 general; u32 com;` («sg»/«sc») | cadenas `… ----- sg=%d -- sc=%d` en cada export |
| `T_SendStatus` | `u16 general; u16 com; u32 resultSize;` | salida de 8 B de 0x22200C (`UUM_DeviceIoControl`); CommCAL `C_Comm_SendCommand` 0x00412e8c |
| `T_VciCmd` | `u8 codeCal; u8 codeCom; u8 block; u8 pad; u32 timeoutMs; u32 dataLen; u8 *data;` | `_ChargeProtocolFileMVCI` arma esta estructura en la pila (`local_a4`…`local_98`) y la pasa a `GestComm_DriverSendCommand` |
| Cabecera VCI en el IOCTL | 12 B: `codeCal, codeCom, block (0x55 siguen / valor del llamante en el último), pad, timeout u32, len u32` + datos | `CUSBCommDriver_SendCmd` 0x10029780 |

## Funciones del camino (PP2000 → Lexia 3 por USB)

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x10001690 | `_CreateRouter` | `void (void)` | Crea el router y carga los drivers | CommCAL `DM_CreateRouter` | `CRouter_GetInstance`, `CRouter_LoadCommDrivers` | export 12; log `Entree CreateRouter` |
| 0x10001820 | `_InitialiseCommBoard` | `void (T_Status*)` | Inicializa la VCI activa; sin VCI → `general=1, com=0x1E` | `DM_InitialiseCommBoard` | `GestComm_GetCurrentVciIndex`, `_InitialiseCommBoardMVCI` | export 29 |
| 0x10005180 | `_InitialiseCommBoardMVCI` | `void (int vci, T_Status*)` | Inicializa la placa | `_InitialiseCommBoard` | FUN_10003320 (acceso a la VCI, «Acces permis») → `CRouter` 0x1001c850 | export 30 |
| 0x100019a0 | `_ResetCommBoard` | `void (T_Status*)` | Reinicia la VCI | `DM_ResetCommBoard` | `_ResetCommBoardMVCI` | export 44 |
| 0x10002dc0 | `_CleanupXS` | `void (void)` | Libera recursos | `DM_CleanupXS` | `CRouter_GetInstance`, 0x1002dba0 | export 9 |
| 0x10002c10 | `_OpenCommSession` | `bool (T_Status*)` | Abre sesión (estado inicial `general=0, com=3`) | `DM_OpenCommSession` | `_OpenCommSessionMVCI` | export 40; log `Entree OpenCommSession : Error USB Connexion` |
| 0x100065d0 | `_OpenCommSessionMVCI` | `bool (int vci, …)` | Registra la sesión en memoria compartida | `_OpenCommSession` | `CRouter_GetCurrentDriver`, 0x10026bc0/0x10027250 | export 41 |
| 0x10002c70 | `_CloseCommSession` | `bool (T_Status*)` | Cierra sesión; sin sesiones → `com=0x36` | `DM_CloseCommSession` | `_GetCommSessions`, `_CloseCommSessionMVCI` | export 10 |
| 0x10002d50 | `_GetCommSessions` | `bool (void *buf, u32 size, u32 *nb)` | Lista sesiones (`ACTIA_CommSessions_FileMapping`) | `DM_GetCommSessions`, `_CloseCommSession` | `CRouter_GetInstance`, 0x10026d70 | export 20 |
| 0x10002210 | `_SetPlusVBat` | `void (char on, T_Status*)` | +VBAT en la toma | `DM_SetPlusVBat` | `_SetPlusVBatMVCI` | export 60 |
| 0x10005590 | `_SetPlusVBatMVCI` | `bool (int vci, char on, T_Status*)` | Comando de sistema 0x0A, 2 B, 1000 ms | `_SetPlusVBat` | `GestComm_DriverSendCommand` | `local_bb = 10`, `uStack_ba = 0xaa`, `uStack_b8 = 1000` |
| 0x10002300 | `_Test_Communication` | `void (T_Status*)` | Estado de comunicación | `DM_TestCommunication` | `_Test_CommunicationMVCI` | export 62 |
| 0x100056e0 | `_Test_CommunicationMVCI` | `void (int vci, T_Status*)` | Comando de sistema 0xFE (STATUS DE COMMUNICATION) y lectura del resultado | `_Test_Communication` | `GestComm_DriverSendCommand`, `GestComm_DriverGetResult` | `local_b3 = 0xfe` |
| 0x10002400 | `_MesureTension` | `void (int canal, float *v, T_Status*)` | Tensión de la toma | `DM_MesureTension` | `_MesureTensionMVCI` | export 38; DbgOut `MesureTension(3, …)` → 12,5 V |
| 0x100058a0 | `_MesureTensionMVCI` | `void (int vci, int canal, float*, T_Status*)` | Comando de sistema 0x0B (VOLTMETRE), 1 B | `_MesureTension` | `GestComm_DriverSendCommand`, `GestComm_DriverGetResult` | `local_453 = 0xb` |
| 0x10002520 | `_BoardGetInfo` | `void (u16 ecuId, int infoType, char*, char*, T_Status*)` | Información de la VCI | `DM_BoardGetInfo` | `_BoardGetInfoMVCI` | export 1; DbgOut `BoardGetInfo(EcuID: 0, InfoType: 1/5/7)` |
| 0x10001c50 | `_RouteECU` | `void (int driverType, u16 ecuId, T_Status*)` | 1 = CAN, 2 = K/L. Registra `ecuId` en la tabla de rutas y, si hace falta, conmuta la aplicación de la VCI con el comando de sistema 0x03 (dato 1 = K/L, 2 = CAN) | `DM_RouteECU` | `CRouter_EnumVciDevices`, 0x10003ab0 (alta en la tabla), `GestComm_DriverSendCommand` | `builtin_memcpy(…"K/L"…)`, log `RouteECU ----- DriverType=%d -- ECUId=%d` |
| 0x10006750 | `_RouteECUMVCI` | `void (u32 vci, int driverType, u16 ecuId, T_Status*)` | Igual, por VCI; log `SwitchFirmware ----- Data =%02x` | exports | `GestComm_DriverSendCommand` | `local_b3 = 3`, `uStack_b0 = 1000` |
| 0x10002200 | `_RemoveECU` | `void (u16 ecuId, T_Status*)` | Baja de la tabla de rutas (*thunk*) | `DM_RemoveECU` | `_RemoveECUMVCI` (0x10006a60) | export 42. **HIPÓTESIS** sobre el prototipo |
| 0x10002900 | `_ChargeProtocolFile` | `void (u16 ecuId, u8 c1, u8 *d1, u32 n1, u8 c2, u8 *d2, u32 n2, u8 c3, u8 *d3, u32 n3, u8 c4, u8 *d4, u32 n4, s16 nbDescr, T_Status*)` | Busca la VCI de `ecuId` y delega | `DM_ChargeProtocolFile` | `_ChargeProtocolFileMVCI` | export 5; log `ChargeProtocolFile ----- EcuID=%d -- NbDescr=%d` |
| 0x100061a0 | `_ChargeProtocolFileMVCI` | (ídem con `vci` delante) | Envía cada descriptor como comando de sistema: `codeCal=0`, `codeCom=cN`, `block=0xAA`, 5000 ms, datos = fichero | `_ChargeProtocolFile` | `GestComm_DriverSendCommand` (estado interno +0xA14 = 7, 8, 9, 10) | `uStack_a2 = 0xaa; uStack_a0 = 5000` |
| 0x10002ab0 | `_ChargeOneProtocolFile` | `void (u16 ecuId, u8 c, u8 *d, u32 n, T_Status*)` | Un solo descriptor | `DM_ChargeOneProtocolFile` | `_ChargeOneProtocolFileMVCI` (0x10006480) | export 3 |
| 0x10002630 | `_SendCommand` | `void (u16 ecuId, T_VciCmd*, T_SendStatus*)` | Busca la VCI de `ecuId` (0 = VCI activa) y delega | `DM_SendCommand` | `GestComm_GetCurrentVciIndex` o tabla de rutas (0x10003b40), `_SendCommandMVCI` | export 52 |
| 0x10005fc0 | `_SendCommandMVCI` | `void (int vci, u16 ecuId, T_VciCmd*, T_SendStatus*)` | Marca el estado (0xC sistema / 0xD centralita) y envía | `_SendCommand` | `GestComm_DriverSendCommand` | `*(iVar2+0xa14) = 0xc/0xd` |
| 0x100027a0 | `_GetResult` | `void (u16 ecuId, u32 size, u8 *buf, T_Status*)` | Copia la última respuesta | `DM_GetResult` | `_GetResultMVCI` | export 25 |
| 0x100060a0 | `_GetResultMVCI` | `void (int vci, u32 size, u8 *buf, T_Status*)` | Error → `general=1, com=0x34`; éxito → `0/3` | `_GetResult` | `GestComm_DriverGetResult` | export 26 |
| 0x100011a0 | `GestComm_GetCurrentVciIndex` | `int (char refrescar)` | Índice de la VCI activa (memoria compartida `SharedMemDiagBox`, enumeración) | casi todos los exports | `CRouter_GetInstance`, `CRouter_GetCurrentDriver`, `CRouter_EnumVciDevices` | lista de llamadores en Ghidra |
| 0x1001d4c0 | `CRouter_GetInstance` | `CRouter* (void)` | *Singleton* (0xC40 B) | todos | `new` + constructor 0x1001c520 | — |
| 0x1001d360 | `CRouter_GetCurrentDriver` | `CDriver* (CRouter*)` | Driver de la VCI activa | `GestComm_DriverSendCommand`… | — | — |
| 0x1001c7b0 | `CRouter_LoadCommDrivers` | `void (CRouter*, char)` | Carga drivers | `_CreateRouter`, `_LoadCommDrivers` | `CRouter_BuildDrivers` | log `Entree LoadCommDrivers` |
| 0x1001d870 | `CRouter_BuildDrivers` | `void (CRouter*)` | Lee `Gestcomm.ini`: `[CommBOARD] Trace, MaxBytesToLog, Dbwin, LogMinLevel, LogMaxNbFiles, LogMaxFileSize`; por driver `ToolName, DriverType, LinkType, BlockDevice, InRegistry, UseDevicesDatasFile, PingTime, USBReconnectionTimeout, ImeDLLName, StartFwBeforeInit`. `LinkType=USB` → flag +0xB02 | `CRouter_LoadCommDrivers`, `_CreateRouter_Exp` | `CRouter_CreateUsbDrivers` (diferido), `CSpyAndSim_Load` | cadenas `Entree CRouter :: BuildDrivers`, `TraceDriverManager%ld_%hd-%02hd-%02hd_.log` |
| 0x10020e60 | `CRouter_CreateUsbDrivers` | `void (CRouter*, char)` | Crea un **`CUSBCommDriver`** (vtable 0x100372cc) por dispositivo UUM; tipo en +0x14D (8 = PassThru XS) | `CRouter_EnumVciDevices`, `CRouter_BuildDrivers` | `UUM_EnumDevices` | `*puVar7 = CUSBCommDriver::vftable` |
| 0x10003530 | `GestComm_DriverSendCommand` | `void (T_VciCmd*, T_SendStatus*)` | Comprueba acceso y llama al método virtual +0x0C del driver | exports `…MVCI`, `_RouteECU` | `CRouter_GetCurrentDriver`, vtable+0x0C | — |
| 0x10003650 | `GestComm_DriverGetResult` | `void (u32 size, u8 *buf)` | Método virtual +0x10 | `_GetResultMVCI`, `_Test_CommunicationMVCI`, `_MesureTensionMVCI` | vtable+0x10 | — |
| 0x10029780 | `CUSBCommDriver_SendCmd` | `void __thiscall (CUSBCommDriver*, T_VciCmd*, T_SendStatus*, u8 *data)` | Trocea en `MaxBlockSize` (+0xE8, defecto 0x3EA), arma la cabecera de 12 B, timeout de `SUPER.PC` si `codeCal==0`, registra `Code cal`/`Code Com` y envía | vtable 0x100372d8 | `CDriver_GetSysCmdTimeout`, `UUM_DeviceIoControl` | logs `Entree CUSBCommDriver::SendCmd`, `------ Code cal = %02x` |
| 0x1002a830 | `CUSBCommDriver_GetResult` | `void __thiscall (…, u32 size, u8 *buf)` | Devuelve la respuesta ya leída | vtable 0x100372dc | `UUM_DeviceIoControl` (rama 0x222010 → caché 0x1002ec40) | — |
| 0x10029700 | `CUSBCommDriver_Init` | `int __thiscall (…, char)` | Inicialización (comando 0x12 en el tipo PassThru) | vtable 0x100372d0 | 0x1000df90 | — |
| 0x1002df00 | `UUM_DeviceIoControl` | `void __fastcall (…, void *in, u32 timeout, DWORD ioctl, u32 inLen, u16 *out, u32 outLen, u32 *ret, u32 tipo, u32 id)` | Abre el dispositivo, `DeviceIoControl(0x22200C)`; si hay datos, `DeviceIoControl(0x222010)` y los guarda; estados 0x65/0x34–0x37 → «Cable disconnected»; reintenta hasta el timeout; cierra | `CUSBCommDriver_SendCmd/GetResult` | `UUM_OpenDevice`, `DeviceIoControl` | `if (param_4 == 0x222010)`; log `UUM: Cable disconnected (status %d)!` |
| 0x1002de10 | `UUM_OpenDevice` | `HANDLE (u32 timeout, u32 tipo, u32 id)` | Busca y abre la ruta del dispositivo | `UUM_DeviceIoControl` | `UUM_EnumByInterfaceGuid` | — |
| 0x1002dd40 | `UUM_EnumDevices` | `int (u32 máscara)` | Enumera dispositivos Actia (primero por GUID, luego método antiguo) | `CRouter_CreateUsbDrivers` | `UUM_EnumByInterfaceGuid`, 0x1002eec0 | — |
| 0x1002f140 | `UUM_EnumByInterfaceGuid` | `int (…, u32 máscara)` | `SetupDiGetClassDevsA(&{75A835F4-D77D-4402-8585-C42247F25B76}, 0, 0, 0x12)` + filtro por VID/PID | `UUM_EnumDevices`, `UUM_OpenDevice` | SetupAPI | GUID en 0x100371c8 |
| 0x1000e5f0 | `CDriver_GetSysCmdTimeout` | `void (u8 codeCom, u32 *timeout)` | Timeout del comando de sistema según `SUPER.PC` (`SysCmdFile`) | `CUSBCommDriver_SendCmd` y otros drivers | `CDriver::InitSysCommandList` | log `CDriver :: GetTimeOutCmd  after InitSysCommandList` |

## Fuera del camino de la Lexia 3 USB (solo referencia)

| Dirección | Nombre | Nota |
|---|---|---|
| 0x100155e0 | `CProtocolV2_BuildFrame` | Cabecera de 10 B (`id`, `dataLength`+4, `timeout`/100, `canalID`, `cmdCode`, `blockInd`) para `LinkType=USB2`/BT |
| 0x1002c2c0 / 0x1002c730 | `CUSBGenDriver_SendCmd` / `_GetResult` | Driver `USB2` (`\\.\VComUSB2%d`) |
| 0x1002e1a0 | `UUM_ReadSerialNumber` | Comando 0x09 (lectura EEPROM), ejemplo en `drivers-usb.md` §2.3 |
| 0x10027d30 | `CSpyAndSim_Load` | `HKCU\Software\Actia\SpyAndSim\ApplicationPath` → `SpyAndSim.dll` |
| 0x100228f0 | `CRouter_InitSharedVciMemory` | `SharedVciMemName` |
| 0x10009a00 / 0x10009a70 / 0x10009c90 | `GestComm_GetLogger` / `GestComm_LogWrite` / `GestComm_OpenLogFile` | Log (`Log_Gestcomm.txt`, `LOG_GESTCOMM%ld`) |

## Vtable de `CUSBCommDriver` (0x100372cc)

| Índice | Desplazamiento | Función |
|---|---|---|
| 0 | +0x00 | destructor (0x100296b0) |
| 1 | +0x04 | `CUSBCommDriver_Init` |
| 3 | +0x0C | `CUSBCommDriver_SendCmd` |
| 4 | +0x10 | `CUSBCommDriver_GetResult` |
| 11–15 | +0x2C…+0x3C | comunes de `CDriver` (0x1000e740…0x1000f060) |

Listado completo de vtables: `tools/ghidra/Fase1ComVtables.java`.

## Fase 3: comandos de sistema de la interfaz

Analizado en el proyecto `re_work/ghidra/fase3-interfaz/` (copia de `GestComm.dll`; los proyectos de la fase 1 no se tocan). Nombres en `tools/ghidra/fase3_if_nombres.csv`. Especificación: [spec.md](../03-interfaz-lexia3/spec.md) §7–§8.

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x1000df90 | `GestComm_SendSysCmd` | `bool __fastcall (u32 len, u8 código, u8 *datos, u32 *out)` (driver en ESI) | Comando de sistema `{00, código, AA, 0, timeout de SUPER.PC, len}`; no lo manda si el código no está en `SUPER.PC` | `CUSBCommDriver_Init`, `CUSBCommDriver_SendBootCmd`, `CUSBCommDriver_BoardGetInfo`, ~40 más | método +0xC del driver | `uStack_12 = 0xaa`; búsqueda en la lista de `SUPER.PC` |
| 0x1000e5f0 | `CDriver_GetSysCmdTimeout` | `bool (u8 código, u32 *timeout)` | **Primera** fila de `SUPER.PC` con ese código; 150 ms si no está. `CUSBCommDriver_SendCmd` lo usa **siempre** que `Code cal == 0`, ignorando el *timeout* del llamante | `CUSBCommDriver_SendCmd` y otros drivers | — | `*param_2 = 0x96` |
| 0x1000e7d0 | `CDriver_ThreadPingVCI` | `void (CDriver*)` | Cada `PingTime` ms (1000): comando `FF` con bloque **0x55** y *timeout* 1000; con `LinkType` BT_2/Ethernet manda `AB` («rssi 0») | `FUN_1000e740` (vtable +0x2C) | `SendCmdBlock`, `GetCmdBlockStatus` | `uStack_423 = 0xff; uStack_422 = 0x55` |
| 0x10029700 | `CUSBCommDriver_Init` | `bool __thiscall (char reiniciar)` | Salvo PassThru XS (tipo 8): `07` → `Sleep(100)` → `12` | vtable +4; `_InitialiseCommBoardMVCI` → `FUN_1001c850` | `CUSBCommDriver_SendBootCmd`, `GestComm_SendSysCmd(…, 0x12, …)` | **corrige** «comando 0x12 en el tipo PassThru» de la tabla de arriba |
| 0x10029770 | `CUSBCommDriver_Reset` | `void (char)` | Solo `07` (0x77 en PassThru XS) | vtable +8; `CRouter_ResetDriver` | `CUSBCommDriver_SendBootCmd` | — |
| 0x1002aa70 | `CUSBCommDriver_SendBootCmd` | `bool (char)` | `07` (vuelta al cargador) o `0x77` (tipo 8) | `Init`, `Reset` | `GestComm_SendSysCmd` | `'\a'`, `'w'` |
| 0x1002aae0 | `CUSBCommDriver_BoardGetInfo` | `void __thiscall (int tipo, u8 *out, u32 tam, T_Status*)` | Tipos 1/2/3 = **lectura de EEPROM `09`** con datos `00 1C` / `06 0A` / `16 06` (tipo 3 = n.º de serie); PassThru XS: textos fijos | vtable +0x24; `_BoardGetInfoMVCI` (0x10005aa0) tipos 1–3 | `GestComm_SendSysCmd`, `CUSBCommDriver_GetResult` | `local_5c/local_5b`; tipos 4–7 de `_BoardGetInfoMVCI` no tocan la interfaz (5 = `MaxBlockSize`) |
| 0x10003420 | `GestComm_ResetAccess` | `void (int, char)` | Acceso y reinicio del driver | `_ResetCommBoardMVCI`, `_CleanMVCI` | `CRouter_ResetDriver` | «Acces permis» |
| 0x1001c8e0 | `CRouter_ResetDriver` | `bool __thiscall (CRouter*, int)` | Métodos +8 (reset), +0x3C y +0x18 (cierre) del driver activo (o de todos) | `GestComm_ResetAccess`, `_Clean` | vtable | — |
| 0x10007a70 | `CASCommDriver_ConcatResponse` | — | Driver `VCommAS` (no la Lexia por USB): respuestas en bloques con byte 4 = 0xAA/0x55 y «ACK for response» | `FUN_10006fe0` (vtable `CASCommDriver` 0x1003468c +0xC) | `DeviceIoControl` | referencia para la cabecera de respuesta (**HIPÓTESIS**) |

Datos de los comandos que ya estaban en la tabla de la fase 1: `_SetPlusVBatMVCI` manda `0A` con **`03 00`** para activar y `03 01` para desactivar (ensamblador 0x100055f0–0x100055fb); `_MesureTensionMVCI` lee `[V][cV]`; `_Test_CommunicationMVCI` pone `general = 0x65` si `datos[0] == 0`. `CUSBCommDriver_SendCmd` resta 20 al tamaño de la respuesta y `CUSBCommDriver_GetResult` copia desde +0x14.

## Pendiente

- Prototipo exacto de `_RemoveECU`.
- Formato de las respuestas de `FF`, `FE` y `09` (captura, fase 3).
