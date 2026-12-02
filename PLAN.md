# Plan: ingeniería inversa de Diagbox/PP2000 y herramienta propia para el Peugeot 307

El porqué de cada decisión está en [GUIA.md](GUIA.md). El progreso se ve en `progress.html`, que se regenera con `python3 -I tools/progress.py`.

Estado: `[ ]` pendiente · `[~]` en curso · `[x]` hecho. Cada fase termina con sus entregables en `docs/`, una entrada en el registro del final, la regeneración de `progress.html` y un commit.

**Orden:** las fases 0 y 1 son solo de análisis estático. Las fases 2 y 3 necesitan la VM funcionando con la Lexia 3 y el coche, y pueden ir en paralelo. La fase 3 es la que desbloquea el producto.

---

## Fase 0: Inventario y triaje

Saber exactamente qué hay instalado sin arrancar la VM, y decidir qué merece análisis a fondo.

- [x] Extraer la partición C: de `HDD_9.91.vmdk` a una imagen dispersa (`tools/dump_disk.sh`)
- [x] Localizar las instalaciones: PP2000 = `APP/OUTILREP`, Lexia = `APP/LEXIA`, Diagbox = `AWRoot`, drivers en `APPLIC/DRIVER`, `AWRoot/drv`, `AWRoot/extra/Drivers`; trazas de Actia en `oud/traceActia`
- [x] Extraer esas carpetas a `re_work/fs/` (solo lectura), con los `.inf` de terceros y las colmenas del registro
- [x] `docs/00-inventario/binarios.csv`: una fila por binario (ruta, hash, tipo, componente…), generado con `tools/inventory.py`
- [x] Triaje: nivel A/B/C para cada binario, con el motivo en `notas` (`triage_*.csv` → `tools/merge_triage.py`): A 76 · B 246 · C 2.701
- [x] `docs/00-inventario/datos.md`: ficheros de datos agrupados por formato; formatos y menciones al 307 en `pp2000.md` y `diagbox.md`
- [x] Driver USB de Actia: UMDF `VCommUsb.dll` sobre WinUSB, VID 103A / PID F008 (`drivers-usb.md`, `registro.md`)
- [~] Repositorio git con `.gitignore` y primer commit (inicializado; falta el commit)

- [x] `docs/00-inventario/README.md`: mapa de componentes, hallazgos y por dónde empezar en cada fase

**Entregable:** `docs/00-inventario/README.md` con el mapa de componentes y por dónde empezar en cada fase.

## Fase 1: Arquitectura del software

La cadena completa desde que el usuario elige "307" hasta que un byte sale por el USB.

- [x] Cadena de arranque: lanzador de Diagbox → selección de vehículo → PP2000 → proceso que habla con la interfaz
- [x] Mecanismos entre componentes: COM, sockets, pipes, memoria compartida, ficheros, línea de comandos, registro de Windows
- [x] DLL o DLLs que hablan con la Lexia 3, con su API exportada
- [x] **¿PP2000 es un motor genérico que interpreta datos por centralita?** **Sí**: `WINCAD.EXE` interpreta los árboles `<arbdiag>` y llama a los CAL solo por nombre de función (`docs/01-arquitectura/motor.md`, `formato-arbdiag.md`).
- [x] Ficheros de configuración y qué controlan
- [x] Protecciones y licencias que afecten al análisis (solo documentarlas)
- [x] Revisar el triaje con lo aprendido: `GestProt.dll` y `CAL224.dll` suben a A; `FNCGPC.DLL` baja a B

**Entregable:** `docs/01-arquitectura/README.md` con diagramas de componentes y de secuencia, y una ficha `docs/binarios/<binario>.md` por cada binario A y B tocado.

## Fase 2: Mapa funcional de PP2000 para el 307 (matriz de paridad)

La lista completa de lo que hay que igualar. Sin ella no se puede afirmar que no falta nada.

- [x] **Identificar la variante del 307 del usuario**: **307 VAN** (bi-VAN/CAN; toma OBD a la izquierda del volante, tras una tapa junto a la BSI). Evidencia: frases 125554/125555 de `THESAUFR.DBZ`. Solo PP2000 (vehículo `307`); el modo experto de Diagbox pasa a nivel C
- [ ] Motor, año y caja (manual o AL4) del coche del usuario, de la ficha técnica o del VIN, para decidir qué inyección, BSI (224/413/871) y caja se estudian primero
- [x] Generar un primer `docs/paridad.csv` **desde los datos** con `tools/fase2_paridad.py`: 1.515 filas del 307 VAN y 1.264 del CAN; en git solo códigos, los textos van a `db/local/paridad_textos.csv` (`docs/02-mapa-funcional/README.md`)
- [ ] Laboratorio: la VM arranca en este Linux (VMware Player o VirtualBox) y la Lexia 3 se le pasa por USB
- [ ] Recorrer **todos** los menús de PP2000 con el 307 conectado, centralita por centralita. Capturas de pantalla en `docs/02-mapa-funcional/`.
- [~] `docs/paridad.csv`: una fila por función (identificación, lectura y borrado de averías por centralita, cada pantalla de parámetros, cada prueba de actuador, cada telecodificación, cada procedimiento). Falta contrastarla con el recorrido de los menús en la VM y resolver las dudas del README de la fase 2
- [ ] Contrastar con lo que dicen los datos (fase 5) y añadir lo que el menú no enseña en este coche, pero existe para otras versiones del 307
- [x] `docs/mejoras.md`: lo que el programa nuevo hará y PP2000 no (primera versión; se amplía)

**Entregable:** `docs/paridad.csv` completo, con la columna `encontrada` marcada.

## Fase 3: Interfaz Lexia 3 (PC ↔ interfaz por USB)

Hablar con la Lexia 3 sin el software de Actia. Desbloquea todo lo demás.

- [ ] Confirmar VID/PID y endpoints de la Lexia 3 del usuario (`lsusb -v -d 103a:`) y anotar su versión de firmware
- [ ] Descriptores USB: VID/PID, endpoints, tipos de transferencia
- [~] (análisis estático hecho en `docs/03-interfaz-lexia3/spec.md`; falta la captura) `VCommUsb.dll` (x86/x64) y `GestComm.dll` (nivel A): IOCTLs 0x22200C/0x222010/0x222014 → transferencias USB; trama de 12 + 20 bytes, paquetes de 251 bytes, checksum (ya esbozado en `drivers-usb.md`)
- [~] (gramática en `docs/03-interfaz-lexia3/descriptores.md`; falta probar un descriptor generado) Descriptores de protocolo `C_*.68k` / `P_*.68K` / `P_*.PRO` (texto en GPC `PROTOCOL`, **no son código 68000**) y `SUPER.PC`: semántica de cada campo con `GestProt.dll` (nivel A), para escribir descriptores propios (`docs/01-arquitectura/comunicacion.md`)
- [ ] Al capturar, activar en la VM la traza `DbgOut.txt` de PP2000 (`Stream32.ini`, `FileOutput=yes`) para cuadrar cada trama USB con la llamada que la origina
- [ ] Capturas USB de operaciones conocidas: en bruto en `captures/raw/` (fuera de git) y cada una con su nota en `captures/`
- [ ] `tools/decode_lexia3.py`: decodificador de capturas que cuadre con el código
- [~] Catálogo de comandos de la interfaz: versión, reset, K-line, CAN, tensión, LEDs, firmware (`spec.md`; los de firmware, EEPROM y número de serie, solo identificados y bloqueados)
- [~] `proto/lexia3_frames.py`: tramas y lista blanca de comandos, con 23 pruebas (sin E/S USB)
- [ ] `proto/lexia3.py` (pyusb) funcionando en Linux y en Windows 10/11 x64 con WinUSB, sobre `lexia3_frames.py`

**Entregable:** `docs/03-interfaz-lexia3/spec.md` + prototipo.

## Fase 4: Protocolos de diagnóstico del 307

- [ ] Buses y pines del OBD del 307 VAN (K-line, líneas VAN de diagnóstico, si las hay, y si el CAN llega a la toma), confirmados en el coche. **HIPÓTESIS:** en el VAN casi todo el diagnóstico va por K-line y la BSI hace de pasarela hacia las centralitas VAN; ver la apertura "BSI + 2180"
- [ ] K-line: KWP2000 (ISO 14230), init, direcciones, tiempos y variantes PSA
- [ ] CAN: ISO-TP, IDs por centralita, velocidad, KWP sobre CAN / UDS
- [ ] Sesiones, tester present, respuestas negativas
- [ ] Acceso de seguridad: qué centralitas y servicios lo piden, y dónde está el cálculo en el código
- [ ] Verificación independiente con sniffer en el OBD

**Entregable:** `docs/04-protocolos/` + `proto/kwp_kline.py` y `proto/isotp_can.py`.

## Fase 5: Centralitas, formatos de datos e intérprete

El corazón de la paridad: todo lo que PP2000 sabe de cada centralita del 307.

- [ ] Leer las bases Firebird con su esquema real (Firebird 2.5 embebido o en contenedor): `GPC_PP2000.FDB`, `DSD.FDB`, `PP2000V1.FDB`
- [ ] Lista de centralitas del 307 por versión y motor (primera versión: 95 tipos en `pp2000.md` §7)
- [x] DLL `CAL<n>.dll` del 307 (nivel B): patrón común de exports `_<FUNCIÓN><ID>` y qué hace cada familia de funciones (`docs/01-arquitectura/cal.md`)
- [x] CAL de las centralitas VAN/K-line: medir cuánta lógica llevan compilada. **Resultado:** las tramas son plantillas de GPC `COMMAND`; lo compilado es la decodificación, en tablas extraíbles (BSI 224: 2.090 parámetros, 603 averías, 43 fórmulas)
- [ ] `tools/extract_cal.py`: extractor de las tablas compiladas de los CAL VAN (LID, bit → avería, conversiones), con un juego de patrones por familia de biblioteca. Parte de `tools/fase1_cal_tables.py`. Estimación: 3–4 semanas para las ~45 centralitas VAN
- [ ] Formatos de datos: estructura, compresión y cifrado, documentados a partir del código que los lee (`docs/05-ecus-307/formatos.md`)
- [ ] Intérprete de procedimientos (si existe, según la fase 1): instrucciones, semántica y ejemplos
- [ ] `tools/extract_307.py`: convierte los datos del 307 a nuestro formato
- [ ] `db/schema.json` (en git) + `db/local/307/*.yaml` (generado, fuera de git), con procedencia en cada campo
- [ ] Una ficha por centralita en `docs/05-ecus-307/<ecu>.md`
- [ ] Marcar `documentada` en `docs/paridad.csv` y añadir lo que solo aparezca en los datos

**Entregable:** la base de datos del 307 completa y la matriz de paridad cruzada con ella.

## Fase 6: Prototipo de punta a punta (solo lectura)

- [ ] `proto/diag307.py`: detectar centralitas, identificación, averías y parámetros en vivo de todas las centralitas
- [ ] Comparación con PP2000 en el mismo coche y en la misma sesión (`docs/06-prototipo.md`)
- [ ] Marcar `prototipo` en la matriz de paridad

## Fase 7: Producto

- [ ] Workspace de Rust en `app/` (ver la arquitectura en CLAUDE.md)
- [ ] Transporte Lexia 3 con `nusb` + guía de instalación de WinUSB
- [ ] ISO-TP, KWP2000, UDS y variantes PSA (evaluar los crates `ecu_diagnostics` / `automotive_diag`)
- [ ] Carga de `db/` + intérprete de procedimientos propio
- [ ] Servicio: API REST (OpenAPI) + WebSocket para datos en vivo
- [ ] UI web con Tauri, instalador para Windows 10/11 x64
- [ ] Simulador de centralitas y tests con `captures/`
- [ ] CI: build de Windows x64, tests y lint
- [ ] Mejoras de `docs/mejoras.md`
- [ ] Marcar `producto` en la matriz de paridad

## Fase 8: Escritura: actuadores, borrado de averías, telecodificación y procedimientos

**Todas** las filas de la matriz de paridad que escriben o actúan, una a una y con confirmación (reglas en CLAUDE.md).

- [ ] Borrado de averías en todas las centralitas
- [ ] Todas las pruebas de actuadores
- [ ] Acceso de seguridad donde haga falta
- [ ] Telecodificación y configuración (leer → copia de seguridad → escribir → verificar)
- [ ] Procedimientos: aprendizajes, inicializaciones, codificación de inyectores, aditivo del FAP, purgas, etc.
- [ ] Marcar `verificada` en la matriz de paridad tras probar cada función en el coche

**Proyecto terminado** cuando todas las filas de `docs/paridad.csv` están en `verificada` o en `na` con motivo.

---

## Registro

| Fecha | Fase | Qué se hizo | Dónde |
|---|---|---|---|
| 2026-12-01 | 0 | Partición C: de la VM volcada a imagen dispersa fuera del home cifrado | `tools/dump_disk.sh` |
| 2026-12-01 | — | Plan, guía del método, prompts y panel de progreso | `PLAN.md`, `GUIA.md`, `PROMPTS.md`, `tools/progress.py` |
| 2026-12-01 | 0 | Programas de la VM extraídos (132.735 ficheros, 6,5 GB) e inventario inicial: 3.001 binarios PE | `re_work/fs/`, `docs/00-inventario/` |
| 2026-12-01 | 0 | Análisis en paralelo (drivers/USB, PP2000, Diagbox, registro) y triaje de los 3.023 binarios: A 76 · B 246 · C 2.701 | `docs/00-inventario/README.md` |
| 2026-12-01 | 2 | El coche del usuario es un **307 VAN** (toma OBD junto a la BSI). PP2000 solo usa `GestComm.dll` de Diagbox, así que el modo experto (solo 307 CAN) pasa a C: A 10 · B 113 · C 2.900 | `docs/00-inventario/triage_variante_van.csv` |
| 2026-12-02 | 1 | Arquitectura de PP2000 (3 análisis en paralelo): WINCAD es un intérprete genérico; la Lexia hace el enlace con descriptores de texto que pueden ser propios; los CAL VAN llevan la decodificación en tablas extraíbles. Triaje: A 11 · B 112 · C 2.900 | `docs/01-arquitectura/README.md` |
| 2026-12-02 | 2 | Matriz de paridad generada desde los datos: 1.515 funciones del 307 VAN (62 fuera de alcance) y 1.264 del CAN | `docs/02-mapa-funcional/README.md` |
| 2026-12-02 | 3 | Especificación estática de la Lexia 3: enlace USB, comandos de sistema y gramática de los descriptores (se pueden generar propios); `proto/lexia3_frames.py` con lista blanca | `docs/03-interfaz-lexia3/spec.md` |
