# El motor de PP2000: `WINCAD.EXE` y sus lectores de datos

Fase 1 (arquitectura), agente «motor». Binarios: `APP/OUTILREP/EXE/WINCAD.EXE` (A), `FNCGPC.DLL` (A), `SM32.DLL` (A).
Análisis estático (Ghidra 12.2, proyecto `re_work/ghidra/fase1-motor/`, nombres en `tools/ghidra/fase1_motor_nombres.tsv`)
contrastado con las trazas reales de PP2000 que hay en la VM (`APP/OUTILREP/EXE/DbgOut*.txt`; se citan por fichero y línea; contienen VIN, que aquí se omiten).

Detalle por función: [WINCAD.EXE](../binarios/WINCAD.EXE.md), [FNCGPC.DLL](../binarios/FNCGPC.DLL.md), [SM32.DLL](../binarios/SM32.DLL.md).
Formato de los árboles: [formato-arbdiag.md](formato-arbdiag.md).

---

## 0. Respuesta corta

**Sí: WINCAD es un intérprete genérico de árboles `<arbdiag>`.** No hay lógica por vehículo ni por centralita en WINCAD:

1. Carga el árbol `.S` con un lector propio orientado a líneas (`Tree_LoadFromFile` 0x5f083c, fuente `WCELL.CPP`) y monta una cuadrícula de celdas
   (`FIRST`, `ACT`, `RES`, `TEST`, `LIEN`, `SOUS ARBRE`, `MULTI`, `TITRE ARBRE`) con posición (`poscol`,`poslig`) y destinos.
2. Ejecuta celda a celda (`Tree_NextCell` 0x5ef74d) eligiendo entre alternativas `<partdiag>` según la aplicabilidad `<appl>`.
3. Cuando una celda contiene una **llamada** (`<lecturezi>`, `<lecturedef>`, `<mpm>`, `<testactionneur>`, `<telecodagemanuel>`…), crea una
   «tarjeta» de comunicación (`IdCard`) y la ejecuta `COM_Manager_REEL`, que llama a la función del CAL **por nombre**:
   `GestCad_ExecCalcFunction(hCalc, "TESTACTIONNEUR1", …)` → `FNCCOM.DLL DllComDynamique::CalcExecFunc` → `CommVeh.dll _COM_CalcExecFunc`.
4. **WINCAD no construye `_<FUNCIÓN><ID>`.** Lo hace `COMMVEH.DLL` (`C_Cal::ExeFnc`): busca el `FUNCID` en `GPC_PP2000.FDB`
   («La FA est trouvee dans la base») y resuelve el export `_<FUNCIÓN><ID>` de `EXE\com\CAL<ECUTYID>.dll` con `GetProcAddress` (la traza imprime el nombre sin el `_`)
   (trazas `DbgOut.txt_2018-03-27_18h49.txt` 2509–2517, 2808–2830, 3402–3408). Es frontera con el agente de comunicación.

Consecuencia para el proyecto: la paridad sale de **árboles + diccionario + GPC/DSD + las funciones de cada CAL**. El intérprete de árboles se puede
reimplementar a partir de [formato-arbdiag.md](formato-arbdiag.md); lo que hace cada función `<FUNCIÓN>` está en los `CAL<n>.dll` (agente CAL).

---

## 1. Componentes

```mermaid
flowchart TD
  subgraph WINCAD["WINCAD.EXE (motor, OWL/Borland C++)"]
    BOOT["Arranque<br/>InfoBurDiag_Extract 0x526e02<br/>Setup.cad · LANGUE.INI · DICO.TXT"]
    TL["Lector de árboles<br/>Tree_ResolveFilePath 0x52e266<br/>Tree_LoadFromFile 0x5f083c"]
    TM["Motor de celdas<br/>TreeManager_ReactToStatus 0x41ee26<br/>Tree_NextCell 0x5ef74d · Tree_GotoCell 0x5efa34"]
    EX["Intérprete de cuerpos<br/>ExecTextual_LoadCellBody 0x5458d9<br/>Applic_* · PileContexte"]
    AD["Action_Do / Action_React<br/>(First/Second por tipo de llamada)"]
    CAD["CAD_Manager_OneRun 0x47a72e"]
    COM["COM_Manager_REEL<br/>ComManager_CardManagement 0x4f811d<br/>GestCad_ExecCalcFunction 0x520a38"]
    BOOT --> TL --> TM --> EX --> AD --> CAD --> COM
  end
  SM["SM32.DLL<br/>diccionario DBZ + CSentenceExpander"]
  GPC["FNCGPC.DLL<br/>consultas a GPC_PP2000.FDB"]
  MPM["FNCMPM.DLL<br/>pantallas MPM (agente CAL)"]
  BDM["BDDMOTR.DLL<br/>PP2000V1.FDB / BASEMOTR"]
  DEC["Decode32.DLL<br/>árboles cifrados (MDTEP)"]
  ACT["ACTDIAL.DLL / OLDIAL.DLL<br/>diálogos, PathBuilder, verrou OI"]
  FNCCOM["FNCCOM.DLL<br/>DllComDynamique (agente CAL)"]
  CV["CommVeh.dll<br/>_COM_* (agente comunicación)"]
  CAL["EXE/COM/CAL&lt;n&gt;.dll<br/>_&lt;FUNC&gt;&lt;ID&gt;"]
  WINCAD --> SM
  WINCAD --> GPC
  WINCAD --> MPM
  WINCAD --> BDM
  TL --> DEC
  WINCAD --> ACT
  COM --> FNCCOM -->|"LoadLibrary (FncCom.ini NomDllCom)"| CV -->|"LoadLibrary + GetProcAddress"| CAL
  GPC --> FDB1[("GPC_PP2000.FDB")]
  BDM --> FDB2[("PP2000V1.FDB · BASEMOTR.FDB")]
  SM --> DBZ[("Dico/THESAUxx.DBZ")]
  TL --> S[("menu/ · Doc/ · more/ · MDTEP/")]
```

Imports estáticos de WINCAD (tabla de importación, `tools/pp2000_pe_exports.py --imports`): `cw3230`, `OWL52f`, `bds52f` (runtimes Borland),
`SM32`, `Stream32` (trazas), `Actdial`, `OlDial`, `BddMotr`, `FncGPC`, `FncMPM`, `FncCOM`, `ServPSA`, `Distance`, `XmlTrace`, `ActBD48F`,
`RtTool48`, `File32`, `FncXML48`, `HTML48`, `Accost48`, `KeyMgt48`, `DefLog48`, `XmlJdd48`, `XML2TXT48`, `Decode32`, `MpmLog48`, `IrMid48`
y Win32. **No importa `CommVeh.dll` ni ningún CAL.**

---

## 2. Pregunta 1: el intérprete de árboles

### 2.1 Carga

| Paso | Función (WINCAD) | Evidencia |
|---|---|---|
| Nombre lógico → ruta (`MENUxxyy` → `MENU\xx\MENUxxyy.S`; `MENU__A__B__X` → `MENU\A\B\…`; `more`, `tep`, `Doc`) | `Tree_ResolveFilePath` 0x52e266 | cadenas «Open CAD File : », «Fichier 32 Bits : », «menu», «more», «tep», «dia», «.S» en la función; trazas 401–404, 1946–1949 |
| Abrir y leer por líneas | `TextFile_Open` 0x52c5d9, `TextFile_ReadLine` 0x52c712 (**HIPÓTESIS** de nombre) | llamadas desde `Tree_LoadFromFile` (0x5f0915, 0x5f0936…) |
| Descifrar si hace falta | `DECODE32 @DecodeFichier$qpxc` | 0x5f0899, fichero temporal `.DCO` y `_unlink` 0x5f092f |
| Reconocer `<arbdiag`, `<appl`, `<tarb`, `<fonct`, `<cel`, `<partdiag`, `</partdiag`, `</cel>` | `Tree_LoadFromFile` 0x5f083c | comparaciones con `Str_StartsWith` 0x4b6952 en 0x5f09ed…0x5f1226 |
| Tipo de celda por la etiqueta | `Cell_TypeNameFromTagLine` 0x4b69a6 | `<act`→`ACT`, `<result`→`RES`, `<debut`→`FIRST`, `<mlien`→`MULTI`, `<lien`→`LIEN`, `<sarbre`→`SOUS ARBRE`, `<test`→`TEST`, `<titrearbre`→`TITRE ARBRE`, si no `NOTYPE` |
| Atributos de la celda | `Cell_CreateFromTagLine` 0x45696c, `CellAttrNames_ctor` 0x457edb | tabla `poslig, poscol, destl, destc, destouil, destouic, destnonl, destnonc` |
| Guardar el cuerpo como texto | `Tree_LoadElementBody` 0x5f067b → `TextualElement_ctor` 0x4b6565 | objeto de 0x21 bytes por elemento |
| `<partdiag>` | `PartDiag_ctor` 0x5f1c8c (0x48 bytes) | 0x5f0da6 |
| Insertar en la cuadrícula | `Tree_AddCell` 0x5f2c56 (**HIPÓTESIS**) | 0x5f0ff6, 0x5f11f1 |

Estructuras (lo que se puede afirmar):

- **Árbol** (`Tree`, `WCELL.CPP`): nombre, título (`<tarb>`), aplicabilidad global, lista de celdas y de `partdiag`, posición actual, pila de Gosub.
- **Celda** (`PrimitivCell`/`TreeCell`, cadenas «From Class Primitiv Cell» 0x5f14af y «FROM class Tree Cell» 0x5f213f): tipo, (`poscol`,`poslig`),
  destinos según tipo, `nomfichier` (LIEN/SARB), cuerpo textual.
- **Caja** (`Boxe`, «Number of Cell(s) inside Boxe» 0x5f2498): agrupa las celdas alternativas de una misma posición (**HIPÓTESIS**).
- Tipos internos: cadenas globales inicializadas en `CellTypeNames_Init` 0x5f196d (`NOTYPE`, `TITRE ARBRE`, `SOUS ARBRE`, `FIRST`, `LIEN`,
  `MULTI`, `ACT`, `TEST`, `RES`, `GOSUB`, `UNDEFINED` en 0x739890…0x7398b0 y 0x739864/0x739868).

### 2.2 Ejecución

- `TreeManager_ReactToStatus` 0x41ee26 es el bucle de estados (traza «TreeManager::React_To_Status» en cada paso).
- Cada tipo de llamada se trata en dos tiempos: `Action_Do::*First` (preparar y pedir la COM) y `*Second` / `Action_React::React_To_*` (tratar el resultado y elegir la siguiente celda).
  Ejemplos: `ActionDo_TreatTestActFirst` 0x406468, `ActionDo_TreatTestActSecond` 0x407e9e, `ActionDo_TreatDefFirst` 0x402bf3,
  `ActionDo_TreatLectureParamFirst` 0x405a44, `ActionDo_TreatExecFuncAppliFirst` 0x40773a, `ActionReact_ReactToExecFuncAppli` 0x44fc6d
  («CteAnswerYes»/«CteAnswerNo» → `Next_Cell`).
- Avance: `Tree_NextCell` 0x5ef74d compara el tipo de la celda actual con las cadenas globales y despacha (tabla en [formato-arbdiag.md §3](formato-arbdiag.md#3-celdas-coordenadas-y-saltos)).
  Después, mientras la nueva celda sea `LIEN` o `SOUS ARBRE`, la sigue (bucle 0x5ef9a4–0x5efa1e).
- Subárboles: `Tree_Gosub` 0x5ef1d0 carga el árbol hijo y apila el retorno; `Tree_EndOfTree` 0x5ee48d desapila al llegar a `RES`.
- Celda inicial: `Tree_FindFirstCell` 0x5edffe busca la `<debut>` aplicable (mensajes «SGML PART OK APPL FIRST CELL», «… CAN NOT MATCH APPL …»).
- Cuerpos: `ExecTextual_LoadCellBody` 0x5458d9 interpreta el texto guardado de la celda y reconoce `<par>`, `<lis>`, `<exec>`, `<ajoutcontexte>`,
  `<mpm>`, `<lectureparam>`, `<testactionneur(s)>`, `<telecodage(manuel)>`, `<apprentissage>`, `<operationspecifique>`, `<confpvn>`,
  `<pvn>`, `<surequipement>`, `<tchgtcalclocal>`, `<partdiag>`… (trazas «IN : Balise <mpm>» / «OUT : Balise <mpm>»). Las de `<exec>` van en
  `ExecTextual_LoadExec` 0x53fac7 (`lecturezi`, `lectureziflash`, `lecturedef`, `lecturedefGPC`, `effdef`, `effacementdef`, `testglobal`,
  `testglobalPVN`, `identification`, `tchgtcalcdistance`, `telecodageauto`).

### 2.3 Aplicabilidad

`<partdiag><appl><pour><descr>…</descr><sauf>…</sauf></pour></appl>`: se carga con `Applic_Load` 0x54f44e / `ApplFor_Load` 0x54e10e /
`ApplExcept_Load` 0x54ef85 y se evalúa contra el **contexto** (`Contexte`, `WCONTEXT.CPP`) y la pila de contextos (`PileContexte_Push/Pop`).
Un `<descr>` se cumple si es igual a uno de los descriptores del contexto: `DescrList_Contains` 0x53b204 construye la lista
(`Contexte_BuildDescriptorList` 0x5382c4: `ACTIA`, `PP2000`/`MODE_INDEPENDANT`, `LANGUE_<idioma>`, `V4` y los campos del contexto) y compara
cadena a cadena; la usan `ApplFor_Match` 0x53cb85 (`<pour>`) y `ApplExcept_Match` 0x53c259 (`<sauf>`).
Semántica Y dentro de `<pour>`, O entre `<pour>`, exclusión con `<sauf>`: **HIPÓTESIS fuerte** (datos), ver [formato-arbdiag.md §4](formato-arbdiag.md#4-aplicabilidad-partdiag-appl-pour-sauf).

### 2.4 Etiquetas reconocidas

No hay una tabla única: cada función compara las líneas con literales `"<etiqueta"` / `"</etiqueta"` (región 0x2f0000–0x2f8000 del fichero).
Cruce de las 127 etiquetas distintas que aparecen en `menu/`, `more/` y `Doc/` (`tools/fase1_motor_arbdiag_tags.py`) con las cadenas de WINCAD:

- **114** aparecen como literal de apertura `<etiqueta`. La gramática de cada una está en [formato-arbdiag.md](formato-arbdiag.md).
- 6 solo aparecen como cierre (`</retour`, `</ok`, `</notok`, `</pays`, `</typetourisme`, `</typeutilitaire`): se leen dentro de su padre
  (`<effdef>`, `<choixpays>`, `<listetype>`).
- 7 no aparecen como literal `<etiqueta` en **ningún** `.DLL`/`.EXE` de `EXE/` (`<inform>`, `<multimetre>`, `<oscilloscope>`, `<schematique>`,
  `<scopetalon>`, `<sondeo2>`, `<typeprise>`; las palabras sueltas `typeprise`/`schematique` solo salen en nombres de tipos C++ y en SQL).
  Son de los menús de medida `menu/M0/MENUM00*.S` (sonda, osciloscopio). **HIPÓTESIS**: WINCAD salta las etiquetas que no conoce.
- En WINCAD hay literales sin uso en los datos: `<HU>`, `<visumemotep>`, `<typelecturedef>` (1–2 usos) y los de las DTD de informes XML (`<IdCard>`, `<CTrDef>`…), que no son de árboles.

---

## 3. Pregunta 2: despacho de las etiquetas de llamada

### 3.1 Del árbol a la tarjeta COM

Cada llamada genera una tarjeta (`IdCard`) que `CAD_Manager_OneRun` 0x47a72e («operation de COM demandee») entrega a `COM_Manager_REEL`.
`ComManager_CardManagement` 0x4f811d llama al método virtual correspondiente (desplazamiento en la vtable entre paréntesis):

| Etiqueta del árbol | Tarjeta (`IdCard::`) | Método de `COM_Manager_REEL` | Función CAL pedida (nombre) | Evidencia |
|---|---|---|---|---|
| `<lecturezi>` | `_LECTUREZI` (+0x1c) | `RunLectureZI` 0x510ba9 | `LECTUREZI` (y `INITDIAG` al abrir) | literal «LECTUREZI» empujado antes de `GestCad_ExecCalcFunction` (0x511397); traza 2885–2887 «P:funcname : LECTUREZI» |
| `<lectureziflash>` | `_LECTUREZIFLASH` (+0x20) | — | `LECTUREZIFLASH` | fuera de alcance (telecarga) |
| `<lecturedef>`, `<lecturedefGPC>` | `_LECTUREDEF` (+0x24) | `RunLectureDef` 0x50be85 → `AutomateRecupDef_Execute` 0x4e993c | `LECTDEF` vía API DVA (`Initialise_DVA`, `Ouvre_Session`, `Donne_Nb_Defauts`, `Donne_Defaut`…) | traza 3381–3443: `ExeFnc("LECTDEF")` → `GetProcAddress('LECTDEF6316')` |
| `<effdef>`, `<effacementdef>` | `_EFFDEF` (+0x28) | `RunEffDef` 0x50c506 | `EFFDEF` | traza 3959–3971 «P:funcname : EFFDEF» → `EFFDEF1271` |
| `<mpm>`, `<lectureparam>` | `_LECTPAR` (+0x2c) | `RunLectPar` 0x50c772 (+ `FNCMPM MPMEcran`) | valor de `<valeur classe=…>` (`MESUREPARAMETREn`, `IDENTIFICATION`…) | `MPMEcran::MPMEcran(int)` importado en 0x50c772 |
| `<testactionneur>`, `<testactionneurs>` | `_TESTACT` (+0x30) | `RunTestAct` 0x5111c8 | valor de `<type>` (`ACTxxx`, `TESTACTIONNEURn`) | 0x51143e: empuja el nombre leído del objeto (+0x5d) y llama a `GestCad_ExecCalcFunction` |
| `<telecodagemanuel>`, `<apprentissage>`, `<operationspecifique>` | `_EXEC_FUNC_APPLI` (+0x34) | `RunExecFuncAppli` 0x51155b | valor de `<type>` (`TELxxx`, `APPRENTISSAGEn`) o atributo `fonction` | cadenas «eTelecodageManuel», «eApprentissage», «eOperationSpecifique», «Lecture ZI complémentaire»; hace antes una `LECTUREZI` y pide el «verrou OI» (`ACTDIAL DonneesVerrouOI`) |
| `<telecodageauto>`, `<configtelecodageauto>` | `_LANCE_TELECODAGE` (+0x90) | `RunLanceTelecodage` 0x507d51 | `LECTUREZI` + telecodificación por base (`Servpsa`, PP2000V1 `TLCD*`) | «COM : demande de telecodage via SGML» |
| `<pvn action>` | `_LANCE_PVN` (+0x18), `_PVN_CONTACT` (+0x98) | `RunComPvn` 0x512612 | según acción (`dcustart`…) | — |
| `<surequipement>` | (sin tarjeta COM) | `ActionDo_TreatSurequipement` 0x41afc6 → `SERVPSA Basket` | — | imports de `Servpsa.dll` en la función |
| `<testglobal>` | `_IDENTIFICATION`/`_LECTUREDEF` por familia | `CAutomate_TG` (`AutomateTG_RecupererDefautsDeLaCom` 0x4ed966) | `LECTDEF` | literal «LECTDEF» en 0x4ed990 |

Las demás tarjetas (`_VARIABLE_ASSOCIEE` +0x38, `_CHGT_VEHICULE` +0x3c, `_FERMER_CALCULO` +0x40, `_LANCER_TCHGTCALC*`, `_CALCGETINFO*`,
`_TELECODAGEPR*`, `_GETREFHARD_SOFT*`, `_LIRE_JDD` +0x88, `_SESSION_VCI` +0x8c, `_LANCE_MPM_GRAPHIQUES` +0x94) salen de la misma función 0x4f811d.

### 3.2 La llamada que sale de WINCAD

```
GestCad_ExecCalcFunction(hCalc, &resultado, nombreFunción, código, param, longParam)     WINCAD 0x520a38
  └─ ComWrap_CalcExecFunc(gCom, hCalc, nombreFunción, param, longParam)                  WINCAD 0x4bda3b
       └─ FNCCOM.DLL  DllComDynamique::CalcExecFunc(const int, const char*, const char*, const int)   (import @DllComDynamique@CalcExecFunc$qxipxct2xt1)
            └─ CommVeh.dll  _COM_CalcExecFunc(handle, funcname, paramsize, param)        (cargada en tiempo de ejecución; FncCom.ini NomDllCom=CommVeh.dll)
                 └─ COMMVEH C_Cal::ExeFnc: FUNCID desde GPC (FUNC / I_ECUFUN) → GetProcAddress(CAL<ECUTYID>.dll, "<FUNC><ID>")
```

- Después, `GestCad_WaitComEnd` 0x521d82 espera el final (estado COM) y `ComWrap_GetResult` 0x4bd9d2 recoge el búfer; la función traza
  «Erreur : %d», «Taille_res : %d» y vuelca el resultado (`GESTCAD.CPP`).
- **El ID no lo pone WINCAD.** El árbol trae el nombre sin número (`<type>TESTACTIONNEUR1`); en la traza, WINCAD pide `LECTUREZI` y COMMVEH
  ejecuta `LECTUREZI4495` (2808–2887). COMMVEH también llama a funciones internas del CAL desde otras (`OPTIONSVEHICULE15560` dentro de
  `LECTUREZI`, 2831; `LECTDEFECU6788` dentro de `LECTDEF6316`, 3412). Detalle de `C_Cal::ExeFnc`, `mLoadAppFuncDLL` y del protocolo: agente de comunicación.
- Sesión previa: `ComManagerReel_EtablirSessionVehicule` 0x4fade2 → `ComWrap_VehiculeOpen` (`COM_VehiculeOpen(vehicule=<nom interne>, serial, plugtype)`,
  traza 2380–2386) y `ComManagerReel_EtablirSessionCalculo` 0x4fb4b9 → `ComWrap_CalcOpen` (`COM_CalcOpen(handle, family, name)`, traza 2492–2496).
  Al abrir la centralita COMMVEH carga el CAL y ejecuta `INITDIAG<ID>` (2509–2517).
- Valor de retorno: búfer de texto/bytes. Para `LECTUREZI`, una cadena de descriptores `$PV$… $M$… $C$… $PD$… $PT$… $LD$…` (2880) que WINCAD
  separa con `COM_Manager::ExtractTag` 0x4f7330. Para `LECTDEF`, la lista de códigos (traza 3443: búfer `01 00 30 30 5A 00 00` = 1 avería, código `00`, carácter `Z`,
  que es exactamente `<def typedef="00" caract="Z">` de las tablas).

---

## 4. Pregunta 3: arranque y selección del vehículo

### 4.1 Línea de comandos

Diagbox lanza `wincad.exe` con una cadena `clave=valor, …`. La analiza `InfoBurDiag_Extract` 0x526e02 (clase `CInfoBurDiag`):
`shtNoVehicule=`, `ppsVehArchi=`, `ppsDAM=`, `ppsNch=`, `ppsSil=`, `ppsMot=`, `shtNoVin=`, `shtLangue=`, `ppsNomInterne=`, `shtLanguePPO=`
(trazas 26–36 y 66–76 de `DbgOut.txt_2018-03-27_18h49.txt`). Si no hay argumentos, el usuario elige el vehículo en los árboles
(`MENUSAISIETYPEVEHICULE`, traza 485).

`ppsVehArchi` → nombre interno con `BDDMOTR BdD_Bureau::getNomInterneVehicule` (`SELECT NOMINTERNE FROM BUR_VEH WHERE CODE_VEH = '…'`, cadena en `BDDMOTR.DLL`).
En `PP2000V1.FDB BUR_VEH`: `307_` → `307` (307 VAN) y `307_CAN_` → `T5_CAN` (307 CAN). El resultado se guarda como `LB_NOM_INTERNE_VEHICULE`
(traza 43–45, ejemplo `3008_` → `T8`).

### 4.2 Ficheros de configuración

| Fichero | Claves que usa el motor | Quién |
|---|---|---|
| `EXE/Setup.cad` (formato `clave=valor`; lo lee `ACTDIAL @LoadSetupPath`) | `PathFichierSgmlMenu`, `PathFichierSgmlDef`, `PathFichierSgmlTep`, `PathFichierMore`, `SeparatorMenuCalc=__`, `PathBdDMoteur`, `PathFichierCBDParam`/`FichierCBDParam=GPC_PP2000.FDB`/`LoginCBDParam`/`MdpCBDParam`, `PathDico`, `DtdVersion`, `ModeSIMU`, `PathPreservedFiles`, `ActivateLectDefComplete` | trazas «LoadSetupPath('…')»; `ActionDo_TreatDefFirst` 0x402bf3 lee `ActivateLectDefComplete=` |
| `EXE/LANGUE.INI`, `EXE/DICO.TXT` | idioma, fuente, `Dico=THESAUFR.DBZ` | `SM32 GestlangFactory` (traza 1–7) |
| `EXE/FncCom.ini` | `ModeCommunication`, `NomDllCom=CommVeh.dll` | `FNCCOM FncComIni` (WINCAD importa `@FncComIni@general_NomDllCom$xqv`), traza 133–134 |
| `EXE/COMMVEH.INI`, `EXE/commCAL.ini` | `FuncDLLPath=com`, `TYPEDLL=CAL`, `Gestcomm_Path`… | COMMVEH/CommCAL (agente comunicación) |
| `EXE/BD_Fbd.ini` | → `BASEMOTR.FDB` | `BD_Fbd.dll` |

WINCAD importa `GetPrivateProfileStringA` (25 llamadas), `GetPrivateProfileIntA` (7) y `WritePrivateProfileStringA` (12) para otros `.ini` de la herramienta.

### 4.3 Bases Firebird (usuario `SYSDBA`, contraseña por defecto de Firebird, en claro en `Setup.cad` y en las trazas)

| Base | Quién la abre | Para qué | Evidencia |
|---|---|---|---|
| `EXE/BASEMOTR.FDB` | WINCAD vía `ActBD48F CDatabase_48F` (`PathBdDMoteur`) | tabla `SCHEMKEY` (vehículo ↔ nombre interno ↔ clave de esquemas) | traza 38–40 |
| `DATA/PP2000V1.FDB` | `BDDMOTR.DLL` (`Requete_BdD`) | `BUR_VEH` (código → nombre interno), `MENU_DEF` (tabla de averías por centralita), `MENULOCK`, `CFAMILLE`, `INTNAME`, `DEPEND`, `COMPAT`, `CODEPRJT`… | SQL en claro en `BDDMOTR.DLL`, p. ej. `SELECT MENU FROM MENU_DEF WHERE NOMINTERNE = '…' AND TYPEMOTEUR = '…'` |
| `EXE/COM/DATA/GPC_PP2000.FDB` | `FNCGPC.DLL` (`ContexteFDB`, `ConnexionFireBird`), `FNCCOM ContexteCom`, `FNCMPM ContexteMpm`, COMMVEH | catálogo de centralitas, averías, parámetros, funciones CAL | traza 95–103, 127–131 |
| `EXE/DSD.FDB` | `CommCAL.dll` | servicios (centralitas CAN) | agente comunicación |
| `EXE/MDIAG/` | WINCAD (`PathBDMDiag`) | diagnóstico por síntomas (DIAGSYS) | traza 141–142 |

### 4.4 De «307» a centralitas y menús

1. Nombre interno `307` → contexto (`Contexte.NomInterne`) → descriptor `307` disponible para `<appl>`.
2. Los menús generales (`menu0000`, `MENU0009`, `MENU0100`…) y, en vehículos modernos, `menu/navigationVEH/<nom interne>/FONCT/NAVIGATION/…`
   (traza 1946) llevan al test global o a «Test par calculateur». **El 307 VAN no tiene árbol `navigationVEH/307/FONCT/NAVIGATION`**
   (solo `DCU` y `MAINT`): usa los menús clásicos con `<partdiag>` por descriptor (`menu/AG/MENUAG00.S`, `menu/FG/MENUFG00.S`…).
3. La lista de familias y centralitas del vehículo la da COMMVEH al abrir el vehículo (`COM_VehiculeOpen`, «Nb Fam in TG 34 Nb Cal in TG 78» en la traza 2405;
   sale de `GPC_PP2000.FDB VEHICULE/FAMILY/ECU`). WINCAD la usa en `<testglobal>` (`COM_Manager_REEL::GetFamillesTestGlobal` 0x4fd365).
4. Para mostrar averías, `LibelleDefaut_ctor` 0x4e558c busca la tabla de textos con `BdD_MenuLectDef::getNomMenu(nomInterne, calculo, typeMoteur)`
   (`MENU_DEF`). Para el 307 VAN: `307 | BSI → MENUAGA1`, `307 | EDC15C2 | RHY → MENUA019`, `307 | BVA_AL4 → MENUA502`…
   (`tools/pp2000_fdb.py … --rows MENU_DEF`). Si la tabla es `<lecturedefGPC>`, los textos salen de GPC (`LibelleDefaut_IsGpcSource` 0x4e5923, «Flag GPC»).

---

## 5. Pregunta 4: mecanismos entre componentes

| Mecanismo | Dónde | Evidencia |
|---|---|---|
| Imports estáticos de DLL Borland (clases C++ exportadas con nombre decorado) | WINCAD → SM32, FNCGPC, FNCCOM, FNCMPM, BDDMOTR, ACTDIAL, OLDIAL, Servpsa… | tabla de importación |
| `LoadLibrary`/`GetProcAddress` dinámicos | `FNCCOM DllComDynamique` → `CommVeh.dll`; `COMMVEH` → `com\CAL<n>.dll` y `CommCAL.dll`; WINCAD: 3 sitios propios (`FUN_004bdb9d`, `FUN_0052b362`, `FUN_00627d63`; `XMLTrace.dll`, traza 237) | importcalls de Ghidra; trazas 229–234, 266, 2509 |
| Ficheros | árboles `.S`, `.DBZ`, `.ini`, temporales `.DCO`, `TRACE.TXT` (`Tree_FollowLien`) | — |
| Base de datos | Firebird local (`fbclient.dll` vía `ActBD48F`) | — |
| Mensajes de ventana | `SendMessageA` (23), `FindWindowA` (4) para aplicaciones externas (`SM32 Diag2000Langue::RechercheFenetre`, `DemarrerAppliExt`) | imports |
| Procesos | `ShellExecuteA` (3), `FILE32 _CFILE32_ShellExecute` (PPM.EXE, navegador, `EmailDiagLauncher.exe`) | imports, `Setup.cad` |
| Registro / COM / sockets | WINCAD no importa `Reg*`, `socket` ni OLE | tabla de importación |

---

## 6. Pregunta 5: FNCGPC.DLL

DLL Borland (131 KB) que encapsula consultas SQL a `GPC_PP2000.FDB`. Usa `ACTBD48F.DLL` (`CDatabase_48F::Connect`, `CTable_48F::ExecQuery`,
`GetStringValueAt`, `GetShortValueAt`, `GetRecordCount`). El SQL está **en claro** en la DLL (fragmentos concatenados con los valores).

| Clase / método exportado | Consulta | Columnas / tablas |
|---|---|---|
| `ContexteFDB::getInstance/setAttributes(ruta, nombre, usuario, clave)` | — | singleton de conexión (traza 95–103) |
| `ConnexionFireBird::ConnectBD/DisconnectBD` | — | |
| `FDB_IEA::CorrespondanceIEA(veh, familia, ecu)` | `SELECT distinct vehcomtype, famname, ecuname, ecuieacode FROM VEHICULE V, FAMILY F, FAMTYPE FT, ECU E, ECUTYPE ET WHERE … and ET.ECUNAME = '…' and FT.FAMNAME = '…' and v.VEHCOMTYPE = '…'` | código IEA de la centralita |
| `FDB_IEA::CorrespondanceNomFamille(veh, iea)` | `SELECT distinct famname … and E.ECUIEACODE = '…' and famname not like 'PVN$_%' … not like 'TELE$_%'` | familia por código IEA |
| `FDB_JDD::getPhraseCodeDefaut(Ex)(ecuCode, veh, codigo)` | `SELECT distinct fa.FAULIB FROM VEHICULE v, FAMILY f, ECU e, ECUTYPE et, I_ECUFAU i, FAULT fa WHERE … et.ECUFAUTYPE in ('00'…'12') and e.ECUISINJDD = 1 and e.ECUCODE = '…' and v.VEHCOMTYPE = '…' and fa.FAUCODEECU = '…'` + `UNION` con `ECU_BODYGENERIC` | texto de avería (con marcado `@P<n>-THESAU`) para el «JDD» |
| `FDB_JDD::getFamilleCodeDefaut`, `getFamilleFromVehicule` | `SELECT distinct ft.FAMNAME FROM VEHICULE v, FAMILY f, FAMTYPE ft, ECU e WHERE … e.ECUISINJDD = 1 …` | |
| `FDB_TLCDG::getTypeTelecodage(veh, familia, ecu)` | `… ecutypetele FROM … ecutypetele is not null …` | tipo de telecodificación |
| `FDB_TCHGT::getTypeTelechargement`, `getCalibration`, `estTelechargeable` | `… ecutypetlch …`, `E.ECUTYPETLCH = 'CAL'` | telecarga (fuera de alcance) |
| `InfosDefauts::GetInfosDefauts*`, `ConstruireRequete*`, `InterrogerBD` | `SELECT f.FAUCODEECU, FAUCODEMETHOD, FAUTYPE, FAUSTAT, FAULIB FROM FAULT f, I_ECUFAU i, ECU ecu WHERE ecu.ECUID = … AND …` (`FAUCODEECU NOT IN ('00Z','ZZZ')`) | averías por código ECU o código de método, con tipo y estado |
| `InfosDefauts::GetInfosDefautsHabitacle` | ídem con `ECUTYPE.ECUNAME = 'ECU_BODYGENERIC'` | averías genéricas de habitáculo |
| `FiltrageDefauts::FiltrerDefautSystHote/Centralise/Deportes`, `EstSystemHote` | `SELECT DISTINCT D.FAUCODEECU, FAUCODEMETHOD, FAMNAME … FROM FAULT D, I_ECUFAU I, ECU E, FAMILY F, FAMTYPE FT, VEHICULE V …` | separar averías de la BSI (sistema anfitrión) de las de centralitas remotas |

Quién la usa en WINCAD: `CAutomateRecupererDefautsDeLaCOM` (`FiltrageDefauts::Initialiser` en 0x4e993c), `RunLectPar`/`RunExecFuncAppli`
(`FDB_IEA` para el código IEA), telecarga (`FDB_TCHGT`). Para el 307 VAN (centralitas K-line/VAN con tablas `<lecturedef>` propias),
FNCGPC solo interviene en averías «GPC» (`<lecturedefGPC>`) y en el filtrado BSI/remotas.

---

## 7. Pregunta 6: SM32.DLL, expansión de frases

Diccionario: `SetDBZFileFullName` (traza 84), `GetDicoPhrase(long n[, const char* dico])`, `it_dico_GetStringInDicoDBZ`
(formato DBZ ya resuelto en `tools/pp2000_dbz.py`).

Marcado de frases (`CSentenceExpander`, exportado). La cadena se parte en tokens que empiezan por `@` (`getDisplayText` 0x407fac) y cada token
se interpreta en `parseText` 0x40814f según su segundo carácter:

| Token | Significado | Evidencia |
|---|---|---|
| `@P<n>-<DICO>` | frase n del diccionario; `DICO`=`THESAU` es el principal (`THESAUxx.DBZ`); otros nombres eligen otro diccionario (p. ej. `CITACT`) | `parseText`: rama `'P'`, `atol`, `GetDicoPhrase`; `concatCode` 0x4077a6 genera `@P%ld-%s` o `@P%ld-THESAU` |
| `@T<texto>` | texto libre literal | rama `'T'`, `insertText`/`insertChar` |
| `@\*<valor>` | sustituye el **primer** `*` del texto ya construido por `<valor>` (el último en modo derecha-a-izquierda) | `replaceStar` 0x408bde (`find`/`rfind` de `'*'` y `replace`) |
| `@\+` | separador: un espacio | rama `'+'` inserta `" "` (constante 0x40d11a) |
| `@\n` | salto de línea | rama `'n'` (constante 0x40d11f) |
| `@\t` | tabulación: `tabulationSize` espacios | rama `'t'` |

- Al construir, `addBuffer` 0x407ea0 antepone `@\+` entre dos elementos salvo que el anterior sea un salto o una tabulación.
- Ejemplos: `@P107619-THESAU@\*@\+@P109076-THESAU` = frase 107619 con su `*` borrado, un espacio y la frase 109076.
  `@P131511-THESAU@\*1` = frase 131511 con el `*` sustituido por «1».
- WINCAD usa sobre todo `concatCodeAndSymbol` (100 llamadas), `concatCode` (71), `GetDicoPhrase` (69), `concatCodeStarAndSymbol` (56),
  `replaceStar` (19) y `>>` para obtener el texto final.
- En los árboles no se usa este marcado: `<phrase code=N>` y `<param type="VALEUR">` se convierten a la cadena interna `$PH$`/`$TL$`/`$PR$`
  ([formato-arbdiag.md §5.1](formato-arbdiag.md#51-textos)).

---

## 8. Pregunta 7: ejemplo de punta a punta (307 VAN, BSI)

Lectura de averías de la BSI y prueba de actuador «TESTACTIONNEUR1» con BSI del tipo `BSI_A`.

```mermaid
sequenceDiagram
  autonumber
  participant DB as Diagbox (PortailPSA)
  participant W as WINCAD.EXE
  participant B as BDDMOTR / PP2000V1.FDB
  participant F as FNCCOM DllComDynamique
  participant C as CommVeh.dll (COMMVEH)
  participant G as GPC_PP2000.FDB
  participant L as COM/CAL224.dll (BSI SAGEM-UTA)
  DB->>W: CreateProcess "shtNoVehicule=…, ppsVehArchi=307_, …"
  W->>B: SELECT NOMINTERNE FROM BUR_VEH WHERE CODE_VEH='307_' → 307
  W->>W: Tree_LoadFromFile(menu0000) … menús clásicos
  W->>W: MENUAG00: partdiag "307 sauf T5_CAN" → lien MENUAGA1
  Note over W: celda #lt;act#gt; con #lt;lecturezi#gt; famille BMF (identificación)
  W->>F: VehiculeOpen("307", serie, prise)
  F->>C: _COM_VehiculeOpen
  W->>F: CalcOpen(hVeh, "BMF", "")
  F->>C: _COM_CalcOpen
  C->>G: ECU/ECUTYPE de la familia → ECUTYID 224
  C->>L: LoadLibrary(com\cal224.dll) + INITDIAG#lt;ID#gt;
  W->>F: CalcExecFunc(hCalc, "LECTUREZI", "", 0)
  F->>C: _COM_CalcExecFunc
  C->>G: FUNC/I_ECUFUN: LECTUREZI → ID
  C->>L: _LECTUREZI#lt;ID#gt;()
  L-->>W: "$PV$… $C$… …" → descriptores en el contexto (p. ej. BSI_A)
  Note over W: MENUAGA1 #lt;result#gt;#lt;exec#gt;#lt;lecturedef#gt; 715 #lt;def#gt;
  W->>F: Initialise_DVA / Ouvre_Session / Donne_Nb_Defauts
  F->>C: DVA → C_SessionDVA::mCharge_Defaut → ExeFnc("LECTDEF")
  C->>L: _LECTDEF#lt;ID#gt;() (llama a LECTDEFECU…)
  L-->>W: lista de códigos (typedef + caract, p. ej. "0D"+"L")
  W->>W: busca #lt;def typedef="0D" caract="L"#gt; → frases 8921+108243 y ayuda Doc D6J0DL00
  Note over W: MENUFG00: partdiag "307 + BSI_A sauf CALC_T5LIGHT" → mlien → MENUFG01
  W->>W: #lt;result#gt;#lt;testactionneur#gt;#lt;type#gt;TESTACTIONNEUR1 #lt;famille#gt;BMF
  W->>F: CalcExecFunc(hCalc, "TESTACTIONNEUR1", param, lg)
  F->>C: _COM_CalcExecFunc
  C->>G: FUNC/I_ECUFUN: TESTACTIONNEUR1 → 3762
  C->>L: _TESTACTIONNEUR13762()
  L-->>W: estado + búfer → Action_Do::Exec_Treat_TestActSecond → siguiente celda
```

Evidencias de cada paso:

- Arranque y nombre interno: §4.1 (**HIPÓTESIS**: que Diagbox pase `ppsVehArchi=307_` para el 307 VAN se deduce de `BUR_VEH`; no hay traza de un 307). `MENUAG00`: `menu/AG/MENUAG00.S` (partdiag con `<descr>307` y `<sauf><descr>T5_CAN` → `<lien nomfichier="MENUAGA1">`).
  `MENU_DEF`: fila `307 | BSI | MENUAGA1` de `DATA/PP2000V1.FDB`.
- `MENUAGA1`: `menu/AG/MENUAGA1.S`, celda `<result poscol=5 poslig=3>` con `<exec><lecturedef>` y 715 `<def>`; la avería `typedef="0D" caract="L"` en la línea 44.
- Identificación y apertura: secuencia real (con otro vehículo) en `DbgOut.txt_2018-03-27_18h49.txt` 2351–2517 (`IdCard::_LECTUREZI` → `COM_VehiculeOpen` → `COM_CalcOpen`
  → `C_Cal::Charger … id_type=772` → `LoadLibrary … cal772.dll` → `GetProcAddress('INITDIAG9286')`).
- Lectura de averías: misma traza 3381–3443 (`Initialise_DVA`, `Ouvre_Session`, `Donne_Nb_Defauts`, `ExeFnc("LECTDEF")`, `GetProcAddress('LECTDEF6316')`, retorno `00Z`).
- Actuadores: `menu/FG/MENUFG00.S` (partdiag `307`+`BSI_A`−`CALC_T5LIGHT` → `<mlien>` con `<mitem nomfichier="MENUFG01">`), `menu/FG/MENUFG01.S`
  (`<testactionneur>` con `<type>TESTACTIONNEUR1`, `<famille>BMF`). `CAL224.dll` exporta `_TESTACTIONNEUR13762` (`tools/pp2000_pe_exports.py`).
- Qué BSI (224, 413 u 871) y por tanto qué CAL se carga lo decide COMMVEH con GPC al abrir la familia BMF (**HIPÓTESIS** para el 307 VAN: no hay traza de un 307).
- **HIPÓTESIS:** los descriptores `BSI_A`…`BSI_F` los añade al contexto un `<ajoutcontexte>` tras la `LECTUREZI` de la BSI (patrón visto en `menu/DG/MENUDG00.S` para el ABS); falta localizar el árbol exacto.

---

## 9. Hallazgos laterales

- **Árboles cifrados:** WINCAD descifra `MDTEP` llamando a `Decode32.DLL DecodeFichier` y borra el temporal `.DCO` (0x5f0899–0x5f092f). La clave está en `Decode32.DLL` (no se reproduce).
- **Licencias y bloqueos:** `RunExecFuncAppli` y `ActionDo_TreatSurequipement` piden el «verrou OI» (`ACTDIAL DonneesVerrouOI::setCodeFonctionnalite/setDonneesOperation`)
  antes de telecodificar o hacer procedimientos; `BdD_Menu_Lock::isLock` (`MENULOCK`) bloquea menús. Solo se anota (fuera de alcance).
- **Modo simulación:** `COM_Manager_SIMU` (`ModeSIMU=` de `Setup.cad`) reproduce las tarjetas sin interfaz; útil como referencia para el simulador propio.
- **Lectura de averías «completa»:** `ActivateLectDefComplete=` y `BdD_LectDefCompatibility` (`LECTDEF` de PP2000V1) eligen entre estrategias `LECT_DEF_STANDARD`,
  `LECT_DEF_COMPLETE`, `LECT_DEF_TG`, `LECT_DEF_PVN` (`AutomateRecupDef_Factory` 0x4f0053).

## 10. Dudas abiertas

1. Combinación Y/O exacta en `ApplFor_Match` 0x53cb85 / `ApplExcept_Match` 0x53c259, `<periode>`, y qué campo del contexto da cada descriptor (`Contexte_BuildDescriptorList` 0x5382c4).
2. Qué hace WINCAD con el resultado de `TESTACT` y de `EXEC_FUNC_APPLI` (códigos de estado, diálogos de ACTDIAL que abre el propio CAL).
3. Dónde se cargan los descriptores `BSI_A…BSI_F` y `CALC_T5LIGHT` para el 307 VAN.
4. `<mpm>`: el reparto entre WINCAD (`RunLectPar`) y `FNCMPM` (`MPMEcran`, pantallas de GPC `SCREEN`) — compartido con el agente CAL.
5. Verificación dinámica: hace falta una traza `DbgOut.txt` con un 307 VAN (la VM la genera sola al usar PP2000).
