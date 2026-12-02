# `APP/OUTILREP/EXE/CommCAL.dll` (nivel A)

- **Qué es:** capa de comunicación de PP2000 (Borland C++Builder, x86, 260 096 B). Dos papeles:
  1. **`C_DriverManager`**: carga `gestcomm.dll` y reexporta sus 17 funciones como `_COM_*`.
  2. **Intérprete DSD**: lee `EXE/DSD.FDB` (servicios, tramas, parámetros, conversiones, estados, CRC) y ejecuta «unidades de servicio».
- **Quién la carga:** `COMMVEH.DLL` (`C_CommCal_LoadFuncCommCAL` 0x004300f8, `LoadLibraryEx` + 61 `GetProcAddress`; DbgOut `DLLShared  CommCal.DLL:C:\APP\OUTILREP\EXE\CommCAL.dll`).
- **Configuración:** `commCAL.ini` (`[PATH] Gestcomm_Path`, `[BD] DSDprefix/DSDBDName`, `[DBDataReadingSIDs]`).
- **Base de datos:** importa `ACTBD32FB.DLL` por ordinal (envoltorio Firebird); usuario `sysdba`/`masterkey` (+0x334d6).
- **Proyecto de Ghidra:** `re_work/ghidra/fase1-comunicacion/` (programa `CommCAL.dll`). Convención Borland: Ghidra pierde a menudo los parámetros en registro; los prototipos se han cruzado con GestComm, COMMVEH y las trazas `DbgOut`.

## Exports `_COM_*` → GestComm (envoltorios 1:1)

Cada export obtiene `C_Comm_GetInstance` (0x004102a4; el objeto tiene en +0x2C el `C_DriverManager`) y llama a un método `DM_*` que hace `call [tabla+desplazamiento]`. Si la función de GestComm no está cargada, el estado vale `general=0x194, com=3`.

| Export | `C_Comm` | `DM_*` (dirección) | Puntero en la tabla | Export de GestComm |
|---|---|---|---|---|
| `_COM_createRouter` | 0x004128f4 | `DM_CreateRouter` (0x00419248) | +0x04 | `_CreateRouter` |
| `_COM_initialiseCommBoard` | 0x004127b4 | `DM_InitialiseCommBoard` (0x00419260) | +0x08 | `_InitialiseCommBoard` |
| `_COM_resetCommBoard` | 0x00412854 | `DM_ResetCommBoard` (0x00419290) | +0x0C | `_ResetCommBoard` |
| `_COM_SendCommand` | `C_Comm_SendCommand` 0x00412e8c | `DM_SendCommand` (0x00419440) | +0x10 | `_SendCommand` |
| `_COM_GetResult` | `C_Comm_GetResult` 0x004129b0 | `DM_GetResult` (0x004194a0) | +0x14 | `_GetResult` |
| `_COM_ChargeProtocolFile` | `C_Comm_ChargeProtocolFile` 0x00412cfc | `DM_ChargeProtocolFile` (0x00419514) | +0x18 | `_ChargeProtocolFile` |
| `_COM_ChargeOneProtocolFile` | 0x00412dd8 | `DM_ChargeOneProtocolFile` (0x0041957c) | +0x1C | `_ChargeOneProtocolFile` |
| `_COM_RouteECU` | `C_Comm_RouteECU` 0x0041298c | `DM_RouteECU` (0x004192c0) | +0x20 | `_RouteECU` |
| `_COM_RemoveECU` | 0x00412970 | `DM_RemoveECU` (0x004192fc) | +0x24 | `_RemoveECU` |
| `_COM_MesureTension` | 0x004129e8 | `DM_MesureTension` (0x00419380) | +0x28 | `_MesureTension` |
| `_COM_SetPlusVBat` | 0x00412ad4 | `DM_SetPlusVBat` (0x0041931c) | +0x2C | `_SetPlusVBat` |
| `_COM_Test_Communication` | 0x00412b78 | `DM_TestCommunication` (0x00419350) | +0x30 | `_Test_Communication` |
| `_COM_BoardGetInfo` | 0x00412c18 | `DM_BoardGetInfo` (0x004193c4) | +0x34 | `_BoardGetInfo` |
| `_COM_closeCommSession` | 0x00412924 | `DM_CloseCommSession` (0x004195f8) | +0x38 | `_CloseCommSession` |
| `_COM_openCommSession` | 0x00412908 | `DM_OpenCommSession` (0x004195b8) | +0x3C | `_OpenCommSession` |
| `_COM_getCommSessions` | 0x0041293c | `DM_GetCommSessions` (0x00419624) | +0x40 | `_GetCommSessions` |
| `_COM_CleanupXS` | 0x0041295c | `DM_CleanupXS` (0x0041968c) | +0x44 | `_CleanupXS` |

Prototipos: los de GestComm (`docs/binarios/GestComm.dll.md`). Particularidades:
- `_COM_SendCommand(…, u16 ecuId, T_VciCmd*, …)` devuelve el `T_SendStatus` y guarda `resultSize`; si GestComm devuelve falso con `general==0`, fuerza `general=0x191, com=0x15` (`C_Comm_SendCommand`).
- `_COM_GetResult(u16 ecuId, u32 size, u8 *buf, T_Status*)` pone a cero el búfer antes (`C_Comm_GetResult` → `memset`), y `DM_GetResult` reserva un búfer temporal, llama a GestComm y copia.

## Funciones del camino

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x00418e90 | `C_DriverManager_LoadGestComm` | `bool (C_DriverManager*)` | Ruta = unidad de `commCAL.dll` + `CommCAL.ini [PATH] Gestcomm_Path` + `\gestcomm.dll`; `LoadLibraryA`; 17 `GetProcAddress` a la tabla +0x04…+0x44; falla si falta alguna (salvo `_CleanupXS`) | constructor de `C_Comm` (0x00410470) | `GetPrivateProfileStringA`, `LoadLibraryA`, `GetProcAddress` | cadenas +0x36e46 `CommCAL.ini`, +0x36e57 `Gestcomm_Path`, +0x36e66 `\gestcomm.dll`, +0x36e76…+0x36f73 |
| 0x0041922c | `C_DriverManager_FreeGestComm` | `bool (C_DriverManager*)` | `FreeLibrary` | 0x00418e18 | — | — |
| 0x00419248…0x0041968c | `DM_*` | ver tabla anterior | Llamada indirecta a GestComm con estado por defecto 0x194/3 | `C_Comm_*` | GestComm | — |
| 0x004102a4 | `C_Comm_GetInstance` | `C_Comm* (void)` | *Singleton* | todos los `_COM_*` | — | — |
| 0x00412e8c | `C_Comm_SendCommand` | `bool (C_Comm*, u16 ecuId, T_VciCmd*, T_SendStatus*)` | Envía y guarda el estado del servicio | `_COM_SendCommand` | `DM_SendCommand`, 0x004150d8 (guarda estado) | `local_4c = 0x191; local_48 = 0x15` |
| 0x00412f80 | `C_Comm_ExecuteServiceUnit` | `bool (C_Comm*, …, u16 ecuId, char simul, u8 hdr[8], …)` | Toma la unidad de servicio abierta, calcula y arma la petición DSD, y la envía con la cabecera de 8 B que le da COMMVEH (`Code cal`, `Code Com`) | `_COM_executeServiceUnit`, `_COM_executeServiceUnitSimul`, 0x004145f4 (`…AndWait`) | `C_DiagService_GetServiceUnit`, `C_DiagServiceUnit_GetRequestSize/BuildRequest/SetRequest`, `DM_SendCommand` | DbgOut: `ExecuteServiceUnit(i_usEcuID: 409) … o_ResultSize: 29` + `Sent: FF 06 00 00 …` + `Sent: 21 80` |
| 0x00414524 | `C_Comm_GetServiceUnitExecutionStatus` | `bool (…, u32 *resultSize, T_Status*)` | Lee la respuesta con `_GetResult` | `_COM_getServiceUnitExecutionStatus` | `DM_GetResult` | DbgOut `GetServiceUnitExecutionStatus() … o_ResultSize: 8` |
| 0x004147c0 | `C_Comm_GetServiceUnitECUAnswer` | `bool (…, u8 *buf, u32 *len)` | Bytes de la centralita (sin la cabecera de estado `4F 4B 00 00 00`) | `_COM_getServiceUnitECUAnswer` | — | DbgOut `Rcvd: 61 80 …` |
| 0x00414a88 | `C_Comm_GetServiceUnitAllParamsValue` | — | Reparte la respuesta en parámetros (`ADDDATA`, `BLOCK`, `MAPPED`) | `_COM_getServiceUnitAllParamsValue` | — | DbgOut |
| 0x00414908 | `C_Comm_GetParamConversionFormula` | — | `CONVFORM` de un parámetro | `_COM_getServiceUnitParamConversionFormul` | — | SQL +0x315b1 |
| 0x00413250 | `C_Comm_OpenDSD` | `void (C_Comm*, long ecuVeId, s16 *status)` | Abre una versión (`ECUVER`) y crea las vistas `SERVVIEW`/`PARAMVIEW`/`STATEVIEW` | `_COM_openDSD` | ACTBD32FB | DbgOut `OpenDSD(idDSD: 4567) - Status: 0`; SQL +0x30d74 |
| 0x00413408 | `C_Comm_OpenDiagService` | `(…, const char *serSName, …)` | Servicio por `SERSNAME` (`SC`, `RDBLID`…) | `_COM_openDiagService` | SQL +0x2e5d4 | DbgOut `OpenDiagService(pServiceName: 'RDBLID')` |
| 0x00413588 | `C_Comm_OpenDiagServiceUnit` | `(…, const char *unit, …)` | Unidad por `SERUNSNAME` o por el valor del byte 2 (LID) | `_COM_openDiagServiceUnit` | SQL +0x2eb94 / +0x2ffc4 | DbgOut `OpenDiagServiceUnit(i_pServiceUnitName: '80')` |
| 0x00413758 | `C_Comm_IdentifyDSD` | — | Elige versión cruzando `IDENTIF` (`IDEMNEMONAME/VALUE`) con la identificación leída | `_COM_identifyDSD` | SQL +0x2e6f0 | COMMVEH `CmCAL IdentifyMessagerie …` |
| 0x0041e6a8 | `C_DiagService_GetServiceUnit` | — | Unidad de servicio activa | `C_Comm_ExecuteServiceUnit` | — | **HIPÓTESIS** |
| 0x00418670 / 0x004186bc / 0x004186ec | `C_DiagServiceUnit_GetRequestSize` / `_BuildRequest` / `_SetRequest` | — | Tamaño, relleno con parámetros y copia de la petición | `C_Comm_ExecuteServiceUnit` | — | **HIPÓTESIS** del reparto exacto |

## Modelo de `DSD.FDB` usado por el intérprete

| Tabla | Columnas que usa CommCAL | Papel |
|---|---|---|
| `ECUVER` | `ECUVEID`, `ECUVEECUNAME`, `ECUVEMNEMONAME`, `ECUVEDEFMODE` | Versión de centralita (p. ej. `HDI_SID803_T5VAN_V3_*`) |
| `IDENTIF` | `ECUVEID`, `IDEMNEMONAME`, `IDEMNEMOVALUE` | Huella para reconocer la versión |
| `I_ECUSER` → `SERVICE` | `SERID`, `SERSNAME`, `SERLNAME`, `SERDESCRIPTION` | Servicios por versión |
| `SERVUNIT` | `SERUNID`, `SERUNSNAME`, `SERUNDESCRIPTION` | Unidad (p. ej. el LID) |
| `SERVUNITFRAME` + `SERVUNITFRAMETYPE` | `SERUNFRID`, `SERUNFRTYID` (0 REQUEST, 1 ANSWEROK, 2 ANSWERKO) | Tramas de la unidad |
| `I_SERPAR` | `ISPBYTEPOS`, `ISPVALUE`, `ISPNUMBER`, `PARTYID`, `PARID`, `BLOID`, `CRCID`, `MAPID` | Contenido de cada trama byte a byte (pos. 1 = SID, pos. 2 = LID) |
| `PARTYPE` | 0 SIMPLE, 1 PARAMETER, 2 MAPPED, 3 BLOCK, 4 CRC | Tipo de elemento |
| `PARAM` + `DATATYPE` | `PARSNAME`, `PARLNAME`, `PARENCODING`, `PARTYPE`; `DATTYID` (0 BINARY, 1 BOOLEAN, 2 NUMERIC) | Parámetro |
| `ADDDATA` + `ADDTYPE` | `ADDABSOLUTENUMBER`, `ADDBYTELENGTH`, `ADDBYTEORDER`, `ADDBITLENGTH`, `ADDBITMASK`; `ADDTYID` (0 BYTES, 1 BITS, 2 MAPPED) | Ubicación y tamaño |
| `BLOCK` | `BLOSNAME`, `BLOBYTEPOS`, `BLOMINOCCURS`, `BLOMAXOCCURS`, `BLOBYTELENGTH` | Grupos repetidos |
| `CRC` | `CRCFIRSTBYTE`, `CRCLASTBYTE`, `CRCPOLYNOM`, `CRCBYTELENGTH`, `CRCBLOCKNAME` | Suma de control dentro de la trama |
| `MAPPED` | `MAPSNAME`, `MAPLID`, `MAPID` | Parámetros «mapeados» por LID |
| `CONVFORM` | `CONTYID`, `CONFACTOR`, `CONOFFSET`, `CONFORMULA`, `CONUNIT` | Conversión a unidad física |
| `STATES` + `STATESTYPE` | `STASNAME`, `STAVALUE`, `STAMINVALUE`, `STAMAXVALUE`; tipos 0–4 | Estados con nombre |

SQL completo en claro: cadenas CommCAL +0x2e5a4 a +0x318ac (no se reproduce entero; se lee con `strings -t x`).

## Pendiente

- Algoritmo exacto de `BuildRequest` (orden de bytes, bits, CRC) y de la decodificación: necesario para el intérprete propio en la fase 5. Se especifica con capturas de centralitas CAN del 307.
- `DBMESS_V0.4.FDB` (+0x33471): nombre de base alternativo sin uso visto.
- `[DBDataReadingSIDs]`: relación con `_COM_getLidList`/`_COM_getMPMLidList` (**HIPÓTESIS**).
