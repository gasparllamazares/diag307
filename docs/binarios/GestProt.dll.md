# `AWRoot/drv/GestProt.dll` (nivel A)

- **Qué es:** intérprete de Actia, en el PC, de los descriptores de protocolo `C_*` (configuración, 28 caracteres), `P_*.68K` (K-line, registros de 45 caracteres) y `P_*.PRO` (CAN, binario). Lo usa `GestComm.dll` (`CPThrCommDriver`, cadenas `_GestProtLoadConf`… en +0x35c6c) para interfaces J2534 que no ejecutan el firmware de Actia: traduce los descriptores a tramas completas y a *comparams* (`CP_P2Max`, `CP_TesterPresentTime`…). MSVC 8, x86, 90 112 B (2020-12-03), 31 exports. Clases RTTI: `CComParamBuilder`, `CProtDesc`, `CProtPSA2x` (K-line KWP2000 PSA), `CProtDOC` (DiagOnCan), `CProtBOSCH`.
- **Por qué es nivel A:** es la mejor fuente para la **semántica de los descriptores** que hay que escribir para la Lexia 3 (regla 5). PP2000 no lo llama con la Lexia por USB (el firmware hace ese trabajo).
- **Proyecto de Ghidra:** `re_work/ghidra/fase3-interfaz/` (programa `/GestProt.dll`, base 0x10000000). Nombres aplicados con `tools/ghidra/Fase3IfRename.java` + `tools/ghidra/fase3_if_nombres.csv` (45 funciones).
- **Especificación resultante:** [docs/03-interfaz-lexia3/descriptores.md](../03-interfaz-lexia3/descriptores.md).
- **Estado global:** `DAT_10010470` → `{+0 conf*, +4 protocolo*, +8, +0xC código de modo degradado}`; último estado en `DAT_10010474` (`_GestProtGetLastStatus`).

## Códigos de estado (`_GestProtGetLastStatus`)

| Código | Causa | Dónde |
|---|---|---|
| 2 | sin memoria | varios |
| 4 | no hay protocolo cargado | exports |
| 5 | ID de parámetro desconocido | `CProtPSA2x_GetParamValue`, `CProtDOC_GetParamValue` |
| 6 | `P_*` mal formado (no múltiplo de 45 / registro binario cortado) | `CProtPSA2x_Parse`, `CProtDOC_ParseBin` |
| 7 / 8 | sin ranura libre (más de 40 comandos) / comando desconocido | `CProtPSA2x_FindCmdSlot` |
| 0xD | `Code cal` del registro distinto del del `C_*` | `CProtPSA2x_Parse` |
| 0x19 | no hay configuración cargada | `_GestProtGetInfosConf`, `GestProtGetLines` |
| 0x1B / 0x1C | protocolo o línea K desconocidos | `GP_ConfKLine` |
| 0x1E / 0x1F | uso de líneas inválido / protocolo K no soportado | `GP_ParseConf` |
| 0x21 | referencia de tensión inválida | `GP_ParseConf` |
| 0x22 | `C_*` de longitud ≠ 28 | `GP_CopyConfText` |
| 0x23 | modo `O` con protocolo K | `GP_ParseConf` |
| 0x30 | línea CAN sin entrada en la tabla | `GP_ConfCan` |
| 0xFF | tipo no soportado (`PT`, `PS`) | `GP_ParseConf`, `GP_LoadConf` |

## Funciones del camino

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x1000ac00 | `_GestProtLoadConf` (export 26) | `bool (u8 *conf, int len)` | Carga un `C_*` | `GestComm` (`CPThrCommDriver`), `CComParamBuilder_Build` | `GP_LoadConf` | export |
| 0x1000ac50 | `_GestProtLoadProt` (export 28) | `bool (u8 *prot)` (longitud en EDI) | Carga un `P_*` en la clase creada por `LoadConf` | ídem | `GP_LoadProt` | export |
| 0x1000acb0 | `_GestProtGetParamValue` (export 24) | `bool (int n, {u32 id; u32 valor}[n], bool extendido, u8 cmd)` | Valores de tiempos por ID | ídem | método +4 | export |
| 0x1000acf0 | `_GestProtGetEntireReq` (export 11) | `int (u8 cmd, u8 *params, int nparams, u8 *trama, …)` | Trama completa de un `Code Com` | ídem | método +0xC | export |
| 0x1000ad40 | `_GestProtGetFollowMsg` (export 13) | `void (u8 cmd, u8 *trama, u32 *periodo, …)` | Trama del comando encadenado | ídem | método +0x10 | export |
| 0x1000ad80 | `_GestProtPrepareResp` (export 30) | `int (u8 cmd, u8 *resp, int n, u8 *out, int *nout)` | Valida y recorta la respuesta | ídem | método +0x14 | export |
| 0x1000af90 | `GetTesterPresentValue` (export 4) | `bool (u8 cmd, {bool; u32 periodo}*)` | ¿Tiene *tester present* periódico? | `CComParamBuilder_Build` | método +0x28 | export |
| 0x1000ab70 | `GP_DllMain` | `BOOL (h, reason)` | Crea/destruye el contexto global (0xF B) | CRT | — | — |
| 0x10005400 | `GP_LoadConf` | `bool (u8 *conf, int len)` | Parsea el `C_*` y crea la clase según el tipo: 0–3, 0xE → `CProtPSA2x` (0x7799 B); 4–9, 0xB–0xD, 0xF–0x11 → `CProtDOC` (0x796E B); 0xA, 0x12 → `CProtBOSCH` (0x7795 B) | `_GestProtLoadConf`, `CComParamBuilder_Build` | `GP_CopyConfText`, constructores | `operator_new(0x7799/0x796e/0x7795)` |
| 0x100046c0 | `GP_CopyConfText` | `bool (u8 *conf, int len, …)` | Exige 28 B y copia | `GP_LoadConf` | `GP_ParseConf` | `if (param_2 != 0x1c)` |
| 0x10004740 | `GP_ParseConf` | `bool (conf*, u32 *baudios, char *proto)` | Campos 0–15 del `C_*`; velocidad CAN por los caracteres 13–14; desplazamiento de cabecera +0x1d = 5 (0 en `PS` y CAN `R`) | `GP_CopyConfText` | `GP_HexToBytes`, `GP_ConfKLine`, `GP_ConfCan` | cadenas `"XX"`, `"KL"`, `"UB"`, `"PT"`, `"PS"` |
| 0x10004d10 | `GP_ConfKLine` | `bool (conf*, int usoLineas)` | Tipo de protocolo K (`K0`–`K8`, `B1`, `B2`, `IS`) y línea (tabla 0x1000d5f8 → vía) | `GP_ParseConf` | — | tabla `{"10","iso",7}…` |
| 0x10004f40 | `GP_ConfCan` | `bool (conf*, int usoLineas)` | Tipo CAN (`C0`–`CR`, `R1`, `R2`) y línea (tabla 0x1000d688) | `GP_ParseConf` | — | tabla `{"C01","CAN_DIAG",1}…` |
| 0x100051b0 | `GP_GetLines` | `void (u32 *viaA, u32 *viaB, conf*)` | Vías de la toma por los caracteres 6–8 (tabla 0x1000d898) | `GestProtGetLines` | — | `C01:3/8`, `C02:6/14`… |
| 0x10005310 | `GP_GetInfosConf` | `void (out*)` | Copia la configuración (incluye +0x1d) | `_GestProtGetInfosConf` | — | — |
| 0x10005660 | `GP_GetBaudRate` | `bool (u32 *, ctx*)` | K: del `P_*`; CAN: de la configuración | `_GestProtGetBaudRate` | método +0x1c | — |
| 0x100078f0 | `GP_LoadProt` | `bool (u8 *prot)` | Copia el `P_*`, llama a Init (+0) y Parse (+8) | `_GestProtLoadProt` | vtable | — |
| 0x1000b740 | `GP_HexToBytes` | `void (u8 *out, char *hex)` | `sscanf("%2x")` por pares (`XX` no se convierte) | varias | `sscanf` | — |
| 0x10001170 | `CComParamBuilder_Build` | `void (conf*, prot*, CComParamBuilder*, int, int)` | Traduce a *comparams*: `CP_K_L_LineInit`, `PINK/PINH/PINL`, `CP_P1Min…CP_P4Max` (×1000), `CP_TIdle`, `CP_TInil`, `CP_TWup`, `CP_InitializationSettings` (1 = 5 baudios, 2 = rápida), direcciones, `CP_TesterPresent*`, `CP_Can*`, `CP_Bs/Cs/Br/Cr/StMin/P2Max/BlockSize/P2Star`, `CP_Baudrate` | `GestProtGetComParamValue` | casi todos los exports | cadenas `CP_*` (+0xd17c…+0xd50c) |
| 0x10009110 | `CProtPSA2x_ctor` | `CProtPSA2x* (conf*, cal, tipo, cmdInit, cmdFin)` | +0xC cal, +0xD init, +0xE fin, +0x7790 tipo | `GP_LoadConf` | — | `CProtPSA2x::vftable` |
| 0x10009160 | `CProtPSA2x_InitDefaults` | método +0 | Valores por defecto de P1–P4 (N/E), W1–W5, TIniL, TWup según el tipo | `GP_LoadProt` | — | constantes 0xfa, 0x3c, 0x14, 0x32… |
| 0x100093a0 | `CProtPSA2x_GetParamValue` | método +4 | ID 1 baudios; 6–0xD P1min…P4max; 0xE–0x12 W; 0x13 TIdle; 0x14 TIniL; 0x15 TWup; 0x1A–0x1C de la ranura (baudios, …) | `_GestProtGetParamValue` | `CProtPSA2x_FindCmdSlot` | `switch` |
| 0x100096a0 | `CProtPSA2x_Parse` | método +8 | Registros de 45 caracteres; `Code cal` = el del `C_*` | `GP_LoadProt` | `CProtPSA2x_ParseRecord`, `CProtPSA2x_CompactFixedPositions` | `% 0x2d`; estados 6 y 0xD |
| 0x100097e0 | `CProtPSA2x_ParseRecord` | `bool (char rec[45], ctx*)` | `P`/`W`/`C`-tiempo → `ParseTiming`; resto → ranura | `CProtPSA2x_Parse` | `ParseTiming`, `FindCmdSlot`, `InitCmdSlot`, `ParseCmdRecord` | — |
| 0x10009b70 | `CProtPSA2x_ParseTiming` | `void (ctx*)` | P1–P4 (col. 5), W1–W5, TWup (`C` col. 12 = `W`), TIniL (`0`); unidad `S` ×1000; `m`/`M`; `N`/`E` | `CProtPSA2x_ParseRecord` | `atoi` | +0x76cf…+0x7705 |
| 0x10009c90 | `CProtPSA2x_FindCmdSlot` | `int (ctx*, u8 cmd, bool marcarError)` | Busca/reserva ranura (40 × 0x2F8 B) | varias | — | estado 7/8 |
| 0x10009da0 | `CProtPSA2x_InitCmdSlot` | `void (ctx*, int idx)` | 10 400 baudios (K) o 9600 (PSA2), 4 o 2 posiciones de cabecera, origen F1 | `CProtPSA2x_ParseRecord` | `GP_HexToBytes` | `0x28a0`, `0x2580`, `0xf1` |
| 0x10009f70 | `CProtPSA2x_ParseCmdRecord` | `void (ctx*, int idx)` | Columnas 15–41: E/R, byte constante, byte del PC (parámetro, `+`), baudios, periodo, comando encadenado, marca 41 | `CProtPSA2x_ParseRecord` | `GP_HexToBytes`, `atoi`, `atol` | offsets +0x7766…+0x7780 |
| 0x1000a5d0 | `CProtPSA2x_CompactFixedPositions` | `void (ctx*)` | Marca las posiciones de cabecera que no da el descriptor | `CProtPSA2x_Parse` | — | — |
| 0x100098a0 | `CProtPSA2x_GetEntireReq` | método +0xC | Trama de un comando con los parámetros; actualiza destino/origen; tipo del encadenado | `_GestProtGetEntireReq`, `CProtPSA2x_GetTesterPresent` | `BuildRequest`, `GetFollowInfo` | — |
| 0x1000a730 | `CProtPSA2x_BuildRequest` | `int (ctx*, u8 *params, int n, u8 *out)` | Plantilla + parámetros en posiciones libres (`0xFF` = el resto) | `GetEntireReq`, `GetFollowMsg` | `SyncAddresses` | — |
| 0x1000a980 | `CProtPSA2x_SyncAddresses` | `void (ctx*)` | Cabecera/destino/origen compartidos entre comandos | `BuildRequest` | — | +0x7795…+0x7798 |
| 0x1000aa00 | `CProtPSA2x_GetFollowInfo` | `void (ctx*, out*)` | Encadenado periódico (2) o simple (1) y su código | `GetEntireReq`, `GetFollowMsg` | — | — |
| 0x10009a10 | `CProtPSA2x_GetFollowMsg` | método +0x10 | Trama del encadenado y su periodo (+0x7707) | `_GestProtGetFollowMsg`, `GetTesterPresent` | `BuildRequest` | — |
| 0x10006e10 | `CProtPSA2x_PrepareResp` | método +0x14 | Valida y recorta la respuesta | `_GestProtPrepareResp` | `MatchAndStripResp` | — |
| 0x1000a880 | `CProtPSA2x_MatchAndStripResp` | `char (…)` | Compara con los bytes `R` esperados (−1 si no cuadra) y copia desde el desplazamiento declarado | `PrepareResp` | — | — |
| 0x10009a90 | `CProtPSA2x_GetInfosProt` | método +0x18 | Destino y origen en texto `%02X` | `_GestProtGetInfosProt` | `sprintf` | — |
| 0x10009b20 | `CProtPSA2x_GetBaudRate` | método +0x1c | Baudios de la ranura del comando de fin | `GP_GetBaudRate` | — | — |
| 0x1000aa60 | `CProtPSA2x_GetTesterPresent` | método +0x28 | Si el encadenado es periódico, su trama y periodo | `GetTesterPresentValue` | `GetEntireReq`, `GetFollowMsg` | — |
| 0x10007980 | `CProtDOC_ctor` | como `CProtPSA2x_ctor` | CAN | `GP_LoadConf` | — | `CProtDOC::vftable` |
| 0x100079e0 | `CProtDOC_InitDefaults` | método +0 | T0–T12 por defecto; IDs 0x6A0/0x680; origen F1 | `GP_LoadProt` | — | `0xa006`, `0x8006` |
| 0x10007c20 | `CProtDOC_GetParamValue` | método +4 | ID 6+n = T[n] | `_GestProtGetParamValue` | — | — |
| 0x10007d20 | `CProtDOC_ParseBin` | método +8 | Registros `T`, `f`, `P`, `Q`, `e`, `C` (+ `D`/`A`/`R`/`V`) | `GP_LoadProt` | `SetTiming`, `SetFlag`, `SetId11`, `SetId29`, `ParseCmd`, `FixPeriodic` | `switch` sobre 0x43/0x50/0x51/0x54/0x65/0x66 |
| 0x10007eb0 / 0x10007f90 / 0x10007fe0 / 0x10008070 | `CProtDOC_SetTiming` / `SetFlag` / `SetId11` / `SetId29` | `void (ctx*, int pos)` | `T n v16`, `f n v16`, `P n v16`, `Q n v32` | `ParseBin` | — | — |
| 0x10008130 | `CProtDOC_ParseCmd` | `bool (ctx*, int pos, int fin)` | Comando `C t v16 cmd m` | `ParseBin` | `FindCmdSlot`, `InitCmdSlot`, `ParseCmdBody` | — |
| 0x10008af0 | `CProtDOC_ParseCmdBody` | `void (ctx*, int idx, int fin)` | `D` dato, `A` respuesta esperada, `V` parámetro del PC, `R` recepción; `t` = `P` periódico | `ParseCmd` | — | `'P'`, `'T'`, `'U'` |
| 0x10008c80 | `CProtDOC_FixPeriodic` | `void (ctx*)` | Enlaza los periódicos | `ParseBin` | — | — |

Funciones vistas pero fuera del camino del 307 (solo API): `CProtBOSCH` (vtable 0x1000d990), variantes `_MCOM` (multisesión con *handle*), `_GestProtActivatePadding`, `GestProtGetPaddingOverLoadValue`, `_GestProtGetDegModeProtCode`.

## Pendiente

- Columnas del `P_*` que `GestProt` no lee (13, 14 en `R`, 39–40, 42–44) y campos 16–27 del `C_*`: solo el firmware los usa (captura).
- `CProtBOSCH` (protocolo BOSCH, comandos 0x0E/0x0F/0x10): no hace falta para el 307.
