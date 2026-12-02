# Fase 0: resumen del inventario

Resultado de cuatro análisis en paralelo, todos estáticos (no se ejecutó nada de la VM). Detalle y evidencias en cada documento:

| Documento | Área |
|---|---|
| [drivers-usb.md](drivers-usb.md) | Driver de la Lexia 3, capa USB, firmware, herramientas de Actia |
| [pp2000.md](pp2000.md) | PP2000 (`APP/OUTILREP`), Lexia (`APP/LEXIA`), formatos de datos, centralitas del 307 |
| [diagbox.md](diagbox.md) | Diagbox (`AWRoot`), cadena de arranque, `dtrd/comm` y `dtrd/tree`, `APP/ddc` |
| [registro.md](registro.md) | Registro de Windows: driver, servicios, PATH, COM ([com.csv](com.csv)) |
| [binarios.csv](binarios.csv) | Los 3.023 binarios con su nivel de triaje (A 10 · B 113 · C 2.900, ya ajustado al 307 VAN del usuario) |
| [datos.md](datos.md) | Ficheros de datos agrupados por formato |

---

## Mapa de componentes

```mermaid
flowchart TD
  LNK["Diagbox 9.91.lnk"] --> LCT["AWRoot/bin/launcher/LctPOLUX.exe<br/>(lee ap.ini, arranca servicios)"]
  LCT --> AWF["AWRoot/bin/fi/AWFInterpreter_vc80.exe<br/>(intérprete de árboles .s; GUI HTML en Firefox 52)"]
  AWF -->|"307 CAN, modo experto<br/>(no aplica al 307 VAN del usuario)"| MCC["MCComm.exe + CommVEH32.dll + DLL_PGP.dll<br/>dtrd/comm/CalNNN.dll + GPC.FDB / DSD.FDB"]
  AWF -->|"PortailPSA: CreateProcessW<br/>(307 VAN y 307 CAN)"| WINCAD["APP/OUTILREP/EXE/WINCAD.EXE (PP2000)<br/>árboles menu/*.S + GPC_PP2000.FDB / DSD.FDB / PP2000V1.FDB"]
  WINCAD --> CV["CommVeh.dll"] --> CCAL["CommCAL.dll"] --> CAL["EXE/COM/CAL&lt;n&gt;.dll<br/>(una DLL por tipo de centralita)"]
  CCAL --> GC["AWRoot/drv/GestComm.dll<br/>(17 exports: OpenCommSession, SendCommand, GetResult…)"]
  MCC --> GC
  GC -->|"DeviceIoControl 0x22200C / 0x222010"| VC["VCommUsb.dll (driver UMDF de Actia)"]
  VC --> WU["WinUSB"] --> LX["Lexia 3 · USB VID 103A / PID F008"]
```

---

## Hallazgos clave

### 1. La interfaz: la Lexia 3 ya funciona sobre WinUSB

- **USB:** VID `0x103A` (Actia), PID `0xF008` ("USB Com Board Evolution").
  - **HIPÓTESIS:** este PID podría ser el de la Lexia de quien preparó la VM. Hay que confirmarlo con la del usuario: `lsusb -v -d 103a:`.
- **Driver:** UMDF de Actia (`VCommUsb.dll`, 31 KB) encima de **WinUSB**. No hay driver de kernel propio.
  - Consecuencia: el producto puede hablar con la interfaz desde modo usuario (`nusb`/libusb) en Windows 10/11 y en Linux. El mayor riesgo técnico del proyecto se reduce mucho.
- **Única DLL que abre el dispositivo:** `AWRoot/drv/GestComm.dll`.
  - IOCTL: `0x22200C` envía, `0x222010` lee el resultado, `0x222014` devuelve la versión.
  - PP2000 usa 17 de sus exports.
- **Protocolo de enlace** (reconstruido con Ghidra a partir de `VCommUsb.dll`; **HIPÓTESIS** hasta tener una captura):
  - Comando de 12 bytes (canal, comando, bloque, timeout, longitud) dentro de una trama USB con cabecera de 20 bytes.
  - Troceo en paquetes de 251 bytes con secuencia de 6 bits.
  - Checksum en complemento a uno.
  - Respuestas ACK `0x06` / NAK `0x15`.
- **La interfaz se programa en tiempo de ejecución:** `ChargeProtocolFile` le carga descriptores de protocolo `C_*.68k` / `P_*.68K`. **Corrección de la fase 1:** no son código 68000, sino texto ([../01-arquitectura/comunicacion.md](../01-arquitectura/comunicacion.md)). Los comandos de sistema están en `AWRoot/dtrd/comm/data/SUPER.PC`.
- **Firmware:** el de la VM es 4.4.0 (`dtrd/firmware/appli.com`). La última Lexia leída tenía la 4.3.7, así que Diagbox o "PSA Interface Checker" (`MajAppCom.exe`) pueden proponer actualizar. **No aceptar** (regla 8).

### 2. PP2000: motor genérico + datos + una DLL por tipo de centralita

- **Programa:** `APP/OUTILREP/EXE/WINCAD.EXE` (Borland C++Builder, versión 800.25). Diagbox lo lanza con `shtLangue=…, shtNoVehicule=…, ppsVehArchi=…, shtNoVin=…, ppsMot=…`.
- **Procedimientos como datos:** 11.717 árboles `<arbdiag>` en `menu/`. Usan las etiquetas `<lecturedef>`, `<mpm>` (medidas), `<testactionneur>`, `<telecodagemanuel>`, `<apprentissage>` y `<operationspecifique>`.
- **Catálogo en Firebird:**
  - `GPC_PP2000.FDB`: centralitas, IDs, 51.000 averías y 72.000 parámetros.
  - `DSD.FDB`: servicios, tramas y conversiones, al estilo ODX.
  - `PP2000V1.FDB`: vehículo → centralita → menú.
- **Textos:** `Dico/THESAUFR.DBZ`, con 154.226 frases. Formato resuelto: lector en `tools/pp2000_dbz.py`.
- **Una DLL por tipo de centralita:** 726 `EXE/COM/CAL<n>.dll`, que exportan `_<FUNCIÓN><ID>` y a las que llama el menú. Para la paridad hay que entender también estas DLL (nivel B), no solo convertir los datos.
- **Cifrados:** `Dicortep/*.COD` y `MDTEP/*.s` tienen clave fija. Probablemente los descifra `Decode32.DLL`.

### 3. Diagbox y el 307

> **El coche del usuario es un 307 VAN.** La toma OBD está a la izquierda del volante, tras una tapa junto a la BSI. PP2000 lo define así (`THESAUFR.DBZ`, frase 125554): «"307 VAN" désigne les véhicules à architecture électronique bi-VAN/CAN (prise de diagnostic côté conducteur)». La frase 125555 define el 307 CAN (toma delante de la palanca).
>
> Consecuencia: la única fuente es PP2000, y de Diagbox solo interesa `GestComm.dll`. PP2000 la carga por una ruta configurable (`Gestcomm_Path` en `OUTILREP/EXE/CommCAL.dll`) y no importa ninguna otra DLL de Diagbox. El modo experto (MCC, `CommVEH32`, `DLL_PGP`, las `CalNNN.dll` del T6) pasa a nivel C con la nota «reactivar si hay un 307 CAN que verificar» ([triage_variante_van.csv](triage_variante_van.csv)). El 307 CAN sigue cubierto por la rama `T5_CAN` de PP2000.

- **Variantes del 307:**
  - **307 VAN** (vehículo «307», toma OBD del lado del conductor): **solo PP2000**.
  - **307 CAN** («T5_CAN» / arquitectura T6, toma OBD delante de la palanca de cambios): **PP2000 y también Diagbox en modo experto**. Diagbox tiene 49 `CalNNN.dll` del T6 en `dtrd/comm` más los árboles de `dtrd/tree/Vehicle/T6` (900 ficheros).
- **PP2000 contempla 95 tipos de centralita de diagnóstico para el 307:** BSI (224, 413 y 871 en VAN; 758 en CAN), unas 15 inyecciones (EDC15C2, EDC16C3, SID801/803, ME744/745/749, MM6LP…), AL4/AM6, ABS/ESP, airbag, cuadro, pantalla, climatización, FAP, etc. Tabla completa en [pp2000.md §7](pp2000.md).
- **Trazas:** no hay trazas útiles con comunicación real con un coche. Las de Actia (`traceTool`, `PartialTrace`) están cifradas con AES-256-CBC; la clave probablemente está en `AWTraceMngr_vc80.dll` o `DataCrypt_vc80.dll`.
- **Fuera de alcance** (regla 7): `vin2pin.dll` y las funciones de llaves de la BSI.

### 4. El registro de Windows apenas interviene

No hay COM, ODBC ni BDE en la cadena. Los componentes se comunican con `.ini`, exports de DLL, ficheros (`CommonInfo.ini`) y sockets locales:

- `MCComm`, `AWRSrv`, `AWRCmd` y `AWFInterpreter` tienen reglas de cortafuegos.
- Firebird corre como servicio local.
- El PATH incluye `AWRoot\bin\common`, `AWRoot\bin\lib` y `APP\DDC\bin`.

---

## Por dónde empezar en cada fase

| Fase | Ficheros clave (nivel A salvo indicación) | Por qué |
|---|---|---|
| 1 Arquitectura | `WINCAD.EXE`, `COMMVEH.DLL`, `CommCAL.dll`, `FNCCOM`/`FNCGPC`/`FNCMPM`, `GestComm.dll` | El intérprete de árboles, la carga de los CAL y la frontera con la interfaz |
| 2 Mapa funcional | `menu/*.S` del 307 VAN (`307`) y después del 307 CAN (`T5_CAN`), tablas `FAULT`/`PARAM` de `GPC_PP2000.FDB` | La matriz de paridad se puede **generar desde los datos** y luego verificarse en los menús |
| 3 Lexia 3 | `VCommUsb.dll` (x86 y x64), `GestComm.dll`, `SUPER.PC`, `P_*.68K`, `vci1417.exe` | Protocolo de enlace completo, comandos de la interfaz y módulos de protocolo |
| 4 Protocolos | `CommCAL.dll` + `DSD.FDB`, `KWP2000.cpp` dentro de los CAL, apertura "BSI + 2180" en VAN | Cómo se habla con cada centralita |
| 5 Datos | `GPC_PP2000.FDB`, `DSD.FDB`, `PP2000V1.FDB`, CAL de la BSI VAN (224, 413 u 871, según el coche), CAL de la inyección del coche | Todo el conocimiento de las centralitas |

---

## Decisiones y preguntas abiertas

1. ~~**Variante del 307 del usuario: VAN o CAN.**~~ **Resuelta: 307 VAN** (ver §3). Falta saber motor, año y caja para elegir qué inyección, BSI y caja se estudian primero.
2. **PID real de la Lexia 3 del usuario:** `lsusb -v -d 103a:` con la interfaz conectada al PC.
3. **Firmware de la Lexia del usuario:** anotarlo antes de abrir Diagbox. Rechazar actualizaciones.
4. ~~**Módulos de protocolo `P_*.68K`.**~~ **Resuelta en la fase 1:** son descriptores de texto, y la Lexia hace el enlace a partir de ellos. El producto escribirá descriptores propios desde la especificación, que se completa en la fase 3 con `GestProt.dll`.
5. **Abrir las bases Firebird de verdad:** los agentes de la fase 0 usaron lectores heurísticos. En la fase 1 ya hay un lector tipado con blobs (`tools/fase1_com_fdb.py`). Falta comprobarlo contra Firebird 2.5, embebido o en contenedor, en la fase 5.
