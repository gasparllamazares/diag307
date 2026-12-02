# Fase 1: arquitectura de PP2000 (resumen)

Resultado de tres análisis estáticos en paralelo. Nada se ha verificado todavía con una captura real de un 307: lo que depende de eso está marcado como **HIPÓTESIS** en cada informe.

| Documento | Qué cubre |
|---|---|
| [motor.md](motor.md) | `WINCAD.EXE`, el intérprete de árboles; `SM32` (textos); `FNCGPC` (consultas de averías) |
| [formato-arbdiag.md](formato-arbdiag.md) | El formato de los árboles `menu/*.S`: etiquetas, atributos y ejemplos. Base del intérprete propio |
| [comunicacion.md](comunicacion.md) | `COMMVEH` → `CommCAL` → `GestComm` → driver; los descriptores de protocolo que se cargan en la Lexia |
| [cal.md](cal.md) | Las DLL por centralita (`CAL<n>.dll`) del 307 VAN, `FNCCOM` y `FNCMPM` |
| [`docs/binarios/`](../binarios/) | Una ficha por binario con las funciones del camino |

---

## La cadena completa

```mermaid
flowchart TD
  ARB["menu/*.S<br/>(árboles arbdiag)"] --> W["WINCAD.EXE<br/>intérprete genérico de árboles"]
  W -->|"textos @P…"| SM["SM32.DLL + THESAUFR.DBZ"]
  W -->|"averías y menús (SQL en claro)"| DB[("GPC_PP2000 · PP2000V1 · DSD (.FDB)")]
  W -->|"solo el nombre: TESTACTIONNEUR1"| FC["FNCCOM.DLL"]
  FC --> CV["COMMVEH.DLL<br/>busca en GPC el CAL y el export"]
  CV --> CAL["COM/CAL&lt;n&gt;.dll<br/>pone los bytes variables y decodifica"]
  CAL -->|"Buf::com('LEC_TRM', datos)"| CV
  CV -->|"plantilla de la tabla COMMAND de GPC"| CC["CommCAL.dll<br/>(+ intérprete DSD, sobre todo en CAN)"]
  CC --> GC["GestComm.dll<br/>17 exports"]
  GC -->|"IOCTL 0x22200C / 0x222010"| VC["VCommUsb (UMDF) → WinUSB"]
  VC --> LX["Lexia 3<br/>hace el enlace según C_*.68k + P_*.68K"]
  LX --> BSI["BSI (pasarela)"] --> ECU["centralitas VAN"]
```

---

## Respuestas a las preguntas de la fase

### 1. ¿PP2000 es un motor genérico? Sí

- `WINCAD.EXE` no contiene lógica de ningún vehículo ni centralita. Lee el árbol `.S` (`Tree_LoadFromFile` 0x5f083c), monta una cuadrícula de celdas y avanza por ella (`Tree_NextCell` 0x5ef74d). Detalle en [motor.md](motor.md).
- Las etiquetas de llamada (`<lecturedef>`, `<testactionneur>`, `<mpm>`…) pasan **solo un nombre de función** a `FNCCOM`, y `COMMVEH` lo resuelve con GPC al export `_<FUNCIÓN><ID>` del CAL que toca.
- Ejemplo del 307 VAN: menú de la BSI (`MENUFG00` → `MENUFG01`) → `TESTACTIONNEUR1` → `CAL224.dll _TESTACTIONNEUR13762`.

**Consecuencia para el producto:** la paridad sale de un intérprete propio de árboles más los datos convertidos. No hay que traducir el programa.

### 2. ¿Quién habla con la Lexia y qué hace cada lado? La Lexia hace el enlace

- **Corrección a la fase 0:** los `P_*.68K` **no son código 68000**. Son descriptores de texto guardados en `GPC_PP2000.FDB` (tablas `PROTOCOL.PROTFILE1..5` y `PROTTYPE.PROTCMDn`). Detalle en [comunicacion.md](comunicacion.md).
- **307 VAN (protocolo PSA2000):** tres ficheros por centralita.

  | Fichero | Qué es | Cómo se envía |
  |---|---|---|
  | `<x>.PC` | catálogo de comandos | no se envía |
  | `C_<x>.68k` | 28 bytes de texto | comando de sistema 0x05 |
  | `P_<x>.68K` | guion de enlace, registros de 45 caracteres | comando de sistema 0x04 |

  En CAN es `P_*.PRO` con el 0x16.
- **La Lexia** se encarga de la init (rápida o de 5 baudios), la cabecera KWP2000, las direcciones, los tiempos P1–P4, el *tester present* y la pasarela por la BSI.
- **El PC** elige el comando (`Code cal` + `Code Com`, tabla `COMMAND` de GPC) y pone los bytes de servicio.
- **Consecuencia:** el producto tiene que cargar un `C_` y un `P_` en la Lexia, pero **pueden ser propios**, escritos desde la especificación. No hace falta nada de Actia. `GestProt.dll` interpreta estos descriptores en el PC: es la fuente para especificarlos y sube a nivel A.
- **Corrección a la fase 0:** el driver que usa `GestComm.dll` para la Lexia 3 es `CUSBCommDriver` + la capa UUM, no `CUSBGenDriver`.

### 3. ¿Cómo se abre una centralita VAN? A través de la BSI

**HIPÓTESIS** sacada de los datos de GPC; falta una captura que la confirme:

1. `INIT` de la BSI: `81 D0 F1 81 C3`. Es un StartCommunication KWP2000 a la dirección 0xD0.
2. `21 80` a la dirección propia de la centralita (p. ej. 0xB5 para la pantalla AMF).
3. La Lexia envía `3E` a la BSI cada 250 ms.

### 4. ¿Cuánto saber hay dentro de cada CAL? En el VAN, la decodificación

- **API común:** todos los exports son `Buf* __cdecl f(Stock&)`. El `Stock` es un bloque de COMMVEH con 13 `Buf` de 0x22 bytes, y guarda estado entre llamadas. Detalle en [cal.md](cal.md).
- **Las tramas son plantillas de datos:** los bytes fijos están en la tabla `COMMAND` de GPC. El CAL solo añade los variables: LID, número de actuador y modo.
- **Lo compilado es la decodificación, en forma de tablas.** La BSI 224 lleva 2.090 parámetros en 33 LID, 603 entradas bit → avería y 43 fórmulas. Un extractor de prueba recupera 2.078 de los 2.090 parámetros y 599 de las 603 averías.
- **VAN frente a CAN:** 35 de los 50 tipos de diagnóstico del 307 VAN no usan DSD. En el 307 CAN la usan 50 de 51.
- **Estrategia:** extraer las tablas con scripts, con un juego de patrones por familia de biblioteca, en vez de estudiar cada DLL a mano. Estimación para las ~45 centralitas VAN: 3–4 semanas.
- `CAL413` es un clon de `CAL224`. `CAL871` (BSI por CAN) solo tiene 6 exports.

### 5. Configuración, protecciones y trazas

- `commCAL.ini`: `Gestcomm_Path`.
- `Stream32.ini`: `FileOutput=yes` genera `DbgOut.txt`, una traza de toda la cadena. **Activarla en la VM al capturar en la fase 3.**
- `BSI.ini`: las tablas LID.
- `Setup.cad`: rutas.
- Protecciones, solo anotadas:
  - `Decode32.DLL` descifra los árboles `MDTEP`.
  - `ACTDIAL.DLL` comprueba un cerrojo de licencia (`DonneesVerrouOI`) antes de telecodificar y de los procedimientos.
  - Acceso de seguridad (seed/key): solo en `CAL871`, en el camino de flasheo (fuera de alcance), y en `CAL758` (`_DEVERBSI13907`).

### 6. Revisión del triaje

| Binario | Cambio | Motivo |
|---|---|---|
| `AWRoot/drv/GestProt.dll` | B → A | Interpreta los descriptores `C_`/`P_` en el PC |
| `COM/CAL224.dll` | B → A | BSI VAN de referencia; el extractor de tablas sale de aquí |
| `FNCGPC.DLL` | A → B | Solo envuelve SQL, que ya está en claro |

Quedan **A 11 · B 112 · C 2.900**.

---

## Dudas abiertas

- Significado exacto de los campos de `C_*.68k` y `P_*.68K`, y de `PROTHEADEROFFSET`. Se estudia con `GestProt.dll` en la fase 3.
- Byte de servicio KWP (`21`, `14`, `30`) y los bytes 0–4 de las respuestas. Hace falta una captura.
- Cómo empaqueta `TableLID` los campos de `BSI.ini`.
- Si la BSI 871 se diagnostica por los menús genéricos de GPC.
- Dónde se cargan los descriptores `BSI_A…F`, uso de `<periode>` y qué hace WINCAD con el resultado de una prueba de actuador.
- No hay ninguna traza real de un 307: todas las trazas de la VM son de otros vehículos.
