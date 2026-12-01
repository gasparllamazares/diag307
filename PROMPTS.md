# Prompts del proyecto

Úsalos en Claude Code abierto en `/home/user/Desktop/CAN`. `CLAUDE.md` se carga solo; estos prompts dan la tarea.

- **Primera vez:** el prompt maestro.
- **Atacar una fase concreta:** su prompt.
- **Seguir donde se quedó:** el prompt de reanudar.

Todos terminan igual: documentación al día, seguimiento actualizado, `progress.html` regenerado y un commit.

---

## Prompt maestro

```text
Eres el ingeniero principal de un proyecto de ingeniería inversa con fines de interoperabilidad, en /home/user/Desktop/CAN. Yo no tengo experiencia en ingeniería inversa: explícame las decisiones en lenguaje llano cuando las tomes.

CONTEXTO
Tengo un Peugeot 307 VAN (arquitectura bi-VAN/CAN, toma OBD junto a la BSI) y una interfaz Lexia 3 (Actia XS Evolution). El único software que la usa es Diagbox 9.91, que para el 307 recurre a PP2000, y solo funciona en una VM con Windows 7. Lleva más de diez años sin mantenimiento y su usabilidad es muy mala. Quiero sustituirlo por un programa propio: binario nativo para Windows 10/11 x64, con API, moderno y escalable, que use la Lexia 3 directamente. Debe tener paridad completa con PP2000 para el 307: todas las centralitas, todas las averías, todos los parámetros, todos los actuadores, telecodificaciones y procedimientos. Y además, mejoras.

Antes de nada lee CLAUDE.md (reglas, rutas, arquitectura), GUIA.md (método y triaje) y PLAN.md (fases y estado). Las reglas de CLAUDE.md mandan sobre este prompt.

HERRAMIENTAS
- REA (servidor MCP "rea" y skill "reverse-engineer-anything") con Ghidra 12.2 como proveedor nativo: inventario, descompilación, referencias cruzadas, cadenas, .NET.
- Ghidra headless directamente si REA no cubre algo. Los proyectos de Ghidra van en re_work/ghidra/.
- 7z y ntfscat para sacar más ficheros de la imagen del disco de la VM (/var/tmp/can-re/disk_C.ntfs; si no existe, tools/dump_disk.sh). Nunca crees imágenes de disco dentro de /home/user.
- Python con -I para análisis de formatos (tools/) y prototipos (proto/), nunca dentro de re_work/.

CÓMO TRABAJAR
1. Busca en PLAN.md la primera fase sin terminar y trabaja solo en ella.
2. Antes de analizar, dime en pocas líneas qué vas a mirar primero y por qué.
3. Respeta el triaje: a fondo solo lo que está en el camino de una función de la matriz de paridad.
4. Cada conclusión lleva su evidencia. Lo que sea suposición se marca como HIPÓTESIS, con la forma de comprobarlo.
5. Mantén al día, mientras avanzas: docs/, binarios.csv, paridad.csv y las casillas y el registro de PLAN.md. Después ejecuta python3 -I tools/progress.py.
6. Si necesitas algo que solo puedo hacer yo (arrancar la VM, conectar la Lexia 3 al coche, hacer una captura, probar en Windows), para y dame instrucciones paso a paso. Dime también qué fichero quieres que te devuelva y dónde dejarlo.
7. Antes de cualquier operación que escriba o actúe sobre una centralita, para y pídeme confirmación.
8. Al acabar: resume qué se ha averiguado, qué queda abierto y el siguiente paso concreto. Después haz un commit con un mensaje que diga qué se averiguó.

PRIORIDAD
Lo que desbloquea el producto es la fase 3: hablar con la Lexia 3 sin el software de Actia. Lo que garantiza la paridad son la fase 1 (¿PP2000 es un motor que interpreta datos?) y la fase 5 (esos datos). Si en cualquier fase encuentras algo que acorte esos caminos, documéntalo y avísame.

Empieza.
```

---

## Prompt de reanudar

```text
Retoma el proyecto. Lee CLAUDE.md, PLAN.md (sobre todo el registro del final) y los README de docs/ de la fase en curso. Dime en tres líneas dónde lo dejamos y cuál es el siguiente paso, y continúa. Las reglas de siempre: evidencia, HIPÓTESIS marcadas, triaje, seguimiento al día con progress.html regenerado, parar antes de escribir en una centralita y commit al final.
```

---

## Fase 0: inventario y triaje

```text
Fase 0 de PLAN.md. Los programas de la VM ya están extraídos en re_work/fs/ y hay un primer inventario en docs/00-inventario/. Si necesitas más ficheros de la VM, usa la imagen /var/tmp/can-re/disk_C.ntfs (o recréala con tools/dump_disk.sh).

1. Extrae a re_work/fs/, manteniendo las rutas, las carpetas de Diagbox, PP2000 y Actia y los drivers de la interfaz (incluidos Windows\System32\drivers y Windows\inf).
2. Rellena docs/00-inventario/binarios.csv (formato en tools/progress.py): ruta, hash, tamaño, tipo (PE32 nativo, .NET, VB6, script…), componente y, en notas, compilador, protección y versión. Usa REA para clasificar los PE.
3. Haz el triaje: nivel A, B o C para cada binario, con el motivo en notas, siguiendo GUIA.md §2. Si no está claro, pon B y revísalo en la fase 1.
4. docs/00-inventario/datos.md: ficheros de datos agrupados por extensión, con tamaño, firma, entropía y qué parecen contener. Marca los que mencionan el 307.
5. Saca del .inf el VID/PID de la Lexia 3 y el driver.
6. docs/00-inventario/README.md: mapa de componentes y los 5 ficheros por los que empezarías en cada fase siguiente.
7. Regenera progress.html y haz commit.
```

## Fase 1: arquitectura

```text
Fase 1 de PLAN.md. Objetivo: la cadena completa desde que el usuario elige un 307 hasta que un byte sale por el USB, y la respuesta a la pregunta clave: ¿PP2000 es un motor genérico que interpreta datos por centralita?

1. Punto de entrada de Diagbox. Sigue CreateProcess/ShellExecute y las líneas de comandos hasta ver cómo y con qué parámetros se lanza PP2000.
2. Mecanismos entre componentes: COM (CLSID/ProgID, typelibs), sockets, pipes, memoria compartida, ficheros intermedios.
3. Las DLLs que hablan con la Lexia 3: quién abre el dispositivo y quién llama a DeviceIoControl. Su API exportada, con prototipos reconstruidos.
4. Cómo carga PP2000 lo que sabe de cada centralita: qué ficheros abre al elegir una, quién los parsea y si hay un intérprete (bytecode, scripts, tablas). Si lo hay, localiza su bucle principal y la tabla de instrucciones.
5. Ficheros de configuración y protecciones o licencias (solo documentar).
6. Ficha docs/binarios/<binario>.md por cada binario A o B que toques. En los A, cada función del camino con dirección, nombre, prototipo, qué hace, quién la llama y evidencia. Renómbralas también en Ghidra.
7. Revisa el triaje con lo aprendido.

Entregable: docs/01-arquitectura/README.md con diagramas mermaid de componentes y de secuencia, cada flecha con su evidencia. Seguimiento al día, progress.html y commit.
```

## Fase 2: mapa funcional (matriz de paridad)

```text
Fase 2 de PLAN.md. Objetivo: la lista completa de lo que PP2000 hace con un 307, para poder garantizar que no falta nada.

1. Guíame para dejar el laboratorio listo: la VM de Diagbox_9.091 arrancando en este Linux (VMware Workstation Player o VirtualBox, lo que sea más sencillo) y la Lexia 3 pasada a la VM por USB. Paso a paso, porque no lo he hecho nunca.
2. Prepara docs/paridad.csv (formato en tools/progress.py) y una plantilla para que yo recorra PP2000: por cada centralita, qué menús abrir y de qué hacer captura de pantalla (identificación, averías, parámetros, cada prueba de actuador, telecodificación, procedimientos). Las capturas van en docs/02-mapa-funcional/<centralita>/.
3. Con mis capturas, rellena paridad.csv: una fila por función, con encontrada = x y origen = menu.
4. Si la fase 1 ya ha encontrado los datos de las centralitas, añade lo que aparezca en los datos y no en el menú (origen = datos), por ejemplo funciones de otras versiones o motores del 307.
5. Empieza docs/mejoras.md con lo que veas que PP2000 hace mal o no hace.

Seguimiento al día, progress.html y commit.
```

## Fase 3: protocolo USB de la Lexia 3

```text
Fase 3 de PLAN.md. Objetivo: hablar con la Lexia 3 desde mi propio código, sin DLLs ni driver de Actia.

Estática:
1. Driver .sys y DLL de bajo nivel (nivel A): cada IOCTL y las transferencias USB que genera (endpoint, tipo, tamaño).
2. Construcción de tramas: cabecera, longitud, comando, numeración y checksum. Reconstruye el checksum y escribe un test con tramas reales.
3. Catálogo de comandos: versión, reset, K-line (baudios, init a 5 baudios / fast init, tiempos P1–P4), CAN (velocidad, IDs, filtros, si el ISO-TP lo hace la interfaz o el PC), tensión, LEDs y firmware (solo documentar).

Dinámica, que hago yo:
4. Escríbeme la guía exacta para capturar el USB entre la VM y la Lexia 3 (usbmon + Wireshark en el host o USBPcap dentro de Windows), con la lista de operaciones a capturar, una por fichero: conectar, versión, entrar en el motor, leer averías, leer un parámetro.
5. Con las capturas en captures/, escribe tools/decode_lexia3.py y cuadra cada trama con el código.

Prototipo:
6. proto/lexia3.py con pyusb: abrir, leer versión e intercambio simple. Explica cómo poner WinUSB a la Lexia 3 en Windows 10/11 x64 (Zadig o .inf propio) y cómo volver al driver original.

Entregable: docs/03-interfaz-lexia3/spec.md y el prototipo funcionando. Seguimiento al día, progress.html y commit.
```

## Fase 4: protocolos de diagnóstico

```text
Fase 4 de PLAN.md. Objetivo: cómo habla PP2000 con cada centralita del 307 a través de la Lexia 3.

1. Qué buses y pines del OBD usa el 307 según la versión (VAN/CAN, K-line, CAN de diagnóstico), con una prueba sencilla para confirmarlo en mi coche.
2. K-line: KWP2000 (ISO 14230), init, direcciones de cada centralita, tiempos y variantes PSA. Evidencia del código y de capturas.
3. CAN: ISO-TP, IDs de petición y respuesta, velocidad, KWP sobre CAN o UDS.
4. Sesiones, tester present, respuestas negativas (0x7F y NRC).
5. Acceso de seguridad: qué centralitas y servicios lo exigen, y dónde está el cálculo en el código. Todavía sin implementarlo.
6. Qué sniffer pasivo comprar o montar (CAN y K-line) y cómo conectarlo con un cable Y.

Entregable: docs/04-protocolos/ + proto/kwp_kline.py y proto/isotp_can.py sobre el transporte de la fase 3. Seguimiento al día, progress.html y commit.
```

## Fase 5: centralitas, datos e intérprete

```text
Fase 5 de PLAN.md. Objetivo: todo lo que PP2000 sabe de cada centralita del 307, convertido a nuestro formato.

1. Cómo se selecciona el vehículo (307, versión, motor) y qué lista de centralitas se carga. Sácala para todas las variantes del 307.
2. Para cada formato de datos implicado: la función que lo abre y lo parsea, y su estructura (cabeceras, tablas, compresión, cifrado). En docs/05-ecus-307/formatos.md.
3. Si hay intérprete de procedimientos: cada instrucción, con su semántica y ejemplos reales.
4. tools/extract_307.py: convierte los datos del 307 a db/local/307/*.yaml (fuera de git: el repositorio es público), validados contra db/schema.json, con procedencia en cada campo. Empieza por motor y BSI y luego el resto.
5. Una ficha por centralita en docs/05-ecus-307/<ecu>.md.
6. Cruza con docs/paridad.csv: marca documentada y añade filas para lo que solo aparezca en los datos.

Seguimiento al día, progress.html y commit.
```

## Fase 6: prototipo de punta a punta

```text
Fase 6 de PLAN.md. Escribe proto/diag307.py usando proto/lexia3.py, los protocolos de la fase 4 y db/local/307/*.yaml, para:
- detectar qué centralitas responden;
- leer identificación, averías y parámetros en vivo de todas ellas, solo lectura.

Dame las instrucciones para probarlo en el coche (contacto puesto, motor parado) y una plantilla para comparar con PP2000 en la misma sesión. Con mis resultados, escribe docs/06-prototipo.md, corrige discrepancias y marca prototipo en la matriz de paridad. Seguimiento al día, progress.html y commit.
```

## Fase 7: producto

```text
Fase 7 de PLAN.md. Crea el workspace de Rust en app/ siguiendo la arquitectura de CLAUDE.md:
- transport-lexia3 (nusb) detrás de un trait Transport;
- isotp, kline, kwp2000, uds y variantes PSA. Antes, evalúa los crates ecu_diagnostics y automotive_diag y justifica si se reutilizan;
- ecu-db (carga y valida db/) e intérprete de procedimientos propio;
- service: API REST con OpenAPI, WebSocket para datos en vivo y autenticación local;
- ui web empaquetada con Tauri, con instalador para Windows 10/11 x64;
- simulador de centralitas y tests que reproducen captures/;
- CI: build de Windows x64, tests, clippy y fmt.

Empieza por el transporte y los tests con capturas. Ningún endpoint de escritura funciona sin un modo "taller" activado a propósito y sin confirmación por operación. Marca producto en la matriz de paridad a medida que avances. Seguimiento al día, progress.html y commit.
```

## Fase 8: escritura (actuadores, borrados, telecodificación, procedimientos)

```text
Fase 8 de PLAN.md. Objetivo: todas las filas de docs/paridad.csv que escriben o actúan, una a una. Orden: borrado de averías → actuadores → acceso de seguridad → telecodificación → procedimientos. Para cada función:
1. Evidencia de cómo lo hace PP2000: datos, código y una captura de PP2000 haciéndolo.
2. Implementación con copia de seguridad previa, escritura, verificación y forma de volver atrás.
3. Plan de prueba: condiciones del coche, qué puede salir mal y cómo recuperarlo. Espera mi confirmación antes de probar en el coche.
4. Con mi resultado, marca verificada en la matriz.
El inmovilizador, las llaves, el odómetro y el flasheo siguen fuera de alcance. Seguimiento al día, progress.html y commit.
```
