# Fase 3 · Especificación PC ↔ Lexia 3 (USB, enlace, comandos de la interfaz)

Qué hay que reimplementar para hablar con la Lexia 3 (Actia XS Evolution) por WinUSB/libusb, **sin ningún software de Actia**: la capa USB, el protocolo de enlace que hoy hace el driver `VCommUsb.dll` y los comandos que manda `GestComm.dll`.

- Método: solo estático. Proyecto de Ghidra `re_work/ghidra/fase3-interfaz/` (programas `/x86/VCommUsb.dll`, `/x64/VCommUsb.dll`, `/GestProt.dll`, `/GestComm.dll`, `/pt4xsev.dll`); nombres aplicados con `tools/ghidra/Fase3IfRename.java` + `tools/ghidra/fase3_if_nombres.csv`. Trazas reales `APP/OUTILREP/EXE/DbgOut*.txt` y `APPLIC/LEXIA/MajAppCom/Majcom.log`.
- Direcciones: VA de Ghidra con la base por defecto (`VCommUsb.dll` x86 0x10000000, x64 0x180000000; `GestComm.dll` y `GestProt.dll` 0x10000000; `COMMVEH.DLL` y `CommCAL.dll` 0x00400000). Los nombres `VCU_*` y `GP_*`/`CProt*` son de este proyecto; los de `GestComm` son los de la fase 1 más los nuevos de la fase 3 (`docs/binarios/GestComm.dll.md`).
- **Todo es HIPÓTESIS hasta la primera captura USB** (regla 9), aunque salga del código. En cada tabla se dice qué es lectura directa del código y qué es deducción.
- Fichas: [VCommUsb.dll](../binarios/VCommUsb.dll.md), [GestProt.dll](../binarios/GestProt.dll.md), [GestComm.dll](../binarios/GestComm.dll.md). Descriptores: [descriptores.md](descriptores.md). Prototipo: `proto/lexia3_frames.py` (+ `proto/test_lexia3_frames.py`).

---

## 0. Resumen

| Pregunta | Respuesta |
|---|---|
| Transporte | USB, interfaz 0, **dos endpoints bulk** (uno IN y uno OUT, paquete máximo ≥ 64 B). No se han visto transferencias de control. Lecturas de 64 B |
| Unidad de trabajo | **Trama** = cabecera de 20 B (`Code cal`, `Code Com`, longitud u16 LE, indicador de bloque) + hasta 8012 B de datos. El *timeout* no viaja a la interfaz |
| Enlace | La trama viaja en **paquetes** `[op][tipo][len+1][ctrl][carga ≤ 251][cks]`; `tipo` = 9 en la XS Evolution (PID F008); `ctrl` = 0x80 primero \| 0x40 último \| secuencia de 6 bits; `cks` = complemento a uno de la suma |
| Transacción | `0x40` envía la trama (ACK `06` por paquete) → `0x41` sondea hasta `'B'` con byte 3 = 0 → `0x43` pide el resultado → la interfaz manda paquetes `'D'` y el PC confirma cada uno con `06 44 09` |
| Errores | NAK `15` con código; hasta **3 reenvíos** por paquete; plazo global = *timeout* del comando |
| Respuesta | Cabecera de 20 B (byte **0x0E = estado del firmware**, 1 = OK) + datos. Comandos de centralita: los datos empiezan por un prefijo de 5 B `01 08 LL 00 05` (`PROTHEADEROFFSET`) |
| Comandos de la interfaz | `Code cal 0x00` + código de `SUPER.PC`. GestComm usa `07`+`12` (reinicio al abrir), `FF` (ping cada 1 s), `03` (K/L ↔ CAN), `04`/`05`/`16` (descriptores), `0A` (+VBAT), `0B` (tensión), `FE` (estado), `09` (EEPROM: info y n.º de serie). El producto **no** usa `09` ni nada de firmware (§8) |

---

## 1. Capa USB

| Dato | Valor | Evidencia | Estado |
|---|---|---|---|
| VID/PID | 0x103A / **0xF008** (XS Evolution); el driver admite también F000, F001, F002, F007, FF08 | `oem2.inf` (fase 0); tabla de `VCU_DeviceTypeFromPid` | verificado en código; PID del aparato del usuario **pendiente** (`lsusb -v -d 103a:`) |
| **Byte de tipo** (2.º byte de cada paquete) | F000 → 5, F001 → 6, F002 → 7, F007 → 8, **F008 → 9**, FF08 → 9 | `VCommUsb` x86 tabla 0x100011d8 (fichero +0x5d8: `05 00 00 F0 06 00 01 F0 … 09 00 08 F0 09 00 08 FF`), idéntica en x64 (+0x620); se lee de `idProduct` del descriptor de dispositivo en `VCU_SetupUsbPipes` (0x10001da0) | verificado en código |
| Interfaz | la 0 (`RetrieveUsbInterface(0)`) | `VCU_SetupUsbPipes` | verificado |
| Endpoints | **exactamente 2**; los dos *bulk* (`UsbdPipeTypeBulk` = 2); paquete máximo ≥ 64 (si no, la tubería se descarta y la preparación falla); uno IN (→ +0x20) y uno OUT (→ +0x24) | `VCU_SetupUsbPipes`: `GetNumEndPoints` ≠ 2 → error `0x8000FFFF`; `IsInEndPoint`/`IsOutEndPoint` + `GetType` == 2 | verificado; direcciones (**HIPÓTESIS** 0x81/0x01) y paquete máximo (**HIPÓTESIS** 64, *full speed*) se leen con `lsusb` |
| Transferencias | escritura y lectura **síncronas** con *timeout* (WDF `Send` síncrono, plazo relativo `-ms×10 000`) | `VCU_WdfWriteSync` (0x100020ed), `VCU_WdfReadSync` (0x10002244), `VCU_PipeWrite` (0x10003ab5), `VCU_PipeRead` (0x10003b61) | verificado |
| Tamaño de lectura | 64 B por petición; un paquete `'D'` de hasta 256 B se lee en varios trozos | `VCU_ReadReply` (0x10003761) y `VCU_ReadExact` (0x10003bda): `FUN_10003b61(…, 0x40, …)` | verificado |
| Transferencias de control | no se ha visto ninguna | las únicas E/S de `VCommUsb` son `VCU_WdfWriteSync`/`VCU_WdfReadSync` sobre las dos tuberías | **HIPÓTESIS:** no hacen falta |
| Velocidad USB | se consulta un dato del dispositivo y solo se registra | `VCU_OnPrepareHardware` (0x10002472): método +0x44 del destino USB con tipo 1 | **HIPÓTESIS:** `QueryDeviceInformation(DEVICE_SPEED)` |
| Paquete de longitud cero | el driver no lo pide; la longitud va en el byte 2 | — | **HIPÓTESIS:** no hace falta ZLP aunque el paquete mida 256 B (4 × 64) |

**Para el producto (Windows 10/11 y Linux):** INF de WinUSB propio o Zadig para `USB\VID_103A&PID_F008`, abrir la interfaz 0 con `nusb`/libusb y usar las dos tuberías *bulk*. `VCommUsb.dll` ya funciona encima de WinUSB en la VM (fase 0), así que no hay nada de USB que el driver haga y nosotros no podamos.

---

## 2. Pila de capas y qué sustituye el producto

```mermaid
flowchart TD
  subgraph Hoy["Hoy (PP2000 en la VM)"]
    CC["CommCAL / COMMVEH"] --> GC["GestComm.dll<br/>T_VciCmd: cabecera de 12 B"]
    GC -->|"DeviceIoControl 0x22200C / 0x222010"| VC["VCommUsb.dll (UMDF)<br/>trama de 20 B → paquetes → ACK/NAK"]
    VC -->|"WinUSB bulk OUT/IN"| LX["Lexia 3"]
  end
  subgraph Producto["Producto (transport-lexia3)"]
    API["execute(code_cal, code_com, datos, timeout)"] --> FR["trama de 20 B (§3)"] --> LK["enlace (§4)"] -->|"nusb / WinUSB bulk"| LX2["Lexia 3"]
  end
```

El producto implementa en una sola capa lo que hoy hacen `GestComm` (comandos, troceo en bloques de 8012 B, *timeouts* de `SUPER.PC`) y `VCommUsb` (trama, paquetes, ACK/NAK). Los IOCTL desaparecen; se documentan porque son la frontera que se ve en el código y en las trazas.

### 2.1 Los IOCTL (referencia)

| IOCTL | Entrada | Salida | Evidencia |
|---|---|---|---|
| 0x22200C (enviar) | `[0] Code cal [1] Code Com [2] bloque (AA/55) [3] 0 [4..7] timeout ms u32 [8..11] longitud u32 [12..] datos`. Mínimo 12 B y ≥ 12 + longitud (si no, estado 0x3A); longitud < 0x1F4D (si no, 0x39) | 8 B: `u16 estado de enlace` (§6), `u16 estado del firmware` (= byte 0x0E de la respuesta), `u32 tamaño de la respuesta con cabecera` | `VCU_IoctlSendCommand` (0x10002802), `VCU_ExecuteCommand` (0x10003360) |
| 0x222010 (resultado) | `u32` tamaño pedido | min(pedido, guardado) B de la respuesta (cabecera de 20 B incluida); la libera si se pidió entera | `VCU_IoctlGetResult` (0x100028f8) |
| 0x222014 (versión del driver) | — | `"VCommUSB UMDF Driver V1.00.00"` (x86) | `VCU_OnDeviceIoControl` (0x10002ab0) |
| otro | — | `0x80070001` | ídem |

`GestComm` (`UUM_DeviceIoControl` 0x1002df00) abre el dispositivo en cada transacción, llama a 0x22200C y, si el tamaño ≠ 0, enseguida a 0x222010; luego **resta 20** al tamaño (`CUSBCommDriver_SendCmd` 0x10029780: `if (0x13 < size) size -= 0x14`) y `_GetResult` entrega los datos sin la cabecera (`CUSBCommDriver_GetResult` 0x1002a830: `memcpy(dst, resp + 0x14, n - 0x14)`).

---

## 3. Trama USB (cabecera de 20 B)

Construida por `VCU_BuildUsbFrame` (0x10003a43) a partir de la cabecera de 12 B del IOCTL:

| Offset | Tamaño | Campo | Origen | Estado |
|---|---|---|---|---|
| 0 | 1 | **Code cal** (0x00 = la propia interfaz; otro = canal/centralita, p. ej. 0x7A BSI, 0xFF CAN) | IOCTL [0] | verificado |
| 1 | 1 | **Code Com** | IOCTL [1] | verificado |
| 2 | 2 | **longitud de datos**, u16 little-endian | IOCTL [8..9] | verificado |
| 4 | 1 | **indicador de bloque**: `0xAA` último o único, `0x55` intermedio | IOCTL [2] | verificado (copia); significado: `CUSBCommDriver_SendCmd` pone 0x55 en los bloques no finales y el valor del llamante (0xAA) en el último |
| 5 | 15 | ceros | — | verificado |
| 20 | n | datos (n ≤ 8012) | IOCTL [12..] | verificado |

- **El *timeout* no viaja**: `VCU_BuildUsbFrame` no copia los bytes 4–7; el driver lo usa como plazo local (§4.7). **Corrige** la idea de la fase 0 de que la interfaz lo recibía.
- Tamaño máximo de trama: 20 + 8012 = **8032 B (0x1F60)** (búfer de `VCU_ExecuteCommand`).
- Datos > 8012 B: `GestComm` parte en **bloques** de `MaxBlockSize` (`Gestcomm.ini`: 8012; por defecto 0x3EA) con 0x55 en los intermedios; cada bloque es una transacción completa (§4). Ejemplo: un `P_*` de 10 800 B → bloques de 8012 (0x55) y 2788 (0xAA).
- **HIPÓTESIS:** el *ping* de `GestComm` (§7) usa 0x55 en un comando de un solo bloque; el significado exacto de 0x55 («no es el final» o «no esperes respuesta») se ve en la captura.

---

## 4. Enlace: paquetes, ACK/NAK, reintentos y tiempos

### 4.1 Paquete del PC

```
[op] [tipo] [len] [ctrl] [carga: len-1 bytes, 0..251] [cks]
```

| Byte | Valor | Evidencia (`VCU_SendPackets` 0x10002c57, ensamblador 0x10002caf–0x10002dc0) |
|---|---|---|
| op | `0x40` enviar trama, `0x41` sondear, `0x43` pedir resultado | `VCU_Transaction` (0x100031e2) |
| tipo | 9 (F008); ver §1 | [ebp-0x107] = parámetro 2 |
| len | carga + 1 (`0xFC` en un paquete lleno; `0x01` sin carga) | [ebp-0x106]; longitud escrita = len + 3, más el checksum |
| ctrl | `0x80` si es el primero, `0x40` si es el último, `\|` secuencia & 0x3F | `VCU_CtrlByte` (0x10002c33) |
| cks | `~(suma de 8 bits de todos los bytes anteriores)` | `VCU_WritePacket` (0x10002ba0) + `VCU_Checksum8` (0x10003b16) |

Tamaño máximo: 4 + 251 + 1 = **256 B**. Igual en x64: `VCU64_SendPackets` (0x180003260): `imul eax,eax,0xfb`, `mov [rsp+0x82],0xfc`, `mov ecx,0x80`, `or al,0x40`, `and edx,0x3f`.

### 4.2 Troceo y secuencia

- N.º de paquetes = `ceil(len(trama)/251)`, mínimo 1 (`VCU_CountPackets` 0x10002bef). El troceo solo existe para tipo < 3 o 5–9; la XS (9) entra.
- La secuencia **empieza en 0 en cada operación** (0x40, 0x41 y 0x43 por separado) y avanza 1 (módulo 64) cada vez que el paquete se confirma; en un reenvío no cambia (`VCU_SendPackets`: `local_120 &= 0xffffff00` al entrar; `+1 & 0x3f` cuando `VCU_ClassifyReply` devuelve 1).
- Ejemplo (trama de 600 B): `40 09 FC 80 …`, `40 09 FC 01 …`, `40 09 63 42 …` (251 + 251 + 98 B de carga). Trama de 502 B: `ctrl` 0x80 y 0x41.

### 4.3 Checksum

Complemento a uno de la suma de 8 bits. Ejemplo: sondeo `41 09 01 C0` → suma 0x10B → 0x0B → `~` = **0xF4** → paquete `41 09 01 C0 F4`. Verificación en recepción: `suma(bytes) + cks == 0xFF` (`VCU_VerifyChecksum` 0x10003b3e). Los ACK/NAK del PC **no** llevan checksum (§4.5).

### 4.4 Respuestas cortas de la interfaz

Tras cada paquete, el PC lee hasta 64 B (mínimo 3) y clasifica por el byte 0 (`VCU_ReadReply` 0x10003761):

| Byte 0 | Nombre | Válido si | Contenido usado | Evidencia |
|---|---|---|---|---|
| `0x06` | ACK | op = 0x40 (o 0x45) y ≥ 3 B | — | `VCU_CheckAck` (0x100034a8) |
| `0x15` | NAK | op ∈ {40, 41, 43, 45} y ≥ 4 B | **byte 3 = código de error** de la interfaz | `VCU_CheckNak` (0x10003502) |
| `0x42` `'B'` | ocupado/estado | op = 0x41 y ≥ 4 B | **byte 3 = pendiente** (0 = resultado listo) | `VCU_CheckBusy` (0x10003568); bucle en `VCU_Transaction` |
| `0x44` `'D'` | datos | op = 0x43 y ≥ 3 B | paquete de datos (§4.5) | `VCU_CheckData` (0x100035bc) |
| 0x20–0x24, 0x40–0x44 fuera de contexto | — | — | error 0xE9 | `VCU_IsKnownReplyByte` (0x100036f7) |
| otro | — | — | error 0xFA | ídem |

**HIPÓTESIS:** bytes 1–2 de ACK/NAK/`'B'` repiten la operación y el tipo, como hacen los ACK/NAK del PC; el driver no los mira.

### 4.5 Recepción del resultado (paquetes `'D'`) y ACK/NAK del PC

Paquete de la interfaz: `[44][x][len][ctrl][carga: len-1 B][cks]`, longitud total = **len + 4**, len < 0xFD (`VCU_ReadDataPacket` 0x100038d7, `VCU_ReadExact` 0x10003bda). `ctrl` como en §4.1; la secuencia esperada empieza en 0 y sube con cada paquete bueno (`VCU_ParseCtrlByte` 0x10003726). Termina con el paquete que lleva 0x40. La respuesta completa es la concatenación de las cargas (≤ 0x1F60 B; si se pasa, error 0x97). **HIPÓTESIS:** `x` = tipo.

| PC → interfaz | Bytes | Cuándo | Evidencia |
|---|---|---|---|
| ACK | `06 <byte 0 recibido> <tipo>` = **`06 44 09`** | paquete `'D'` correcto | `VCU_SendAck` (0x10002eb4): 3 B, sin checksum |
| NAK | `15 <byte 0 recibido> <tipo> <código>` | checksum malo (`01`), secuencia mala (`02`), corto o *timeout* (`E7`), u otro error | `VCU_SendNak` (0x10002f15): 4 B, sin checksum; el código es el interno, antes de traducirlo |

Ídem en x64 (`VCU64_ReceiveData` 0x18000358c: `mov [rsp+0x80],0x6` / `0x15`).

### 4.6 Reintentos

- Envío (op 0x40/0x41/0x43): NAK, lectura fallida (0xFD), byte inesperado (0xE9/0xFA) → se reenvía el **mismo** paquete; tras 3 reenvíos (4 envíos) se abandona (`VCU_RetryCounter` 0x10003610: `if (++n < 4)`). Con 0xE9/0xFA antes de reenviar se espera a que venza un plazo de `timeout` ms (`VCU_ClassifyReply` 0x10003642; **HIPÓTESIS:** para vaciar lo que quede en la tubería).
- Recepción: hasta 3 NAK por paquete `'D'` (`VCU_ReceiveData` 0x10002fd9: `if (local_110 < 3)`); después, error.
- Sondeo: se repite 0x41 mientras llegue `'B'` con byte 3 ≠ 0 y no venza el plazo global.

### 4.7 Tiempos de espera

| Plazo | Valor | Evidencia |
|---|---|---|
| Global de la transacción (envío + sondeo + resultado) | *timeout* del comando, en ms | `VCU_Transaction`: `VCU_TimerStart(ctx+0x34, timeout)`; vencido → estado 0x96 |
| Cada escritura o lectura USB | el mismo *timeout* | `VCU_PipeWrite`/`VCU_PipeRead` reciben `param_5`/`param_3` = *timeout* |
| *Timeout* de un comando de sistema (`Code cal 0x00`) | **siempre** el de `SUPER.PC` (primera fila con ese código, contando las de modo arranque), 150 ms si no está; el del llamante se ignora | `CDriver_GetSysCmdTimeout` (`GestComm` 0x1000e5f0), llamado desde `CUSBCommDriver_SendCmd`; la lista la llena `FUN_1000e0f0` con todas las filas que empiezan por `│`, en orden y sin filtrar por modo |
| *Timeout* de un comando de centralita | 3.ª columna del `.PC` × **55 ms** | `COMMVEH` 0x4250c8/0x4250ea (`imul …,0x37`); trazas `FF 01` → 16 500 ms, `FF 06` → 8250 ms (descriptores.md §5.1) |
| Reintento de apertura en `GestComm` | `Sleep(100)` o `Sleep(200)` tras «cable desconectado» (estados 0x65, 0x34–0x37), hasta el *timeout* | `UUM_DeviceIoControl` (0x1002df00) |

Consecuencia para el producto: **el PC controla el plazo**; la interfaz aplica sus propios tiempos de línea (P1–P4, *tester present*) según los descriptores.

### 4.8 Diagramas

Transacción normal (un paquete de envío, respuesta en dos paquetes `'D'`):

```mermaid
sequenceDiagram
  participant PC
  participant LX as Lexia 3
  Note over PC: trama = cabecera 20 B + datos
  PC->>LX: 40 09 len 80|40|seq0 [trama] cks
  LX-->>PC: 06 .. ..  (ACK)
  loop hasta 'B' con byte 3 = 0, dentro del plazo
    PC->>LX: 41 09 01 C0 F4
    LX-->>PC: 42 .. .. pendiente
  end
  PC->>LX: 43 09 01 C0 F2
  LX-->>PC: 44 09 len 80|seq0 [carga] cks
  PC->>LX: 06 44 09
  LX-->>PC: 44 09 len 40|seq1 [carga] cks
  PC->>LX: 06 44 09
  Note over PC: respuesta = cargas concatenadas (cabecera 20 B + datos)
```

Errores:

```mermaid
sequenceDiagram
  participant PC
  participant LX as Lexia 3
  PC->>LX: 40 09 FC 80 [251 B] cks
  LX-->>PC: 15 .. .. código (NAK)
  PC->>LX: 40 09 FC 80 [251 B] cks   (mismo paquete, secuencia igual)
  LX-->>PC: 06 .. ..
  PC->>LX: 40 09 2D 41 [44 B] cks    (secuencia 1, último)
  LX-->>PC: 06 .. ..
  Note over PC,LX: ... sondeo y resultado ...
  LX-->>PC: 44 09 len C0 [carga] cks-erróneo
  PC->>LX: 15 44 09 01   (NAK checksum)
  LX-->>PC: 44 09 len C0 [carga] cks
  PC->>LX: 06 44 09
```

---

## 5. Respuesta

### 5.1 Formato

Respuesta completa = cargas `'D'` concatenadas = **cabecera de 20 B + datos**.

| Offset | Campo | Evidencia | Estado |
|---|---|---|---|
| 0x0E | **estado del firmware** («Status_Comm», `RL_StatusFirm`) | `VCU_ExecuteCommand`: `out[1] = *(byte*)(resp + 0xe)`; `GestComm` lo devuelve como `T_Status.com` | verificado en código; valores en §6.2 |
| 0x14.. | datos | `CUSBCommDriver_GetResult` copia desde +0x14; `UUM_ReadSerialNumber` (0x1002e1a0) espera 26 B y hace `atoi(resp+0x14)` | verificado |
| 0, 1, 2–3, 4 | **HIPÓTESIS:** `Code cal`, `Code Com`, longitud de datos u16 LE, bloque (0xAA/0x55), como en la petición | otro driver de `GestComm` (`CASCommDriver`, `VCommAS.dll`: `FUN_10006fe0` vtable 0x1003468c índice 3 → `FUN_10007a70`) mira el byte 4 de su cabecera (0xAA fin, 0x55 «siguen» → manda «ACK for response») | **HIPÓTESIS** hasta la captura |
| resto | desconocido | — | — |

### 5.2 Datos de un comando de centralita

Con protocolo PSA2000/DIAGONCAN (`PROTHEADEROFFSET` = 5) los datos empiezan por **5 B**: `01 08 LL 00 05` + `LL` bytes de la centralita. Trazas (`DbgOut.txt_2018-03-27_18h49.txt`, `C_CommCal::GetResult`): L2820 `01 08 1A 00 05 61 FE …` (26 B), L3420 `01 08 02 00 05 57 00`, L3987 `01 08 0E 00 05 61 CF …`; `ResultSize` = 5 + LL en las tres. **HIPÓTESIS:** `01` = OK, `05` = longitud del prefijo, `08` = desconocido. En PSA2 (offset 0) no hay prefijo. Detalle y corrección del «OK/NACK» de la fase 1 en [descriptores.md](descriptores.md) §5.2.

### 5.3 Lo que ve el llamante en `GestComm`

`T_Status = {general, com}`: `general` = estado de enlace (§6.1); `com` = estado del firmware. Éxito: `general = 0` y `com ∈ {1, 3}` (`_MesureTensionMVCI` y `_Test_CommunicationMVCI` exigen `com == 1`; `_GetResultMVCI` pone 3 al terminar bien).

---

## 6. Códigos de estado

### 6.1 Estado de enlace (1.er u16 de la salida de 0x22200C)

Traducción en `VCU_ExecuteCommand` (0x10003360) y `VCU_SendNak`; constantes en `proto/lexia3_frames.py` (`LINK_STATUS`):

| Código | Significado | Origen interno |
|---|---|---|
| 0x00 | OK | — |
| 0x33 | sin memoria | — |
| 0x35 / 0x37 | error de escritura / lectura USB | `VCU_PipeWrite` / `VCU_PipeRead` |
| 0x38 | fallo general | transacción fallida sin código |
| 0x39 | longitud ≥ 0x1F4D | `VCU_IoctlSendCommand` |
| 0x3A | entrada menor que la longitud declarada | ídem |
| 0x64 `'d'` | sin confirmación y sin código | `VCU_SendPackets` |
| 0x66 | fallo de lectura | 0xFD |
| 0x96 | **plazo agotado** | `VCU_TimerExpired` |
| 0x97 | respuesta corta o incompleta | 0xE7 |
| 0x98 | checksum erróneo | 0x01 (propio o en NAK de la interfaz) |
| 0x99 | secuencia errónea | 0x02 |
| 0x9A | tipo de dispositivo sin troceo | 0xE8 |
| 0x9B / 0x9C | byte de respuesta inesperado / desconocido | 0xE9 / 0xFA |
| 0x9D | NAK de la interfaz con código 0x0B | 0x0B |
| otro | código de NAK de la interfaz sin traducir | byte 3 del NAK |

`GestComm` trata 0x65 y 0x34–0x37 como «cable desconectado» (cierra, espera y reabre: `UUM_DeviceIoControl`).

### 6.2 Estado del firmware (byte 0x0E)

| Valor | Visto en | Lectura |
|---|---|---|
| 1 | `Majcom.log` L57 «CompteRendu com = 1» (versión), `DbgOut.txt` `GetServiceStatus … com: 1` | OK |
| 3 | `GestComm` lo usa como «OK» de sus propias funciones | lo pone el PC, no la interfaz (**HIPÓTESIS**) |
| otros (p. ej. 41 en `GetServiceStatus … com: 41`, `DbgOut.txt`) | errores de la sesión con la centralita | **pendiente** de catalogar con capturas |

---

## 7. Cómo usa `GestComm` la interfaz (lo que habrá en las capturas)

| Momento | Comando(s) | Datos | Evidencia |
|---|---|---|---|
| `_InitialiseCommBoard` (abrir) | **`07`** (vuelta al cargador) → `Sleep(100)` → **`12`** (salto a la aplicación en flash) | — | `CUSBCommDriver_Init` (0x10029700) → `FUN_1002aa70` (0x07; 0x77 en la PassThru XS) + `FUN_1000df90(…, 0x12, …)` |
| `_ResetCommBoard` | solo **`07`**, y cierra el dispositivo (vtable+0x18 0x1002aa10). **HIPÓTESIS:** la interfaz queda en el cargador hasta el siguiente `_InitialiseCommBoard` (`07` + `12`) | — | `_ResetCommBoardMVCI` (0x10005320) → `FUN_10003420` → `FUN_1001c8e0` → vtable+8 (0x10029770) → `FUN_1002aa70` |
| Hilo de *ping* | **`FF`** cada `PingTime` (1000 ms) con bloque **0x55** | — | `CDriver_ThreadPingVCI` (`FUN_1000e7d0`): `uStack_423 = 0xff; uStack_422 = 0x55; uStack_420 = 1000` |
| `_RouteECU` (cambio de tipo) | **`03`** | `01` = K/L, `02` = CAN | `_RouteECUMVCI` (0x10006750) |
| `_ChargeProtocolFile` | **`05`** (`C_`), **`04`** (`P_*.68K`) o **`16`** (`P_*.PRO`) | el fichero | `_ChargeProtocolFileMVCI` (0x100061a0) |
| `_SetPlusVBat(on)` | **`0A`** | `03 00` = activar, `03 01` = desactivar (**HIPÓTESIS:** salida 3 activa en bajo) | `_SetPlusVBatMVCI` (0x10005590, ensamblador 0x100055f0–0x100055fb) |
| `_MesureTension(canal)` | **`0B`** | 1 B: canal (PP2000 usa 3) | `_MesureTensionMVCI` (0x100058a0); respuesta `[V][cV]` → V + cV/100 (12,5 V en DbgOut) |
| `_Test_Communication` | **`FE`** | — | `_Test_CommunicationMVCI` (0x100056e0); si `datos[0] == 0` → `general = 0x65` (101, «sin comunicación») |
| `_BoardGetInfo(1/2/3)` | **`09` (lectura de EEPROM)** | `00 1C` / `06 0A` / `16 06` (dirección, longitud) | `FUN_1002aae0` (vtable+0x24). Tipo 3 = n.º de serie, como `UUM_ReadSerialNumber`. **PP2000 pide el tipo 1 al arrancar** (DbgOut `BoardGetInfo(…, InfoType: 1/5/7)`). Tipos 4–7 no tocan la interfaz |
| Versión (MajAppCom) | **`FA`** | — | `majcom.dll` `_GetVersionComposant_COM` (0x10004782: `mov [esp+0x25],0xfa`); respuesta texto `APPLI_XS_Fuji_ P106138A  V4.x.y @ACTIA dd.mm.aa` (`Majcom.log` L58) |

El producto hará lo mínimo: versión (`FF` o `FA`), estado (`FE`), tensión (`0B`), `03` si hace falta, descriptores (`05`/`04`), comandos de centralita y, si se quiere, *ping* `FF`. **No** hará `07`/`12` por defecto ni `09` nunca.

---

## 8. Catálogo de comandos de sistema (`Code cal 0x00`)

Fuente: `AWRoot/dtrd/comm/data/SUPER.PC` (código + *timeout* de `GestComm`, que toma la **primera** fila con ese código) y su uso en el código. Nombres traducidos; las etiquetas originales son de `SUPER.PC`. Clasificación para el producto (regla 8):

- **Permitido**: solo lee o configura la sesión en RAM.
- **Reinicio**: permitido solo con confirmación explícita (`allow_reset=True` en el prototipo).
- **PELIGROSO / no usar**: firmware, cargador de arranque, EEPROM, número de serie o flasheo. Solo se documenta qué es.
- **No necesario**: sin uso en el 307; fuera de la lista blanca.

| Código | Qué es | *Timeout* GestComm | Datos → respuesta | Uso | Clase |
|---|---|---|---|---|---|
| 01 | Eco | 4000 ms | **HIPÓTESIS** devuelve lo enviado | prueba de enlace | Permitido |
| 03 | Cambio de aplicación del firmware (en modo aplicación); en modo arranque, salto a aplicación en RAM | 40 ms (1.ª fila: modo arranque) | `01` K/L o `02` CAN → estado | `_RouteECU` | Permitido **solo con 01/02** |
| 04 | Descriptor de protocolo de texto `P_*.68K` | 100 ms | fichero → estado | carga de protocolo | Permitido |
| 05 | Descriptor de configuración `C_*` (28 B) | 100 ms | fichero → estado | carga de protocolo | Permitido |
| 0A | E/S digital (relé +VBAT de la toma) | 40 ms | `03 00`/`03 01` → estado | `_SetPlusVBat` | Permitido **solo salida 3** |
| 0B | Voltímetro | 40 ms | canal (1 B) → `[V][cV]` | `_MesureTension` | Permitido |
| 16 | Descriptor de protocolo binario `P_*.PRO` (CAN) | 100 ms | fichero → estado | carga de protocolo CAN | Permitido |
| FA / FB | Versión de la aplicación (FLASH2-RAM / FLASH1-FLASH) | 100 ms | — → texto | `majcom` | Permitido |
| FC | Versión del cargador de arranque | 4000 ms | — → texto (**HIPÓTESIS**) | — | Permitido |
| FD | Causa del último reinicio (depuración) | 100 ms | — → **HIPÓTESIS** código | — | Permitido |
| FE | Estado de la comunicación | 100 ms | — → `datos[0]` = estado | `_Test_Communication` | Permitido |
| FF | Versión de la aplicación en curso | 100 ms | — → texto (**HIPÓTESIS**, como `FA`) | *ping* de `GestComm` | Permitido |
| 07 | Vuelta al cargador de arranque (reinicio) | 40 ms | — | `_InitialiseCommBoard`, `_ResetCommBoard` | **Reinicio** (deja la interfaz en el cargador hasta `12`) |
| 12 | Salto del cargador a la aplicación en flash | 40 ms | — | ídem, tras `07` | **Reinicio** |
| 00 | Autotest de RAM / **desbloqueo de EEPROM** (modo arranque) | 20 ms | — | — | **PELIGROSO / no usar** |
| 02 | **Descarga de firmware** (`*.HEX` en arranque, `*.COM` en descarga) | 6000 ms | — | `majcom`, `MajDevice` | **PELIGROSO / no usar** |
| 08 | **Escritura de EEPROM** | 100 ms | — | — | **PELIGROSO / no usar** |
| 09 | **Lectura de EEPROM** (información de la placa y **número de serie**) | 100 ms | `[dirección][longitud]` → bytes | `_BoardGetInfo`, `UUM_ReadSerialNumber` | **PELIGROSO / no usar** (regla 8: EEPROM y n.º de serie) |
| 10 | Salto a descarga FLASH1 (arranque) / descriptor Bosch `*.CMM` | 40 ms | — | — | **PELIGROSO / no usar** |
| 11 | Copia de aplicación a RAM (arranque) / velocidad de comunicación (aplicación) | 40 ms | — | — | **PELIGROSO / no usar** (ambiguo) |
| 22 | CRC del cargador | 100 ms | — | — | **PELIGROSO / no usar** |
| 30 | **Descarga de firmware `*.COM` XS** | 500 ms | — | actualización | **PELIGROSO / no usar** |
| 70 | **Descarga del cargador BOOT2** | 10 000 ms | — | actualización | **PELIGROSO / no usar** |
| 77 | Reinicio especial | 300 ms | — | PassThru XS (tipo 8) | **PELIGROSO / no usar** (efecto desconocido) |
| 80 / 81 / 82 | **Escritura de código en EEPROM** / copia de código a RAM | 10 000 / 100 / 100 ms | — | — | **PELIGROSO / no usar** |
| 88 / 99 | **Escritura / lectura de EEPROM 2** | 100 ms | — | — | **PELIGROSO / no usar** |
| 58, 59, 60, 61, 62 | Microcontrolador PIC: versión, voltímetro, relé, **borrado**, **flasheo** | 300 ms | — | — | **PELIGROSO / no usar** |
| 06 | Descriptor FLASHCODE (códigos de destellos) | 100 ms | — | otras marcas | No necesario |
| 0E / 0F | Descriptores Bosch `*.BLC` / `*.TPS` | 100 ms | — | protocolo BOSCH | No necesario |
| AB | Comando de pasarela (Add-On Bluetooth: *ping* `rssi`) | 100 ms | — | `ThreadPingVCI` con enlace BT | No necesario |
| BB | Comando ATAL | 100 ms | — | — | No necesario (desconocido) |

Notas:
- `SUPER.PC` repite códigos con significado distinto según el modo (arranque, descarga, aplicación); por eso la lista blanca restringe también los **datos** (`03`, `0A`) y excluye los códigos ambiguos (`10`, `11`).
- **LED:** no hay ningún comando de LED en `SUPER.PC`, ni cadenas `LED`/`voyant` en `GestComm.dll`, `VCIAccess.dll`, `vci1417.exe`, `MajDevice.dll`, `majcom.dll` o `GestProt.dll` (búsqueda de cadenas). **HIPÓTESIS:** el firmware gestiona los LED solo; `0A` (E/S digital) podría mover otras salidas, pero solo se ha visto la 3 (+VBAT), y la lista blanca no admite otras.
- La lista blanca está implementada en `proto/lexia3_frames.py` (`ALLOWED_SYSTEM_COMMANDS`, `RESET_COMMANDS`); cualquier otro código lanza `ForbiddenCommandError`.
- `CANTOY.pc` usa `Code cal 0xFF` con `<GENERIQUE_HN>`, `<GENERIC_NO_REP>`, `<STATUS>`, `<MODE_CMD_GEN>` y `<TELECHARGEMENT>`: son comandos de centralita definidos por su descriptor, no de la interfaz.

---

## 9. Secuencia completa (307 VAN, BSI 224) — **HIPÓTESIS hasta la captura**

Bytes calculados con `proto/lexia3_frames.py` (tipo 9). `…` = ceros de la cabecera.

```mermaid
sequenceDiagram
  autonumber
  participant P as Producto
  participant L as Lexia 3
  participant B as BSI (K, 0xD0)
  P->>L: abrir interfaz 0 (bulk IN/OUT)
  P->>L: FF versión → texto APPLI_XS_…
  P->>L: FE estado · 0B 03 tensión
  opt la aplicación activa era la CAN
    P->>L: 03 01 (K/L)
  end
  P->>L: 05 C_ (28 B)
  P->>L: 04 P_ (1530 B, 7 paquetes)
  P->>L: 7A 01 [81 D0 F1 81 C3]
  L->>B: wake-up 25/50 ms + 81 D0 F1 81 C3
  B-->>L: C1 kb1 kb2 (con cabecera KWP)
  L-->>P: resultado (prefijo 01 08 LL 00 05 + bytes)
  loop cada 2 s (descriptor) mientras no haya otro comando
    L->>B: 81 D0 F1 3E
  end
  P->>L: 7A 05 [80]
  L->>B: 82 D0 F1 21 80 cks
  B-->>L: 61 80 …
  L-->>P: resultado
  P->>L: 7A 02 (fin)
```

| Paso | Operación | Paquete(s) PC → Lexia | Respuesta esperada |
|---|---|---|---|
| 1 | Versión `FF` | `40 09 15 C0 00 FF 00 00 AA … 38` → `41 09 01 C0 F4` (repetir) → `43 09 01 C0 F2` | `06 …`; `42 .. .. 00`; `44 09 len C0 [cab. 20 B][texto] cks`; PC `06 44 09` |
| 2 | Estado `FE` | `40 09 15 C0 00 FE 00 00 AA … 39` + sondeo + resultado | `datos[0]` ≠ 0 = comunicación activa |
| 3 | Tensión, canal 3 | `40 09 16 C0 00 0B 01 00 AA … 03 27` + … | `[V][cV]`, p. ej. `0C 32` = 12,5 V |
| 4 | (si hace falta) K/L | `40 09 16 C0 00 03 01 00 AA … 01 31` + … | estado |
| 5 | `C_` | `40 09 31 C0 00 05 1C 00 AA … 37 41 30 31 … 30 85` (1 paquete, 53 B) | estado OK en 0x0E |
| 6 | `P_` | 7 paquetes: `40 09 FC 80 00 04 FA 05 AA …`, `40 09 FC 01 …` … `40 09 FC 05 …`, `40 09 2D 46 …` | ACK por paquete; estado OK |
| 7 | Apertura BSI | `40 09 1A C0 7A 01 05 00 AA … 81 D0 F1 81 C3 2C` | datos `01 08 LL 00 05 [respuesta de la BSI]` |
| 8 | `21 80` | descriptor propio: `40 09 16 C0 7A 05 01 00 AA … 80 36`; con `P_BSIGEN` de PSA: `<IDENTIFICATION>` `40 09 15 C0 7A 05 00 00 AA … B8` o `<LEC_TRM>`/`21 xx` `40 09 16 C0 7A 07 01 00 AA … xx cks` | p. ej. `44 09 30 C0 7A 05 1B 00 AA … [0x0E]=01 … 01 08 16 00 05 61 80 … cks` |
| 9 | Cierre | `40 09 15 C0 7A 02 00 00 AA … BB` | estado |

Timeouts del PC: 100 ms para `04`/`05`/`FE`/`FF` (`SUPER.PC`; **HIPÓTESIS:** quizá corto para un `P_` de 7 paquetes: la captura dirá cuánto tarda); 16 500 ms para la apertura y 8250 ms para las peticiones (`.PC` × 55).

**Caso de prueba sacado del código** (`GestComm` `UUM_ReadSerialNumber` 0x1002e1a0): IOCTL `00 09 AA xx | 88 13 00 00 | 02 00 00 00 | 16 06`, respuesta de 26 B (20 + 6 dígitos ASCII). Es una **lectura de EEPROM**: el prototipo **se niega** a construirla (`test_lectura_eeprom_de_gestcomm_prohibida`) y solo comprueba que sabría decodificar una respuesta de esa forma (`test_forma_de_la_respuesta_del_numero_de_serie`). Sirve para cuadrar la captura de PP2000 (que sí la manda al arrancar), no para el producto.

---

## 10. Qué capturar para validar esta especificación

Captura con `usbmon` + Wireshark en el anfitrión (VM con la Lexia pasada por USB), con `DbgOut.txt` y el log de `GestComm` activos (`[CommBOARD] Trace=1`, fase 1 §7). Una captura por operación, cada una con su nota en `captures/`:

1. `lsusb -v -d 103a:` (sin software de Actia): PID, `bcdDevice`, número de interfaces, direcciones y tamaño de los dos endpoints, velocidad.
2. Conectar la Lexia con la VM arrancada y **sin abrir nada**: tráfico de enumeración.
3. Abrir Diagbox hasta la pantalla de vehículo, **rechazando cualquier actualización de firmware** (regla 8): `07`/`12`, *ping* `FF` cada segundo, `09` (n.º de serie), `FA`. Confirma §1, §3, §4 y §5.1 enteros (cabecera de respuesta, ACK de la interfaz, `'B'`, secuencia).
4. PP2000 → 307 → solo **identificación de la BSI**: `03`, `05`, `04` (dos bloques: 8012 + 2788), `7A 01` con `81 D0 F1 81 C3`, `7A 05`. Confirma el prefijo `01 08 LL 00 05` en K-line y el reparto de paquetes de un descriptor grande.
5. Lo mismo con una **centralita VAN** (pantalla AMF o cuadro): pasarela, *tester present* a 250 ms.
6. **Inyección** por K (`K10`): init descrita en el `P_` (no en bruto).
7. Desconectar el cable OBD a mitad de una petición: NAK/errores de la interfaz y códigos de §6.
8. Con un analizador en la línea K (o *sniffer* en la toma), en paralelo a 4–6: *wake-up*, checksum KWP, byte de longitud con formato `0x80`, periodo del *tester present*.
9. Más tarde: cargar el descriptor propio de [descriptores.md](descriptores.md) §6 desde la herramienta propia (o sustituyendo el blob en una copia de GPC en la VM) y comparar con 4.

---

## 11. Correcciones a fases anteriores

| Decía | Ahora | Evidencia |
|---|---|---|
| La interfaz recibe el *timeout* en la cabecera | **No**: la trama USB solo lleva `Code cal`, `Code Com`, longitud y bloque; el plazo lo aplica el PC | `VCU_BuildUsbFrame` (0x10003a43) |
| `_ChargeProtocolFile` usa 5000 ms | Con `Code cal 0x00` manda `SUPER.PC` (100 ms para 04/05/16) | `CDriver_GetSysCmdTimeout` (0x1000e5f0) |
| Respuesta de la interfaz `4F 4B 00 00 00` («OK») | Lo fabrica `CommCAL`; en bruto es `01 08 LL 00 05` | `CommCAL` 0x4188cc/0x418936; `DbgOut` L2820 |
| Origen del *timeout* de comandos de centralita: **HIPÓTESIS** 3.ª columna del `.PC` | Es la 3.ª columna × 55 ms | `COMMVEH` 0x4250c8 |
| `CUSBCommDriver_Init` manda 0x12 «en el tipo PassThru» | En todos **menos** la PassThru XS: `07` + 100 ms + `12` | `CUSBCommDriver_Init` (0x10029700), `FUN_1002aa70` |
| Leer la versión con `FA`–`FF` es seguro (**HIPÓTESIS**) | `FA` es lo que usa `majcom` para leer la versión; `FF` es el *ping* | `majcom.dll` 0x10004782; `ThreadPingVCI` |
| 2.º byte del paquete = parámetro sin identificar | Tipo de dispositivo por PID (9 = XS Evolution) | `VCU_DeviceTypeFromPid` |

## 12. Pendiente

- Todo lo marcado **HIPÓTESIS**, con las capturas de §10.
- Códigos de error de NAK de la interfaz (byte 3) y del estado de firmware ≠ 1.
- Formato exacto de las respuestas de `FF`, `FD`, `FE`, `01`.
- CAN: parcheo de IDs en `P_*.PRO` (descriptores.md §4) y prefijo de respuesta con varias tramas.
