# Formato de los árboles `<arbdiag>` de PP2000

Especificación del lenguaje de los árboles de diagnóstico (`menu/*.S`, `more/*.S`, `Doc/*.S`).
Es la base del intérprete propio. Fase 1, agente «motor».

Fuentes:

- **Datos:** inventario empírico de las 11 814 árboles de `menu/` + `more/` y las 13 560 de `Doc/`,
  con `tools/fase1_motor_arbdiag_tags.py` (cuenta etiquetas, atributos y relaciones padre → hijo).
- **Código:** el lector y el intérprete de `APP/OUTILREP/EXE/WINCAD.EXE`. Direcciones y nombres
  de Ghidra en [../binarios/WINCAD.EXE.md](../binarios/WINCAD.EXE.md).

Convención: «(N)» es el número de apariciones en `menu/`+`more/`. Lo no verificado en el código se marca **HIPÓTESIS**.

---

## 1. Léxico

- Texto Latin-1, una etiqueta por línea. El lector de WINCAD es **orientado a líneas**: lee una línea
  (`TextFile_ReadLine` 0x52c712) y compara su comienzo con el nombre de la etiqueta
  (`Str_StartsWith` 0x4b6952, el `LigneCommencePar` de las trazas). No es un parser SGML general.
  - Consecuencia: cada etiqueta de apertura o cierre debe empezar línea. Los textos (`<textlibr>`, `<descr>`,
    `<type>`, `<famille>`…) van en la misma línea que la etiqueta de apertura y el cierre va en la línea siguiente.
- Atributos `nombre=valor`, con o sin comillas (`nomfichier="MENUAG50"` y `nomfichier=MENUAG20` conviven en `menu/AG/MENUAG00.S`).
  El extractor de valores busca `nombre=` y corta en espacio o `>` (`Cell_CreateFromTagLine` 0x45696c, constantes `" >"` en 0x68f406).
- Mayúsculas: las etiquetas van en minúscula salvo `<lecturedefGPC>`, `<testglobalPVN>`, `<SaisieIdClient>`, `<SaisieIdPDV>`, `<HU>`
  (cadenas exactas en WINCAD, región 0x2f0000–0x2f8000 del fichero).
- Ficheros cifrados (`MDTEP/*.s`): si el árbol está marcado como cifrado, `Tree_LoadFromFile` (0x5f083c) llama a
  `DECODE32.DLL @DecodeFichier$qpxc` (0x5f0899), lee la copia `.DCO` descifrada y la borra (`_unlink`, 0x5f092f).
  La clave queda en `Decode32.DLL` (no se documenta su valor).

## 2. Estructura general

```
<arbdiag nomfich=NOMBRE>            raíz, 1 por fichero (11 814)
  <tarb> <textlibr>…</textlibr>… </tarb>     título y comentarios de autor (no se muestran)
  [<appl> … </appl>]                 aplicabilidad del árbol entero (raro)
  [<fonct> … </fonct>]               (3)
  <cel>                              la cuadrícula de celdas (1 por árbol)
    <debut …>  … </debut>            celda inicial (1)
    <act …>    … </act>              acción (24 670)
    <result …> … </result>           acción terminal (26 262)
    <test …>   … </test>             pregunta sí/no (10 619)
    <lien …>   </lien>               salto a otro árbol (10 104)
    <sarbre …> </sarbre>             llamada a subárbol con retorno (523)
    <mlien …>  … </mlien>            menú de opciones (9 923)
    <titrearbre …> … </titrearbre>   título visible (96)
    <partdiag> <appl>…</appl> CELDA </partdiag>   celda alternativa con aplicabilidad (28 591)
  </cel>
</arbdiag>
```

Evidencia del orden de lectura: `Tree_LoadFromFile` (0x5f083c) busca en secuencia `<arbdiag` (0x5f09ed), `<appl` (0x5f0a50),
`<tarb` (0x5f0b3c), `<fonct` (0x5f0c28), `<cel` (0x5f0cf7); dentro de `<cel`, `<partdiag` (0x5f0d60), `</partdiag` (0x5f1037)
y `</cel>` (0x5f1226).

**Carga perezosa.** Al cargar el árbol, WINCAD solo interpreta la línea de apertura de cada celda (tipo y atributos).
El **cuerpo** de la celda se guarda como texto (`Tree_LoadElementBody` 0x5f067b, objeto `TextualElement` de 0x21 bytes)
y se interpreta cuando la ejecución llega a esa celda (`ExecTextual_LoadCellBody` 0x5458d9; trazas
`Tree_Textual_Methods::ParTextual_To_Sheet => Récupération de l'arbre`, `DbgOut.txt_2018-03-27_18h49.txt` líneas 465–482).
Lo mismo para `<appl>` de cada `<partdiag>`: se guarda crudo y se evalúa al elegir celda.

## 3. Celdas, coordenadas y saltos

| Etiqueta | Tipo interno (`CellTypeNames_Init` 0x5f196d) | Atributos | Hijos frecuentes |
|---|---|---|---|
| `<debut>` | `FIRST` | `poscol poslig destc destl ident` | `<vide>` |
| `<act>` | `ACT` | `poscol poslig destc destl ident` | `<par>`, `<exec>`, `<ajoutcontexte>`, llamadas (§5) |
| `<result>` | `RES` | `poscol poslig ident` (`destc/destl`=0 si aparecen) | `<par>`, llamadas (§5) |
| `<test>` | `TEST` | `poscol poslig destouic destouil destnonc destnonl ident` | `<par>` (pregunta), `<lis>`, `<exec>` |
| `<lien>` | `LIEN` | `poscol poslig nomfichier ident` | — |
| `<sarbre>` | `SOUS ARBRE` | `poscol poslig destc destl nomfichier ident` | — |
| `<mlien>` | `MULTI` | `poscol poslig ident` | `<mitem nomfichier>`, `<mitemcell destc destl>`, `<liaison>`, `<mltitre>` |
| `<titrearbre>` | `TITRE ARBRE` | `poscol poslig` | `<tarb>` |

- Cada celda ocupa la posición (`poscol`, `poslig`) de una cuadrícula. Los saltos se expresan con la posición de destino:
  `destc`/`destl` (columna/línea siguiente), `destouic`/`destouil` (respuesta «sí»), `destnonc`/`destnonl` (respuesta «no»).
  Nombres de atributos: `CellAttrNames_ctor` (0x457edb) crea la tabla `poslig, poscol, destl, destc, destouil, destouic, destnonl, destnonc`.
- `ident` es un número de celda (aparece en todas las celdas generadas por la herramienta de autor). El motor no lo usa para saltar
  (**HIPÓTESIS**: sirve para trazas e históricos).
- Avance (`Tree_NextCell` 0x5ef74d), según el tipo de la celda actual:

| Tipo actual | Qué hace | Función |
|---|---|---|
| `FIRST`, `ACT` | va a (`destc`,`destl`) | `Tree_FollowDest` 0x5eeaef / `Tree_FollowDestAct` 0x5eec28 |
| `TEST` | va a `destoui*` o `destnon*` según la tecla del usuario o el resultado | `Tree_FollowDestTest` 0x5eed61 |
| `LIEN` | carga el árbol `nomfichier` y empieza en su `<debut>`; no vuelve (no tiene `destc`/`destl`; **HIPÓTESIS** por los datos) | `Tree_FollowLien` 0x5eef7c |
| `SOUS ARBRE` | carga `nomfichier` como subárbol y apila el retorno a (`destc`,`destl`) (**HIPÓTESIS**: destino de retorno) | `Tree_Gosub` 0x5ef1d0 (cadenas «Gosub to be done.»; llama a `TreeManager_BuildTree` y `Tree_FindFirstCell`) |
| `RES` | fin: si hay un Gosub pendiente, vuelve a la celda de retorno; si no, vuelve al menú | `Tree_EndOfTree` 0x5ee48d («Gosub action done sucessfully.», «Call back to menu tryed») |
| `MULTI` | espera la elección del usuario (`<mitem>` → otro árbol; `<mitemcell>` → celda del mismo árbol) | `ActionReact_ReactToMenuItem` 0x44b110 («Cellule MItemCell», «pLinkedCell») |
| `NOTYPE` | fin | — |

- `Tree_GotoCell` (0x5efa34) encadena: si la celda de destino es `LIEN` o `SOUS ARBRE`, la sigue sin mostrarla
  (trazas «ArrowCell->Type_Of_Cell== PrimitivCell::CteTypeLIEN / CteTypeSARB»).
- `<test>` muestra el texto de sus `<par>` y las teclas sí/no (cadenas `YES`/`NO` en 0x28dffd del fichero).
  Cuando contiene `<exec>` u otra llamada, el sí/no lo da el resultado (p. ej. `<lecturezi>` correcta o no). **HIPÓTESIS** a confirmar con captura.

## 4. Aplicabilidad: `<partdiag>`, `<appl>`, `<pour>`, `<sauf>`

Una misma posición de la cuadrícula puede tener varias celdas alternativas, cada una dentro de un `<partdiag>` con su `<appl>`.
Al llegar a esa posición (y para la celda inicial: `Tree_FindFirstCell` 0x5edffe, «SGML PART SEARCH A CORRECT APPL FIRST CELL»)
el motor evalúa los `<appl>` y se queda con la celda aplicable. Si hay más de una, lo traza
(«SGML PART MANY TEST ACT WITH CORRECT APPL», «… MANY LECT PAR …», «… MANY TELECODAGE …» en `ExecTextual_LoadCellBody`).

Gramática (`Applic_Load` 0x54f44e, `ApplFor_Load` 0x54e10e, `ApplExcept_Load` 0x54ef85; clases `Applic`, `FOR`,
`SetOfExcepts`, `Except`, `Period`, `SetOfPeriods` por sus cadenas «From class …» en 0x53c810–0x53d0ec y 0x533733–0x534038):

```
<appl>
  <pour>                 (1..n)
    <descr>VALOR</descr> (1..n)
    <sauf> <descr>VALOR</descr>… </sauf>   (0..n)
    <periode type=enlign> <deb>…</deb> <fin>…</fin> </periode>   (0..n, 76 en total)
  </pour>
</appl>
```

Evaluación (código): un `<descr>` se cumple si su texto es **igual** (comparación de cadenas `string::compare`) a uno de los descriptores
del contexto. `DescrList_Contains` (0x53b204) construye la lista con `Contexte_BuildDescriptorList` (0x5382c4) y compara uno a uno; la llaman
`Descr_IsInContext` (0x533a9d), y a esta `ApplFor_Match` (0x53cb85, un `<pour>`) y `ApplExcept_Match` (0x53c259, un `<sauf>`).
La lista contiene siempre `ACTIA`, `PP2000` (o `MODE_INDEPENDANT` y la variante «PP2000 Ri…» según el modo), `LANGUE_<idioma>` (del nombre del
diccionario, en mayúsculas), `V4`, y después los campos del contexto (nombre interno, motor, sistemas, opciones…, con prefijo `M_` en algún caso).

Combinación (**HIPÓTESIS fuerte**, deducida de los datos; el papel exacto de cada clase está por confirmar):

- `<descr>` es un **descriptor** del contexto: nombre interno del vehículo (`307`, `T5_CAN`), código de proyecto (`T12001`, `M59`, `V`),
  nombre de centralita o de versión (`ABR5.3`, `BSI_A` … `BSI_F`, `CALC_T5LIGHT`), proveedor (`BOSCH`)…
- Dentro de un `<pour>`, todos los `<descr>` deben estar en el contexto (Y) y ningún `<sauf>` debe estarlo.
- Varios `<pour>` en un `<appl>` se combinan con O.
- Ejemplo (`menu/FG/MENUFG00.S`, «TEST ACTIONNEURS BSI»): `<pour><descr>307</descr><descr>BSI_A</descr><sauf><descr>CALC_T5LIGHT</descr></sauf></pour>`
  elige el menú de actuadores de la BSI «A» del 307; otra alternativa es «307 sin BSI_A…BSI_F, sin CALC_T5LIGHT y sin T5_CAN».
- Ejemplo (`menu/AG/MENUAG00.S`): `<pour><descr>307</descr><sauf><descr>T5_CAN</descr></sauf></pour><pour><descr>V</descr></pour><pour><descr>M59</descr></pour><pour><descr>T12001</descr></pour>` → `<lien nomfichier="MENUAGA1">` (tabla de averías de la BSI del 307 VAN).

**Cómo entran descriptores en el contexto:**

- Al arrancar: nombre interno del vehículo (`InfoBurDiag_Extract` 0x526e02, «LB_NOM_INTERNE_VEHICULE = %s») y demás campos de la clase
  `Contexte` (`WCONTEXT.CPP`; cadenas «NomInterne», «Silhouette», «VIN», «Km», «Prise 16 voies», «IdentificationMoteur»,
  «IdentificationSystemes», «IdentificationOptions», «Pays», «Pvn» en 0x536f8e y 0x53b486).
- Desde el árbol, con `<ajoutcontexte>` (5 494): `<charge><appl><pour><descr>…` añade descriptores y `<decharge>` los quita
  (`PileContexte_Push` 0x536dad / `PileContexte_Pop` 0x536e9d). Patrón típico (`menu/DG/MENUDG00.S`): `<lecturezi>` del ABS y, en la
  celda siguiente, `<ajoutcontexte><charge>…<descr>ABR5.3</descr><descr>BOSCH</descr>`.
- `<lecturezi>` devuelve además descriptores de la centralita (`$PV$… $M$… $C$… $PD$… $PT$…`, traza línea 2880:
  «Result Calc_Open: $PV$… $M$… $C$DCM3.5 …»; `COM_Manager::ExtractTag` 0x4f7330 los extrae).

## 5. Contenido de las celdas

### 5.1 Textos

| Etiqueta | Uso |
|---|---|
| `<par>` (216 378) | párrafo. Hijos: `<phrase code=N [numdico=THESAU\|CITACT]>`, `<textlibr>` (texto libre), `<sep>` (separador literal), `<formattexte gras italique souligne taille couleur>` |
| `<phrase code=N>` (402 464) | frase N del diccionario (`Dico/THESAUxx.DBZ`). Hijo opcional `<param type="VALEUR">`: hueco que se rellena con un valor (p. ej. de la avería) |
| `<lis>` / `<eli>` / `<tli>` | lista: título (`<tli>`) y elementos (`<eli>`) |
| `<img format numfich texte>`, `<htm fichier libelle titreecran>`, `<encodedtext>` | imagen, página HTML, texto codificado |

WINCAD convierte cada `<par>` a una cadena interna (`TreeTextual_ParToSheet` 0x550dc4): `$PH$<n>` = frase n, `$TL$<texto>` = texto libre,
`$PR$` = parámetro. Trazas: `str_raw_tmp = '$PH$46937$TL$$PH$43584$TL$?'` → «Choix du type commercial du véhicule correct? .»
(`DbgOut.txt_2018-03-27_18h49.txt` 475–476) y `'$PH$37707$PH$46486'` → «Identification du système. Interrogation du calculateur en cours.» (2289–2290).
El marcado `@P<n>-THESAU@\*…` de las bases es otro (lo expande `SM32.DLL`, ver [motor.md §6](motor.md#6-sm32dll-expansión-de-frases)).

### 5.2 Llamadas al motor (lo que ejecuta algo)

| Etiqueta | Dónde va | Hijos | Qué pide | Tarjeta COM (§ motor.md) |
|---|---|---|---|---|
| `<exec><lecturezi>` (3 359) | `act`/`test` | `<par>`, `<etat><arret/><nonreco/><erreur/>` (textos de error), `<famille>`, `<systeme>`, `<typemoteur>` | identificar la centralita de la familia | `_LECTUREZI` → función CAL `LECTUREZI` |
| `<exec><lectureziflash>` (1 199) | | ídem | zona de identificación para telecarga | `_LECTUREZIFLASH` (fuera de alcance) |
| `<exec><lecturedef>` (571) | `result` | `<par>`, n × `<def typedef caract famille numfich><par>…</par></def>`, `<typelecturedef>` | leer averías y mostrarlas con su texto | `_LECTUREDEF` → `LECTDEF` |
| `<exec><lecturedefGPC>` (313) | | `<def>`, `<par>` | ídem, textos desde `GPC_PP2000.FDB FAULT` (no puede llevar `<def>` propias: «Source GPC, il ne peut y avoir…» en `ExecTextual_LoadLectureDef` 0x541e5c) | `_LECTUREDEF` |
| `<exec><effdef>` / `<effacementdef>` (762) | | `<retour><ok/><notok/></retour>` | borrar averías | `_EFFDEF` → `EFFDEF` |
| `<exec><testglobal>` (1 456) | | `<tgfamille nomfamille nomfichier cachee>`, `<etat>`, `<fonction>` | test global de todas las familias | `CAutomate_TG` (`LECTDEF` por centralita) |
| `<mpm>` (4 713) / `<lectureparam>` | `result`/`act` | `<valeur classe="MESUREPARAMETREn">`, `<famille>`, `<testval>` | pantalla de parámetros en vivo | `_LECTPAR` → función `classe` |
| `<testactionneur>` (6 307) | `result` | `<par>`, `<type>ACTxxx</type>`, `<famille>` | prueba de actuador | `_TESTACT` → función `type` |
| `<testactionneurs>` | | `<voie>`, `<voiea>`, `<voieb>` | variante con medida (sobre todo en `Doc/`) | `_TESTACT` |
| `<telecodagemanuel>` (4 409) | `act`/`result` | `<par>`, `<type>TELxxx</type>`, `<famille>`, `<testval>`, `<systeme>` | telecodificación manual | `_EXEC_FUNC_APPLI` (eTelecodageManuel) |
| `<apprentissage>` (2 304) | | `<type>APPRENTISSAGEn</type>`, `<famille>` | aprendizaje | `_EXEC_FUNC_APPLI` (eApprentissage) |
| `<operationspecifique type fonction>` (1 656) | | `<famille>`, `<par>`, `<testval>`; puede contener celdas | procedimiento (`type`=AUTRE, APPAIRAGE, ADDITIVATION, PURGE…; `fonction`=APPRENTISSAGECMM, HISTORIQUE, EFFDEF…) | `_EXEC_FUNC_APPLI` (eOperationSpecifique) |
| `<exec><telecodageauto>` / `<configtelecodageauto>` (446/448) | | — | telecodificación automática por base | `_LANCE_TELECODAGE` |
| `<pvn action=…>` (364) | | — | preparación de vehículo nuevo (`dcustart`, `dcustop`, `dcu_razman`, `dculist`) | `_LANCE_PVN` |
| `<surequipement lcdv operation>` (1 387) | | — | montaje de accesorios (`avantmontage`, `apresmontage`, `envoi`) | `Servpsa.dll` (`Basket`) |
| `<exec><tchgtcalcdistance fonction>` / `<tchgtcalclocal>` | | — | telecarga de calibraciones | **fuera de alcance** |

Gramática de `<testval>` (893): `<testval typetest=egal|inf|sup><valeur classe=…><val>…</val></valeur></testval>` —
condición sobre el valor que devuelve la función (`ExecTextual_LoadTestValList` 0x54ab03, `ExecTextual_LoadTestValeur` 0x54ba3d).

Ejemplos cortos:

```
<result poscol=5 poslig=3>
<testactionneur>
<par>
<phrase code="78759">
</phrase>
</par>
<type>TESTACTIONNEUR1
</type>
<famille>BMF
</famille>
</testactionneur>
</result>
```
(`menu/FG/MENUFG01.S`, prueba de actuadores de la BSI del 307 VAN con BSI_A; frase 78759 = «Valider pour continuer».)

```
<def typedef="0D" caract="L" famille="BMF" numfich="D6J0DL00">
<par>
<phrase code="8921">
</phrase>
<phrase code="108243">
<param type="VALEUR">
</param>
</phrase>
</par>
</def>
```
(`menu/AG/MENUAGA1.S`, una avería de la tabla de la BSI del 307 VAN.)

### 5.3 Contexto, navegación y otros

| Etiqueta | Uso |
|---|---|
| `<ajoutcontexte>` (`<charge>`, `<decharge>`, `<saisie imgimpl imgprec nbchiffres>`, `<listetype>`, `<listemin>`) | añadir/quitar descriptores del contexto o pedir un dato |
| `<mitem nomfichier>` / `<mitemcell destc destl>` / `<liaison>` / `<mltitre>` | opciones de un `<mlien>` |
| `<touchediagsys nomfichier>`, `<diagsys>`, `<etatsymptome>`, `<fonction>` | diagnóstico por síntomas |
| `<aide nomfichier>`, `<scopetalon nomfichier>` | ayuda, osciloscopio |
| `<vide>` | celda sin contenido |
| `<choixpays>`, `<pays>`, `<langue>`, `<inet link>`, `<imprim>`, `<memoris>`, `<desactiv>`, `<fichequalite>`, `<demandeassistance>`, `<SaisieIdClient>`, `<SaisieIdPDV>`, `<majdistance>`, `<test_batterie>`, `<mesuautonome>`, `<ecraninfo>`, `<visumemotep>`, `<trace type>` | funciones de la herramienta (UI, red, licencias). No hacen falta para la paridad del 307 salvo `<test_batterie>` (**HIPÓTESIS**) |

Etiquetas que solo aparecen en `Doc/` (medidas con multímetro en ayudas): `<faisceau>`, `<trig>`, `<moins>`, `<plus>`, `<tolerance>`,
`<unit>`, `<mode>`, `<rapport>`, `<frequence>`, `<voiea>`, `<voieb>`.

## 6. Resolución de nombres de fichero

`Tree_ResolveFilePath` (0x52e266, `WFTOOLS.CPP`) convierte el nombre lógico en ruta (trazas «Open CAD File», «Fichier 32 Bits»):

- `MENUxxyy` → `MENU\<xx>\MENUxxyy.S` (caracteres 5–6 del nombre). Ej.: `MENU0009` → `MENU\00\MENU0009.S` (traza línea 447).
- `MENU__A__B__C__NOMBRE` → `MENU\A\B\C\MENU__A__B__C__NOMBRE.S` (separador `__`, clave `SeparatorMenuCalc=__` de `Setup.cad`).
  Ej.: `MENU__NAVIGATIONVEH__T8__FONCT__NAVIGATION__GEN` (traza línea 1948).
- Prefijos `more` → `PathFichierMore`, `tep` → `PathFichierSgmlTep` (MDTEP, cifrado), `dia` y ayudas `numfich` → `PathFichierSgmlDef` (`Doc`).
  Rutas base en `EXE/Setup.cad` (`PathFichierSgmlMenu=%HD%\APP\OUTILREP\MENU`, `PathFichierSgmlDef=…\DOC`, `PathFichierSgmlTep=…\MDTEP`).
- Si el fichero no está, `VerifyFileOnCDROM` de `OLDIAL.DLL` y el mensaje «NO CD: ».

## 7. Versión de DTD

`Dtd_GetVersion` (0x53efb4) lee `DtdVersion=` (por defecto `OLD`; valores `DTD_FINALE`, `DTD_MIXTE`). En la VM vale `DTD_FINALE`
(«Version de DTD : 1», traza líneas 91–92). Con DTD nueva, algunas etiquetas se validan (cadenas «La balise : … n'est pas compatible avec la DTD»
y «Possible mauvaise utilisation de la balise <testactionneur>» en 0x53f0ed y 0x53f2e2). El intérprete propio debe aceptar ambas.

## 8. Pendiente

- Combinación Y/O de `<descr>`/`<pour>`/`<sauf>` y `<periode>`: leer `ApplFor_Match` 0x53cb85 y `ApplExcept_Match` 0x53c259; correspondencia campo del contexto → descriptor en `Contexte_BuildDescriptorList` 0x5382c4.
- Semántica completa de `<test>` con `<exec>` dentro (qué resultado es «sí»).
- `<testval>`: cómo se compara el valor devuelto por la función CAL.
- Lista de todos los descriptores que pone `<lecturezi>` (`$PV$`, `$M$`, `$C$`, `$PD$`, `$PT$`, `$LD$`…): depende del CAL y de COMMVEH.
