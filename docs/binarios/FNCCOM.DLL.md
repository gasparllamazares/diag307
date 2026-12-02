# FNCCOM.DLL: comandos de diagnóstico y análisis de respuestas

| Campo | Valor |
|---|---|
| Ruta | `APP/OUTILREP/EXE/FNCCOM.DLL` (548 864 bytes) |
| Tipo | PE32 DLL, Borland C++ (`../Src/Com/*.cpp`) |
| Exports | 778 (clases C++ exportadas) |
| Imports | `ActBD48F.DLL` (Firebird: `CDatabase_48F`, `CTable_48F`), `cw3230`, `Stream32`, `KERNEL32` (`LoadLibraryA`, `GetProcAddress`, `GetPrivateProfileStringA`), `USER32`. **No importa `COMMVEH.DLL`** |
| Lo importan | `WINCAD.EXE`, `FNCMPM.DLL` (barrido de imports de todo `OUTILREP/EXE`) |
| Configuración | `EXE/FncCom.ini`: `[General] ModeCommunication=Reel|Simule`, `NomDllCom=CommVeh.dll` |
| Nivel | A (se mantiene): está en el camino de todas las funciones. Por ahora documentado en B (API y comportamiento); faltan las funciones internas |
| Ghidra | `re_work/ghidra/fase1-cal/`, programa `FNCCOM.DLL` (1 250 funciones, 85 633 instrucciones) |

## 1. Papel

FNCCOM está entre WINCAD (y FNCMPM) y la DLL de comunicación.

1. **Carga la DLL de comunicación en tiempo de ejecución.**
   - `DllComDynamique::ChargerDll` (0x00406679) hace `LoadLibraryA(NomDllCom)` y resuelve con `GetProcAddress` la API `_COM_*` de COMMVEH en una tabla de punteros:

     | Puntero | Función |
     |---|---|
     | `0x4513e8` | `_COM_Init` |
     | `0x4513ec` | `_COM_Reset` |
     | `0x4513f8` | `_COM_GetResult` |
     | `0x4513fc` | `_COM_VehiculeOpen` |
     | `0x451404` | `_COM_CalcOpen` |
     | `0x451408` | `_COM_CalcClose` |
     | `0x45140c` | `_COM_CalcExecFunc` |
     | `0x451410` | `_COM_CalcGetInfo` |
     | `0x451414` | `_COM_FamilyGetList` |

     Hay más: `_COM_OpenSessionParam`, `_COM_GetValParam`, `_COM_CloseSessionParam`, `_COM_GetScreenIdent`, `_COM_GetMnemoActia`, `_COM_ReadVoltage`, `_COM_SetPlusVBAT`…
   - Cada método `DllComDynamique::X` comprueba la carga y llama al puntero. Ejemplo: `DllComDynamique::CalcExecFunc` (0x0040782b) → `(*0x45140c)()`.
2. **Ofrece comandos como objetos.**
   - `CommandeCom` es la base (`executerRequete`, `analyserTrame`, `simulerRequeteCom`).
   - Las subclases `CmdCom*` cubren sesión, vehículo, centralita, familias, identificación, parámetros y tensión.
   - Las subclases `ExFnc*` son una por familia de función de diagnóstico.
3. **Analiza las respuestas en texto** con `AnalyseurTrame`, por palabras clave.
4. **Modo simulado.** Con `ModeCommunication=Simule`, cada comando responde con `simulerRequeteCom` (p. ej. `CmdComFamillesBSI::simulerRequeteCom`) sin hablar con la VCI. Útil para el simulador del producto (`docs/mejoras.md`).

## 2. API pública (clases exportadas)

| Clase (nº de exports) | Para qué | Métodos clave (dirección) |
|---|---|---|
| `DllComDynamique` (40) | Envoltorio de la API `_COM_*` cargada dinámicamente | `ChargerDll` 0x00406679, `CalcExecFunc` 0x0040782b, `CalcGetInfo` 0x00407860, `FamilyGetList` 0x00407895, `OpenSession`, `Reset`, `Donne_CodeDefaut`/`Donne_StatutDefaut`/`Donne_LocalisationDefaut` |
| `ContexteCom` (49) | Estado de la sesión: vehículo y centralita abiertos, *handle* de la centralita | `calculateurOuvert` 0x0040da12, `getHandleCalculateur` |
| `CommandeCom` (24) | Base de todos los comandos | `executerRequete`, `analyserTrame`, `simulerRequeteCom` |
| `CmdComExecFonction` | **Ejecuta una función del CAL por nombre** | `setFonction`, `associerParametres`, `executerRequete` 0x00415972 (traza «Handle Calculateur», «Nom Fonction», `../Src/Com/ExecFnct.cpp`) |
| `CmdComOuvertureVehicule`, `CmdComOuvertureCalculateur`, `CmdComCalculateurDeLaFamille`, `CmdComFamillesVehicule` | Abrir el vehículo y la centralita; familias presentes | `executerRequete` |
| `CmdComFamillesBSI` | Familias declaradas por la BSI (test global) | `executerRequete` 0x004161f8, `analyserTrame` 0x00416254, `familles` |
| `CmdComIdECU` | Identificador de la centralita | `executerRequete` 0x00420dd5, `RecupererIdECU`, `GetIdECU` |
| `CmdComOuvertureSessionParam` / `CmdComFermetureSessionParam` / `CmdComValeursParametres` / `CmdComIdEcran` / `CmdComMnemoActia` | Sesión de medidas para FNCMPM | `executerRequete` 0x00436df5 / 0x00444cd7; `fournirMnemosSimules` |
| `CmdComLectureDefauts` (18), `LectureDefautsGenerique`, `InterfaceLectureDefaut`, `CmdTypeDefauts` | Lectura de averías y su codificación | `LireCodifDefautSimule`… |
| `CmdComLectureTension`, `CmdComInfoCarte`, `CmdComSessionCarteCom` | Tensión de la toma, datos de la VCI | — |
| `ExFncLectureZi`, `ExFncLectureDefautsStandard`, `ExFncEffacementDefaut`, `ExFncTestActionneur`, `ExFncLectureParametre`, `ExFncTelecodage`, `ExFncTelecodageDlpr`, `ExFncSaisieCodeADC`, `ExFncTelechargement*`… | Una clase por familia de función: preparan el nombre, llaman al CAL y analizan la respuesta | `ExFncTestActionneur::analyserTrame` 0x0043b571 (traza «Echec du Test Actionneur»); `ExFncLectureParametre::analyserTrame` 0x0043218a, `nomEcranRTep` 0x00432238 |
| `AnalyseurTrame` (13) | Troceo de respuestas en texto | `AnalyserTrame` 0x00401ea8, `DecomposerBuffer` 0x00402a9f, `ExtraireDonnee` 0x0040218d, `AffecterMotCle` |
| `TrameZI` (20), `TrameGC` (13), `TrameValeursParametres` (38), `ValeurParam` (13) | Estructuras de resultado (identificación, «GC», valores de parámetro) | — |
| `FncComIni` (11), `LibraryLoaderFncCom` (12), `HashTableFARPROC` (8) | Configuración y carga de DLL | — |
| `StringVectorFncCom` (32) | Vector de cadenas usado en toda la API | — |

`ExFncSaisieCodeADC` y `ExFncUtiliseCodeADC` (código de acceso de las llaves) y `ExFncTelechargement*` (flasheo) quedan **fuera de alcance**: solo se listan.

## 3. Camino de una función del árbol hasta el CAL

```mermaid
sequenceDiagram
  participant W as WINCAD (Action_Do)
  participant X as FNCCOM ExFnc*/CmdComExecFonction
  participant D as FNCCOM DllComDynamique
  participant CV as CommVeh.dll
  participant CAL as CALn.dll
  W->>X: p. ej. etiqueta testactionneur TESTACTIONNEUR1
  X->>D: CalcExecFunc(handle, "TESTACTIONNEUR1", …) 0x0040782b
  D->>CV: (*0x45140c) = _COM_CalcExecFunc
  CV->>CAL: _TESTACTIONNEUR13762(Stock&) (nombre + FUNCID de GPC)
  CAL-->>CV: Buf* resultado
  CV-->>D: estado
  X->>D: _COM_GetResult → texto
  X->>X: AnalyseurTrame / analyserTrame
  X-->>W: resultado (OK / error / valores)
```

- El detalle de WINCAD está en [motor.md](../01-arquitectura/motor.md) (`GestCad_ExecCalcFunction`).
- El de COMMVEH (`_COM_CalcExecFunc` 0x00404f15, carga del CAL y `GetProcAddress`), en [comunicacion.md](../01-arquitectura/comunicacion.md).
- **HIPÓTESIS:** el texto que lee `_COM_GetResult` es la serialización que COMMVEH hace del `Buf` devuelto por el CAL (p. ej. `NOMBRE|tipo|valor|` en las medidas de la BSI). Falta confirmarlo en COMMVEH.

## 4. Para el producto

- La capa `ExFnc*`/`CmdCom*` define las **operaciones** que expone PP2000 (abrir, identificar, leer y borrar averías, actuador, telecodificación, parámetros). Es una buena guía para la API REST del producto.
- El modo `Simule` y los ficheros `SIM` (`ComSimulee::ProtocoleTlchg_TraiteRequest : fichier SIM de …`) indican que PP2000 ya tenía un simulador. Su formato queda pendiente (nivel B).

## 5. Pendiente

- Formato exacto de las palabras clave de `AnalyseurTrame` y del texto de `_COM_GetResult`.
- Correspondencia exacta `ExFnc*` ↔ etiqueta del árbol (la tiene el agente del motor por el lado de WINCAD).
