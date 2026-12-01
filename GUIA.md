# Guía del método

Esta guía explica cómo se organiza el trabajo y por qué, para alguien que empieza en ingeniería inversa. `PLAN.md` dice qué hacer y en qué orden; `PROMPTS.md`, cómo pedírselo a Claude.

---

## 1. La idea central: no se traduce todo

Diagbox y PP2000 son cientos de ficheros entre ejecutables, DLLs y datos. Documentar cada función de cada librería llevaría años, y la mayor parte no sirve para el objetivo: interfaz gráfica, licencias, actualizaciones, ayuda, red, otras marcas y runtimes de terceros.

Lo que hace que PP2000 sepa diagnosticar un 307 está en tres sitios:

| Pieza | Qué es | Tamaño probable | Cómo se trata |
|---|---|---|---|
| **Canal con la interfaz** | Cómo habla el PC con la Lexia 3 por USB | Pequeño | A fondo, función por función |
| **Pila de protocolos** | K-line/KWP2000, CAN/ISO-TP, UDS y las variantes propias de PSA | Mediano, mucho estándar | A fondo en lo propio de PSA; lo estándar se toma de las normas |
| **Datos y procedimientos de cada centralita** | Qué peticiones enviar, cómo interpretar las respuestas, textos de averías, parámetros, pruebas de actuadores, aprendizajes, codificaciones | Grande | Se entiende el formato **y** el motor que lo interpreta, y se convierte **todo** lo del 307 a formato propio |

En el tercer punto está casi toda la funcionalidad. Lo más probable (**HIPÓTESIS**, se confirma en la fase 1) es que PP2000 sea un motor genérico que lee una descripción de cada centralita. Si es así:

> **La paridad completa no se consigue traduciendo DLLs, sino entendiendo bien el motor y convirtiendo todos sus datos del 307.**
> Con los datos completos y un intérprete fiel, todas las funciones aparecen, también las que nadie ha probado a mano.

### Traducir frente a reimplementar

Ghidra convierte el código máquina en pseudocódigo parecido a C. No se trata de pasar ese pseudocódigo a otro lenguaje línea a línea. Se hace así:

1. Se lee el pseudocódigo para entender **qué** hace y **por qué**.
2. Se escribe en `docs/` como especificación: formatos, mensajes, secuencias, fórmulas.
3. El programa nuevo se escribe **a partir de la especificación**, con un diseño moderno.

Así el código sale limpio y mantenible, se puede probar contra la especificación y no se copia código propietario.

---

## 2. Triaje: tres niveles de profundidad

Cada binario del inventario recibe un nivel. Un binario **sube de nivel** cuando aparece en el camino de una función que necesitamos.

| Nivel | Qué entra | Qué se documenta | Dónde |
|---|---|---|---|
| **A: a fondo** | Driver y DLL del USB, pila de protocolos, lectores de formatos de datos, intérprete de procedimientos, cálculo seed/key | **Cada función del camino**: dirección, nombre que le damos, prototipo, qué hace, quién la llama, a quién llama, evidencia. Además se renombra en Ghidra. | `docs/binarios/<binario>.md` + proyecto de Ghidra |
| **B: comportamiento** | Selección de vehículo, gestión de sesión, secuencias de actuadores, flujo de telecodificación, gestión de errores | API pública, diagrama de secuencia, estados y errores. No cada función interna. | `docs/binarios/<binario>.md` |
| **C: catálogo** | UI, licencias, actualizaciones, ayuda, red, otras marcas, runtimes (MFC, VB6, etc.) | Una fila: qué es y por qué no importa | `docs/00-inventario/binarios.csv` |

**¿Hay que documentar todas las llamadas?** Las de nivel A, sí, todas las del camino. Las de nivel B, solo la interfaz. Las de nivel C, no.

**El proyecto de Ghidra es la "traducción" viva.** Allí se renombran funciones, variables y estructuras a medida que se entienden. Los `.md` son el resumen legible y con evidencia. Se mantienen las dos cosas.

---

## 3. El método: de arriba abajo y de abajo arriba

- **Arriba** está lo que se ve en pantalla: los menús de PP2000 con el coche conectado.
- **Abajo** están los bytes: por el USB hacia la Lexia 3 y por el OBD hacia el coche.
- Se trabaja desde los dos extremos hasta encontrarse en el medio, en el código.

Dos formas de mirar, y hacen falta las dos:

- **Estático**: leer el código sin ejecutarlo (Ghidra, REA). Dice qué es *posible*.
- **Dinámico**: observar el programa funcionando (capturas USB, sniffer en el OBD, depurador dentro de la VM). Dice qué *pasa de verdad*.

### El bucle, por cada funcionalidad

1. **Observar** en PP2000/Diagbox: captura de pantalla + captura USB de esa acción.
2. **Localizar** en el código y en los datos dónde se define y se ejecuta.
3. **Formular una hipótesis**: "la petición es X, la respuesta se interpreta con la fórmula Y".
4. **Confirmar** con otra captura o con el prototipo contra el coche.
5. **Documentar** en `docs/`, con evidencia.
6. **Añadir** a `db/` y marcarla en la matriz de paridad.

---

## 4. Matriz de paridad: cómo garantizar que no falta nada

`docs/paridad.csv` tiene **una fila por cada función que PP2000 ofrece para el 307**:

- **Columnas de identidad:** centralita, variante del 307 (versión, motor, VAN/CAN), tipo de función (identificación, lectura de averías, borrado, parámetros en vivo, prueba de actuador, telecodificación, procedimiento o aprendizaje, descarga) y nombre tal como aparece en PP2000.
- **Columnas de estado:** encontrada en datos, documentada, en `db/`, en prototipo, en el producto y verificada en el coche.

Se rellena por **dos vías que se contrastan entre sí**:

1. **Recorriendo todos los menús de PP2000** en la VM con el coche conectado, con capturas de pantalla.
2. **Extrayendo de los datos** todo lo que existe, incluido lo que el menú solo enseña en otras versiones del 307.

Si una función aparece en una vía y no en la otra, hay algo sin entender.

**"Terminado"** significa que todas las filas están verificadas en el coche o marcadas como "no aplica a mi coche", con el motivo.

### Más allá de PP2000

En una lista aparte (`docs/mejoras.md`), lo que el programa nuevo puede hacer y PP2000 no:

- registro y gráficas de datos en vivo, con exportación a CSV;
- varias centralitas en el mismo panel;
- historial de averías por coche (por VIN);
- búsqueda en averías y parámetros;
- API para automatizar y scripts;
- modo sin coche con simulador;
- varios idiomas y conexión más rápida.

---

## 5. Dónde va cada cosa

```
CAN/
├── CLAUDE.md, PLAN.md, PROMPTS.md, GUIA.md     ← cómo se trabaja (en git)
├── docs/                                       ← lo que se averigua (en git)
│   ├── 00-inventario/   binarios.csv, datos.md, README.md
│   ├── 01-arquitectura/ README.md con diagramas
│   ├── 02-mapa-funcional/ capturas de pantalla de los menús
│   ├── 03-interfaz-lexia3/ spec.md
│   ├── 04-protocolos/
│   ├── 05-ecus-307/     una ficha por centralita + formatos.md
│   ├── binarios/        un .md por binario de nivel A y B
│   ├── paridad.csv      la matriz de paridad
│   └── mejoras.md
├── captures/            una nota .md por captura (en git); raw/ con las capturas en bruto (FUERA de git: llevan el VIN)
├── db/                  schema.json (en git); local/ con los datos convertidos desde PSA (FUERA de git, se regenera)
├── tools/               scripts de análisis: decodificadores, extractores (en git)
├── proto/               prototipos en Python (en git)
├── app/                 el producto en Rust (en git)
├── re_work/             FUERA de git
│   ├── fs/              ficheros extraídos de la VM (solo lectura)
│   └── ghidra/          proyectos de Ghidra (hacer copia de seguridad aparte)
└── Diagbox_9.091/       la VM original (FUERA de git)
```

---

## 6. Git

**Sí, desde el primer día.** Da un historial de cada hallazgo, permite volver atrás si algo se rompe y deja trabajar en paralelo en ramas.

- **Qué entra:** todo lo que **producimos** nosotros: `docs/`, `db/schema.json`, `tools/`, `proto/`, `app/`, las notas de `captures/` y los `.md` de la raíz.
- **Qué no entra** (está en `.gitignore`): la VM, la imagen del disco, los ficheros extraídos, los proyectos de Ghidra y el `.rar`, que son enormes y propiedad de PSA/Actia. Tampoco `db/local/` (los datos de centralitas convertidos desde las bases de PSA; se regeneran con `tools/extract_307.py` desde la instalación propia) ni `captures/raw/` (las capturas en bruto, que llevan el VIN del coche).
- **Ritmo:** un commit por hallazgo o paso cerrado, con un mensaje que diga qué se averiguó. Por ejemplo: `fase 3: formato de trama USB de la Lexia 3 y checksum`.
- **Ramas:** opcionales. Una por fase (`fase-3-lexia3`) si se trabaja en varias a la vez.
- **El repositorio es público en GitHub.** Antes de cada commit hay que revisar que no entre nada de esto: ficheros de PSA/Actia o volcados en bloque de sus bases y diccionarios (las citas cortas como evidencia sí), claves, ni datos personales (VIN, números de serie, nombres de equipo, emails). Una captura solo entra anonimizada.
- **Copia de seguridad:** `re_work/ghidra/` no está en git, así que hay que copiarlo aparte de vez en cuando. Ahí está todo el trabajo de renombrado.

---

## 7. Reparto del trabajo

| Quién | Qué |
|---|---|
| **Claude** (con REA y Ghidra) | Análisis estático, documentación, scripts, decodificadores, prototipos y el código del producto. Te dice exactamente qué necesita de ti. |
| **Tú** | Lo físico y las decisiones: arrancar la VM, conectar la Lexia 3 al coche, hacer capturas siguiendo las guías, probar en el coche y confirmar cualquier escritura. |

**Ritmo de una sesión:** prompt de la fase o de reanudar → trabajo → resumen → commit.

Lee los `.md` de `docs/` según se escriben. Si algo no se entiende, pide que se explique: esa documentación es tuya y es lo que queda.

---

## 8. Material

- **Ya lo tienes:** la Lexia 3, el 307, la VM, Ghidra y REA.
- **Para ejecutar la VM en este Linux:** VMware Workstation Player (la VM viene para VMware) o VirtualBox, que importa el `.vmdk`. Debe permitir pasar el USB de la Lexia 3 a la VM.
- **Para capturar el USB:** Wireshark con `usbmon` en el host (necesita `sudo` una vez) o USBPcap dentro de la VM.
- **Para verificar el bus por tu cuenta** (fase 4): un adaptador CAN-USB tipo candleLight/CANable, un cable KKL USB para la K-line y un cable OBD-II en Y. Opcional: un analizador lógico barato.
- **Un cargador o mantenedor de batería** para las sesiones largas con el contacto puesto.

---

## 9. Riesgos y expectativas

- **Es un proyecto de meses.** Las fases 0–3 son las más inciertas. Cuando ya se habla con la Lexia 3 y se entiende el formato de los datos, el resto es mucho trabajo, pero predecible.
- **Datos cifrados u ofuscados.** Es posible encontrarlos. El programa los necesita para funcionar, así que la forma de leerlos está en su código: se localiza ahí y se documenta.
- **El coche.** Leer no tiene riesgo. Escribir sí (pruebas de actuadores, borrados, codificaciones, procedimientos): siempre con copia de seguridad, confirmación y plan para volver atrás. El inmovilizador, las llaves, el odómetro y el flasheo quedan fuera.
- **Legal.** En la UE, la ingeniería inversa para lograr interoperabilidad está permitida al usuario legítimo de un programa (Directiva 2009/24/CE, art. 6). La información obtenida solo se usa para ese fin. El repositorio es público, así que solo contiene documentación propia, scripts y código nuevo: nada de PSA ni de Actia (ver §6).
