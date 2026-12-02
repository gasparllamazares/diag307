# Mejoras sobre PP2000

Lo que el programa nuevo hará y PP2000 no hace. La paridad (`paridad.csv`) va primero: nada de esta lista sustituye a una función que PP2000 ya tiene.

Cada mejora indica de qué capa del producto depende (ver la arquitectura en `CLAUDE.md`).

## Uso diario

| Mejora | Qué aporta | Depende de |
|---|---|---|
| **Escaneo completo en un clic** | Recorre todas las centralitas del coche, lee identificación y averías, y da un informe único. PP2000 obliga a entrar centralita por centralita | intérprete + `ecu-db` |
| **Datos en vivo con gráficas** | Varias magnitudes en la misma gráfica, con escala de tiempo, pausa y zoom | `service` (WebSocket) + `ui` |
| **Registro y exportación** | Grabar los datos en vivo y exportarlos a CSV para analizarlos después | `service` |
| **Varias centralitas a la vez** | Parámetros de motor, caja y ABS en el mismo panel, alternando peticiones | intérprete + transporte |
| **Historial por coche** | Cada sesión se guarda por VIN, en local: averías, borrados y escrituras con su fecha. Permite ver si una avería vuelve | `service` |
| **Búsqueda** | Buscar por código, por texto de avería o por nombre de parámetro en todas las centralitas | `ecu-db` |
| **Consulta sin coche** | Leer qué significa un código de avería o qué hace un actuador sin conectar nada | `ecu-db` |
| **Idioma** | Interfaz y textos en español (diccionario `THESAUSP` de la instalación local) o en cualquier otro idioma del diccionario | `ecu-db` |

## Seguridad al escribir en el coche

| Mejora | Qué aporta |
|---|---|
| **Copia previa automática** | Antes de cualquier telecodificación o escritura se lee y se guarda el valor actual, con opción de volver a él |
| **Confirmación clara** | Cada escritura o actuación muestra qué va a hacer, en qué centralita y qué condiciones pide (motor parado, contacto, cargador) |
| **Registro de escrituras** | Cada cambio queda anotado con su valor anterior y el nuevo |
| **Bloqueos** | El inmovilizador, las llaves, el odómetro y el flasheo no existen en el producto (regla 7). Los comandos de firmware de la Lexia están bloqueados en el código (regla 8) |

## Técnica

| Mejora | Qué aporta | Depende de |
|---|---|---|
| **Binario nativo moderno** | Un `.exe` para Windows 10/11 x64 sin VM, sin Diagbox y sin drivers de Actia: WinUSB en modo usuario. También funciona en Linux | `transport-lexia3` |
| **Arranque rápido** | Sin la cadena Diagbox → intérprete → PP2000 → Firebird: de abrir el programa a hablar con la BSI en segundos | todo |
| **API REST + WebSocket** | Automatizar diagnósticos, hacer scripts o integrarlo con otras herramientas | `service` |
| **Simulador y reproducción de capturas** | Probar el programa sin coche, y repetir una sesión real para depurar | simulador |
| **Transportes intercambiables** | Lexia 3 primero; después, si interesa, ELM327 (solo lo que permita), J2534 o SocketCAN | trait de transporte |
| **Datos abiertos al usuario** | La base de centralitas se genera en local en un formato legible (YAML) y se puede revisar y corregir | `db/local` |

## Ideas para más adelante

- Paneles por síntoma (p. ej. «no arranca»: batería, régimen, presiones y averías del motor en una pantalla).
- Comparar dos sesiones del mismo coche.
- Avisos cuando un valor en vivo sale de su rango esperado, si el rango se conoce por los datos de PSA.
