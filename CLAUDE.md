# Proyecto: diagnóstico PSA moderno (Peugeot 307 + Lexia 3)

## Objetivo

Construir una herramienta de diagnóstico propia para el **Peugeot 307** (2001–2008, incluidos SW y CC) que:

- use la interfaz **Lexia 3** (Actia XS Evolution, original o clon) por USB;
- funcione como binario nativo en **Windows 10/11 x64**, sin VM ni drivers antiguos de Actia;
- exponga una **API** (REST + WebSocket para datos en vivo) y una UI moderna;
- sea **modular y escalable**: transportes, protocolos y definiciones de centralitas son piezas separadas;
- tenga **paridad completa con PP2000/Diagbox para el 307**: todas las centralitas, todas las averías, todos los parámetros, todos los actuadores, todas las telecodificaciones y todos los procedimientos. Además, mejoras que PP2000 no tiene.

Para llegar ahí se hace ingeniería inversa de **Diagbox 9.91** y de **PP2000**, solo en lo que el 307 necesita. El método, el triaje y el porqué de cada decisión están en `GUIA.md`; las fases, en `PLAN.md`.

## Entorno

| Qué | Dónde |
|---|---|
| VM original (Windows 7 x64, 2 GB de RAM, USB 2.0 + Diagbox 9.91 REV04 + PP2000 + drivers Actia) | `Diagbox_9.091/HDD_9.91.vmdk` y `Diagbox_9.091/*.vmx` |
| Imagen de la partición C: de la VM (NTFS dispersa, ~15 GB; **fuera del home**, que es eCryptfs y no admite archivos dispersos) | `/var/tmp/can-re/disk_C.ntfs`; se recrea con `tools/dump_disk.sh` |
| Ficheros extraídos de la VM (**solo lectura, nunca ejecutar en el host**) | `re_work/fs/` |
| Proyectos de Ghidra | `re_work/ghidra/` |
| Ghidra 12.2 (JDK 25 propio) | `~/.local/opt/ghidra_12.2_PUBLIC` |
| REA (MCP `rea` + skill `reverse-engineer-anything`) | registrado en Claude Code; proveedor nativo: Ghidra |

Para sacar más ficheros de la imagen sin montarla:
`7z x /var/tmp/can-re/disk_C.ntfs -ore_work/fs '<ruta dentro de la imagen>'` o `ntfscat /var/tmp/can-re/disk_C.ntfs '<ruta>'`. Si la imagen no existe (p. ej. tras reiniciar), `tools/dump_disk.sh`. **Nunca crear imágenes de disco dentro de `/home/user`**: ocupan su tamaño completo y llenan el disco.

## Mapa rápido (fase 0; detalle en `docs/00-inventario/README.md`)

- **PP2000** = `APP/OUTILREP/EXE/WINCAD.EXE`. Interpreta los árboles `menu/*.S` con datos de Firebird (`GPC_PP2000.FDB`, `DSD.FDB`, `PP2000V1.FDB`) y textos de `Dico/THESAUFR.DBZ`. Llama a una DLL por tipo de centralita (`EXE/COM/CAL<n>.dll`, exports `_<FUNCIÓN><ID>`).
- **Cadena de comunicación:** `WINCAD` → `CommVeh.dll` → `CommCAL.dll` → `AWRoot/drv/GestComm.dll` → IOCTL → `VCommUsb.dll` (UMDF) → **WinUSB** → Lexia 3 (USB VID `103A`, PID `F008` en la VM).
- **Diagbox** (`AWRoot`): lanza PP2000 con `CreateProcessW` desde `PortailPSA`. Para el 307 CAN (arquitectura T6) tiene además su propio modo experto: `dtrd/comm/CalNNN.dll` + `GPC.FDB`, y árboles `dtrd/tree/Vehicle/T6`.
- **307 VAN** = solo PP2000 (vehículo «307»). **307 CAN** = PP2000 («T5_CAN») y Diagbox experto.
- **El coche del usuario es un 307 VAN** (bi-VAN/CAN; toma OBD a la izquierda del volante, junto a la BSI). Prioridad: rama `307` de PP2000; la rama `T5_CAN` va después. El modo experto de Diagbox está en nivel C; de Diagbox solo se usa `GestComm.dll`.
- **Fase 1** (detalle en `docs/01-arquitectura/README.md`):
  - `WINCAD` es un **intérprete genérico** de árboles (formato en `formato-arbdiag.md`) y llama a los CAL solo por nombre de función.
  - **La Lexia hace el enlace** (init, KWP2000, tiempos, *tester present*, pasarela BSI) a partir de descriptores de texto `C_*.68k`/`P_*.68K` guardados en GPC `PROTOCOL`. No son código 68000, y el producto puede escribir los suyos.
  - Los CAL VAN llevan la **decodificación en tablas extraíbles** (LID, bit → avería, fórmulas). Las tramas son plantillas de GPC `COMMAND`.
- **Fase 2:** `docs/paridad.csv` lo genera `tools/fase2_paridad.py`. Se vuelve a ejecutar en vez de editar a mano las columnas de identidad; conserva las etapas y las notas. Textos legibles en `db/local/paridad_textos.csv`.
- **Fase 3:** especificación de la Lexia en `docs/03-interfaz-lexia3/`. Toda trama hacia la Lexia pasa por `proto/lexia3_frames.py`, que bloquea firmware, EEPROM y número de serie.
- Las herramientas de lectura ya escritas están en `tools/` (`pp2000_*.py`, `diagbox_*.py`, `drivers_usb_pe.py`, `registry_dump.py`): reutilizarlas antes de escribir otras.

## Estructura

```
docs/00-inventario/     binarios.csv (seguimiento de cada binario), datos.md, README.md
docs/01-arquitectura/   cadena Diagbox → PP2000 → DLLs → driver, con diagramas
docs/02-mapa-funcional/ capturas de pantalla de los menús de PP2000
docs/03-interfaz-lexia3/ protocolo USB PC ↔ Lexia 3
docs/04-protocolos/     K-line/KWP2000, CAN/ISO-TP, PSA, UDS, seed/key
docs/05-ecus-307/       formatos.md + una ficha por centralita
docs/binarios/          un .md por binario de nivel A o B
docs/paridad.csv        matriz de paridad: una fila por función de PP2000 para el 307
docs/mejoras.md         lo que el programa nuevo hará y PP2000 no
captures/               una nota .md por captura; raw/ = capturas en bruto (fuera de git: llevan el VIN)
db/                     schema.json; local/ = datos del 307 convertidos desde las bases de PSA (fuera de git; los genera tools/extract_307.py)
tools/                  scripts de análisis y tools/progress.py (panel de progreso)
proto/                  prototipos en Python
app/                    producto (Rust)
progress.html           panel de progreso generado (no editar a mano)
```

En git entra todo lo de arriba más `CLAUDE.md`, `PLAN.md`, `GUIA.md` y `PROMPTS.md`. Fuera de git: `Diagbox_9.091/`, `re_work/`, el `.rar`, `db/local/` y `captures/raw/`.

## Reglas

1. **Evidencia.** Toda afirmación técnica en `docs/` cita su evidencia: binario + función/dirección, fichero + offset, o captura + número de trama. Lo no verificado se marca como **HIPÓTESIS**.
2. **Triaje antes de profundizar** (GUIA.md §2). Nivel A: cada función del camino documentada en `docs/binarios/` y renombrada en Ghidra. Nivel B: API y comportamiento. Nivel C: una fila en `binarios.csv`. No analizar a fondo nada que no esté en el camino de una función de la matriz de paridad.
3. **Seguimiento siempre al día.** Al avanzar, actualizar `estado` y los contadores de funciones en `binarios.csv`, las columnas de etapa en `paridad.csv`, las casillas y el registro de `PLAN.md`. Los agentes no tocan `binarios.csv`: escriben `docs/<fase>/seguimiento_*.csv` y se vuelca con `python3 -I tools/merge_seguimiento.py` (si se vuelve a ejecutar `merge_triage.py`, ejecutar después `merge_seguimiento.py`, que tiene la última palabra). Después, ejecutar `python3 -I tools/progress.py`. Los formatos de los CSV están en la cabecera de ese script.
4. **Datos no confiables.** Los ficheros de la VM se analizan de forma estática (REA, Ghidra, ILSpy) o dentro de la VM. Nunca se ejecutan en el host. Los scripts de análisis viven en `tools/` y se ejecutan con `python3 -I`.
5. **Reimplementar, no copiar.** El código nuevo se escribe a partir de las especificaciones de `docs/`, no traduciendo pseudocódigo. `app/` y `db/` no incluyen binarios, DLLs ni bases de datos de PSA o Actia. Los datos de centralitas convertidos desde PSA van a `db/local/` (fuera de git) y se generan desde la instalación local del usuario.
6. **Seguridad del vehículo.** Por defecto, solo lectura. Todo lo que escribe o actúa exige confirmación explícita del usuario en ese momento, con copia de seguridad previa del valor actual, motor parado salvo que el procedimiento diga otra cosa y batería con cargador: borrado de averías, actuadores, escrituras/telecodificación, rutinas, procedimientos, reset, acceso de seguridad y descargas.
7. **Fuera de alcance:** escribir o aprender en el inmovilizador/antiarranque, programar llaves, modificar el odómetro y flashear calibraciones. Las lecturas de estado (p. ej. si el antiarranque reconoce la llave, o el valor del odómetro) sí entran, porque solo leen.
8. **Firmware de la Lexia 3.** No forzar actualizaciones de firmware desde Diagbox: en clones hay riesgo conocido de dejarlas inservibles. Si ocurre, se captura y se documenta.
9. **Verdad de campo.** Una especificación no está terminada hasta que un prototipo la reproduce contra el coche o contra una captura y el resultado coincide con PP2000.
10. **Git.** Un commit por hallazgo o paso cerrado, con un mensaje que diga qué se averiguó. Nunca se añaden ficheros de `re_work/` ni de la VM. **El repositorio es público** (GitHub): antes de cada commit, revisar que no entren ficheros ni volcados en bloque de PSA/Actia (las citas cortas como evidencia sí), claves ni datos personales (VIN, números de serie, nombres de equipo, emails).

## Arquitectura del producto

- **Núcleo en Rust**, por capas: `transport-lexia3` (USB en modo usuario con WinUSB/libusb vía `nusb`, sin el driver de Actia) → `isotp` / `kline` → `kwp2000` / `uds` / variantes PSA → `ecu-db` (carga `db/`) + intérprete de procedimientos → `service` (API REST/OpenAPI + WebSocket) → `ui` (web, empaquetada con Tauri como `.exe`).
- **Transportes intercambiables** detrás de un trait, para añadir ELM327, J2534 o SocketCAN.
- **Simulador de centralitas y reproducción de capturas** para probar sin coche.
- Prototipos rápidos en Python antes de pasar a Rust.
