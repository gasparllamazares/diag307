# diag307

Herramienta de diagnóstico moderna para el **Peugeot 307** con la interfaz **Lexia 3**, en construcción.

El único software que usa esta interfaz con el 307 es Diagbox 9.91 / PP2000. Lleva más de diez años sin mantenimiento y solo funciona en una máquina virtual con Windows 7. Este proyecto documenta cómo funciona, por ingeniería inversa y solo con fines de interoperabilidad, para escribir un sustituto propio:

- binario nativo para Windows 10/11 x64, sin VM ni drivers antiguos de Actia;
- API REST + WebSocket para datos en vivo y una interfaz moderna;
- paridad completa con PP2000 para el 307: averías, parámetros, actuadores, telecodificaciones y procedimientos.

## Estado

| Fase | Estado |
|---|---|
| 0. Inventario y triaje | Cerrada: 3.023 binarios clasificados; 11 se estudian a fondo para el 307 VAN |
| 1. Arquitectura del software | Cerrada: PP2000 es un intérprete genérico de árboles; la Lexia hace el enlace ([resumen](docs/01-arquitectura/README.md)) |
| 2–8. Mapa funcional, interfaz, protocolos, datos, prototipo, producto, escritura | Pendientes |

El detalle está en [PLAN.md](PLAN.md). Para ver el panel de progreso: `python3 -I tools/progress.py` y abrir `progress.html`.

## Qué hay aquí

| Ruta | Contenido |
|---|---|
| [GUIA.md](GUIA.md) | El método: triaje, qué se documenta y por qué |
| [PLAN.md](PLAN.md) | Fases, tareas y registro de hallazgos |
| [PROMPTS.md](PROMPTS.md) | Prompts para trabajar cada fase con Claude Code |
| [CLAUDE.md](CLAUDE.md) | Contexto y reglas del proyecto |
| [docs/](docs/) | Lo averiguado, con su evidencia. Empieza por [docs/00-inventario/README.md](docs/00-inventario/README.md) |
| [tools/](tools/) | Scripts de análisis estático |

## Qué no hay aquí

Ningún fichero de PSA ni de Actia: ni binarios, ni bases de datos, ni diccionarios. Los datos de las centralitas se generarán en local a partir de una instalación propia, con los scripts de `tools/`.

## Nota legal

La ingeniería inversa se hace para lograr la interoperabilidad con una interfaz de diagnóstico (Directiva 2009/24/CE, art. 6). Peugeot, PSA, Diagbox, PP2000, Lexia y Actia son marcas de sus titulares. Este es un proyecto independiente, sin relación con ellos.
