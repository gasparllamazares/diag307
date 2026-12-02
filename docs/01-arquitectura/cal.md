# Fase 1: los módulos `CAL<n>.dll` del 307 VAN y los servicios `FNCCOM` / `FNCMPM`

Análisis estático (Ghidra 12.2, proyecto `re_work/ghidra/fase1-cal/`; `objdump`; lectores propios de GPC). Nada se ha ejecutado.
Binarios: BSI VAN `CAL224.dll` (referencia), `CAL413.dll`, `CAL871.dll`; inyección de muestra `CAL207.dll` (EDC15C2); BSI CAN `CAL758.dll` para contrastar; `FNCCOM.DLL`, `FNCMPM.DLL`.
Fichas por binario: [CAL224.dll.md](../binarios/CAL224.dll.md), [FNCCOM.DLL.md](../binarios/FNCCOM.DLL.md), [FNCMPM.DLL.md](../binarios/FNCMPM.DLL.md). Seguimiento: [seguimiento_cal.csv](seguimiento_cal.csv).
Fronteras: el intérprete de árboles está en [motor.md](motor.md); `COMMVEH` / `CommCAL` / `GestComm` y el catálogo `.PC` de la VCI, en [comunicacion.md](comunicacion.md).

Direcciones: VA de Ghidra (base `0x400000`). «Bn» = n-ésimo `Buf` del bloque `Stock` (§1.2).

---

## 0. Resumen

1. **Todos los exports `_<FUNCIÓN><ID>` tienen la misma firma:** `Buf* __cdecl f(Stock& st)`. `Stock` es un bloque de COMMVEH con 13 `Buf` de 0x22 bytes (`B0`…`B12`) y un puntero de contexto. La función deja el resultado en un `Buf` y devuelve su dirección: `B2` (datos), `B4` (medida), `B7` (lista de averías) o `B9` (estado o error).
2. **Las tramas no están escritas enteras en el CAL.** El CAL pide comandos **por nombre** con `Buf::com(respuesta, "NOMBRE", parámetros)`. COMMVEH busca el nombre en la tabla `COMMAND` de `GPC_PP2000.FDB` (código del comando + datos fijos) y la VCI monta la trama con el módulo de protocolo `P_*.68K`.
   - Ejemplo: `INIT` de la BSI 224 = `COMDATA 81 D0 F1 81 C3`.
   - Lo que sí pone el CAL son los **bytes variables**: LID, número de actuador, modo.
3. **La decodificación de la BSI VAN sí está compilada en el CAL**, como tablas en `DATA` y en código:
   - 2 090 definiciones de parámetro en 33 LID;
   - 603 entradas «bit → código de avería»;
   - listas de actuadores;
   - una tabla de 43 fórmulas de conversión.
   - Son tablas regulares, así que **se pueden extraer con un script** sin traducir lógica a mano.
4. **La HIPÓTESIS de fase 0 queda confirmada:**
   - 307 VAN: de los 50 tipos de diagnóstico, 35 CAL no importan nada de DSD y la BSI 224 hace 114 llamadas a `Buf::com` y 0 a DSD.
   - 307 CAN: 50 de 51 importan DSD, y CAL758 hace 79 llamadas a servicios DSD y lee averías con `Buf::GetListOfDefaults`.
5. **CAL413 es un clon de CAL224:** las 20 funciones del camino tienen la misma huella (misma secuencia de mnemónicos y de imports).
   - CAL871 (BSI con `Can2.EQU`) solo tiene 6 exports; el diagnóstico de esa BSI no pasa por su CAL.
   - CAL207 lleva sus actuadores como **datos** en `COMMAND` (`ACT_x` = `xx 00`, `ETAT_x` = `xx 01`, `STOP_x` = `xx 11`).
6. **FNCCOM** es el cliente de la API `_COM_*` de COMMVEH: la carga en tiempo de ejecución y analiza las respuestas en texto. **FNCMPM** monta las pantallas de medidas con `SCREEN` / `PARAM` / `DISCVAL` de GPC y pide los valores a través de FNCCOM.

---

## 1. Patrón común de los exports `_<FUNCIÓN><ID>`

### 1.1 Quién los llama

`WINCAD` (intérprete de `<arbdiag>`) → `FNCCOM.DLL` (`CmdComExecFonction::executerRequete` 0x00415972, `DllComDynamique::CalcExecFunc` 0x0040782b) → `CommVeh.dll _COM_CalcExecFunc` (0x00404f15) → `GetProcAddress(hCAL, "_<FUNCNAME><FUNCID>")` → export del CAL.

Detalle de los dos primeros saltos: [motor.md](motor.md) y [FNCCOM.DLL.md](../binarios/FNCCOM.DLL.md).
- **HIPÓTESIS** (agente de comunicación): COMMVEH compone el nombre con las cadenas `_%s` y `%s%d` de `COMMVEH.DLL`.
- El nombre sale de GPC `FUNC`/`I_ECUFUN` ([pp2000.md §3](../00-inventario/pp2000.md)).

### 1.2 Firma, parámetro y retorno (verificado en CAL224; el mismo patrón de accesos aparece en CAL413, CAL207 y CAL758)

| Elemento | Valor | Evidencia |
|---|---|---|
| Convención | `__cdecl`: un argumento en la pila, sin registros; el llamante limpia la pila | `_INITDIAG3115` 0x403cf4 y `_TENSIONBATTERIE3729` 0x406c70: leen `[ebp+8]` y terminan en `ret` sin operando |
| Parámetro | `Stock&`: 13 `Buf` contiguos de 0x22 bytes (`B0`…`B12`), luego 8 bytes y un puntero de contexto en +0x1C2 | Accesos `+0x22·n` en todos los exports (p. ej. `B1`=+0x22, `B2`=+0x44, `B7`=+0xEE, `B9`=+0x132, `B10`=+0x154). Nombre `Stock`: aserción `sizeof(TempoChaine) >= STOCK.B5.getsizebuf()` en CAL758 (`FNC13907.cpp`) y `CommVEH @Buf@ExecuteFnc$qpxcr5Stock` |
| Contexto en +0x1C2 | `+4` → objeto `TableLID` (tablas LID de `BSI.ini`); `+8` → nombre del vehículo (cadena; se compara con `"A08"`) | `Cal_ReadFaultsLidPair` 0x461945 y `_LECTDEF3020` 0x40177e |
| Retorno | `Buf*` dentro del `Stock`: `B2` (+0x44) datos, `B4` (+0x88) medida, `B7` (+0xEE) averías, `B9` (+0x132) estado o error | `_INITDIAG3115` devuelve `B2` si va bien y `B9` si falla; `_LECTDEF3020` devuelve `B7` o `B9`; `_TENSIONBATTERIE3729` devuelve `B4` o `B9` |
| Formato del resultado | Texto/binario en un `Buf`; FNCCOM lo convierte en campos (`AnalyseurTrame`) | `Cal_ReadLidParams` 0x497cf1 escribe `NOMBRE|tipo|valor|` en el `Buf` de salida |

### 1.3 API de COMMVEH que usan los CAL (frontera con el agente de comunicación)

| Import de `CommVEH.DLL` | Uso en el CAL | Llamadas en CAL224 |
|---|---|---:|
| `Buf::com(char* nombre, Buf* params)` | Envía el comando `nombre` de `COMMAND` con los bytes de `params`; la respuesta queda en `this`. Devuelve 0 si va bien | 114 |
| `Buf::set/get/clear/concat/getsizebuf/move` | Construir parámetros y leer respuestas por desplazamiento | ~1 900 |
| `TableLID::GetParamValue/GetListDef/GetParamAbs…` | Extraer valores y bits de un LID según `EXE/COM/DATA/BSI.ini` | 94 |
| `Sort_Faults(Buf&)` | Ordena la lista de averías | 1 |
| `Stock::GetContexteTEP/SetContexteTEP` | Variables de contexto compartidas entre llamadas (`CHG00`…`CHG22`) | 33 |
| `Buf::ExecuteFnc(char*, Stock&)` | Llamar a otra función por nombre | — |
| `Temporisation(ms)`, `Buf::ReadVoltage` | Esperas, tensión de la toma | 32 |
| Solo en CAN: `Buf::createServiceUnit/executeServiceUnit/getServiceUnitParamValue…`, `Buf::GetListOfDefaults`, `Buf::GetECUFaultType` | Servicios DSD (CommCAL) y averías genéricas | 0 en CAL224; 79 en CAL758 |

La interfaz de usuario (listas, confirmaciones, «activation en cours») la pinta el propio CAL con `ACTDIAL.DLL` (`CDlgTele`, `OuvrirDialogueGeneric`): 1 342 llamadas en CAL224. Por eso un export de actuador o de telecodificación **no es una función pura**: dialoga con el usuario.

### 1.4 Estado compartido entre llamadas

- **El `Stock` vive entre exports.**
  - `_LECTDEF3020` deja `1` en `B10[100]` («averías leídas»).
  - `_EFFDEF3021` comprueba ese indicador antes de borrar (0x4019cc).
  - `_EFFDEF3021` vuelve a llamar a `_LECTDEF3020` para verificar el borrado.
- **Variante de la BSI.**
  - `_LECTUREZI3019` (0x4011e0) identifica la BSI y guarda el contexto `CHG00`…`CHG04` con `Stock::SetContexteTEP`, junto con el descriptor `$PV$307 $C$BSI $B$BSI_T5 $PD$BSI|BSI_A`…`BSI_E`.
  - `_TESTACTIONNEUR13762` lee ese contexto (`CHG11`, `CHG22`, `CHG0`) y con él elige la lista de actuadores.

### 1.5 Familias de exports por DLL

Recuento con `python3 -I tools/fase1_cal_pe.py families` (patrones en la cabecera del script; «otras» = exports con nombre de medida o de procedimiento suelto).

| Familia | Significado | CAL224 | CAL413 | CAL871 | CAL207 | CAL758 |
|---|---|---:|---:|---:|---:|---:|
| `INITDIAG` / `FINDIAG` | abrir y cerrar sesión | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| `LECTUREZI` | identificación | 1 | 1 | 1 | 1 | 1 |
| `LECTDEF*` / `EFFDEF*` | leer y borrar averías | 1/1 | 1/1 | 0/0 | 1/1 | 3/3 |
| `MESUREPARAMETREn` | pantalla de parámetros | 0 | 0 | 0 | 0 | 0 |
| `MESUREGLOBALE` | medida global | 1 | 1 | 0 | 0 | 1 |
| `TESTACTIONNEURn` | menú de actuadores | 7 | 8 | 0 | 0 | 0 |
| `ACT*` | actuador concreto | 11 | 17 | 0 | 15 | 10 |
| `TELECODAGE*` / `TEL*` | telecodificación | 6/14 | 3/14 | 0 | 4/0 | 4/19 |
| `TEL_DLPR*`, `TLCD_DLPR*`, `MENUTELPR` | telecodificación «DLPR» | 6 | 6 | 2 | 1 | 7 |
| `APPRENTISSAGE*` | aprendizajes | 9 | 9 | 0 | 1 | 8 |
| `TRAME*` | lectura de un LID en bruto | 20 | 15 | 0 | 17 | 32 |
| `OPTIONSVEHICULE`, `IDENTIF*`, `INFOBUREAUDIAG`, `VARCONTEXTE` | contexto | 4 | 4 | 1 | 4 | 3 |
| `PVN*` | preparación de vehículo nuevo | 5 | 5 | 0 | 0 | 0 |
| llaves e inmovilizador (`CODEACCES`, `NOMBRECLE*`, `CODEADC*`) | fuera de alcance: solo se listan | 3 | 1 | 0 | 0 | 1 |
| `JDD*` | juego de datos | 2 | 2 | 0 | 0 | 3 |
| otras: medidas sueltas (`TENSIONBATTERIE`, `TEMPERATUREEAU`, `PORTEAVG`…) y procedimientos (`DCU_RAZ`, `INSTMAE`…) | | 43 | 13 | 0 | 8 | 40 |
| **total** | | **136** | **103** | **6** | **55** | **137** |

**Observación: el 307 VAN no usa `MESUREPARAMETREn` en la BSI.** Las medidas se piden **una a una por nombre**, con `<mpm><valeur classe="TENSIONBATTERIE"></valeur><famille>BMF</famille></mpm>` (`Doc/MODEL/DIA04900.S`, líneas 50–55). Cada nombre es un export (`_TENSIONBATTERIE3729`).

---

## 2. ¿Compilado o datos? Quién construye y quién decodifica

### 2.1 Tres capas

| Capa | Dónde está | Tipo |
|---|---|---|
| **Catálogo de comandos** (nombre → código de la VCI → datos fijos) | GPC `COMMAND` (`ECUTYID`, `COMNAME`, `COMCODE`, `COMECU`, `COMDATATYPE`, `COMDATA`) + `P_*.PC` / `P_*.68K` en la VCI | **Datos**. Lector: `tools/fase1_cal_gpc.py` |
| **Bytes variables de la petición** (LID, número de actuador, modo) | En el código del CAL (`Buf::set` con inmediatos) o en cadenas descriptor (`"C50AFFFFFF"`) | **Compilado**, pero regular |
| **Decodificación de la respuesta** (posición de cada parámetro, conversión, bit → avería) | BSI VAN: tablas del CAL (`DATA` + llamadas en serie) + `BSI.ini` vía `TableLID` de COMMVEH. CAN: DSD (`PARAM`/`CONVFORM`/`STATES`) | VAN **compilado como tablas**; CAN **datos** |

Ejemplo de la tabla `COMMAND` (salida de `fase1_cal_gpc.py … command 224 207`):

```
224|10506|INIT|D|5|81 D0 F1 81 C3|01|7A
224|10515|LEC_TRM|+|0|-|07|7A          ← el CAL añade el LID
224|10521|LECTURE_DEFAUTS|D|2|FF 00|0D|7A
224|10525|EFFACE_DEFAUTS|+|0|-|0F|7A    ← el CAL añade FF 00
224|10518|ACTIVATION|+|0|-|0A|7A       ← el CAL añade LID, modo, actuador
207|1597|INIT|D|5|81 10 F1 81 03|01|73
207|1629|ACT_STOP|D|2|23 00|0B|73      ← actuador completo como dato
207|1630|ETAT_STOP|D|2|23 01|0B|73
207|1631|STOP_STOP|D|2|23 11|0B|73
```

- `COMDATATYPE`: `D` = los datos fijos de `COMDATA` bastan; `+` = el CAL pasa los datos.
- Formato del registro y del blob: cabecera de `tools/fase1_cal_gpc.py`.
- El agente de comunicación relaciona `COMCODE`/`COMECU` con el catálogo `P_BSIGEN.PC` ([comunicacion.md §5](comunicacion.md)).

**De qué servicio se trata.** El byte de servicio KWP2000 no está en el CAL ni en `COMMAND`: lo pone el módulo de la VCI según `COMCODE`. Se deduce de la respuesta positiva que comprueba el CAL:

| Comando | Comprobación en el CAL | Servicio deducido |
|---|---|---|
| `LEC_TRM` | `0x61` y eco del LID (`Cal_ReadLidParams` 0x497cf1) | `0x21` readDataByLocalIdentifier |
| `EFFACE_DEFAUTS` | `54 FF` (`_EFFDEF3021`, cadena en 0x4a2598) | `0x14` clearDiagnosticInformation |
| `ACTIVATION` | `0x70` o `0x71` (`Act_Run` 0x43cd11, 0x43cf5d) | `0x30` IOControlByLocalIdentifier; `0x31` para rutinas |

Es **HIPÓTESIS** hasta tener una captura, aunque la traza `Sent: 21 80` de `DbgOut` ([comunicacion.md](comunicacion.md)) la apoya.

### 2.2 Cuantificación por DLL (Ghidra, `Fase1CalDump.java` + `fase1_cal_stats.py dump`)

| DLL | Funciones | Exports | Instrucciones | Llamadas `Buf::com` | Llamadas DSD | Llamadas `TableLID` | Llamadas IHM (ACTDIAL) | Descriptores LID en cadenas | Códigos de avería en cadenas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CAL224 (BSI VAN) | 990 | 137 | 155 129 | 114 | 0 | 94 | 1 342 | 126 | 816 |
| CAL413 (BSI VAN «light») | 977 | 104 | 149 252 | 112 | 0 | 94 | 1 408 | 128 | 816 |
| CAL871 (BSI VAN, `Can2.EQU`) | 165 | 7 | 5 994 | 10 | 0 | 23 | 27 | 0 | 0 |
| CAL207 (EDC15C2) | 589 | 56 | 70 245 | 115 | 0 | 6 | 1 148 | 3 | 3 |
| CAL758 (BSI CAN) | 1 191 | 138 | 203 525 | 49 | 79 | 95 | 1 126 | 25 | 4 |

Tablas compiladas que se han medido en CAL224 (todas extraíbles; ver §3.4):

| Tabla | Dónde | Tamaño |
|---|---|---|
| Parámetros por LID: registro de 37 bytes `{índice en BSI.ini, 3 bytes de posición, tamaño, NOMBRE[30], tipo, id de conversión}` | `Cal_GetLidParamTable` 0x4a07b4 (LID → puntero + número) | 33 LID, **2 090 parámetros** (C0 131, B1 366, B2 250, B9 204…) |
| Bit → código de avería `{permanente, fugitiva, marca}` | `Cal_LoadFaultCodeMap` 0x45d25e (603 llamadas a `Cal_SetFaultMapEntry` 0x45d15c) | `D6J` 251, `D6J_2` 128, `D6P` 55, `D6Q` 34, `D6J_N68` 69… |
| Fórmulas de conversión | `Cal_ConvertRawToPhys` 0x49943a (`switch` de 43 casos con constantes x87) | p. ej. id 1 = ×30; id 2 (y 11–14, 20) = ×0,1; id 37 = ×0,1 + 10,6; 0, 16, 17, 21, 31, 32 y 34 = sin conversión (30 bloques de código distintos) |
| Actuadores por menú y variante | Cada `_TESTACTIONNEURn` llama en serie a `Cal_DefineListItem` 0x47deb0 con un descriptor `"C50AFFFFFF"` y un texto | `TESTACTIONNEUR1`: 13 actuadores en `CHG11` |

### 2.3 Por familia

| Familia | BSI VAN (224/413) | EDC15C2 (207) | BSI CAN (758) |
|---|---|---|---|
| `INITDIAG`/`FINDIAG` | `Buf::com("INIT")` + `IDENTIFICATION`; la trama sale de `COMMAND` | Igual (`INIT` = `81 10 F1 81 03`) | `INIT` / `SDS_INIT` (`COMMAND` tipo `P`, DSD) |
| `LECTUREZI` | `LEC_TRM` + decodificación compilada (`InitTab`, variante `CHGxx`) | Comandos `IDENTIFICATION*` con datos fijos (`80`, `FE`, `A0`) | DSD |
| `LECTDEF` | `LEC_TRM` de LID 83/84 y 87/88 + `TableLID::GetListDef` + mapa compilado bit → código | `LECTURE_DEFAUTS` (`FF 00`) + decodificación en el CAL (**pendiente** de detallar) | `Buf::GetECUFaultType` + `Buf::GetListOfDefaults` (COMMVEH, datos) + `ExecuteFnc("LECTDEFECU")` |
| `EFFDEF` | `EFFACE_DEFAUTS` + `FF 00` del CAL | `EFFACE_DEFAUTS` (`D`, sin datos) | `GENERIQUE_HN` |
| Medidas | `LEC_TRM <LID>` + tabla de 37 bytes + `TableLID` + conversión compilada | `LECTURE_PARAM_<LID>` con datos fijos (`C0`…`CA`, `99`…`9F`) + exports `TRAMExx`; pantallas en GPC `SCREEN` (**HIPÓTESIS**, §6) | DSD (`getServiceUnitParamValue`) |
| Actuadores | `ACTIVATION` + 4 bytes construidos en el código; `Act_Run` común | `ACT_x`/`ETAT_x`/`STOP_x` **completos como datos** en `COMMAND`; `Act_Run` común | `ACTIVATION` + DSD |
| Telecodificación | `TELECODAGE`/`TELECODAGE1`/`ECR_CONFIG` + mucha IHM | `ECRITURE_CONFIG`, `ECRITURE_ZONE_APV` | `ExecuteFnc("DEVERBSI")` + DSD |

---

## 3. Comprobación de la HIPÓTESIS VAN frente a CAN y estrategia

### 3.1 Resultado

**Confirmada.** Clasificación por imports de los 726 CAL (`fase1_cal_stats.py imports`), cruzada con los tipos del 307 de `pp2000_gpc_ecus.py`:

| Conjunto | Tipos de diagnóstico | Solo `Buf::com` (sin DSD) | `Buf::com` + DSD |
|---|---:|---:|---:|
| 307 VAN (`307`) | 50 (sin `TELE_*`) | **35** | 15 (AL4 229/415/419, MM6LP 242/885, RT3 347, EDC16C3 757, SID803 762, ME744/745 882/884 y los 5 genéricos) |
| 307 CAN (`T5_CAN`) | 51 | 1 (GEP 228, compartida con VAN) | **50** |
| Todos los CAL de PP2000 | 726 | 389 | 332 (+5 sin `Buf::com`) |

- **HIPÓTESIS:** importar DSD no significa usarlo para todo. CAL758 todavía hace 49 llamadas a `Buf::com`.
- Lo que separa de verdad es dónde se decodifica la respuesta. En la BSI VAN, con tablas del CAL (2 090 parámetros y 603 entradas de averías). En la BSI CAN, con DSD y GPC (79 llamadas DSD, `GetListOfDefaults`).

### 3.2 Nivel propuesto para cada CAL del 307 VAN que se ha mirado

| CAL | Propuesta | Motivo | Esfuerzo estimado |
|---|---|---|---|
| **CAL224** BSI SAGEM-UTA | **Sube a A** las ~20 funciones de biblioteca del camino (`Cal_ReadLidParams`, `Cal_ConvertRawToPhys`, `Cal_ReadFaultsLidPair`, `Act_Run`…); el resto, B | La lógica de tramas y la decodificación están aquí y no en GPC/DSD. Es la BSI de referencia | Hecho: ~20 funciones nombradas y extractor de tablas de prueba. Faltan el extractor de «recetas» (2–3 días) y la telecodificación y los procedimientos en B (5–8 días) |
| **CAL413** BSI «light» | B (sin RE adicional) | Las 20 funciones del camino tienen la misma huella que en CAL224 (`Fase1CalRename.java apply`: 20/20). Solo cambian las tablas | 0,5 días: pasar los extractores y comparar tablas |
| **CAL871** BSI (`Can2.EQU`) | B | 6 exports (`INITDIAG`, `FINDIAG`, `LECTUREZI`, `OPTIONSVEHICULE`, `TEL_DLPR*`). Sin `LECTDEF` ni actuadores: **HIPÓTESIS**, el diagnóstico de esta BSI va por los menús genéricos GPC (`LECTDEFGPC`, FNCGPC) | 1 día: confirmar en `PP2000V1.FDB MENU_DEF` qué menú se usa |
| **CAL207** EDC15C2 | B | Actuadores como datos en `COMMAND`; medidas `LECTURE_PARAM_<LID>` con datos fijos; usa la biblioteca común (`Act_Run`) | 2–3 días: decodificación de averías y de los LID de medida |
| **CAL758** BSI CAN | B (no cambia) | DSD + GPC; fuera del coche del usuario | — |

### 3.3 Las ~45 centralitas del 307 VAN sin mirar cada DLL a mano

Los CAL salen de las mismas fuentes (`KWP2000.cpp`, `MAPPING.cpp` de CAL196, `COMMANDE.cpp`, `JDDBSI.cpp`). Las funciones de biblioteca se repiten. Lo que cambia son las **tablas** y las **secuencias de llamadas** de cada export. Estrategia:

1. **Clasificar** cada CAL por imports (`fase1_cal_stats.py imports`, hecho): `com` frente a `dsd`.
2. **Reconocer las funciones de biblioteca por huella** (`Fase1CalRename.java`: nº de instrucciones + secuencia de mnemónicos + imports llamados). Resultado de la prueba:
   - CAL413: 20/20.
   - CAL207: 4/20 (`Act_Init`, `Act_SetCommands`, `Act_Run` y el prólogo de excepciones de Borland).
   - CAL758: 5/20.
   - CAL871: 1/20.
   Cada función nombrada en un CAL de referencia se propaga sola a los demás.
3. **Extraer con un script de Ghidra**, por cada export, su «receta»:
   - la secuencia de `Buf::com(nombre, datos)`, con los inmediatos que se meten en el `Buf` de parámetros;
   - las frases `THESAU` que se pasan a `GetDicoPhrase`;
   - los descriptores de cadena (`"C50AFFFFFF"`).
   El patrón de llamada es fijo: `push` de los argumentos y `call` al *thunk* del import.
4. **Volcar las tablas compiladas** de las funciones reconocidas en el paso 2:
   - `Cal_GetLidParamTable`: tabla de LID → registros de 37 bytes en `DATA`; lectura directa.
   - `Cal_LoadFaultCodeMap`: llamadas en serie `push str; push str; push str; lea; call`.
   - `Cal_DefineListItem` y `Act_DefineLabel`: listas de actuadores.
   - `Cal_ConvertRawToPhys`: tabla de saltos + constantes `float`/`double`. Se lee una vez por familia de biblioteca.
5. **Cruzar** con los datos de PP2000 para validar:
   - `<def typedef caract>` de las tablas de averías (`MENUAGA1.S`): el código `96C` de la tabla `D6J` aparece como `<def typedef="96" caract="C" … numfich="D6J96C00">`;
   - `<testactionneur><type>` y `<mpm classe>` frente a los exports;
   - `COMMAND` frente a los nombres que usa el CAL.
6. **A mano (nivel B)** solo lo que el extractor no cubra: flujos de telecodificación y procedimientos con mucha IHM. Se documenta su secuencia, no cada función.

**Prueba del extractor** (`tools/fase1_cal_tables.py`, patrones de máquina, sin Ghidra):
- En CAL224 recupera 32 de 33 tablas LID (2 078 de 2 090 parámetros; falta `A0`) y 599 de 603 entradas del mapa de averías.
- Pasado a los 50 CAL de diagnóstico del 307 VAN:
  - las tablas LID solo aparecen en las BSI (224, 413, 871);
  - el mismo mapa de averías de 599 entradas aparece en 224 y 413 y también en las puertas (225, 226) y el conmutador COM2000 (227). **HIPÓTESIS:** sus averías se leen a través de la BSI.
  - Conclusión: hay **un juego de patrones por familia de biblioteca**. El de la BSI cubre 6 CAL; inyección, caja, ABS y el resto necesitan el suyo.

**Reparto de comandos en `COMMAND`** (50 tipos del 307 VAN):
- 645 comandos `D` (datos fijos) y 463 `+` (datos del CAL).
- Solo 3 tipos llevan los actuadores completos como datos (`ACT_`/`ETAT_`/`STOP_`): EDC15C2 207 y 468, y el cambiador de CD 217.
- Por tanto, en casi todas las VAN el CAL construye los bytes variables, y el extractor de «recetas» (paso 3) es el que más cubre.

**Esfuerzo total estimado para las ~45 del 307 VAN:**
- 3–4 semanas:
  - extractor de recetas: 1 semana, vale para todas;
  - un juego de patrones de tablas por familia de biblioteca: 2–3 días por familia;
  - flujos B de telecodificación y procedimientos.
- **HIPÓTESIS:** hay 4–6 familias de biblioteca (BSI y sus esclavos VAN, inyección K-line, caja AL4, ABS/ESP, módulos de confort), según el reparto de `EQU` de la tabla del §3.1.

---

## 4. Ejemplos de punta a punta en la BSI VAN (CAL224)

### 4.1 Medida: tensión de la batería (`_TENSIONBATTERIE3729`, 0x406c70)

**Origen en los árboles:** `Doc/MODEL/DIA04900.S`, líneas 50–55: `<mpm><valeur classe="TENSIONBATTERIE"></valeur><famille>BMF</famille></mpm>`.

**Pasos en el CAL** (disassembly 0x406c70–0x406d27):

1. `Cal_GetLidParamTable(0xC0, &tabla)` (0x4a07b4) devuelve 131 registros de 37 bytes (en `0x4f89f0`) para el LID `C0`.
2. `Cal_ReadLidParams(lid=0xC0, n=131, tabla, usarTableLID=1, conNombres=1, st, &B2)` (0x497cf1):
   - pone `B[0] = 0xC0`;
   - llama a `Buf::com(resp, "LEC_TRM", B)`;
   - comprueba que en la respuesta `resp[5] = 0x61` (`'a'`) y `resp[6] = 0xC0`;
   - toma los datos desde `resp[7]`, con longitud `resp[2] − 2`;
   - para cada registro llama a `TableLID::GetParamValue(…, índice, datos)`, que en COMMVEH sitúa el campo según `BSI.ini [C0]` (`b` = bit, `B` = byte, `W` = palabra, `D` = doble palabra);
   - escribe en `B2` la lista `NOMBRE|tipo|valor|…`. Si el tipo es 4, el valor sale de `Cal_ConvertRawToPhys` (0x49943a).
3. `Cal_FindParamInList(&B2, "TENSIONBATTERIE", &tipo, &B4)` (0x4977d4) copia el valor a `B4`; `Cal_ParamToFloat` (0x4979d9) lo pasa a `float`.
4. Devuelve `&B4`, o `&B9` si falla.

**Registro del parámetro** (tabla `0x4f89f0`, entrada 30): índice `0x15` (= 21 en `BSI.ini [C0]`, tipo `B`, 1 byte), tipo `4` (real), conversión `2`.

**Petición** (**HIPÓTESIS** del byte de servicio; ver §2.1): comando `LEC_TRM` (`COMCODE 07`, BSI `COMECU 7A`) con dato `C0` → en el bus `21 C0`.

**Respuesta:** `61 C0 <datos del LID C0>`. El byte del parámetro 21 está en la posición que calcula `TableLID` a partir de los tamaños de `[C0]`. **HIPÓTESIS:** los campos `b` se empaquetan de 8 en 8 (lo resuelve el agente de COMMVEH).

**Conversión** (`Cal_ConvertRawToPhys`, caso 2 en 0x499616: `fld [valor]; fmul qword [0x499946]`, constante = 0,1):
- **U (V) = bruto × 0,1**;
- si el bruto vale `0xFF` (1 byte) o `0xFFFF` (2 bytes), el valor no es válido: se pone `16777215.0` y no se convierte (0x4994fb–0x49953e).

```mermaid
sequenceDiagram
  participant T as Árbol (DIA04900.S)
  participant W as WINCAD
  participant F as FNCCOM
  participant CV as CommVeh.dll
  participant CAL as CAL224.dll
  participant VCI as VCI (P_BSIGEN.68K)
  participant BSI as BSI
  T->>W: etiqueta mpm, classe TENSIONBATTERIE, famille BMF
  W->>F: CmdComExecFonction("TENSIONBATTERIE")
  F->>CV: _COM_CalcExecFunc
  CV->>CAL: _TENSIONBATTERIE3729(Stock&)
  CAL->>CAL: Cal_GetLidParamTable(C0) → 131 registros
  CAL->>CV: Buf::com(resp, "LEC_TRM", [C0])
  CV->>VCI: COMMAND 224/LEC_TRM → COMCODE 07, COMECU 7A, datos C0
  VCI->>BSI: 21 C0 (HIPÓTESIS del byte de servicio)
  BSI-->>VCI: 61 C0 d0 d1 …
  VCI-->>CV: respuesta
  CV-->>CAL: resp[5]=61, resp[6]=C0, datos desde resp[7]
  CAL->>CV: TableLID::GetParamValue(índice 21, BSI.ini [C0]) → 1 byte
  CAL->>CAL: Cal_ConvertRawToPhys(conv 2): V = bruto × 0,1
  CAL-->>CV: &B4 = float
  CV-->>F: resultado
  F-->>W: valor → pantalla
```

### 4.2 Actuador: «éclairage signalisation» (`_TESTACTIONNEUR13762`, 0x4072e8)

**Origen en los árboles:** `menu/FG/MENUFG0C.S` («test actionneurs BSI 307»), líneas 12–21: `<testactionneur>`, frase 1732 («éclairage signalisation»), `<type>TESTACTIONNEUR1`, `<famille>BMF`.

**Pasos en el CAL:**

1. **Lista de actuadores según la variante.**
   - Lee el contexto `Stock::GetContexteTEP` (variante de la BSI que dejó `LECTUREZI`).
   - Con `CHG11` define 13 actuadores con `Cal_DefineListItem` (0x47deb0, registro de 35 bytes). El primero de ellos, en 0x407a3f: descriptor `"C50AFFFFFF"` y texto.
   - Las demás entradas usan `C50C`, `C50F`, `C510`…`C51B`, todas en el LID `C5` (cadenas en 0x4a3692…).
2. **Elección.** `Act_SelectItem` (0x464ec3) muestra la lista (`CDlgTele`) y deja en `B2` el registro elegido: `[LID][—][nº actuador][—]`.
3. **Tres bloques de datos** (0x4080cc–0x4081da). El byte 1 es el modo y el byte 3 vale siempre `06`:

   | Bloque | Datos | Semántica |
   |---|---|---|
   | A | `C5 00 <n> 06` | arranque |
   | B | `C5 11 <n> 06` | parada |
   | C | `C5 01 <n> 06` | estado |

   - Con la variante `CHG22` solo se envían 2 bytes (`C5 11` / `C5 01`) y el número de actuador se corrige (`n−1`, o `0x0A` si era 0).
   - La semántica de cada modo sale de los comandos de datos fijos de la EDC15C2 en GPC: `ACT_x` = `xx 00`, `ETAT_x` = `xx 01`, `STOP_x` = `xx 11` (§2.1).
4. **Ejecución.**
   - `Act_SetCommands(obj, "ACTIVATION", "ACTIVATION", "ACTIVATION", "")` (0x43c079): fija los comandos de arranque (+0xD4), parada (+0xE8) y estado (+0x1D7); sin comando de sondeo (+0x1C3 vacío).
   - Después `Act_Run` (0x43c2a0, común a CAL224, CAL413, CAL207 y CAL758):
     1. `Buf::com(B1, "ACTIVATION", A)` (0x43c61f) y comprueba el byte 7 de la respuesta;
     2. muestra «activation en cours» (frase 46501, `push 0xb5a5` en 0x43c79d);
     3. envía estado/parada (`Buf::com(B1, "ACTIVATION", B o C)` en 0x43cc4f y 0x43cca6) mientras `resp[5]` sea `0x70` o `0x71` (0x43cd11);
     4. repite cada 1 000 ms (`Temporisation(0x3e8)` 0x43cea4) hasta el fin o la parada del usuario.
   - **HIPÓTESIS:** el orden exacto entre parada y estado dentro del bucle hay que confirmarlo con una captura.

**Petición** (**HIPÓTESIS** del byte de servicio `0x30`): `30 C5 00 0A 06` (arranque del primer actuador de la lista), `30 C5 01 0A 06` (estado), `30 C5 11 0A 06` (parada).

**Respuesta esperada:** `70 C5 …`; el CAL solo mira `resp[5]` (y `resp[7]` en el arranque).

**Seguridad del vehículo (regla 6):** el producto debe pedir confirmación, enviar siempre la parada (`11`) al salir y tener un tiempo máximo.

```mermaid
sequenceDiagram
  participant T as Árbol (MENUFG0C.S)
  participant W as WINCAD/FNCCOM
  participant CV as CommVeh.dll
  participant CAL as CAL224.dll
  participant U as Usuario
  participant BSI as BSI (vía VCI)
  T->>W: etiqueta testactionneur, TESTACTIONNEUR1, famille BMF
  W->>CV: _COM_CalcExecFunc
  CV->>CAL: _TESTACTIONNEUR13762(Stock&)
  CAL->>CV: Stock::GetContexteTEP → CHG11 / CHG22 / CHG0
  CAL->>CAL: Cal_DefineListItem × 13 ("C50AFFFFFF", …)
  CAL->>U: lista (CDlgTele) — Act_SelectItem
  U-->>CAL: actuador n (p. ej. 0A)
  CAL->>CAL: A=C5 00 0A 06, B=C5 11 0A 06, C=C5 01 0A 06
  CAL->>CV: Buf::com("ACTIVATION", A)
  CV->>BSI: COMCODE 0A + datos → 30 C5 00 0A 06 (HIPÓTESIS)
  BSI-->>CAL: 70 … (resp[5]=0x70)
  CAL->>U: «activation en cours» (46501)
  loop cada 1000 ms, hasta fin o parada
    CAL->>CV: Buf::com("ACTIVATION", C o B)
    BSI-->>CAL: 70 …
  end
  CAL->>CV: Buf::com("ACTIVATION", B) → 30 C5 11 0A 06
  CAL-->>W: &B9 (estado)
```

---

## 5. Lectura y borrado de averías en la BSI VAN

### 5.1 Lectura (`_LECTDEF3020`, 0x40177e)

1. Si el vehículo es `"A08"`, llama antes a 0x4016e4 (rama especial, **pendiente**). Vacía `B7`.
2. Llama dos veces a `Cal_ReadFaultsLidPair(lidA, famA, lidB, famB, "LEC_TRM", tabla, &excluir, st)` (0x461945); argumentos vistos en 0x401849 y 0x40188e:
   - `(0x83, 0x83, 0x84, 0x84, "LEC_TRM", "D6J")`;
   - `(0x88, 0x88, 0x87, 0x87, "LEC_TRM", "D6J_2")`.
3. Dentro de `Cal_ReadFaultsLidPair`, para cada LID:
   - `B2 = [LID]`, `Buf::com(B3, "LEC_TRM", B2)`;
   - comprueba `0x61` y copia los datos (desde el byte 6, eco del LID incluido; longitud `resp[2] − 1`) a `B1` o `B2`;
   - `TableLID::GetListDef(tabla LID, B8, B2, B1)` (COMMVEH) recorre los bits según `BSI.ini [83]`, `[84]`, `[87]`, `[88]` (252 entradas cada una, tipo `b`) y devuelve registros de 4 caracteres: `P`, `F` o `E` + índice de 3 cifras.
4. `Cal_LoadFaultCodeMap(tabla, "D6J")` (0x45d25e) carga el mapa compilado. Cada entrada: `{marca, código permanente, código fugitivo}`. Primera entrada: `"96C"` / `"R6C"` (0x45d27f–0x45d28f).
5. **Traducción de cada registro:**
   - `P` → código permanente; `F` → código fugitivo;
   - `E` o índice > 250 → `"ZZZ"` (avería desconocida);
   - sin averías → `"00Z"`.
6. **Salida en `B7`:** `[número][x][código de 3 caracteres]…`. Después `Sort_Faults(B7)` (COMMVEH). Marca «averías leídas» en `B10[100]` y devuelve `&B7`.

**Formato del código:**
- 2 caracteres de `typedef` + 1 de **caracterización**. En `MENUAGA1.S`: `Z` 581, `B` 42, `A` 30, `C` 24, `X` 20, `L` 10, `E` 4 y `J` 4.
- WINCAD lo busca en la tabla del menú. Por ejemplo:
  - `96C` → `menu/AG/MENUAGA1.S` `<def typedef="96" caract="C" famille="BMF" numfich="D6J96C00">`;
  - `00Z` → `<def typedef="00" caract="Z" … numfich="MENUZD00">`, frase 11833 «absence de défaut».
- **Permanente o fugitiva** no es un campo aparte: es otro código. En `MENUAGA1.S`, `0D` lleva la frase 8921 «défaut permanent» y `HD` la 10069 «défaut fugitif».

### 5.2 Borrado (`_EFFDEF3021`, 0x4019cc)

1. Si `B10[100] ≠ 1` (no se han leído averías), muestra un mensaje (0x44cd15) y sale. El borrado exige lectura previa.
2. `B2 = FF 00`, `Buf::com(B1, "EFFACE_DEFAUTS", B2)`. **HIPÓTESIS:** en el bus, `14 FF 00`.
3. Lee 3 bytes desde `resp[5]` y exige `54 FF`.
   - Si el tercero es `FF`: `FIN_DIAG`, espera 3 000 ms, `IDENTIFICATION` (reabre la sesión).
   - Si no: muestra un error según ese byte (`Cal_ShowClearFaultsError` 0x44de53) y espera 4 000 ms.
4. Vuelve a llamar a `_LECTDEF3020` y comprueba que el primer código es `00Z`. Guarda el resultado en `B9` y devuelve `&B9`.

**Regla 6:** confirmación del usuario, motor parado y lectura previa (que PP2000 ya exige).

---

## 6. FNCCOM y FNCMPM (resumen; detalle en sus fichas)

- **FNCCOM.DLL** (778 exports, 1 250 funciones):
  - capa de **comandos de diagnóstico** entre WINCAD/FNCMPM y la DLL de comunicación;
  - **no importa COMMVEH**: la carga con `DllComDynamique::ChargerDll` (0x00406679; `FncCom.ini` `NomDllCom=CommVeh.dll`) y resuelve `_COM_Init`, `_COM_CalcOpen`, `_COM_CalcExecFunc`, `_COM_OpenSessionParam`, `_COM_GetValParam`, `_COM_GetResult`…;
  - ofrece clases `CmdCom*` (abrir vehículo y centralita, familias de la BSI, `CmdComIdECU`, sesión de parámetros, valores de parámetros) y `ExFnc*` (una por familia de función: `ExFncLectureDefautsStandard`, `ExFncEffacementDefaut`, `ExFncTestActionneur`, `ExFncLectureParametre`, `ExFncTelecodage`…);
  - `AnalyseurTrame` (0x00401ea8) trocea las respuestas en texto por palabras clave;
  - tiene un modo **simulado** (`ModeCommunication=Simule`, `simulerRequeteCom`).
  - Importado por `WINCAD.EXE` y `FNCMPM.DLL`.
- **FNCMPM.DLL** (155 exports):
  - motor de **pantallas de medidas** (`MesureParametre`, `MPMEcran`, `MPMCalculateur`, `MpEcu`, `MpKon`);
  - lee GPC `SCREEN`, `I_SCRPAR`, `PARAM`, `I_PARDIS`, `DISCVAL` por SQL (`C_BdScreen`, `C_BdParam`, `C_BdValDisc`, `FDB_PARAM`; consultas con `S.SCRNAME not like 'IDENTIFICATION%'`…);
  - pide los valores con objetos de FNCCOM (`CmdComOuvertureSessionParam`, `CmdComValeursParametres` → `_COM_OpenSessionParam` / `_COM_GetValParam`);
  - lo importa solo `WINCAD.EXE`.
  - **En la BSI VAN no interviene:** las medidas son exports por nombre (§4.1). **HIPÓTESIS:** sí lo usan las pantallas `MESUREPARAMETREn` de inyección y caja del 307 VAN (p. ej. EDC15C2, que no exporta `MESUREPARAMETREn` pero tiene `LECTURE_PARAM_<LID>` en `COMMAND`).

---

## 7. Acceso de seguridad (solo ubicación; no se analiza el algoritmo)

| Dónde | Función / dato | Dirección | Nota |
|---|---|---|---|
| GPC `COMMAND`, ECUTYID 871 | `SECURITY_ACCESS_1` (`COMCODE 1F`, `D`), `SECURITY_ACCESS_2` (`20`, `+`) | filas 10610/10611 | Junto a `EFFACE_FLASH`, `CHECK_FLASH`, `TELECHARGEMENT`: camino de **flasheo**, fuera de alcance. En los strings de CAL871 no aparece ningún usuario directo (**HIPÓTESIS:** lo usan `_TEL_DLPR` / `_TEL_DLPR_SECU`) |
| CAL758 (BSI CAN) | `_DEVERBSI13907` (desbloqueo de la BSI antes de telecodificar; fuente `FNC13907.cpp`; tramas `GENERIQUE_HN`) | 0x461789 | Lo llaman por nombre los `TEL*` (`_TELALARME8375` 0x4095d8, `_TELVISIBILITE8389` 0x414eb8…) |
| CAL758 | `_REVERBSI13908` (rebloqueo), `_ESTSECURITAIRE13906`, `_SAISIEPWD14399` (introducir contraseña) | 0x461dec, 0x461598, 0x477e27 | Solo ubicación |
| CAL224 / CAL413 | No hay comando `SECURITY_ACCESS` en `COMMAND`; sí `ECR_PROTECT` (`1B`) y `ECR_CONFIG` (`1D`) | — | **HIPÓTESIS:** la telecodificación de la BSI VAN no usa seed/key; hay que confirmarlo con captura. Las escrituras exigen confirmación (regla 6) |
| CAL207 | Sin comando de seguridad; `ECRITURE_APV` con datos fijos y `ECRITURE_CONFIG` | — | ídem |
| **Llaves e inmovilizador (solo se listan)** | CAL224 `_CODEACCES4180` (0x413c20, lee `CODEADCPROG`), `_NOMBRECLEACTIVES4171`, `_NOMBRECLESYNCHRO4170`, `_ECMVERROUILLE3755`, `_CODEADCVIERGE8551`; CAL758 `_CODEADCVERIF13701` | — | Fuera de alcance (regla 7) |

---

## 8. Comparativa de CAL413, CAL871, CAL207 y CAL758

| | CAL413 | CAL871 | CAL207 | CAL758 |
|---|---|---|---|---|
| Centralita (GPC) | BSI «Light» T5, `P_BSIGEN.EQU` | BSI, `Can2.EQU` | EDC15C2 Bosch, `p_crv65f.EQU` | BSI T5 CAN, `CanMess2.EQU` |
| Parecido con CAL224 | Clon: 20/20 funciones del camino por huella; mismos comandos `COMMAND` (39); 816 cadenas de código de avería | Distinto: 165 funciones, sin averías ni medidas | Comparte la biblioteca de actuadores (`Act_Run`) | Comparte `Act_Run` y la IHM |
| Comandos en `COMMAND` | 39 (= 224) | 39, con `SECURITY_ACCESS_*`, `EFFACE_FLASH`… | 94; actuadores completos como datos | 21; varios de tipo `P` (DSD) |
| Medidas | Exports por nombre + tablas LID | — | `LECTURE_PARAM_<LID>` + `TRAMExx` (17) | DSD + `TRAMExx_MESS` (32) |
| Averías | Igual que 224 | — (**HIPÓTESIS:** genérico GPC) | `LECTURE_DEFAUTS FF 00` + decodificación del CAL | `GetListOfDefaults` (COMMVEH) |
| Nivel | B | B | B | B |

---

## 9. Pendiente y dudas abiertas

- Cabecera de la respuesta en el `Buf` (bytes 0–4; el byte 2 se usa como longitud). Le corresponde al agente de comunicación (fase 3) con una captura.
- Byte de servicio que pone la VCI para cada `COMCODE` (`21`, `14`, `30`…): deducido de las respuestas; falta la captura.
- `TableLID`: empaquetado exacto de los campos `b`/`B`/`W`/`D` de `BSI.ini` (COMMVEH).
- `_INITDIAG3115`: la función intermedia 0x49ad84 (entre `INIT` e `IDENTIFICATION`) está sin nombrar.
- Rama `"A08"` de `_LECTDEF3020` (0x4016e4) y tablas `D6P`, `D6Q`, `D6J_N68`: qué variantes las usan.
- `_MESUREGLOBALE5891` (0x42fb10), telecodificación (`TELECODAGE1`…`6`, `TEL*`) y procedimientos (`APPRENTISSAGE*`, `PVN*`, `INSTMAE`): solo nivel B, pendientes.
- CAL207: decodificación de averías de la EDC15C2 y relación entre `TRAMExx` y las pantallas de FNCMPM.
- Comprobar en `PP2000V1.FDB MENU_DEF` qué menú usa la BSI 871.

## 10. Herramientas de esta fase

| Herramienta | Qué hace |
|---|---|
| `tools/fase1_cal_pe.py` | Imports con nombre de función, exports con dirección y recuento de familias |
| `tools/fase1_cal_gpc.py` | Tabla `COMMAND` de GPC por ECUTYID, con blobs `COMDATA`/`COMCODE`/`COMECU` decodificados |
| `tools/fase1_cal_tables.py` | Extractor de prueba de las tablas compiladas de la familia BSI (tablas LID y mapa bit → avería) por patrones de máquina; recuento sobre un directorio de CAL |
| `tools/fase1_cal_stats.py` | Clasificación de los 726 CAL por imports y métricas por programa a partir de los volcados de Ghidra |
| `tools/ghidra/Fase1CalSigs.java` | Firmas `__cdecl` para los imports Borland (`$q…`) a partir del nombre decorado |
| `tools/ghidra/Fase1CalDump.java` | Grafo de llamadas, cadenas y pseudocódigo **a un directorio fuera del repositorio** |
| `tools/ghidra/Fase1CalRename.java` | Nombres del camino en CAL224 y propagación por huella a otros CAL |
