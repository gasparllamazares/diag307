# Fase 3 · Descriptores de protocolo de la Lexia 3 (`C_*`, `P_*.68K`, `P_*.PRO`, `*.PC`, `*.EQU`)

Objetivo: entender los descriptores que el PC carga en la Lexia 3 lo bastante bien como para **escribir descriptores propios** (regla 5: el producto no redistribuye los de PSA/Actia).
Método: solo estático. Semántica sacada de `AWRoot/drv/GestProt.dll` (intérprete de Actia en el PC para interfaces J2534; proyecto de Ghidra `re_work/ghidra/fase3-interfaz/`, nombres en `tools/ghidra/fase3_if_nombres.csv`), de `GestComm.dll`, `COMMVEH.DLL`, de las trazas `DbgOut*.txt` y de los blobs de `GPC_PP2000.FDB` (leídos con `tools/fase1_com_fdb.py`; las copias van al *scratchpad*, nunca al repositorio).
Ficha del binario: [GestProt.dll](../binarios/GestProt.dll.md). Enlace USB y comandos de la interfaz: [spec.md](spec.md).

**Aviso importante.** `GestProt.dll` no es el firmware: es la reimplementación en el PC que Actia usa cuando la interfaz no tiene su firmware (J2534). Que `GestProt` interprete un campo de una forma es una evidencia fuerte de que el firmware hace lo mismo, pero **no una prueba**. Todo lo que dependa del firmware está marcado **HIPÓTESIS** hasta la primera captura.

---

## 0. Resumen

| Fichero | Formato | Viaja a la interfaz | Comando de sistema | Quién lo interpreta |
|---|---|---|---|---|
| `C_<x>.68k` / `C_<x>.PRO` | texto, **exactamente 28 caracteres** | sí | `0x05` | firmware; en el PC `GestProt` `GP_ParseConf` (0x10004740) |
| `P_<x>.68K` | texto, **n registros de 45 caracteres**, sin separadores | sí | `0x04` | firmware; en el PC `CProtPSA2x_Parse` (0x100096a0) |
| `P_<x>.PRO` | **binario**, registros de longitud variable | sí | `0x16` | firmware; en el PC `CProtDOC_ParseBin` (0x10007d20) |
| `<x>.PC` | texto CP437, tabla con marcos | **no** | — | PP2000 (`COMMVEH`): catálogo de comandos y timeout |
| `<x>.EQU` | — | **no** (solo un nombre en `ECUTYPE.ECUEQUFNAME`) | — | nadie en el camino |

- **Se pueden escribir descriptores propios.** Los tres formatos que viajan a la interfaz tienen una gramática pequeña y cerrada (§2–§4). Falta comprobar con una captura que el firmware acepta un descriptor no firmado ni cifrado (no hay checksum ni firma en ninguno de los tres: `GestComm _ChargeProtocolFileMVCI` 0x100061a0 los manda tal cual).
- `PROTHEADEROFFSET` (5 en PSA2000 y DIAGONCAN, 0 en PSA2) = **bytes que la interfaz antepone a la respuesta de la centralita**. En las trazas son `01 08 LL 00 05` (§5.2).
- La interfaz hace el enlace K-line completo: *wake-up*, cabecera KWP, tiempos P1–P4, *tester present* periódico y encadenado de comandos (pasarela BSI). El PC elige el comando (`Code Com`) y pasa los bytes variables.

---

## 1. De dónde salen y cómo llegan a la interfaz

1. GPC: `ECU.ECUTYID` → `ECUTYPE.PROTID` → `PROTOCOL` (`PROTFILE1..5` = blobs, `PROTFNAME1..5` = nombres) + `PROTTYPE` (`PROTCMD1..5` = código de comando de sistema por fichero; `PROTHEADEROFFSET`). Tabla completa de `PROTTYPE` en `docs/01-arquitectura/comunicacion.md` §4.1.
2. `COMMVEH` → `CommCAL` → `GestComm _ChargeProtocolFile`. `GestComm _ChargeProtocolFileMVCI` (0x100061a0) envía cada fichero como **comando de sistema** `Code cal 0x00`, `Code Com = PROTCMDn`, bloque `0xAA`, datos = fichero sin tocar.
3. **Corrección a la fase 1:** el timeout de 5000 ms que pone `_ChargeProtocolFileMVCI` no se usa. Para todo comando con `Code cal 0x00`, `CUSBCommDriver_SendCmd` (0x10029780) toma el timeout de `SUPER.PC` (`CDriver_GetSysCmdTimeout` 0x1000e5f0, primera fila con ese código; 150 ms si no está). Para 0x04, 0x05 y 0x16: **100 ms**. Detalle en [spec.md](spec.md) §8.
4. Un descriptor mayor que `MaxBlockSize` (8012 B) se parte en bloques: `0x55` en los intermedios y `0xAA` en el último (`CUSBCommDriver_SendCmd`). `P_BSIGEN.68K` (10 800 B) va en dos bloques: 8012 + 2788.
5. **HIPÓTESIS:** el firmware guarda los descriptores en RAM y los olvida al reiniciar; ningún comando de carga es de escritura en EEPROM ni en flash (`SUPER.PC` los llama «DESCRIPTEUR», en la sección `APPLI`).

---

## 2. `C_<x>` — descriptor de configuración (28 caracteres)

`GP_CopyConfText` (0x100046c0) rechaza cualquier longitud distinta de 28 (`0x1C`, estado 0x22). `GP_ParseConf` (0x10004740) lee estos campos (posición = índice del carácter, desde 0):

| Pos. | Long. | Campo | Valores | Evidencia | Estado |
|---|---|---|---|---|---|
| 0 | 2 | **Code cal** (hex) | `7A` BSI y VAN; `8C`/`8D`/`8E` inyecciones; `6F` ABR; `FF` CAN | `GP_HexToBytes` → conf+4; `CProtPSA2x_Parse` exige que cada registro del `P_*` lo repita (estado 0xD) | verificado |
| 2 | 2 | **Code Com de apertura** (hex) o `XX` | `01` = `<INIT>` en todos los `.PC` mirados | conf+5; en `CProtPSA2x_ParseCmdRecord` activa el tratamiento de init a 5 baudios | verificado (código + `.PC`) |
| 4 | 2 | **Code Com de cierre** (hex) o `XX` | `02` = `<FIN_DIAG>` en todos los `.PC` mirados | conf+6; `CProtPSA2x_GetBaudRate` (0x10009b20) toma la velocidad de ese comando | verificado (código + `.PC`); uso en el firmware **HIPÓTESIS** |
| 6 | 3 | **Línea** | `K16`, `K10`, `K11`… (K-line); `C00`, `C01`… (CAN) | ver tablas 2.1 y 2.2 | verificado (tablas) |
| 9 | 2 | Referencia de tensión | `UB` → 3; `+n`/`-n` (n = 1..9) → n; otro → estado 0x21 | conf+0x15 | **HIPÓTESIS:** `UB` = +batería; `+n` = vía n de la toma |
| 11 | 2 | Uso de líneas | `KL` → 0; `XX` → 3; contiene `K` → 1; contiene `L` → 2; otro → estado 0x1E | conf+0x19; `GP_GetLines` anula la 2.ª vía si vale 0 o 2 | **HIPÓTESIS** sobre el significado |
| 13 | 2 | **Protocolo** | `K0`–`K3` → tipo 0; `K4` → 1; `K5` → 2; `K6`–`K8` → 0xE (todos KWP2000 sobre K, clase `CProtPSA2x`); `B1`/`B2` → 0xA y `IS` → 0x12 (Bosch); `PS` → PSA2 (tipo 3, desplazamiento de cabecera 0); `PT` → no soportado; `C<x>`, `R1`, `R2` → CAN (tipos 4–0x11, `CProtDOC`) | `GP_ConfKLine` (0x10004d10), `GP_ConfCan` (0x10004f40) | verificado en `GestProt` |
| 15 | 1 | Modo | `N` en todos los del 307; `O` con protocolo K → estado 0x23 | `GP_ParseConf` | **HIPÓTESIS:** N = normal |
| 16 | 2 | — | `XX` en todos | no lo lee `GestProt` | desconocido |
| 18 | 10 | — | `0000000000` en todos | no lo lee `GestProt` | desconocido |

En CAN, el carácter 14 da además la velocidad (`GP_ParseConf`): `C0/C9/CE/CR` 125 kbit/s, `C1/C8/CK` 250, `C2/C5/C6/CA/CD/CF/CG` 500, `C3` 1000, `C4/C7` 50, `CI` 95, `CJ` 33,3; `J1/J2` 250, `JP/JW` 41,6, `JV` 10,4; `R1` 250, `R2` 500; `S1/S2/S3` 4,8/9,6/19,2 (RS232). Con `CR` el desplazamiento de cabecera pasa a 0.

Ejemplos del 307 VAN (citas cortas): BSI 224/413 `7A0102K16UBKLK1NXX0000000000`; inyección EDC16C3 `8C0102K10UBKLK1NXX0000000000`; ABR5.3 (PSA2) `6F0102K11UBK_PSNXX0000000000`; BSI 871 (CAN) `FF0102C00UBKLC2NXX0000000000` → CAN 500 kbit/s.

### 2.1 Línea K: `K<nn>` → vía de la toma (tabla `GestProt` 0x1000d5f8)

`GP_ConfKLine` busca los dos dígitos tras la `K` en una tabla `{código, nombre, valor}`:

| Código | Nombre interno | Valor | Uso en el 307 VAN |
|---|---|---|---|
| `10` | `iso` | 7 | inyecciones (`K10`) |
| `08` | `2` | 6 | — |
| `16` | `3` | 11 | **BSI y centralitas VAN por la BSI** (`K16`) |
| `11` | `4` | 12 | ABR5.3 (`K11`) |
| `19` | `5` | 14 | — |
| `07` | `6` | 13 | — |
| `04` | `7` | 9 | — |
| `02` | `8` | 2 | — |
| `14` | `9` | 10 | — |
| `40` | `40` | 1 | — |
| `42` | `42` | 8 | — |

**HIPÓTESIS:** el valor es la vía (pin) de la toma OBD. Encaja con `vci1417.exe` («voies autorisées : 2, 6, 7, 9 à 14» para línea K) y con `iso` = pin 7. Para el 307 VAN saldría **BSI por el pin 11** e inyección por el pin 7. Se confirma con continuidad en la toma o con la captura.

### 2.2 CAN: `C<nn>` → par de vías (tabla `GestProt` 0x1000d898, `GP_GetLines`)

`C01`/`C51`/`C50` → vías 3 y 8; `C02`/`C52`/`C00` → 6 y 14; `C03`/`C53` → 3 y 11; `C04`/`C54` → 1 y 9. La BSI 871 usa `C00` → **6 y 14** (**HIPÓTESIS** hasta verlo en el coche). Nota: la tabla de nombres CAN de `GP_ConfCan` (0x1000d688: `C01 CAN_DIAG`, `C02 CAN_IS`…) no tiene `C00`, así que `GestProt` rechaza `C_Can2` (estado 0x30); el firmware sí lo acepta (PP2000 lo usa).

---

## 3. `P_<x>.68K` — guion de enlace K-line (registros de 45 caracteres)

`CProtPSA2x_Parse` (0x100096a0): la longitud debe ser múltiplo de 45 (si no, estado 6); cada registro repite el `Code cal` del `C_*` en las posiciones 1–2 (si no, estado 0xD). No hay separadores de línea ni checksum. Máximo 40 `Code Com` distintos (`CProtPSA2x_FindCmdSlot` 0x10009c90, estado 7).

### 3.1 Columnas

Posición = índice del carácter. `-` = campo vacío. Desplazamientos en el objeto de `GestProt` entre paréntesis (registro copiado en +0x7757).

| Pos. | Long. | Campo | Uso | Evidencia |
|---|---|---|---|---|
| 0 | 1 | **Tipo de registro** | ver 3.2 | `CProtPSA2x_ParseRecord` (0x100097e0) |
| 1 | 2 | Code cal (hex) | igual al del `C_*` | `CProtPSA2x_Parse` |
| 3 | 2 | **Code Com** (hex) al que pertenece | en `P`/`W`: el comando de apertura (`01`) | `CProtPSA2x_ParseRecord` (+0x775a) |
| 5 | 1 | Índice | `P`: 1–4 (P1–P4); `W`: 1–5 (W1–W5); resto `-` | `CProtPSA2x_ParseTiming` (+0x775c) |
| 6 | 5 | **Valor numérico** (decimal, alineado a la derecha) | tiempo o periodo | `atoi` (+0x775d) |
| 11 | 1 | Unidad | `M` = ms; `S` = s (×1000) | (+0x7762) |
| 12 | 1 | Calificador | `P`/`W`: `m` = mínimo, `M` = máximo. `C` de tiempo: `W` = TWup, `0` = TIniL. `-` = ninguno | (+0x7763) |
| 14 | 1 | Juego / contador | `P`/`W`: `N` = juego normal, otro (`E`) = juego extendido. En registros `R`: `1` | (+0x7765). **HIPÓTESIS** en `R`: n.º de respuestas esperadas |
| 15 | 1 | **Periodo/encadenado** | `1` = el valor de 6–11 es el periodo del comando encadenado de 35–38 | `CProtPSA2x_ParseCmdRecord` (+0x7766, tabla de periodos +0x7707) |
| 16 | 1 | **Sentido** | `E` = emisión (byte que se envía); `R` = recepción | (+0x7767) |
| 17 | 2 | **Byte constante** (hex) o `--` | p. ej. `81`, `D0`, `F1`, `21` | (+0x7768) |
| 19 | 1 | **Byte del PC** | `1` = el byte sale de los datos que manda el PC | (+0x776a) |
| 20 | 3 | **N.º de parámetro** (decimal) | `  1`, `  2`…; `---` o 0 = todos los datos del PC | (+0x776b) |
| 23 | 1 | Extensión | `+` = ese parámetro y todos los siguientes (longitud variable); espacio = 1 byte | (+0x776e) |
| 24 | 1 | Marca de recepción | `1` en la recepción de la init a 5 baudios | (+0x776f). **HIPÓTESIS:** recibir los *key bytes* |
| 25 | 4 | Formato UART | `181N` = 1 bit de arranque, 8 de datos, 1 de parada, sin paridad | `GestProt` solo lee 26 y 28 en la init a 5 baudios. **HIPÓTESIS** |
| 29 | 5 | **Velocidad** (decimal) o `-----` | `10400`, ` 9600`, `    5` (init a 5 baudios) | `atol` (+0x7774) → ranura +0x1f |
| 35 | 2 | Code cal del comando encadenado | p. ej. `7A` | — |
| 37 | 2 | **Code Com encadenado** (hex) | se ejecuta después; con 15 = `1`, periódicamente | (+0x777c) |
| 41 | 1 | Marca | `1` en algunas recepciones (fin de diálogo y algunos *tester present*) | (+0x7780) → ranura +0x15 = 2; hace que `GetTesterPresent` no lo trate como periódico. **HIPÓTESIS:** respuesta opcional |
| 42 | 1 | Marca | `1` en casi todas las recepciones | no lo lee `GestProt`. **HIPÓTESIS:** respuesta obligatoria |
| 13, 39–40, 43–44 | — | sin uso visto | siempre `-` | — |

### 3.2 Tipos de registro (columna 0)

| Tipo | Significado | Evidencia |
|---|---|---|
| `P` | Tiempo KWP P1–P4 (mín./máx., juego N o E) | `CProtPSA2x_ParseTiming` (0x10009b70) → +0x76cf… |
| `W` | Tiempo de la init a 5 baudios W1–W5 (ISO 14230-2) | ídem → +0x76ef… |
| `C` | **Control**: (a) con 12 = `W`/`0`: tiempos del *wake-up* (TWup, TIniL); (b) con 15 = `1`: periodo + comando encadenado; (c) con 16 = `E`/`R`: trama en bruto (no se le pone cabecera KWP) | `CProtPSA2x_ParseTiming`; en K-line `ParseCmdRecord` no añade sus bytes a la plantilla |
| `H` (o `E`) | Byte de formato KWP2000 (`0x80` \| longitud) | ranura +0x16 (posición 0) |
| `T` | Byte de destino | posición 1 |
| `S` | Byte de origen | posición 2 |
| `L` | Byte de longitud (formato `0x80` sin longitud) | posición 3; ninguno de los del 307 lo usa |
| `D` | Byte de datos (servicio, LID, parámetros) | se añaden a partir de la posición 4 |
| `-` | Registro genérico: recepción o encadenado | — |
| `*` | Especial de PSA2 | solo con tipo 3 |

### 3.3 Cómo se forma una trama

Con los registros `E` de un `Code Com` se forma la plantilla `[H][T][S]([L])[D…]` (`CProtPSA2x_InitCmdSlot` 0x10009da0 reserva 4 posiciones de cabecera en K-line y 2 en PSA2). Los bytes con 19 = `1` se rellenan con los datos que manda el PC en `SendCommand`, en orden de parámetro (`CProtPSA2x_BuildRequest` 0x1000a730). Ejemplo con la BSI 224 (`P_BSIGEN.68K`, reconstruido, no copiado):

| Code Com (`.PC`) | Trama resultante | Datos que manda el PC |
|---|---|---|
| 02 `<FIN_DIAG>` | `81 D0 F1 82` | — |
| 03 `<TP>` | `81 D0 F1 3E` | — |
| 05 `<IDENTIFICATION>` | `82 D0 F1 21 80` | — |
| 06 `<GENERIQUE>` | `80 <p1> F1 <p2…>` | destino + servicio completo |
| 07 `<LEC_TRM>`… | `82 D0 F1 21 <p1>` | el LID |

Citas cortas de registros (evidencia): `H7A05-----------E82------181N10400-----------`, `D7A05-----------E21------181N10400-----------`, `T7A06-----------E--1  1 -181N10400-----------`, `D7A06-----------E--1  2+-181N10400-----------`.

**Checksum y longitud:** ningún registro lleva el checksum KWP; la única trama que lo lleva es la de `<INIT>` de la BSI, que el PC manda entera (`81 D0 F1 81 C3`, GPC `COMMAND.COMDATA`, `COMDATATYPE=D`), y va en un registro `C` (en bruto). **HIPÓTESIS:** el firmware añade el checksum (suma de 8 bits) a las tramas `H/T/S/D` y envía tal cual las `C`. Con formato `0x80` (longitud 0 en el byte de formato) **HIPÓTESIS:** el firmware inserta el byte de longitud. Se confirma con un analizador en la línea K.

### 3.4 Init rápida y a 5 baudios

| | Init rápida (*fast init*) | Init a 5 baudios |
|---|---|---|
| Registros | `C<cal>01-   nnMW` (TWup) y `C<cal>01-   nnM0` (TIniL); después la trama `StartCommunication` | `W<cal>01k` (W1–W5); `T<cal>01…E<dir>…    5` (dirección a 5 baudios) y recepción `C<cal>01…R…10400` con 2 bytes (*key bytes*) |
| Trama | descrita (`H81 T10 SF1 D81`, inyección) o en bruto desde el PC (`C…E--1`, BSI: `81 D0 F1 81 C3`) | la dirección (p. ej. `0x10`) |
| Evidencia | `CProtPSA2x_ParseTiming`; `CComParamBuilder_Build` (0x10001170): baudios del comando de apertura ≠ 5 → `CP_InitializationSettings=2` | ídem: = 5 → `CP_InitializationSettings=1` |
| Tiempos del 307 | BSI: TWup 47 ms, TIniL 24 ms (ISO 14230-2: 50 y 25) | `P_INJ5B`: W1 60–250, W2 5–20, W3 0–20, W4 25–50, W5 300 ms–5 s |

Los registros `W` (W5 mínimo) dan también `CP_TIdle` (tiempo de reposo antes de la init) en `CProtPSA2x_GetParamValue` (0x100093a0, ID 0x13); TIniL → ID 0x14 `CP_TInil`; TWup → ID 0x15 `CP_TWup`.

### 3.5 Direcciones

- **Destino** (`T`): fijo en el descriptor (`D0` BSI, `10` inyección, `B5` pantalla AMF por la BSI) o tomado del parámetro 1 del PC (`<GENERIQUE>`).
- **Origen** (`S`): `F1` (equipo de diagnóstico) en todos; valor por defecto de `GestProt` también `F1` (`CProtPSA2x_InitCmdSlot`).
- `GestProt` actualiza destino y origen al construir cada trama y los expone como `CP_PhysReqTargetAddr`, `CP_TesterSourceAddress`… (`CProtPSA2x_GetInfosProt` 0x10009a90). Respuestas: `CP_PhysRespFormatPriorityType=0x80`, `CP_FuncRespFormatPriorityType=0xC0` (constantes en `CComParamBuilder_Build`).

### 3.6 Tiempos P1–P4

`P<cal>01<k>  <valor><unidad><m|M>-<N|E>`. Ejemplo `P7A012  250MM-N` = P2 máximo 250 ms, juego normal. `CComParamBuilder_Build` los publica como `CP_P1Min`… `CP_P4Max` en microsegundos (×1000).
Valores por defecto de `GestProt` si faltan (`CProtPSA2x_InitDefaults` 0x10009160, tipo 0): P1 5–10 ms, P2 1–250 ms, P3 1–5000 ms, P4 1–10 ms. **Sobrescritura desde GPC** (`ECU.ECUP2TIMEOUT`, `ECUP3TIMEOUT`, `ECUSTMIN`): vacías en todo el 307 VAN, así que no afectan (fase 1 §2.3).

### 3.7 *Tester present* y encadenado periódico

Un registro con 15 = `1` y 37–38 = `<cmd>` dice: «tras ejecutar este comando, repite `<cmd>` cada `<valor>`». La interfaz lo mantiene sola hasta el siguiente comando que encadene otro, o hasta el cierre. Evidencia: `CProtPSA2x_GetFollowInfo` (0x1000aa00), `CProtPSA2x_GetTesterPresent` (0x1000aa60, exportada como `GetTesterPresentValue`) y los `CP_TesterPresent*` de `CComParamBuilder_Build`. BSI 224:
- `<INIT>` (01) encadena `<TP_PAS>` (04: `81 D0 F1 3E`) **cada 250 ms**: `C7A01-  250M---1-------------------7A04------`.
- `<IDENTIFICATION>` (05) encadena `<TP>` (03) cada 3 s.

**HIPÓTESIS:** el firmware sustituye el encadenado activo cada vez que un comando declara otro, y lo para con el comando de cierre del `C_*` (cols. 4–5).

### 3.8 Pasarela por la BSI («BSI + 2180»)

En las centralitas VAN del 307 (familias `FAMMUX=1`) el `P_*` de cada centralita (`C_bsigen.68k` + su propio `P_*`, todas con `Code cal 7A`) hace (fase 1 §6):
1. `<INIT>` → StartCommunication **a la BSI** (`81 D0 F1 81 C3`, en bruto desde el PC) y encadena *tester present* a la BSI cada 250 ms (`TP_PAS`).
2. `<IDENTIFICATION>` → `82 <dir. VAN> F1 21 80` (p. ej. `B5` = pantalla AMF): la petición va por la línea K con la **dirección KWP de la centralita VAN**; la BSI la reenvía al VAN. Después encadena *tester present* a la centralita VAN cada 3 s.
3. Resto de servicios con destino la dirección VAN. `<FIN_DIAG_PAS>` cierra la BSI.

Es decir, «BSI + 2180» = init con la BSI + `21 80` a la centralita VAN. No hace falta nada especial en la interfaz: son tramas KWP normales con otro destino. El tiempo entre tramas que necesita la pasarela (`STmin`, «temps de passerelle BSI» en `vci1417.exe` +0x259b5) sale de `ECU.ECUSTMIN` (vacío en el 307 VAN) o del valor por defecto del firmware (**HIPÓTESIS**).

---

## 4. `P_<x>.PRO` — descriptor CAN binario (comando 0x16)

`CProtDOC_ParseBin` (0x10007d20) recorre registros con una letra ASCII y una longitud fija (estado 6 si se corta). Enteros en little-endian.

| Registro | Bytes | Significado | Evidencia |
|---|---|---|---|
| `T` n v16 | 4 | Tiempo T[n] (n = 0..12). `CProtDOC_GetParamValue` (0x10007c20) los publica como ID 6+n: T0 `CP_Bs`, T1 `CP_Cs`, T2 `CP_Br`, T3 `CP_Cr`, T4 `CP_StMin`, T5 `CP_P2Max`, T8 `CP_BlockSize`, T10 `CP_P2Star` (resto sin nombre) | `CProtDOC_SetTiming` (0x10007eb0), `CComParamBuilder_Build` |
| `f` n v16 | 4 | Opción n (0..6). f0 = 1 → IDs de 29 bits (`Q`); f5 = origen (por defecto `F1`) | `CProtDOC_SetFlag` (0x10007f90) |
| `P` n v16 | 4 | Con IDs de 11 bits: P1 = ID de petición, P2 = ID de respuesta, P3 = relleno (por defecto 10), P0 = opción | `CProtDOC_SetId11` (0x10007fe0); por defecto 0x6A0/0x680 |
| `Q` n v32 | 6 | Igual que `P` con IDs de 29 bits | `CProtDOC_SetId29` (0x10008070) |
| `e` x | 2 | Sin uso en `GestProt` | — |
| `C` t v16 cmd m | 6 | Cabecera de comando: t = `U` (normal), `T`, `P` (**periódico**, v16 = periodo en ms); cmd = **Code Com**; m = modo (0, 1, 2) | `CProtDOC_ParseCmd` (0x10008130), `CProtDOC_ParseCmdBody` (0x10008af0) |
| `D` b | 2 | Byte constante de la petición | ídem |
| `A` b | 2 | Byte esperado en la respuesta (p. ej. `7E` para `3E`) | ídem |
| `V` p n x | 4 | Bytes del PC: parámetro p, n bytes (`FF` = el resto) | ídem |
| `R` a b c | 4 | Recepción (`00 FF 00` en todos los vistos) | ídem |

Ejemplo (BSI 871, reconstruido): el comando 08 es `C P B8 0B 08 00 | D 3E | A 7E` = *tester present* `3E` cada 3000 ms esperando `7E`; el 06 es `C U 00 00 06 01 | D 10 | V 01 01 00 | R 00 FF 00` = `10 <p1>`.
**Pendiente (CAN, fase 4):** P1/P2 del `P_Can2.PRO` valen 0x6A7/0x687, pero la BSI 871 usa 0x752/0x652 (`FAMIDCANE/R` de GPC, que `COMMVEH` lee: cadenas +0x58ecc/+0x58ed6). **HIPÓTESIS:** `COMMVEH` parchea `P1`/`P2` antes de cargarlo. ISO-TP (segmentación, control de flujo) lo hace la interfaz con los T[n].

---

## 5. Lo que se queda en el PC

### 5.1 `<x>.PC`

Tabla `Code cal | Code Com | tiempo | <MNEMÓNICO>` (CP437). Es el catálogo de comandos que el PC puede pedir (el mismo que GPC `COMMAND`). No se envía (`PROTCMD1` vacío).
**Hallazgo:** la 3.ª columna es el timeout del comando **en ticks de 55 ms**: `COMMVEH` multiplica por 0x37 (`imul …,0x37` en 0x4250c8 y 0x4250ea, función 0x424fd9) y el resultado es el timeout de la cabecera VCI. Comprobado con dos trazas: `CanMess.PC` `FF 01 300` → `Sent: FF 01 00 00 74 40 …` (0x4074 = 16 500 = 300 × 55) y `FF 06 150` → `3A 20` (0x203A = 8250 = 150 × 55) (`DbgOut.txt_2018-03-27_18h49.txt` L2529, L2555). Ese timeout solo lo usa el PC (no viaja a la interfaz: [spec.md](spec.md) §3).

### 5.2 `PROTHEADEROFFSET`

- `GestProt`: conf+0x1d vale 5 por defecto y 0 con protocolo `PS` (PSA2) o CAN `CR` (`GP_ParseConf`); se copia en `GP_GetInfosConf`. `PROTTYPE` de GPC: 5 en PSA2000/DIAGONCAN/KWP, 0 en PSA2/BOSCH. `COMMVEH` lo registra como `Header Size 5`.
- Respuestas en bruto (lo que devuelve `GestComm _GetResult`, ya sin la cabecera USB de 20 B), 3 trazas CAN: `01 08 1A 00 05 61 FE …` (26 B de centralita), `01 08 02 00 05 57 00` (2 B), `01 08 0E 00 05 61 CF …` (14 B) (`DbgOut.txt_2018-03-27_18h49.txt` L2820, L3420, L3987).
- **Conclusión:** `PROTHEADEROFFSET` = **longitud del prefijo que la interfaz antepone a los bytes de la centralita**. Bytes 2–3 = longitud (u16 LE) de los bytes de la centralita en las 3 trazas. **HIPÓTESIS:** `01` = estado OK, `08` = desconocido, `05` = longitud del propio prefijo. En PSA2 (offset 0) los bytes de la centralita vienen sin prefijo.
- **Corrección a la fase 1:** `4F 4B 00 00 00` («OK») y `4E 41 43 4B 00` («NACK») **no vienen de la interfaz**: los fabrica `CommCAL` al comparar la respuesta con las tramas `ANSWEROK`/`ANSWERKO` de la DSD (`CommCAL` 0x4188cc/0x418936, cadenas en 0x437687/0x43768a).

### 5.3 `<x>.EQU`

Solo un nombre en `ECUTYPE.ECUEQUFNAME`. No está en `PROTOCOL` ni en el camino de envío (fase 1 §4.1). Nada que especificar.

---

## 6. Ejemplo: descriptor mínimo para abrir la BSI 224 — **HIPÓTESIS**

Generado con un script desde la gramática de §2–§3, con los tiempos de ISO 14230-2/-3. Aun así, buena parte coincide con el descriptor de PSA (ver abajo). **No probado**: es el primer candidato para la prueba de campo (con PP2000 como referencia y la batería con cargador). Todo lo que hace es lectura (`21`), *tester present* y cierre.

**Decisiones:**
- `Code cal` `7A` (**HIPÓTESIS:** el firmware admite cualquier valor siempre que `C_` y `P_` coincidan; usamos el de PSA para no depender de ello).
- 5 comandos: `01` apertura, `02` cierre, `03` *tester present*, `04` trama libre, `05` lectura `21 <LID>`.
- Apertura en bruto desde el PC (como PP2000), así la trama de `StartCommunication` queda en el código propio y se ve entera en la captura.
- *Tester present* a la BSI cada 2 s (P3 máx. 5 s). Para pasarela VAN habría que bajarlo a 250 ms, como hace PSA.

`C_` (28 caracteres): `7A0102K16UBKLK1NXX0000000000` — `7A` cal, `01` apertura, `02` cierre, `K16` línea de la BSI, `UB`, `KL`, `K1` (KWP2000 sobre K), `N`, `XX`, relleno.

`P_` (34 registros × 45 = 1530 caracteres, sin saltos de línea; aquí uno por línea). Generado con un script a partir de la tabla de §3.1; el mismo script reproduce carácter a carácter 8 registros de referencia de `P_BSIGEN.68K`, lo que confirma la alineación de columnas:

```
P7A011    0Mm-N------------------------------
P7A011   20MM-N------------------------------
P7A012    0Mm-N------------------------------
P7A012  250MM-N------------------------------
…
```

**El descriptor completo no está en el repositorio.** 22 de sus 34 registros coinciden con los de `P_BSIGEN.68K` de Actia, porque describen el mismo protocolo con la misma gramática. Por eso se guarda solo en local, en `db/local/descriptores/ejemplo_bsi224.68K` (fuera de git). El producto lo generará en tiempo de ejecución a partir de la gramática de §2–§3.

Lectura: P1 0–20 ms, P2 0–250 ms (la BSI contesta despacio; ISO 14230-3 admite P2 extendido), P3 55 ms–5 s, P4 5–20 ms; *wake-up* 25 ms bajo / 50 ms total; `01` = trama en bruto del PC + recepción + *tester present* (`03`) cada 2 s; `02` = `81 D0 F1 82` (fin, marca 41); `03` = `81 D0 F1 3E`; `04` = `80 <p1> F1 <p2…>`; `05` = `82 D0 F1 21 <p1>`. Solo juego `N`; **HIPÓTESIS:** si el firmware exige el juego `E`, se duplican los `P` con `E` en la columna 14.

Uso (secuencia completa en [spec.md](spec.md) §9):
1. `0x05` con el `C_`, `0x04` con el `P_`.
2. `SendCommand(7A, 01, 81 D0 F1 81 C3)` → la interfaz hace el *wake-up* y manda la trama; respuesta positiva esperada `C1 <kb1> <kb2>` con cabecera KWP (ISO 14230-2).
3. `SendCommand(7A, 05, 80)` → `82 D0 F1 21 80 <cks>` → `61 80 …`.
4. `SendCommand(7A, 02)` al terminar.

Comprobaciones antes de usarlo: (a) generar el texto con un script y verificar longitud múltiplo de 45 y columnas 1–2 = `7A` en todos; (b) contrastar en la captura el *wake-up* (24–25 ms bajo, 47–50 ms total), la trama y el periodo del *tester present*; (c) comparar la respuesta `61 80` con la de PP2000 en el mismo coche.

---

## 7. Qué falta para dar los descriptores por confirmados

| # | Duda | Cómo se resuelve |
|---|---|---|
| 1 | ¿El firmware acepta un `P_` propio (distinto en longitud y orden de registros)? | Captura: cargar el ejemplo de §6 con la herramienta propia (o sustituir el blob en una copia de GPC dentro de la VM) y ver la respuesta a `0x04` (estado de firmware en el byte 0x0E de la respuesta) |
| 2 | Checksum KWP y byte de longitud con formato `0x80` | Analizador en la línea K (o *sniffer* en la toma) durante `<GENERIQUE>` |
| 3 | Columnas 14, 24, 41, 42 | Comparar recepciones con y sin respuesta de la centralita en la captura |
| 4 | `UB`/`+n`, `KL`, `N`, columnas 16–27 del `C_` | Captura con `C_Conf.68K` (`+1`, `K--`) frente a `C_bsigen` |
| 5 | Vía física de `K16` (pin 11) | Continuidad en la toma del 307 o captura con osciloscopio |
| 6 | Prefijo `01 08 LL 00 05` en K-line | Primera respuesta K-line en la captura USB |
| 7 | Parcheo de IDs CAN (`FAMIDCANE/R`) | Fase 4 (CAN), `COMMVEH` |
