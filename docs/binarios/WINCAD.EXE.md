# WINCAD.EXE (PP2000, motor)

| Campo | Valor |
|---|---|
| Ruta | `APP/OUTILREP/EXE/WINCAD.EXE` |
| Nivel | A |
| Tipo | PE32 i386, Borland C++ 5 + OWL 5.2 (`cw3230`, `owl52f`, `bds52f`), base 0x400000, sección `CODE` 0x401000–0x66dfff |
| Versión | 800.25 (`EXE/VERSION.TXT`, traza `DbgOut.txt_2018-03-27_18h49.txt` 80–84) |
| Exports | solo `__DebuggerHookData`, `__GetExceptDLLinfo`, `___CPPdebugHook` (runtime Borland) |
| Ghidra | `re_work/ghidra/fase1-motor/` (programa `WINCAD.EXE`), nombres de `tools/ghidra/fase1_motor_nombres.tsv` |
| Informe | [../01-arquitectura/motor.md](../01-arquitectura/motor.md), formato en [../01-arquitectura/formato-arbdiag.md](../01-arquitectura/formato-arbdiag.md) |

## Cómo se analizó

1. Importación y análisis automático de Ghidra 12.2. Cobertura inicial pobre (3 066 funciones): el código Borland llega por vtables y tablas de eventos OWL.
2. `tools/ghidra/Fase1MotorFindFuncs.java`: crea funciones en destinos de punteros reubicados (tabla `.reloc`) y en prólogos `55 8B EC`. Resultado: 8 384 funciones; solo 19 referencias a cadenas quedan fuera de función.
3. `tools/ghidra/Fase1MotorParamIdAll.java`: «Decompiler Parameter ID» sobre todas las funciones (el analizador automático solo lo aplica a las nuevas).
4. `tools/ghidra/Fase1MotorDump.java`: vuelca funciones, referencias a cadenas, llamadas e imports. Casi todas las funciones del motor llevan una cadena de traza con su nombre de clase y método (`Action_Do::Exec_Treat_TestActFirst`, `Tree::NextCell`…) o el fichero fuente (`../Src/Moteur/WCELL.CPP`, `../Src/DIVERS/WFTOOLS.CPP`, `../Src/comw/GESTCAD.CPP`, `../Src/COM/WGest_R1.cpp`, `../Src/DTD/WCONTEXT.CPP`). Los nombres que damos siguen esas cadenas.
5. `tools/fase1_motor_disasm.py`: desensamblado anotado con cadenas (patrón Borland `mov edi, base; lea edx,[edi+off]`). El descompilador de Ghidra pierde argumentos por el prólogo de excepciones de Borland (`FUN_0066a82c` = `__InitExceptBlockLDTC`), así que la evidencia principal es el desensamblado.
6. Contraste con las trazas reales `EXE/DbgOut*.txt` (contienen VIN; no se copian).
7. `tools/fase1_motor_tabla.py` genera las columnas «quién la llama / a quién llama» desde el volcado (los `FUN_xxxxxxxx` son funciones sin nombre todavía).

Convención de llamada: casi todo es **cdecl** con `this` como primer argumento en la pila (Borland C++ sin `__fastcall`); el que llama limpia la pila (`add esp, n`). Los prototipos son los que se deducen de esa limpieza y del uso de los argumentos; los tipos son aproximados.

## Mapa de fuentes (por las cadenas `../Src/…`)

| Fuente | Contenido | Rango aproximado |
|---|---|---|
| `Src/Moteur/WCELL.CPP`, `WCELLTWO.CPP` | árbol, celdas, `partdiag`, `NextCell`/`GotoCell`, lector | 0x5ed000–0x5f3000 |
| `Src/DTD/WEVAL.CPP`, `WCONTEXT.CPP`, `Exec_Textual_Methods`, `Tree_Textual_Methods` | intérprete de cuerpos, aplicabilidad, contexto | 0x530000–0x553500 |
| `Src/DIVERS/WFTOOLS.CPP` | rutas, ficheros de texto | 0x52c000–0x530000 |
| `Action_Do` / `Action_React` / `TreeManager` | ejecución de llamadas y reacciones | 0x401000–0x460000 |
| `Src/CAD/WGESTCAD.CPP` (`CAD_Manager`) | puente motor ↔ IHM ↔ COM | 0x460000–0x47b000 |
| `Src/COM/WGest_R1.cpp`, `RecupDef.cpp`, `Src/comw/GESTCAD.CPP` (`COM_Manager_REEL/SIMU`) | tarjetas COM, lectura de averías, llamadas al CAL | 0x4b9000–0x522000 |

## Funciones del camino

### Arranque

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x526e02 | `InfoBurDiag_Extract` | cdecl (CInfoBurDiag*, …) | Línea de comandos → campos; nombre interno vía `BdD_Bureau` | — | FUN_0040e6a4, FUN_005261a7, FUN_00526806, FUN_0052763c (+1); BDDMOTR:@BdD_Bureau@getLangue$qrx6stringr6string, BDDMOTR:@BdD_Bureau@getNomInterneVehicule$qrx6stringr6string, BDDMOTR:@BdD_Bureau@getVehicule$qrx6stringr6string, BDDMOTR:@Requete_BdD@$bctr$qv (+3) | «CInfoBurDiag::Extract», «LB_NOM_INTERNE_VEHICULE = %s»; trazas 26–45 |

### Lector de árboles

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x52e266 | `Tree_ResolveFilePath` | cdecl (string* out, const string& nombre, …) | Nombre lógico de árbol → ruta absoluta (`MENU\xx\`, `MENU__A__B`, `more`, `tep`/MDTEP, `Doc`); comprueba CD | LibelleDefaut_LoadTable, TreeManager_BuildTree, TreeManager_GotoMenu0000, TreeManager_LoadTreeFile (+1) | FUN_00456355, FUN_004fa486, FUN_0052c9e8, FUN_0052dad4 (+2); ACTDIAL:@PathBuilder@$bctr$qv, ACTDIAL:@PathBuilder@$bdtr$qv, ACTDIAL:@PathBuilder@buildCDPath$qr6string, FILE32:_CFILE32_GetShortPathName (+2) | «Open CAD File : », «Fichier 32 Bits : », «.S», «NO CD: »; `WFTOOLS.CPP`; trazas 401–404 |
| 0x52c5d9 | `TextFile_Open` | cdecl (TextFile*, const string& ruta) → int | Abre el `.S` con `BDS52F TFile::Open` y lo carga (**HIPÓTESIS** de nombre) | Tree_LoadFromFile | FUN_0052c57f, FUN_0052c5a4, FUN_0066a82c; BDS52F:@TFile@Close$qv, BDS52F:@TFile@Length$xqv, BDS52F:@TFile@Open$qpxcusus | imports `TFile::Open/Length/Close`; llamada en 0x5f0915 |
| 0x52c712 | `TextFile_ReadLine` | cdecl (TextFile*) → char* línea | 0 | Siguiente línea del fichero (**HIPÓTESIS** de nombre) | Tree_LoadElementBody, Tree_LoadFromFile | — | llamado tras cada etiqueta en 0x5f083c |
| 0x4b6952 | `Str_StartsWith` | cdecl (const char* línea, const char* prefijo) → int | 1 si la línea empieza por el prefijo (comparación byte a byte) | Cell_TypeNameFromTagLine, Tree_LoadElementBody, Tree_LoadFromFile, FUN_004b68f7 | — | código completo 0x4b6952–0x4b6984 |
| 0x5f083c | `Tree_LoadFromFile` | cdecl (TreeManager*, TextFile*, Tree*, …) → int | Lector de `<arbdiag>`: descifra si hace falta (`.DCO`), reconoce `<arbdiag`, `<appl`, `<tarb`, `<fonct`, `<cel`, `<partdiag`, `</cel>`, crea celdas y `partdiag` | TreeManager_BuildTree, TreeManager_GotoMenu0000, TreeManager_LoadTreeFile, FUN_00451aa9 | Cell_CreateFromTagLine, Cell_TypeNameFromTagLine, PartDiag_ctor, Str_StartsWith (+11); DECODE32:@DecodeFichier$qpxc | literales y llamadas 0x5f0899–0x5f1236; `WCELL.CPP` |
| 0x5f067b | `Tree_LoadElementBody` | cdecl (…, TextFile*, TextualElement*, línea) → int | Copia el cuerpo de un elemento (hasta su cierre) en un `TextualElement` | Tree_LoadFromFile | Str_StartsWith, TextFile_ReadLine, FUN_004b6d03, FUN_004b6e1a (+1) | llamado para `<appl>`, `<tarb>`, `<fonct>`, cuerpo de celda |
| 0x4b6565 | `TextualElement_ctor` | cdecl (TextualElement* this) | Constructor de `TextualElement` (0x21 bytes, `new` previo) | Tree_LoadFromFile, FUN_004b6e94, FUN_004b6ec8, FUN_0053f80b (+1) | FUN_0066a82c | 0x5f0c3e `push 0x21; call new` |
| 0x4b69a6 | `Cell_TypeNameFromTagLine` | cdecl (const char* línea, string* tipo) | Etiqueta de apertura → nombre de tipo de celda | Tree_LoadFromFile, FUN_004b6985 | Str_StartsWith, FUN_0066a82c | literales `<act`→`ACT` … `NOTYPE` |
| 0x45696c | `Cell_CreateFromTagLine` | cdecl (…, const string& línea, …) | Extrae `nombre=valor` de la línea de la celda (busca `=`, corta en `" >"`, `atol`) | Tree_LoadFromFile | FUN_00530314, FUN_0066a82c | `find`, `find_first_of(" >")`, `_atol` |
| 0x457edb | `CellAttrNames_ctor` | cdecl (CellAttrNames* this) | Tabla de nombres de atributos de posición y salto | FUN_0045a894 | FUN_00457906, FUN_0066a82c | literales `poslig`…`destnonc` en 0x457eff–0x457fa3 |
| 0x5f1c8c | `PartDiag_ctor` | cdecl (PartDiag* this) | Constructor de `partdiag` (0x48 bytes) | Tree_LoadFromFile, FUN_005f29e3 | FUN_005f13bf, FUN_005f155f, FUN_005f172f, FUN_0066a82c | 0x5f0da6 `push 0x48; call new` |
| 0x5f2c56 | `Tree_AddCell` | cdecl (Tree*, Cell*, …) | Inserta la celda en la cuadrícula (**HIPÓTESIS**) | Tree_LoadFromFile | FUN_0040ee55, FUN_004b6985, FUN_005f21bf, FUN_005f2bed (+3) | llamado tras `<vide>` en 0x5f0ff6/0x5f11f1 |
| 0x5f196d | `CellTypeNames_Init` | inicializador estático | Crea las cadenas globales de tipo de celda | — | FUN_0066a82c | literales `NOTYPE`…`RES` → globales 0x739890–0x7398b0 |
| 0x53efb4 | `Dtd_GetVersion` | cdecl () → int | Lee `DtdVersion=` (OLD / DTD_FINALE / DTD_MIXTE) | ExecTextual_LoadCellBody, ExecTextual_LoadExec, ExecTextual_LoadTelecodageConfPvn, ExecTextual_LoadTestActionneur (+2) | FUN_0066a82c; ACTDIAL:@LoadSetupPath$qpxcrx6stringr6string | literales; traza 91–92 |

### Motor de celdas

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x5edc53 | `TreeManager_BuildTree` | cdecl (TreeManager*, const string& nombre, …) → Tree* | Resuelve ruta, crea el árbol y lo carga | Tree_Gosub, FUN_0040d144, FUN_005edf31 | Tree_LoadFromFile, Tree_ResolveFilePath, FUN_0052c9e8, FUN_0052ca0a (+6) | «BUILD TREE.», «Fail to creat new tree.» |
| 0x420dae | `TreeManager_LoadTreeFile` | cdecl (…) | Carga y trata un fichero de árbol; avisa de marcas SGML incorrectas | FUN_0046e800 | Tree_FindFirstCell, Tree_LoadFromFile, Tree_ResolveFilePath, FUN_0052ca0a (+8) | «Can not load and treat this file», «Wrong sgml markers certainly !?» |
| 0x40d292 | `TreeManager_GotoMenu0000` | cdecl (…) | Vuelve al árbol raíz `menu0000` | ActionReact_ReactToAffLectureDef, ActionReact_ReactToMenuItem, ActionReact_ReactToTestGlobal, FUN_00422a26 (+2) | Tree_FindFirstCell, Tree_LoadFromFile, Tree_ResolveFilePath, FUN_0052de5c (+6) | literal `menu0000` |
| 0x5edffe | `Tree_FindFirstCell` | cdecl (Tree*) → Cell* | Busca la celda `<debut>` aplicable | TreeManager_GotoMenu0000, TreeManager_LoadTreeFile, Tree_Gosub, FUN_0040d144 (+2) | Applic_IsApplicable, FUN_0040ee55, FUN_004b6985, FUN_0052c9e8 (+2) | «SGML PART SEARCH A CORRECT APPL FIRST CELL», «… CAN NOT LOCALIZE …» |
| 0x5ef74d | `Tree_NextCell` | cdecl (Tree*, …, int respuesta) → int | Avance según el tipo de la celda actual; sigue `LIEN`/`SARB` encadenados | ActionDo_Dispatch, ActionDo_TreatDefSecond, ActionDo_TreatEcranInfo, ActionDo_TreatSurequipement (+42) | Tree_EndOfTree, Tree_FollowDest, Tree_FollowDestAct, Tree_FollowDestTest (+3) | comparaciones con globales de tipo 0x5ef793–0x5ef983; «Tree::NextCell ==> CteTypeACT/TEST» |
| 0x5efa34 | `Tree_GotoCell` | cdecl (Tree*, Cell* destino) → int | Va a una celda (menús); si es `LIEN` o `SARB` la sigue | ActionReact_ReactToMenuItem | Tree_FollowLien, Tree_Gosub, FUN_0040ee55, FUN_00530314 (+4) | «Tree::GotoCell ==> ArrowCell->Type_Of_Cell== PrimitivCell::CteTypeLIEN/SARB» |
| 0x5eeaef | `Tree_FollowDest` | cdecl (Tree*) | Sigue `destc`/`destl` desde `FIRST` | Tree_NextCell, FUN_005f1286 | FUN_0040ee55, FUN_00457410, FUN_004b6cc7, FUN_005f13a6 (+2) | `Tree_NextCell` 0x5ef780 |
| 0x5eec28 | `Tree_FollowDestAct` | cdecl (Tree*) | Sigue `destc`/`destl` desde `ACT` | Tree_NextCell | FUN_0040ee55, FUN_00457410, FUN_004b6cc7, FUN_005f13a6 (+2) | `Tree_NextCell` 0x5ef8de |
| 0x5eed61 | `Tree_FollowDestTest` | cdecl (Tree*, int respuesta) | `TEST`: elige `destoui*` o `destnon*` | Tree_NextCell | FUN_0040ee55, FUN_00456e59, FUN_004b6cc7, FUN_005f13a6 (+3) | dos comparaciones de la respuesta 0x5eedae/0x5eedda |
| 0x5eef7c | `Tree_FollowLien` | cdecl (Tree*) | `LIEN`: carga otro árbol, sin retorno | Tree_GotoCell, Tree_NextCell, FUN_005f1286 | FUN_0045819a, FUN_004b6cc7, FUN_005edf31, FUN_005f13a6 (+3) | «$TECH$$FCT$$FET$$TL$», «TRACE.TXT» |
| 0x5ef1d0 | `Tree_Gosub` | cdecl (Tree*) | `SOUS ARBRE`: carga subárbol y apila retorno | Tree_GotoCell, Tree_NextCell, FUN_005f1286 | TreeManager_BuildTree, Tree_FindFirstCell, FUN_0040ee55, FUN_00457410 (+8) | «Gosub to be done.», llama a `TreeManager_BuildTree`, `Tree_FindFirstCell` |
| 0x5ee48d | `Tree_EndOfTree` | cdecl (Tree*) | `RES`: vuelve del Gosub o al menú | Tree_NextCell, FUN_005f1286 | FUN_0052c9e8, FUN_0053adb5, FUN_0053adbc, FUN_005efdd2 (+5) | «Gosub action done sucessfully.», «Call back to menu tryed» |
| 0x41ee26 | `TreeManager_ReactToStatus` | thiscall-like cdecl (TreeManager*, estado) | Bucle de estados: según el estado llama a `Action_React::React_To_*` | TreeManager_Step | ActionReact_ReactToAffLectureDef, ActionReact_ReactToExecFuncAppli, ActionReact_ReactToIdentificationVehicule, ActionReact_ReactToLectDef (+56) | «TreeManager::React_To_Status»; 60 llamadas a React_* |
| 0x421155 | `TreeManager_Step` | cdecl (TreeManager*) | Un paso del motor: `ActionDo_Dispatch` + `ReactToStatus` | CadManager_OneRun | ActionDo_Dispatch, TreeManager_ReactToStatus, FUN_0052c788, FUN_0052c9e8 (+2) | «End Moteur»; llamado por `CadManager_OneRun` |
| 0x41f754 | `ActionDo_Dispatch` | cdecl (TreeManager*, Cell*) | Despacha a `Action_Do::*First/*Second` según la acción de la celda | TreeManager_Step | ActionDo_MenuTreatFirst, ActionDo_TreatDefFirst, ActionDo_TreatDefSecond, ActionDo_TreatEcranInfo (+73); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@CGDIDataServer@getTarget$xqv, KERNEL32:OutputDebugStringA, USER32:MessageBoxExA | «FONCTIONNALITE NON SUPPORTEE», «Non Applicable» |

### Aplicabilidad y contexto

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x53f585 | `Applic_IsApplicable` | cdecl (Tree*, TextualElement* appl) → int | Carga `<appl>` y lo evalúa contra el contexto (**HIPÓTESIS** de detalle) | Tree_FindFirstCell, FUN_0053f80b, FUN_005f2352 | Applic_Load, FUN_004b683d, FUN_0052c96c, FUN_0053cdf2 (+5) | llama a `Applic_Load`; llamado por `Tree_FindFirstCell` |
| 0x54f44e | `Applic_Load` | cdecl (…, TextFile*, Applic*) → int | Lee `<appl>` → lista de `<pour>` | Applic_IsApplicable, ExecTextual_LoadCellBody, FUN_00540752, FUN_005408e0 | ApplFor_Load, FUN_004b683d, FUN_004b68f7, FUN_0052c844 (+2) | literales `<appl`, `<pour`, `</appl` |
| 0x54e10e | `ApplFor_Load` | cdecl (…, FOR*) → int | Lee `<pour>`: `<descr>`, `<sauf>`, `<periode>` | Applic_Load | ApplExcept_Load, FUN_0040f166, FUN_004b68f7, FUN_0052c844 (+7) | literales `<pour`, `<descr`, `<periode`, `<sauf`, `</pour` |
| 0x54ef85 | `ApplExcept_Load` | cdecl (…, SetOfExcepts*) → int | Lee `<sauf>` | ApplFor_Load | FUN_0040f166, FUN_004b68f7, FUN_0052c844, FUN_0053c075 (+5) | literales `<descr`, `<periode`, `</sauf` |
| 0x5382c4 | `Contexte_BuildDescriptorList` | cdecl (Contexte*, lista*) | Construye la lista de descriptores del contexto: `ACTIA`, `PP2000`/`MODE_INDEPENDANT`, `LANGUE_<idioma>`, `V4`, campos (getters en offsets 0x1c, 0x73, 0x77, 0xd2, 0xd6…) y listas | DescrList_Contains, FUN_00409a05, FUN_0053b486, FUN_0053bf47 | SM32:`Diag2000Langue::GetNomThesau`, getters del contexto (+20) | literales «ACTIA», «MODE_INDEPENDANT», «PP2000», «LANGUE_», «V4», «M_» |
| 0x53b204 | `DescrList_Contains` | cdecl (const string& descr, …) → int | Compara el descriptor con cada elemento de la lista (igualdad de cadena) | Descr_IsInContext | Contexte_BuildDescriptorList, `string::compare` | bucle 0x53b2b8–0x53b321 |
| 0x533a9d | `Descr_IsInContext` | cdecl (…) → int | **HIPÓTESIS**: `<descr>` presente en el contexto | ApplExcept_Match, ApplFor_Match | DescrList_Contains | llamadas |
| 0x53cb85 | `ApplFor_Match` | cdecl (FOR*, …) → int | **HIPÓTESIS**: evalúa un `<pour>` (sus `<descr>` y `<sauf>`) | FUN_0053d09e | ApplExcept_Match, Descr_IsInContext | llamadas |
| 0x53c259 | `ApplExcept_Match` | cdecl (SetOfExcepts*, …) → int | **HIPÓTESIS**: evalúa un `<sauf>` | ApplFor_Match, FUN_0053c6f7 | Descr_IsInContext | llamadas |
| 0x536dad | `PileContexte_Push` | cdecl (PileContexte*, Contexte*) | Apila un contexto (`<ajoutcontexte><charge>`) | FUN_00536cdc, FUN_00537ba3, FUN_00538bfa, FUN_00538ca2 (+13) | FUN_00536f8e, FUN_0066a82c | «PileContexte::Push => Begin» |
| 0x536e9d | `PileContexte_Pop` | cdecl (PileContexte*) | Desapila | FUN_0053a459 | FUN_00536f8e, FUN_0066a82c | «PileContexte::Pop => Begin» |

### Interpretación de cuerpos de celda

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x5458d9 | `ExecTextual_LoadCellBody` | cdecl (…, TextFile*, Cell*, …) → int | Interpreta el cuerpo de una celda (todas las llamadas salvo `<exec>`) | FUN_005453b1 | Applic_Load, Dtd_GetVersion, ExecTextual_LoadExec, ExecTextual_LoadExecFuncAppli (+62) | «IN : Balise <mpm>» … 60 literales de etiquetas |
| 0x53fac7 | `ExecTextual_LoadExec` | cdecl (…) → int | Interpreta `<exec>` | ExecTextual_LoadCellBody | Dtd_GetVersion, ExecTextual_LoadLectureDef, ExecTextual_LoadTestValList, FUN_0045d958 (+17) | literales `<lecturezi`, `<lecturedef`, `<effdef`, `<testglobal`, `<telecodageauto`… |
| 0x541e5c | `ExecTextual_LoadLectureDef` | cdecl (…) → int | `<lecturedef>`/`<lecturedefGPC>` + `<typelecturedef>` | ExecTextual_LoadExec | ExecTextual_LoadDef, FUN_0045a169, FUN_00481fa0, FUN_004b68f7 (+12) | «Exec_Textual_Methods::LoadLectureDef ==> …» |
| 0x542823 | `ExecTextual_LoadDef` | cdecl (…) → int | `<def typedef caract famille numfich>` + `<par>` | ExecTextual_LoadLectureDef | FUN_0040f0e1, FUN_0045794c, FUN_00482ae8, FUN_00483473 (+17) | literales `typedef`, `caract`, `famille`, `numfich` |
| 0x54acc3 | `ExecTextual_LoadMpm` | cdecl (…) → int | `<mpm>`/`<lectureparam>`: `<valeur>`, `<famille>`, `<testval>`, `<faisceau>` | ExecTextual_LoadCellBody | ExecTextual_LoadValeur, FUN_0048a509, FUN_004b68f7, FUN_0052c844 (+4) | literales |
| 0x54b826 | `ExecTextual_LoadValeur` | cdecl (…) → int | `<valeur classe>` con `<val>`, `<unit>`, `<mode>` | ExecTextual_LoadMpm, ExecTextual_LoadTelecodageConfPvn, FUN_0054b273 | FUN_0045794c, FUN_004b46c9, FUN_004b68f7, FUN_004b6cc7 (+5) | literales `classe`, `<val`, `<unit`, `<mode` |
| 0x54ab03 | `ExecTextual_LoadTestValList` | cdecl (…) → int | Lista de `<testval>` | ExecTextual_LoadExec | FUN_0045794c, FUN_004b0e35, FUN_004b46c9, FUN_004b68f7 (+4) | literales |
| 0x54ba3d | `ExecTextual_LoadTestValeur` | cdecl (…, FullParam&) → int | `<testval typetest>` | FUN_0054b027 | FUN_0045794c, FUN_004b46c9, FUN_004b68f7, FUN_004b6cc7 (+3) | «Exec_Textual_Methods::LoadTestValeur(FullParam& TheValue)» |
| 0x54c39e | `ExecTextual_LoadTestActionneur` | cdecl (…) → int | `<testactionneur(s)>`: `<type>`, `<famille>`, `<par>`, `<voie*>` | ExecTextual_LoadCellBody | Dtd_GetVersion, FUN_004b68f7, FUN_0052c844, FUN_0053130f (+9) | «Pb check : Balise </testactionneur>» |
| 0x54c9a3 | `ExecTextual_LoadExecFuncAppli` | cdecl (…) → int | `<telecodagemanuel>`, `<apprentissage>`, `<operationspecifique>` | ExecTextual_LoadCellBody | FUN_0040ee55, FUN_0045794c, FUN_004b68f7, FUN_004b6cc7 (+10) | «Pb check : Balise </telecodagemanuel> </apprentissage> </operationspecifique>» |
| 0x54bf2c | `ExecTextual_LoadTelecodageConfPvn` | cdecl (…) → int | `<telecodage>`/`<confpvn>` | ExecTextual_LoadCellBody | Dtd_GetVersion, ExecTextual_LoadValeur, FUN_004b68f7, FUN_0052c844 (+10) | «Pb check : Balise </telecodage> </confpvn>» |
| 0x550dc4 | `TreeTextual_ParToSheet` | cdecl (…) → int | `<par>` → cadena interna `$PH$n`/`$TL$`/`$PR$` y texto expandido | FUN_00483d27, FUN_00550ba9, FUN_00550c19 | FUN_0040e6a4, FUN_0040f0e1, FUN_004b68f7, FUN_0052c844 (+8); SM32:@SM_GlobalExternalData@gObj$qv | «ParTextual_To_Sheet => str_raw_tmp = …»; trazas 465–482 |

### Action_Do / Action_React

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x4041bd | `ActionDo_UsualTreatFirst` | cdecl (…) | Celda ordinaria: muestra textos; si hay llamada, la encola | ActionDo_Dispatch, ActionDo_TreatExecFuncAppliFirst, ActionDo_TreatLectureParamFirst, ActionDo_TreatLectureParamSecond (+20) | FUN_0040132f, FUN_004055df, FUN_0040e6a4, FUN_0040ee55 (+20); SM32:@GetDicoPhrase$ql | «Action_Do::Usual_TreatFirst» |
| 0x4055e6 | `ActionDo_MenuTreatFirst` | cdecl (…) | Celda `MULTI`: muestra el menú | ActionDo_Dispatch | FUN_004055df, FUN_0040e6a4, FUN_0048d849, FUN_0048efa8 (+11); KERNEL32:lstrcmpiA | «Action_Do::Menu_TreatFirst()» |
| 0x402bf3 | `ActionDo_TreatDefFirst` | cdecl (…) | `<lecturedef>`: decide estrategia (`ActivateLectDefComplete`, `isNewLectDefEcuCompatible`) | ActionDo_Dispatch | FUN_0040132f, FUN_0040167c, FUN_0045cd86, FUN_0048d849 (+15); ACTDIAL:@LoadSetupPath$qpxcrx6stringr6string, BDDMOTR:@BdD_LectDefCompatibility@isNewLectDefEcuCompatible$qrx6stringri, BDDMOTR:@Requete_BdD@$bctr$qv, BDDMOTR:@Requete_BdD@$bdtr$qv (+2) | «Action_Do::Exec_TreatDefFirst ==> BEGIN» |
| 0x403472 | `ActionDo_TreatDefSecond` | cdecl (…) | Tras la lectura de averías | ActionDo_Dispatch | Tree_NextCell, FUN_00402495, FUN_004055df, FUN_0040cdb6 (+14); ACTDIAL:@FacadeClientHistoric@$bctr$qv, ACTDIAL:@FacadeClientHistoric@$bdtr$qv, ACTDIAL:@FacadeClientHistoric@Pop$xq11eClientType | «Action_Do::Exec_TreatDefSecond» |
| 0x405a44 | `ActionDo_TreatLectureParamFirst` | cdecl (…) | `<mpm>`: prepara la tarjeta `_LECTPAR` | ActionDo_Dispatch | ActionDo_UsualTreatFirst, FUN_0040ee55, FUN_0045cd86, FUN_004607be (+10) | «Action_Do::Exec_Treat_LectureParamFirst» |
| 0x4060d0 | `ActionDo_TreatLectureParamSecond` | cdecl (…) | Fin de `<mpm>` | ActionDo_Dispatch | ActionDo_UsualTreatFirst, FUN_0040e6a4, FUN_005efdd2 | «… LectureParamSecond» |
| 0x4061ef | `ActionDo_TreatTelecodageFirst` | cdecl (…) | `<telecodage>` | ActionDo_Dispatch | ActionDo_UsualTreatFirst, FUN_0040e6a4, FUN_0045cd86, FUN_0048d849 (+7) | «… TelecodageFirst» |
| 0x4063e1 | `ActionDo_TreatTelecodageSecond` | cdecl (…) | Fin de `<telecodage>` | ActionDo_Dispatch | FUN_0040e6a4, FUN_005efdd2 | «… TelecodageSecond» |
| 0x406468 | `ActionDo_TreatTestActFirst` | cdecl (…) | `<testactionneur>`: prepara la tarjeta `_TESTACT` | ActionDo_Dispatch, FUN_0040b429 | ActionDo_UsualTreatFirst, FUN_0040e6a4, FUN_0040ee55, FUN_0045cd86 (+15) | «Action_Do::Exec_Treat_TestActFirst» |
| 0x407e9e | `ActionDo_TreatTestActSecond` | cdecl (…) | Fin de prueba de actuador | ActionDo_Dispatch | FUN_0040810a, FUN_0040e6a4, FUN_0053bdff, FUN_005efdd2 (+1) | «… TestActSecond» |
| 0x40773a | `ActionDo_TreatExecFuncAppliFirst` | cdecl (…) | `<telecodagemanuel>`/`<apprentissage>`/`<operationspecifique>`: tarjeta `_EXEC_FUNC_APPLI` | ActionDo_Dispatch | ActionDo_UsualTreatFirst, FUN_0040ee55, FUN_0045cd86, FUN_0048d849 (+8) | «… ExecFuncAppliFirst --> IN» |
| 0x408004 | `ActionDo_TreatExecFuncAppliSecond` | cdecl (…) | Fin de función aplicativa | ActionDo_Dispatch | FUN_005efdd2, FUN_0066a82c | «… ExecFuncAppliSecond» |
| 0x4081c8 | `ActionDo_TreatTestGlobalFirst` | cdecl (…) | `<testglobal>` | ActionDo_Dispatch | FUN_004055df, FUN_0040ee55, FUN_0040efdb, FUN_0040f166 (+21); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@CContext@GetNomInterne$xqv, ACTDIAL:@CContext@SetVehiculeType$qrx6string, SM32:@GetDicoPhrase$ql | «… TestGlobalFirst» |
| 0x41afc6 | `ActionDo_TreatSurequipement` | cdecl (…) | `<surequipement>` → `SERVPSA Basket` | ActionDo_Dispatch | Tree_NextCell, FUN_00402495, FUN_0040cdb6, FUN_0040d144 (+18); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@DonneesVerrouOI@$bctr$qv, ACTDIAL:@DonneesVerrouOI@$bdtr$qv, ACTDIAL:@DonneesVerrouOI@setCodeFonctionnalite$qrx6string (+15) | imports `Servpsa.dll`, «apresmontage», «avantmontage», «envoi» |
| 0x416fc0 | `ActionDo_TreatLancePVN` | cdecl (…) | `<pvn action>` | ActionDo_Dispatch | FUN_0040e6a4, FUN_0045cade, FUN_0045cc8c, FUN_0048d849 (+13); ACTDIAL:@CApiIhmTlcdPVN@CreateInstance$qv, ACTDIAL:@CApiIhmTlcdPVN@DeleteInstance$qv, ACTDIAL:@CApiIhmTlcdPVN@GetInstance$qv, ACTDIAL:@CApiIhmTlcdPVN@insertContext$qipxc (+6) | «Action_Do::Exec_Treat_LancePVN» |
| 0x41c305 | `ActionDo_TreatEcranInfo` | cdecl (…) | `<ecraninfo>` | ActionDo_Dispatch | Tree_NextCell, FUN_0040e6a4, FUN_0066a82c | «Action_Do::Exec_TreatEcranInfo»; traza 436 |
| 0x448075 | `ActionReact_ReactToLectDef` | cdecl (…) | Resultado de lectura de averías | TreeManager_ReactToStatus | Tree_NextCell, FUN_00402495, FUN_004055df, FUN_0040cdb6 (+25) | «Action_React::React_To_LectDef» |
| 0x453c85 | `ActionReact_ReactToAffLectureDef` | cdecl (…) | Muestra averías y textos | TreeManager_ReactToStatus | TreeManager_GotoMenu0000, Tree_NextCell, FUN_0040132f, FUN_0040167c (+38); ACTDIAL:@FacadeClientHistoric@$bctr$qv, ACTDIAL:@FacadeClientHistoric@$bdtr$qv, ACTDIAL:@FacadeClientHistoric@Push$xq11eClientTyperx6stringxi, SM32:@CSentenceExpander@$bctr$qv (+5) | «… React_To_AffLectureDef» |
| 0x44c3d7 | `ActionReact_ReactToLectureParam` | cdecl (…) | Resultado de `<mpm>` | TreeManager_ReactToStatus | ActionDo_UsualTreatFirst, Tree_NextCell, FUN_00402495, FUN_0040cdb6 (+33); SM32:@GetDicoPhrase$ql, SM32:@SM_GlobalExternalData@gObj$qv | «… React_To_LectureParam» |
| 0x44fc6d | `ActionReact_ReactToExecFuncAppli` | cdecl (…) | Resultado de función aplicativa: sí/no → `Next_Cell` | TreeManager_ReactToStatus | ActionDo_UsualTreatFirst, Tree_NextCell, FUN_00402495, FUN_0040cdb6 (+29); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, SM32:@GetDicoPhrase$ql, USER32:PostQuitMessage | «CteAnswerYes», «CteAnswerNo», «Next_Cell == 0 !!!!!» |
| 0x43e4dc | `ActionReact_ReactToTestGlobal` | cdecl (…) | Resultado del test global | TreeManager_ReactToStatus | TreeManager_GotoMenu0000, Tree_NextCell, FUN_00402495, FUN_0040cdb6 (+52); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@CContext@SetCalculatorType$qrx6string, ACTDIAL:@CContext@SetMotorType$qrx6string, ACTDIAL:@FacadeClientHistoric@$bctr$qv (+3) | «… React_To_TestGlobal» |
| 0x42154c | `ActionReact_ReactToIdentificationVehicule` | cdecl (…) | Identificación del vehículo (contexto: km, motor…) | TreeManager_ReactToStatus | FUN_0040e6a4, FUN_0040ee55, FUN_0040f0e1, FUN_004353fd (+24); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@CContext@SetKM$qrx6string, ACTDIAL:@CContext@SetMotorType$qrx6string, ACTDIAL:@CContext@SetNomInterne$qrx6string (+11) | «… React_To_IdentificationVehicule»; traza 1509 |
| 0x44b110 | `ActionReact_ReactToMenuItem` | cdecl (…) | Elección en un menú `MULTI` (`<mitem>`/`<mitemcell>`) | TreeManager_ReactToStatus | TreeManager_GotoMenu0000, Tree_GotoCell, FUN_00402495, FUN_0040cdb6 (+30); ACTDIAL:@FacadeClientHistoric@$bctr$qv, ACTDIAL:@FacadeClientHistoric@$bdtr$qv, ACTDIAL:@FacadeClientHistoric@Push$xq11eClientTyperx6stringxi, ACTDIAL:@FacadeClientHistoric@isSessionFlagUp$xqv (+5) | «Cellule MItemCell», «pLinkedCell != NULL» |

### Tarjetas COM y frontera con FNCCOM/COMMVEH

| Dirección | Nombre | Prototipo | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x47a72e | `CadManager_OneRun` | cdecl (CAD_Manager*) | Ejecuta un paso del motor y, si hay tarjeta, la COM | FUN_00597e2b, FUN_0059ffd6 | CadManager_Trace, TreeManager_Step, FUN_0040e6a4, FUN_0048d849 (+8); ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv, BDS52F:@TMsgThread@PumpWaitingMessages$qv, OWL52F:@TWindow@SendMessageA$quiuil | «CAD_Manager::OneRun -- operation de COM demandee»; traza |
| 0x47a1aa | `CadManager_Trace` | cdecl (CAD_Manager*) | Traza de peticiones a la IHM | CadManager_OneRun | CadManager_TraceParamReturned, FUN_0040ee55, FUN_00471813, FUN_004fa486 (+4); KERNEL32:lstrcmpiA | «CAD_Manager::trace(): %d requests» |
| 0x46e9d1 | `CadManager_TraceParamReturned` | cdecl (…) | Trata el valor devuelto por la IHM | CadManager_Trace, FUN_0055629e, FUN_005574fd, FUN_00566497 (+1) | FUN_0040e6a4, FUN_0040ee55, FUN_004609e4, FUN_00460bdd (+54); OLDIAL:@VariableAssociee@GetLibelle$xqv, OLDIAL:@VariableAssociee@GetUnite$xqv, OLDIAL:@VariableAssociee@GetValeur$xqv, XMLTRACE:@InfoClient@GetConstatation$xqv (+7) | «CAD_Manager::trace_param_returned» |
| 0x4f811d | `ComManager_CardManagement` | cdecl (COM_Manager*, IdCard*) | Tarjeta → método virtual (+0x18…+0x98) | — | FUN_0048e235, FUN_0048eaa3, FUN_0066a82c | literales «IdCard::_LECTUREZI ==> Begin» … y `call [reg+off]` |
| 0x4facda | `ComManagerReel_Run` | cdecl (COM_Manager_REEL*) | Bucle de la COM real | — | FUN_0048e15c, FUN_004f730f, FUN_0066a82c | «void COM_Manager_REEL::Run() ==> Begin» |
| 0x4fade2 | `ComManagerReel_EtablirSessionVehicule` | cdecl (COM_Manager_REEL*, …) → BOOL | Abre sesión vehículo (`COM_VehiculeOpen`) | ComManagerReel_GetFamillesTestGlobal, ComManagerReel_RunComPvn, ComManagerReel_RunEffDef, ComManagerReel_RunExecFuncAppli (+21) | ComWrap_CalcClose, ComWrap_VehiculeOpen, GestCad_WaitComEnd, FUN_0040e6a4 (+9) | «EtablirSessionVehicule( )=> Begin»; traza 2380 |
| 0x4fb4b9 | `ComManagerReel_EtablirSessionCalculo` | cdecl (COM_Manager_REEL*, …) → BOOL | Abre la centralita de la familia (`COM_CalcOpen`) | ComManagerReel_GetFamillesTestGlobal, ComManagerReel_RunComPvn, ComManagerReel_RunEffDef, ComManagerReel_RunExecFuncAppli (+20) | ComWrap_CalcClose, ComWrap_CalcOpen, ComWrap_GetResult, GestCad_WaitComEnd (+10) | «EtablirSessionCalculo»; traza 2492 |
| 0x50d950 | `ComManagerReel_RunIdentification` | cdecl (…) | Identificación del vehículo / modo degradado | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, ComManagerReel_GetFamillesTestGlobal, ComWrap_CalcExecFunc (+23); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@CGDIDataServer@getToolTitle$xqv, ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv (+24) | «COM_Manager_REEL::Run ===> Début Identification du véhicule» |
| 0x510ba9 | `ComManagerReel_RunLectureZI` | cdecl (…) | Tarjeta `_LECTUREZI` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0040e6a4 (+5); ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv | literal «LECTUREZI» 0x511397 |
| 0x50be85 | `ComManagerReel_RunLectureDef` | cdecl (…) | Tarjeta `_LECTUREDEF` | — | AutomateRecupDef_Execute, AutomateRecupDef_Factory, ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule (+14); ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv | «runLectureDef => Récupération des défauts» |
| 0x50c506 | `ComManagerReel_RunEffDef` | cdecl (…) | Tarjeta `_EFFDEF` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0040e6a4 (+6); ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv, BDDMOTR:@BdD_JDD@getJDDPhase$qrx6string, BDDMOTR:@Requete_BdD@$bctr$qv (+3) | «COM: EFFDEF: Ouverture session COM KO» |
| 0x50c772 | `ComManagerReel_RunLectPar` | cdecl (…) | Tarjeta `_LECTPAR` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0040e6a4 (+12); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@DonneesVerrouOI@$bctr$qv, ACTDIAL:@DonneesVerrouOI@$bdtr$qv, ACTDIAL:@DonneesVerrouOI@setCodeFonctionnalite$qrx6string (+10) | «COM: LECTPAR: …», import `MPMEcran` |
| 0x5111c8 | `ComManagerReel_RunTestAct` | cdecl (…) | Tarjeta `_TESTACT` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0040e6a4 (+7); ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv | «COM: TESTACT: …», llamada 0x511446 |
| 0x51155b | `ComManagerReel_RunExecFuncAppli` | cdecl (…) | Tarjeta `_EXEC_FUNC_APPLI` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0040e6a4 (+9); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@DonneesVerrouOI@$bctr$qv, ACTDIAL:@DonneesVerrouOI@$bdtr$qv, ACTDIAL:@DonneesVerrouOI@setCodeFonctionnalite$qrx6string (+8) | «eTelecodageManuel», «eApprentissage», «eOperationSpecifique» |
| 0x507d51 | `ComManagerReel_RunLanceTelecodage` | cdecl (…) | Tarjeta `_LANCE_TELECODAGE` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0040e6a4 (+11); ACTDIAL:@ACTDIAL_GlobalExternalData@gObj$qv, ACTDIAL:@DonneesVerrouOI@$bctr$qv, ACTDIAL:@DonneesVerrouOI@$bdtr$qv, ACTDIAL:@DonneesVerrouOI@setCodeFonctionnalite$qrx6string (+7) | «COM : demande de telecodage via SGML» |
| 0x512612 | `ComManagerReel_RunComPvn` | cdecl (…) | Tarjeta `_LANCE_PVN` | — | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, GestCad_ExecCalcFunction, FUN_0045c5e4 (+11); ACTDIAL:@CApiIhmTlcdPVN@GetInstance$qv, ACTDIAL:@CApiIhmTlcdPVN@readContext$qipci, ACTDIAL:@SourisAttente$qv, ACTDIAL:@SourisNormale$qv (+1) | «COM_Manager_REEL::runComPvn» |
| 0x4fd365 | `ComManagerReel_GetFamillesTestGlobal` | cdecl (…) | Familias del test global | ComManagerReel_RunIdentification, FUN_004fe5d7, FUN_00508655 | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, ComWrap_GetResult, GestCad_WaitComEnd (+10) | «GetFamillesTestGlobal» |
| 0x4ebefc | `ComManagerReel_DeterminerTypeLectDef` | cdecl (…) | BSI anfitriona o sistema centralizado (BECB) | AutomateRecupDef_Execute | FUN_0040e6a4, FUN_0042f7b4, FUN_0052b4f0, FUN_0052b672 (+11); ACTDIAL:@LoadSetupVar$qpxcrx6stringr6string, BDDMOTR:@BdD_SatelliteECU@isSatelliteEcu$qrx6stringt1ri, BDDMOTR:@Requete_BdD@$bctr$qv, BDDMOTR:@Requete_BdD@$bdtr$qv (+6) | «DeterminerTypeLectDef, système hôte (type BSI)» |
| 0x4e993c | `AutomateRecupDef_Execute` | cdecl (…) | Ejecuta la lectura de averías (DVA) y les pone texto | ComManagerReel_RunLectureDef | ComManagerReel_DeterminerTypeLectDef, LibelleDefaut_ctor, FUN_0040e6a4, FUN_004a2ba9 (+3); FNCGPC:@FiltrageDefauts@Initialiser$qrx6stringt1 | «CAutomateRecupererDefautsDeLaCOM::execute…» |
| 0x4f0053 | `AutomateRecupDef_Factory` | cdecl (…) | Elige estrategia de lectura de averías | ComManagerReel_RunLectureDef | FUN_0040e6a4, FUN_004ecc67, FUN_004ed64a, FUN_004ed8cf (+2) | «LECT_DEF_STANDARD», «LECT_DEF_COMPLETE», «LECT_DEF_TG», «LECT_DEF_PVN» |
| 0x4e558c | `LibelleDefaut_ctor` | cdecl (LibelleDefaut*, nomInterne, calculo, typeMoteur) | Busca en `MENU_DEF` la tabla de textos de avería y la carga | AutomateRecupDef_Execute | LibelleDefaut_IsGpcSource, LibelleDefaut_LoadTable, FUN_0040e6a4, FUN_0066a82c; BDDMOTR:@BdD_MenuLectDef@getNomMenu$qrx6stringt1t1r6string, BDDMOTR:@Requete_BdD@$bctr$qv, BDDMOTR:@Requete_BdD@$bdtr$qv, BDDMOTR:@Requete_BdD@close$qv (+1) | «LibelleDefaut::LibelleDefaut (%s, %s, %s)», import `BdD_MenuLectDef::getNomMenu` |
| 0x4e5ea3 | `LibelleDefaut_LoadTable` | cdecl (…) | Carga el árbol de la tabla de averías | LibelleDefaut_ctor | Tree_ResolveFilePath, FUN_0040e6a4, FUN_0052de5c, FUN_0052f65c (+1) | llama a `Tree_ResolveFilePath` |
| 0x4e5923 | `LibelleDefaut_IsGpcSource` | cdecl (…) → int | ¿Tabla `<lecturedefGPC>`? | LibelleDefaut_ctor | FUN_0066a82c | literal `<lecturedefGPC`; «Flag GPC : %s» |
| 0x4ed966 | `AutomateTG_RecupererDefautsDeLaCom` | cdecl (…) | Test global: `LECTDEF` por centralita | — | ComWrap_CalcExecFunc, ComWrap_GetResult, GestCad_WaitComEnd, FUN_0040e6a4 (+1) | literal «LECTDEF» 0x4ed990 |
| 0x4f7330 | `ComManager_ExtractTag` | cdecl (const string& res, const string& tag, string* v1, string* v2) → int | Extrae `$XX$valor` del resultado de `LECTUREZI` | FUN_004f7866, FUN_004f7a7b, FUN_005169aa | FUN_0040e6a4, FUN_0066a82c | «COM_Manager::ExtractTag: Descripteur non trouve» |
| 0x520a38 | `GestCad_ExecCalcFunction` | cdecl (int hCalc, string* res, const char* func, int código, const char* param, int lgParam) → int | Ejecuta una función del CAL por nombre y recoge el resultado | ComManagerReel_RunComPvn, ComManagerReel_RunEffDef, ComManagerReel_RunExecFuncAppli, ComManagerReel_RunLanceTelecodage (+14) | ComWrap_CalcExecFunc, ComWrap_GetResult, GestCad_WaitComEnd, FUN_0040e6a4 (+1) | «Exécution de la fonction %s avec parametre %s»; `GESTCAD.CPP` |
| 0x521d82 | `GestCad_WaitComEnd` | cdecl (int h, …) → int | Espera el fin de la operación COM (**HIPÓTESIS**) | AutomateTG_RecupererDefautsDeLaCom, ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule, ComManagerReel_GetFamillesTestGlobal (+19) | ComWrap_GetStatus, FUN_0040e6a4 | llama a `ComWrap_GetStatus` |
| 0x4bda3b | `ComWrap_CalcExecFunc` | cdecl (Com* gCom, int h, const char* func, const char* param, int lg) → int | → `DllComDynamique::CalcExecFunc(const int, const char*, const char*, const int)` | AutomateTG_RecupererDefautsDeLaCom, ComManagerReel_RunIdentification, GestCad_ExecCalcFunction, FUN_004bde50 (+16) | FNCCOM:@DllComDynamique@CalcExecFunc$qxipxct2xt1 | 0x4bda4a |
| 0x4bd987 | `ComWrap_VehiculeOpen` | cdecl (Com*, const char* veh, const char* serie, …, T_TypePrise) | → `DllComDynamique::VehiculeOpen` | ComManagerReel_EtablirSessionVehicule | FNCCOM:@DllComDynamique@VehiculeOpen$qpxct1t1x11T_TypePrise | import `@DllComDynamique@VehiculeOpen$qpxct1t1x11T_TypePrise` |
| 0x4bd9ae | `ComWrap_CalcOpen` | cdecl (Com*, int hVeh, const char* familia, const char* nombre) | → `DllComDynamique::CalcOpen` | ComManagerReel_EtablirSessionCalculo | FNCCOM:@DllComDynamique@CalcOpen$qxipxct2 | import `…CalcOpen$qxipxct2` |
| 0x4bd9c4 | `ComWrap_CalcClose` | cdecl (Com*, int h) | → `DllComDynamique::CalcClose` | ComManagerReel_EtablirSessionCalculo, ComManagerReel_EtablirSessionVehicule | FNCCOM:@DllComDynamique@CalcClose$qxi | import |
| 0x4bd9d2 | `ComWrap_GetResult` | cdecl (Com*, int h, char* buf, int tam) | → `DllComDynamique::GetResult` | AutomateTG_RecupererDefautsDeLaCom, ComManagerReel_EtablirSessionCalculo, ComManagerReel_GetFamillesTestGlobal, ComManagerReel_RunIdentification (+30) | FNCCOM:@DllComDynamique@GetResult$qxipcxt1 | import `…GetResult$qxipcxt1` |
| 0x4bd9e8 | `ComWrap_GetStatus` | cdecl (Com*, int h, T_COM_State*, T_CMStats*, int*) | → `DllComDynamique::GetStatus` | GestCad_WaitComEnd, FUN_004bcb27, FUN_004c2c9a, FUN_004c2f59 (+6) | FNCCOM:@DllComDynamique@GetStatus$qxip11T_COM_Statep9T_CMStatspi | import |
| 0x4bdb2f | `ComWrap_OpenSessionParam` | cdecl (Com*, int, const char*) | → `DllComDynamique::OpenSessionParam` | — | FNCCOM:@DllComDynamique@OpenSessionParam$qxipxc | import |
| 0x4bdb71 | `ComWrap_OpenSession` | cdecl (Com*, T_CMStats*) | → `DllComDynamique::OpenSession` | FUN_004bd2b0 | FNCCOM:@DllComDynamique@OpenSession$qp9T_CMStats | import; traza 229–234 |
| 0x4bda72 | `ComWrap_InitialiseDVA` | cdecl (Com*) | → `DllComDynamique::Initialise` (DVA) | FUN_004ecd1e | FNCCOM:@DllComDynamique@Initialise$qv | import; traza 3381 |
| 0x4bdb05 | `ComWrap_DonneNbDefauts` | cdecl (Com*, int*) | → `Donne_Nb_Defauts` | FUN_004ecd1e | FNCCOM:@DllComDynamique@Donne_Nb_Defauts$qpi | import; traza 3389 |
| 0x4bdaab | `ComWrap_DonneDefaut` | cdecl (Com*, char*, int) | → `Donne_Defaut` | FUN_004ecd1e | FNCCOM:@DllComDynamique@Donne_Defaut$qpci | import; traza 3484 |
| 0x4bdabe | `ComWrap_DonneCodeDefaut` | cdecl (Com*, char*, int) | → `Donne_CodeDefaut` | FUN_004ecd1e | FNCCOM:@DllComDynamique@Donne_CodeDefaut$qpci | import |
| 0x4bdad1 | `ComWrap_DonneLocalisationDefaut` | cdecl (Com*, char*, int) | → `Donne_LocalisationDefaut` | FUN_004ecd1e | FNCCOM:@DllComDynamique@Donne_LocalisationDefaut$qpci | import |
| 0x4bdae4 | `ComWrap_DonneStatutDefaut` | cdecl (Com*, char*, int) | → `Donne_StatutDefaut` | FUN_004ecd1e | FNCCOM:@DllComDynamique@Donne_StatutDefaut$qpci | import |
| 0x4bdaf7 | `ComWrap_DefautPossedeVA` | cdecl (Com*, int) | → `Defaut_Possede_VA` | FUN_004ecd1e | FNCCOM:@DllComDynamique@Defaut_Possede_VA$qi | import |
| 0x4bda98 | `ComWrap_DonneNbVA` | cdecl (Com*, int*, int) | → `Donne_Nb_VA` | FUN_004ed6e7, FUN_00521bee | FNCCOM:@DllComDynamique@Donne_Nb_VA$qpii | import |
| 0x4bda7c | `ComWrap_DonneVA` | cdecl (Com*, char*, char*, char*, int, int) | → `Donne_VA` | FUN_004ed6e7, FUN_00521bee | FNCCOM:@DllComDynamique@Donne_VA$qpct1t1ii | import |

## Frontera con otros binarios

| Hacia | Cómo | Funciones de WINCAD |
|---|---|---|
| `FNCCOM.DLL` (agente CAL) | import estático de `DllComDynamique::*` | `ComWrap_*` (0x4bd987–0x4bdb71) |
| `CommVeh.dll` (agente comunicación) | **indirecto**: `FNCCOM` la carga por `FncCom.ini NomDllCom` | — |
| `CAL<n>.dll` | **indirecto**: COMMVEH (`C_Cal::ExeFnc`, `GetProcAddress("<FUNC><ID>")`) | `GestCad_ExecCalcFunction` pasa solo el nombre |
| `FNCGPC.DLL` | import estático | `AutomateRecupDef_Execute` (`FiltrageDefauts`), `RunLectPar`/`RunExecFuncAppli` (`FDB_IEA`) |
| `FNCMPM.DLL` (agente CAL) | import estático (`MPMEcran`) | `ComManagerReel_RunLectPar` |
| `SM32.DLL` | import estático (`CSentenceExpander`, `GetDicoPhrase`) | textos en toda la IHM |
| `BDDMOTR.DLL` | import estático (`Requete_BdD`, `BdD_*`) | `InfoBurDiag_Extract`, `LibelleDefaut_ctor`, `ActionDo_TreatDefFirst` |
| `Decode32.DLL` | import `@DecodeFichier$qpxc` | `Tree_LoadFromFile` |
| `ACTDIAL.DLL` / `OLDIAL.DLL` | import (diálogos, `LoadSetupPath`, `PathBuilder`, `DonneesVerrouOI`) | varias |
| `Servpsa.dll` | import (`Basket`) | `ActionDo_TreatSurequipement` |

## Pendiente

- Confirmar la combinación Y/O de `ApplFor_Match` 0x53cb85 / `ApplExcept_Match` 0x53c259 y el campo que da cada descriptor en `Contexte_BuildDescriptorList` 0x5382c4.
- `Tree_AddCell` 0x5f2c56 y la estructura `Boxe`: confirmar cómo se indexa la cuadrícula.
- `ActionDo_Dispatch` 0x41f754 (5 349 bytes): tabla completa acción → `First/Second`.
- Funciones `FUN_` frecuentes sin nombre aún: `FUN_0040e6a4` (traza tipo `printf`), `FUN_0040ee55`, `FUN_0048d849`, `FUN_0048e235` (comparación de tarjeta en `CardManagement`).
