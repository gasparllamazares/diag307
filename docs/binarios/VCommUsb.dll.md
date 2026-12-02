# `AWRoot/extra/Drivers/Vista_7_8_10_x86_x64/dp/x86/VCommUsb.dll` (nivel A)

- **Qué es:** driver UMDF 1.9 de Actia para la Lexia 3 y otras placas USB de Actia (PID F000–F008, FF08), encima de WinUSB. Corre en `WUDFHost.exe`. Implementa el **protocolo de enlace** PC ↔ interfaz: trama de 20 B, paquetes de ≤ 251 B con secuencia y checksum, ACK/NAK, sondeo y recepción del resultado. Versión `"VCommUSB UMDF Driver V1.00.00"`; PDB `e:\projets\vcommusb\vcommusb_v1.00.00_umdf\…`.
- **Gemelo x64:** `…/dp/AMD64/VCommUsb.dll` (el que está instalado en la VM, SHA-256 igual a `Windows/System32/drivers/UMDF/VCommUsb.dll`, fase 0). **Misma lógica, comprobado por constantes** (tabla abajo): se da por **cubierto** con la x86 como referencia.
- **Proyecto de Ghidra:** `re_work/ghidra/fase3-interfaz/` (programas `/x86/VCommUsb.dll` y `/x64/VCommUsb.dll`). Nombres aplicados con `tools/ghidra/Fase3IfRename.java` + `tools/ghidra/fase3_if_nombres.csv`.
- **Especificación resultante:** [docs/03-interfaz-lexia3/spec.md](../03-interfaz-lexia3/spec.md) §1–§6.
- **Interfaces:** exports `DllGetClassObject`, `Microsoft_WDF_UMDF_Version`; lo demás por COM (`IDriverEntry`, `IQueueCallbackDeviceIoControl`, `IPnpCallbackHardware`).

## Tipos

| Tipo | Disposición | Evidencia |
|---|---|---|
| Entrada de 0x22200C | `u8 codeCal; u8 codeCom; u8 bloque; u8 pad; u32 timeoutMs; u32 len; u8 datos[len]` | `VCU_IoctlSendCommand` (lee +8 = len); `VCU_BuildUsbFrame` (lee +0, +1, +2, +8) |
| Salida de 0x22200C | `u16 estadoEnlace; u16 estadoFirmware; u32 tamañoRespuesta` (8 B) | `VCU_IoctlSendCommand` (`*param_2 = 8`), `VCU_ExecuteCommand` |
| Trama USB | `[0] codeCal [1] codeCom [2..3] len u16 LE [4] bloque [5..19] 0 [20..] datos` | `VCU_BuildUsbFrame` |
| Paquete del PC | `[op][tipo][len+1][ctrl][carga ≤ 251][cks]` | `VCU_SendPackets` |
| Contexto de dispositivo | +0x10 dispositivo WDF; +0x18 destino USB; +0x1c interfaz; +0x20 tubería IN; +0x24 tubería OUT; +0x30/+0x34 plazos; +0x38 tipo de dispositivo | `VCU_SetupUsbPipes`, `VCU_Transaction` |

## Funciones del camino (x86)

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x10002472 | `VCU_OnPrepareHardware` | `HRESULT (IPnpCallbackHardware*)` | Nombre del dispositivo, prepara tuberías, consulta un dato del dispositivo (**HIPÓTESIS:** velocidad) | vtable 0x10001238 | `VCU_SetupUsbPipes` | trazas WPP 0xa–0xe |
| 0x10001da0 | `VCU_SetupUsbPipes` | `HRESULT (ctx*)` | Destino USB, descriptor de dispositivo (18 B) → tipo; interfaz 0; **exige 2 endpoints bulk** de ≥ 64 B; IN → +0x20, OUT → +0x24 | `VCU_OnPrepareHardware` | `VCU_DeviceTypeFromPid`, métodos WDF | `GetNumEndPoints != 2 → 0x8000FFFF`; `GetType == 2` |
| 0x10001cb5 | `VCU_DeviceTypeFromPid` | `HRESULT (ctx*, u16 pid)` | Tabla 0x100011d8: F000→5, F001→6, F002→7, F007→8, F008→9, FF08→9 → +0x38 | `VCU_SetupUsbPipes` | — | bytes en fichero +0x5d8 |
| 0x10001bb4 | `VCU_ConfigureDevice` | `void (ctx*)` | Crea la cola de IOCTL y la interfaz de dispositivo `{75A835F4-…}` con referencia `vcommusb%u` | `FUN_100019ad` (OnDeviceAdd) | `VCU_CreateIoQueue` | cadena `vcommusb%u` |
| 0x10002a5b | `VCU_CreateIoQueue` | `HRESULT (dev, obj**)` | Objeto de cola (0x1c B): +0x14 respuesta pendiente, +0x18 tamaño | `VCU_ConfigureDevice` | — | `operator_new(0x1c)` |
| 0x10002ab0 | `VCU_OnDeviceIoControl` | `void (queue*, req*, ioctl, inLen, outLen)` | Despacho 0x22200C / 0x222010 / 0x222014; otro → 0x80070001 | vtable 0x100012e4 | `VCU_IoctlSendCommand`, `VCU_IoctlGetResult` | comparaciones con 0x22200c, 0x222010, 0x222014 |
| 0x10002802 | `VCU_IoctlSendCommand` | `HRESULT (queue*, req*, u32 *outLen)` | Valida (≥ 12 B, ≥ 12+len, len < 0x1F4D; salida ≥ 4 B); libera la respuesta anterior; ejecuta | `VCU_OnDeviceIoControl` | `VCU_ExecuteCommand` | estados 0x39, 0x3A; `0x8007007A` |
| 0x100028f8 | `VCU_IoctlGetResult` | `HRESULT (queue*, req*, u32 *outLen)` | Copia min(pedido, guardado); libera si se pidió entera | `VCU_OnDeviceIoControl` | `memcpy` | — |
| 0x10003360 | `VCU_ExecuteCommand` | `bool (u8 tipo, hdr*, datos*, u16 out[4], u8 **resp, ctx*)` | Búfer de 0x1F60, trama, transacción; traduce errores (01→98, 02→99, 0B→9D, E7→97, E8→9A, E9→9B, FA→9C, FD→66); `out[1] = resp[0x0E]`, `out[2..3] = len(resp)` | `VCU_IoctlSendCommand` | `VCU_BuildUsbFrame`, `VCU_Transaction` | constantes de la tabla |
| 0x10003a43 | `VCU_BuildUsbFrame` | `void (hdr*, datos*, u32 *len, u8 *trama)` | Cabecera de 20 B; **no copia el *timeout*** | `VCU_ExecuteCommand` | `memcpy` | `param_4[4] = param_1[2]`; `*(u16*)(param_4+2) = *(u16*)(param_1+8)` |
| 0x100031e2 | `VCU_Transaction` | `bool (…, tipo, len, trama*, timeout, timeout, resp**, resp_len*, u8 *estado, ctx*)` | Plazo global; op 0x40 (trama), bucle op 0x41 hasta `'B'` con byte 3 = 0, op 0x43 y recepción | `VCU_ExecuteCommand` | `VCU_SendPackets`, `VCU_ReceiveData`, temporizadores | `FUN_10002c57(0x40…)`, `(0x41…)`, `(0x43…)`; `local_109 == 'B' && local_105 == 0` |
| 0x10002c57 | `VCU_SendPackets` | `bool (op, tipo, len, datos*, timeout, rx*, rxlen*, u8 *clase, u8 *estado, ctx*)` | Trocea en 251 B; arma `[op][tipo][len+1][ctrl]`; envía, lee respuesta, reenvía (≤ 3); secuencia +1 por confirmación | `VCU_Transaction` | `VCU_CountPackets`, `VCU_CtrlByte`, `VCU_WritePacket`, `VCU_ReadReply`, `VCU_ClassifyReply` | ensamblador 0x10002caf–0x10002e3d |
| 0x10002bef | `VCU_CountPackets` | `u32 (len, tipo, u32 *resto)` | `ceil(len/251)`, mín. 1, solo si tipo < 3 o 5–9 | `VCU_SendPackets` | — | `/ 0xfb`, `% 0xfb` |
| 0x10002c33 | `VCU_CtrlByte` | `u8 (i, n, seq)` | 0x80 primero, 0x40 último, `\| seq` | `VCU_SendPackets` | — | — |
| 0x10002ba0 | `VCU_WritePacket` | `bool (pkt*, bool cks, timeout, estado*, ctx*)` | Añade el checksum si se pide y escribe | `VCU_SendPackets`, `VCU_SendAck`, `VCU_SendNak` | `VCU_Checksum8`, `VCU_PipeWrite` | longitud en pkt+0x100 |
| 0x10003b16 | `VCU_Checksum8` | `u8 (u8*, n, bool complemento)` | Suma de 8 bits; `~` si se pide | `VCU_WritePacket`, `VCU_VerifyChecksum` | — | — |
| 0x10003b3e | `VCU_VerifyChecksum` | `bool (u8*, n, u8 cks)` | `suma + cks == 0xFF` | `VCU_ReadExact` | `VCU_Checksum8` | — |
| 0x10003761 | `VCU_ReadReply` | `bool (op, tipo, timeout, clase*, rx*, rxlen*, estado*, ctx*)` | Lee ≤ 64 B (mín. 3); clasifica 06/15/42/44; otro → E9/FA; fallo → FD | `VCU_SendPackets` | `VCU_PipeRead`, `VCU_Check*`, `VCU_IsKnownReplyByte` | — |
| 0x10003642 | `VCU_ClassifyReply` | `bool (clase, reintentos*, timeout, reenviar*, ok*, ctx*)` | ACK → ok; NAK → reintento; B/D → ok; E9/FA → espera el plazo y reintento; FD → reintento | `VCU_SendPackets` | `VCU_RetryCounter`, temporizadores | — |
| 0x10003610 | `VCU_RetryCounter` | `void (n*, reenviar*, ok*)` | `++n < 4` → reenviar | `VCU_ClassifyReply` | — | — |
| 0x100034a8 | `VCU_CheckAck` | `bool (tipo, op, …, estado*, …, rxlen*)` | ACK válido para op 0x40/0x45 y ≥ 3 B | `VCU_ReadReply` | — | `'@'`, `'E'` |
| 0x10003502 | `VCU_CheckNak` | ídem | NAK válido para op 40/41/43/45 y ≥ 4 B; estado = rx[3] | `VCU_ReadReply`, `VCU_ReadDataReply` | — | — |
| 0x10003568 | `VCU_CheckBusy` | ídem | `'B'` válido para op 0x41 y ≥ 4 B | `VCU_ReadReply` | — | `'A'` |
| 0x100035bc | `VCU_CheckData` | ídem | `'D'` válido para op 0x43 y ≥ 3 B | `VCU_ReadReply`, `VCU_ReadDataReply` | — | `'C'` |
| 0x100036f7 | `VCU_IsKnownReplyByte` | `bool (u8)` | 06, 15, 0x20–0x24, 0x40–0x44 | `VCU_ReadReply`, `VCU_ReadDataReply` | — | — |
| 0x10002fd9 | `VCU_ReceiveData` | `void (0x43, tipo, timeout, estado*, resp**, len*, rx*, rxlen*, ctx*)` | Bucle de paquetes `'D'` hasta el último; ACK por bueno; NAK y ≤ 3 reintentos por malo; ≤ 0x1F60 B | `VCU_Transaction` | `VCU_ReadDataReply`, `VCU_ReadDataPacket`, `VCU_SendAck`, `VCU_SendNak` | `operator_new(0x1f60)`, `local_110 < 3` |
| 0x10003839 | `VCU_ReadDataReply` | como `VCU_ReadReply` | Lee el siguiente paquete si no hay ya ≥ 3 B | `VCU_ReceiveData` | `VCU_PipeRead` | — |
| 0x100038d7 | `VCU_ReadDataPacket` | `void (clase, rx*, rxlen*, primero*, último*, seq, carga*, n*, timeout, estado*, ctx*)` | `'D'`: lee len+4 B, comprueba checksum y secuencia; carga = len-1 | `VCU_ReceiveData` | `VCU_ReadExact`, `VCU_ParseCtrlByte` | `uVar3 < 0xfd`; estado 2 si la secuencia no cuadra |
| 0x10003726 | `VCU_ParseCtrlByte` | `void (pkt*, seq*, primero*, último*)` | Bits 7/6/0–5 | `VCU_ReadDataPacket` | — | — |
| 0x10003bda | `VCU_ReadExact` | `bool (n, buf*, got*, estado*, timeout, rx*, rxlen*, ctx*)` | Lee de 64 en 64 hasta n; checksum malo → estado 1 | `VCU_ReadDataPacket` | `VCU_PipeRead`, `VCU_VerifyChecksum` | — |
| 0x10002eb4 | `VCU_SendAck` | `void (byte0, tipo, timeout, estado*, ctx*)` | `[06][byte0][tipo]`, 3 B, sin checksum | `VCU_ReceiveData` | `VCU_WritePacket` | ensamblador 0x10002ee9–0x10002ef6 |
| 0x10002f15 | `VCU_SendNak` | ídem | `[15][byte0][tipo][código]`, 4 B, sin checksum | `VCU_ReceiveData` | `VCU_WritePacket` | ensamblador 0x10002f30–0x10002f5c |
| 0x10003ab5 | `VCU_PipeWrite` | `bool (buf*, n, timeout, estado*, ctx*)` | Escritura síncrona; error → 0x35; corta → 0x96 | `VCU_WritePacket` | `VCU_WdfWriteSync` | `timeout * -10000` |
| 0x10003b61 | `VCU_PipeRead` | `bool (timeout, max, estado*, buf*, got*, mín, ctx*)` | Lectura síncrona; error → 0x37; < mín → 0x96 | `VCU_ReadReply`, `VCU_ReadDataReply`, `VCU_ReadExact` | `VCU_WdfReadSync` | — |
| 0x100020ed | `VCU_WdfWriteSync` | `HRESULT (ctx*, buf*, n, got*, timeout64)` | `FormatRequestForWrite` en la tubería +0x24 y `Send` síncrono | `VCU_PipeWrite` | WDF | — |
| 0x10002244 | `VCU_WdfReadSync` | ídem | `FormatRequestForRead` en la tubería +0x20 | `VCU_PipeRead` | WDF | — |
| 0x100039fb / 0x10003a18 / 0x10003a21 | `VCU_TimerStart` / `VCU_TimerStop` / `VCU_TimerExpired` | — | Plazos con `GetTickCount` | varias | — | — |

## Cobertura del x64 (por constantes)

| x64 | Equivale a | Constantes comprobadas (`objdump -d -M intel`) |
|---|---|---|
| 0x180002df0 `VCU64_OnDeviceIoControl` | 0x10002ab0 | `sub r9d,0x22200c` (0x180002e14) |
| 0x180002f24 `VCU64_IoctlSendCommand` | 0x10002802 | `cmp ecx,0x1f4c` (0x180002fef) |
| 0x180003260 `VCU64_SendPackets` | 0x10002c57 (+ 0x10002bef, 0x10002c33 en línea) | `imul eax,eax,0xfb`, `mov [rsp+0x82],0xfc`, `mov ecx,0x80`, `or al,0x40`, `and edx,0x3f`; bytes [rsp+0x80..0x83] = op, tipo, len, ctrl |
| 0x18000358c `VCU64_ReceiveData` | 0x10002fd9 (+ ACK/NAK en línea) | `mov ecx,0x1f60`, `cmp edx,0x1f60`, `[rsp+0x80]=0x15/0x6`, `cmp al,0x44`, `cmp al,0x3f` |
| 0x180003c58 `VCU64_ExecuteCommand` | 0x10003360 | `mov ebx,0x1f60`; traducción 0x66/0x9a/0x9b/0x9c (0x18000391e…) |
| tabla PID → tipo | 0x100011d8 | fichero +0x620, mismos 24 bytes que x86 +0x5d8 |

## Pendiente

- Direcciones y tamaño de los endpoints (`lsusb`), contenido de las respuestas cortas de la interfaz (bytes 1–2), significado de los códigos de NAK de la interfaz: captura (spec.md §10).
