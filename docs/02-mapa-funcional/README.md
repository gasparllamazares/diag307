# Fase 2: mapa funcional de PP2000 para el 307 (matriz de paridad desde los datos)

Primera vía de la GUIA §4: **extraer de los datos** todo lo que PP2000 ofrece para el 307. La segunda vía (recorrer los menús en la VM con el coche) está en el §6.

| Fichero | Qué es | En git |
|---|---|---|
| `tools/fase2_paridad.py` | Genera la matriz. Solo lee `re_work/fs/APP/OUTILREP`; no ejecuta nada de la VM | sí |
| `docs/paridad.csv` | La matriz: 307 VAN (`307`) y 307 CAN (`T5_CAN`) | sí |
| `db/local/paridad_textos.csv` | `id,nombre_es,nombre_fr`: textos de `THESAUSP.DBZ` y `THESAUFR.DBZ` | **no** (textos de PSA) |

Regenerar (unos 15 s):

```
python3 -I tools/fase2_paridad.py              # docs/paridad.csv
python3 -I tools/fase2_paridad.py --textos     # además db/local/paridad_textos.csv
python3 -I tools/fase2_paridad.py --informe    # además las tablas de este README en la salida
python3 -I tools/progress.py                   # panel
```

- **Determinista:** dos ejecuciones seguidas dan el mismo CSV byte a byte (el orden de los conjuntos de Python no influye en el recorrido).
- **Re-ejecutable:** conserva por `id` las marcas `x` de `documentada`, `prototipo`, `producto` y `verificada`, y las notas manuales. **Las notas manuales van tras « || »** en `notas`; lo de delante lo regenera el script. Un `na` puesto a mano solo se conserva si lleva su motivo tras « || ». Una fila que deja de salir de los datos se conserva si tenía trabajo hecho, con la nota «ya no sale de los datos».
- Rutas de `origen`: relativas a `APP/OUTILREP` (= `re_work/fs/APP/OUTILREP`), con la línea de la llamada.

---

## 1. Resultado

Filas por tipo. «Fuera» = fuera de alcance (regla 7): todas las etapas en `na`, el panel no las cuenta.

| Tipo | 307 VAN | fuera | 307 CAN | fuera |
|---|---:|---:|---:|---:|
| identificacion | 44 | 0 | 35 | 0 |
| lectura_averias | 55 | 0 | 52 | 0 |
| borrado_averias | 37 | 0 | 40 | 0 |
| parametros | 587 | 17 | 447 | 17 |
| actuadores | 377 | 0 | 321 | 0 |
| telecodificacion | 190 | 13 | 178 | 6 |
| procedimientos | 208 | 15 | 171 | 7 |
| descargas | 17 | 17 | 20 | 20 |
| **total** | **1 515** | **62** | **1 264** | **50** |

- Valores de `centralita`: 62 por vehículo (61 ECUTYID más «Vehículo»); con funciones dentro de alcance, 45 (VAN) y 42 (CAN). El resto solo tienen telecarga.
- Más funciones (VAN): `INJ EDC16C3 757` 126, `INJ EDC15C2 207` y `468` 95, `INJ EDC16C3 206` 67, `INJ HDI_SID803 762` 62, `BSI 413` 60, `BSI 224` 59. Casi todo son pantallas de parámetros de GPC.
- Más funciones (CAN): `INJ EDC16C3 756` 121, `BSI 758` 91, `INJ EDC15C2 712` 88, `INJ DCM3.4 947` 67.
- Panel (`progress.html`): 87 grupos de centralita (los de solo telecarga no salen) y 2 667 filas que cuentan. Se lee bien; la tabla es larga pero tiene desplazamiento.

**Cómo leer una fila** (`307-224-ACT-TESTACTIONNEUR6`):

| Columna | Valor | Significado |
|---|---|---|
| `id` | `307-224-ACT-TESTACTIONNEUR6` | vehículo (`307` o `T5CAN`) - ECUTYID - tipo (`ID DEF EFF PAR ACT TEL PROC DESC`) - nombre |
| `centralita` | `VAN BSI 224` | `VAN`/`CAN` + familia + `ECUNAME` + ECUTYID (= `EXE/COM/CAL224.dll`) |
| `variante` | `307 VAN · !BSI_F \| …` | vehículo + aplicabilidad (§2.2). Vacía = siempre |
| `nombre` | `TESTACTIONNEUR6 · @P14748` | función del CAL (`<type>`) + frase de la opción de menú que lleva a ella |
| `origen` | `menu/FG/MENUFG08.S:16 (+1 árboles)` | primer árbol y línea de la llamada |
| `notas` | `2 llamadas en 2 árboles` | recuentos automáticos; manual tras « || » |

---

## 2. Método

### 2.1 Puntos de entrada

| Raíz | Por qué | Evidencia |
|---|---|---|
| `menu0000` | primer árbol de WINCAD | `EXE/DbgOut.txt_2018-03-27_18h49.txt` 401–403 |
| Tablas de `PP2000V1.FDB MENU_DEF` del vehículo (53 filas y 35 tablas en `307`; 58 y 26 en `T5_CAN`) | WINCAD abre la tabla de textos de averías por nombre (`BdD_MenuLectDef::getNomMenu`) | `docs/01-arquitectura/motor.md` §4.4 |
| «Portal»: todos los árboles de `menu/CALCULATEUR/<veh>/` y `menu/navigationVEH/<veh>/` (40 en `307`, 179 en `T5_CAN`) | En modo portal (Diagbox) WINCAD abre `MENU__CALCULATEUR__<veh>__<familia>__<$PT$>__DIAG`, con `$PT$` sacado de la identificación | traza de un 3008 (`T8`): `$PT$DCM35` → `MENU__CALCULATEUR__T8__INJ__DCM35__DIAG`, `DbgOut.txt_2018-03-27_18h49.txt` 3045–3121 |

Camino del 307 desde `menu0000`:

1. `menu/00/MENU0000.S` → `MENU0009` (descriptor `V4`).
2. `menu/00/MENU0009.S`: el usuario elige el tipo comercial en `<listetype>` (línea 149) y teclea 5 cifras (`<saisie nbchiffres=5 imgimpl=imp307>`, línea 446). Lleva a `MENU0100`.
3. `menu/01/MENU0100.S`:
   - `<partdiag>` de la línea 115 (`307` sin `T5_CAN`): siete opciones (`MENU0200`, `MENU0306`, `MENU030T`, `MENU030Y`, `MENU__NAVIGATIONVEH__307__FONCT__DCU__GEN`, `MENU0103`, `MENU__NAVIGATIONVEH__307__FONCT__MAINT__GEN`).
   - `<partdiag>` de la línea 287 (`T5_CAN`): solo `MENU0200` y `MENU0306`. Por eso casi todo el 307 CAN se alcanza solo como raíz «portal».
4. El 307 VAN no tiene `navigationVEH/307/FONCT/NAVIGATION`: va por los menús clásicos (test global `MENUTG00` → `MENU090x` → menú de cada familia).

Nombres de vehículo: `PP2000V1.FDB BUR_VEH` (`307_` → `NOMVEH=307`, sin nombre interno; `307_CAN_` → `307` / `T5_CAN`) e `INTNAME` (`TYPE_COM=307` → `NOM_INT` `307` y `T5_CAN`, los dos con `DAM` 0…−1).

### 2.2 Contexto y aplicabilidad

Cada `<appl>` se evalúa con lógica de tres valores (cierto, falso, desconocido). Y dentro de un `<pour>`, O entre `<pour>`, `<sauf>` excluye (formato-arbdiag.md §4, **HIPÓTESIS fuerte**).

| Clase | Descriptores | Evidencia |
|---|---|---|
| Ciertos | `307` (VAN); `307` y `T5_CAN` (CAN); `ACTIA`, `PP2000`, `V4`, `WINCAD` | **HIPÓTESIS fuerte** para el CAN: `MENU0009` evalúa `<descr>307` justo tras `<listetype>`, antes de conocer el nombre interno, y los árboles usan `307` + `<sauf>T5_CAN` (`MENU0100.S` 115–121, `MENUAG00.S` 81, `MENUFG00.S` 379) |
| Falsos: otros vehículos | 68 nombres: `BUR_VEH`, `INTNAME`, `CODEPRJT`, GPC `VEHICULE`, carpetas de `menu/CALCULATEUR` y `menu/navigationVEH`, `<listetype>` y `<vehinterne>` | — |
| Falsos: centralitas de otros vehículos | 276 (VAN) / 272 (CAN) `ECUNAME` de GPC o `CALCULO` de `MENU_DEF` que no son del vehículo ni nombres de familia | **HIPÓTESIS**: COMMVEH solo carga los tipos de GPC del vehículo abierto. Sin esta poda salen 17 filas más, todas de otros vehículos (p. ej. 9 actuadores de `ESP_BOSCH5.7 325` desde `MENU__CALCULATEUR__U5__ABRASR__ABS80__DIAG`). Se desactiva con `--sin-poda-ecu` |
| Falsos: motores de otros vehículos | 77 códigos de `MENU_DEF.TYPEMOTEUR` | **HIPÓTESIS**. Motores propios = los de `MENU_DEF` más los que dan nombre a los árboles propios (`RHL` en el VAN por `…__hdi_sid803__RHL__ZIDIAG`). Se desactiva con `--sin-poda-motor` (cambia la aplicabilidad, no el número de filas) |
| Propios del 307 | `T5`, `T56` (proyecto y silueta) | `CODEPRJT`; GPC `ECUTYPE` 224 «BSI generique sur T5», 313 «Toit Escamotable 307 (T56)» |
| De flujo (se ignoran) | `…_ARRET`, `…_ERREUR`, `…_INCONNU`, `…_SUITE`, `VIDE`, `LANGUE_*`, `MODE_*` | resultado de la identificación o del idioma; no son aplicabilidad |
| Desconocidos | el resto: variante de centralita (`BSI_A`…`BSI_F`, `CALC_T5LIGHT`), motor del 307, opciones (`OPT_*`), país (`PAYS*`)… | forman la columna `variante` |

- La condición de cada función es la conjunción de los desconocidos del camino; varias rutas se unen con O y se simplifican (tabla de verdad + Quine-McCluskey). `!CALC_T5LIGHT | CALC_T5LIGHT` queda vacía (siempre).
- En las tablas de `MENU_DEF` la variante es el motor de `MENU_DEF` (`mot. 8HZ`).
- Límite: 12 condiciones por celda y familia. Si hay más, se ensancha a lo común (más alcance, nunca menos).

### 2.3 Recorrido

- Lector propio del SGML (una etiqueta por línea, como `Tree_LoadFromFile` 0x5f083c). Si falta el cierre de una celda, se cierra al abrir la siguiente (ninguna celda va dentro de otra).
- Se siguen: `destc/destl`, `destoui*/destnon*`, `<lien>`, `<sarbre>` (se supone que vuelve a su `destc/destl`), `<mitem>`, `<mitemcell>` (también dentro de `<liaison>`), `<tgfamille>`, `<touchediagsys>`, `<aide>`, `<scopetalon>` y las ayudas `<def numfich>` (árboles de `Doc/`).
- `MDTEP/` está cifrado (`Decode32.DLL`): no se lee.
- **Familia de la sesión:** `<effdef>`, `<lecturedef>` y muchas `<mpm>` no llevan `<famille>`. Se toma, por orden: su `<famille>` si es una familia de GPC, la carpeta `menu/CALCULATEUR/<veh>/<FAMILIA>/`, o la última familia abierta en el camino (`<famille>` de otra llamada o `<tgfamille nomfamille>`).
- **Celdas huérfanas:** en los árboles propios del vehículo se recogen también las llamadas de celdas aplicables a las que no llega ninguna flecha (§4). Llevan la nota «huérfanas».

Volumen alcanzado: VAN 3 339 árboles (1 135 de `menu/`, 2 204 de `Doc/`); CAN 1 516 (533 + 983).

### 2.4 De la llamada a la centralita

1. Familia → tipos de GPC del vehículo (`ECU` + `FAMILY` + `FAMTYPE` + `ECUTYPE`).
2. La función tiene que existir en el CAL: `FUNC` + `I_ECUFUN`. Coincide con los exports (`CAL224.dll`: 134 de 137; los otros 3 no son funciones). Para `<mpm>` vale también una pantalla `SCREEN` o un parámetro `PARAM` (vía `I_SCRPAR`) del `ECUID`: los `MESUREPARAMETREn` son pantallas de GPC, no exports.
3. Si en la condición o en la carpeta del árbol hay un `ECUNAME`, se restringe a ese.
4. Si quedan varios (p. ej. `TESTACTIONNEUR1` en `CAL224` y `CAL413`), **una fila por tipo**.
5. PVN, sobreequipamiento y telecodificación automática sin familia → centralita `VAN Vehículo` / `CAN Vehículo`.
6. Llamadas descartadas por no poder ejecutarse en el vehículo: VAN 833 y CAN 365 «función ausente en los CAL de la familia» (árboles genéricos de otras centralitas), más unas pocas sin familia.

### 2.5 Granularidad

| Tipo | Fila | `notas` |
|---|---|---|
| `identificacion` | una por ECUTYID (`LECTUREZI`) | llamadas y árboles |
| `lectura_averias` | una por ECUTYID y tabla. Tablas = las de `MENU_DEF` del vehículo + las `<lecturedef>` de `menu/CALCULATEUR/<veh>/`. Las tablas a las que solo llegan despachadores genéricos (p. ej. `MENUA000` → tablas de otros motores) no cuentan | nº de `<def>` y fichero; para `<lecturedefGPC>`, nº de `FAULT`/`I_ECUFAU` del `ECUID` y, en `…HABITACLE_CAN`, el catálogo genérico `ECU_BODYGENERIC` (16 134) |
| `borrado_averias` | una por ECUTYID (`EFFDEF`) | — |
| `parametros` | una por pantalla o función de medida. Las pantallas de `SCREEN` del `ECUID` a las que no llama ningún `<mpm>` alcanzado también tienen fila (VAN 293, CAN 176). Los `<mpm>` de un solo parámetro de `PARAM` (sobre todo en ayudas) se agrupan en `PARAMETROS_SUELTOS` | nº de parámetros (`I_SCRPAR`) |
| `actuadores`, `telecodificacion`, `procedimientos` | una por función (`<type>`, `fonction=`, `action=`, `operation=`) | — |
| `descargas` | una por tipo `TELE_*` de GPC (17 VAN, 20 CAN) | fuera de alcance |

`nombre` no lleva textos de PSA: función + `@P<n>`, la frase de la opción de menú (`<mitem>`/`<mitemcell>`) que llevó a la llamada o, si no hay, la de su `<par>`. Es una heurística: a veces la opción es la del menú padre.

**Fuera de alcance (regla 7), etapas en `na`:**

- descargas y todo lo que se llama dentro de una telecarga (familias `TELE_*`);
- inmovilizador y llaves: por nombre (`CODEACCES`, `CODEADC*`, `NOMBRECLE*`…) o por el texto francés de la opción de menú (clé, antidémarrage, transpondeur…), solo en telecodificación y procedimientos. P. ej. `APPRENTISSAGE1` y `APPRENTISSAGE20` de las BSI, `CODEADCVERIF` de la BSI 758;
- odómetro: igual, solo si escribe.

Las lecturas relacionadas (pantalla del antiarranque `MESUREPARAMETRE7` de las inyecciones, `MESUREPARAMETRE8` de la BSI, prueba `ACTODOMETRE` del cuadro) **se dejan dentro** con la nota «revisar» (duda 7).

---

## 3. Resumen por centralita

Filas por tipo, incluidas las de fuera de alcance. «Averías» suma las `<def>` (o `FAULT` de GPC) de sus tablas; «Parámetros», los de sus pantallas (`·` = 0). Una tabla compartida (p. ej. `MENUAGA1` en 224, 413 y 871) cuenta en cada centralita.

### 3.1 307 VAN

| Centralita | ID | DEF | EFF | PAR | ACT | TEL | PROC | DESC | Averías | Parámetros |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| VAN AAS AIDE_STAT 301 | 1 | 1 | 1 | 4 | 1 | · | · | · | 61 | 32 |
| VAN ABS ABR5.3 276 | 1 | 1 | 1 | 3 | 6 | 5 | 3 | · | 54 | 32 |
| VAN ABS ESP_BOSCH5.7 325 | 1 | 1 | · | 5 | 2 | 5 | 4 | · | 155 | 36 |
| VAN ABS ESP_BOSCH8 478 | 1 | 1 | 1 | 8 | 16 | 5 | 6 | · | 153 | 62 |
| VAN ABS8_BOSCH 364 | 1 | 2 | 1 | 4 | 12 | 5 | 3 | · | 306 | 31 |
| VAN ADDITIVATION ADDGO2 303 | 1 | 1 | 1 | 2 | 1 | 7 | · | · | 27 | 13 |
| VAN AFFICHEUR AMF 222 | 1 | 1 | 1 | 6 | 3 | 5 | · | · | 35 | 32 |
| VAN AFFICHEUR RT3 347 | 1 | 1 | 1 | 12 | 9 | 11 | 3 | · | 48 | 88 |
| VAN AIRBAG SAC_CENT_SIEMENS 232 | 1 | 1 | 1 | 3 | · | 1 | · | · | 151 | 52 |
| VAN ALARMES ALARME_TEXTON 214 | 1 | 1 | 1 | 2 | 2 | 1 | · | · | 11 | 19 |
| VAN AUTORADIO 223 | 1 | 1 | 1 | 2 | 6 | 1 | 6 | · | 7 | 26 |
| VAN BOITEVIT BVA_AL4 229 | 1 | 1 | 1 | 14 | 11 | 2 | 9 | · | 980 | 123 |
| VAN BOITEVIT BVA_AL4 250 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| VAN BOITEVIT BVA_AL4 415 | 1 | 1 | 1 | 14 | 11 | 2 | 9 | · | 980 | 123 |
| VAN BOITEVIT BVA_AL4 418 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| VAN BOITEVIT BVA_AL4 419 | 1 | 1 | 1 | 14 | 11 | 2 | 9 | · | 980 | 123 |
| VAN BOITIER_RETOURNEMENT BRET 423 | 1 | 1 | 1 | 2 | · | 1 | 1 | · | 47 | 34 |
| VAN BSI 224 | 1 | 1 | 1 | 15 | 7 | 24 | 12 | · | 715 | 232 |
| VAN BSI 334 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| VAN BSI 413 | 1 | 1 | 1 | 15 | 8 | 24 | 12 | · | 715 | 227 |
| VAN BSI 871 | 1 | 1 | · | · | · | 2 | 3 | · | 715 | · |
| VAN CHANGEUR_CD 217 | 1 | 1 | 1 | 2 | 5 | 1 | 6 | · | 7 | 20 |
| VAN CLIM_T5 231 | 1 | 1 | 1 | 4 | 6 | 1 | 6 | · | 35 | 33 |
| VAN COMBINE_SAGEM 218 | 1 | 1 | 1 | 2 | 11 | 1 | 6 | · | 19 | 26 |
| VAN CPL CPT_PLUIE_LUM 293 | 1 | · | · | 1 | · | · | · | · | · | 13 |
| VAN DIRECTN GEP 228 | 1 | 1 | 1 | 3 | · | 1 | · | · | 21 | 30 |
| VAN ECOLE_DAV 221 | 1 | 1 | · | 2 | 17 | · | 6 | · | · | 27 |
| VAN HDC COM2000 227 | 1 | 1 | · | 7 | · | · | · | · | 29 | 43 |
| VAN INJ EDC15C2 162 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ EDC15C2 207 | 1 | 1 | 1 | 70 | 14 | 5 | 3 | · | 418 | 666 |
| VAN INJ EDC15C2 302 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ EDC15C2 468 | 1 | 1 | 1 | 70 | 14 | 5 | 3 | · | 418 | 666 |
| VAN INJ EDC16C3 206 | 1 | 4 | 1 | 46 | 6 | 7 | 2 | · | 1351 | 364 |
| VAN INJ EDC16C3 314 | · | · | · | 1 | · | 1 | 4 | 1 | · | 1 |
| VAN INJ EDC16C3 503 | · | · | · | 1 | · | 1 | 3 | 1 | · | 12 |
| VAN INJ EDC16C3 757 | 1 | 4 | 1 | 80 | 10 | 12 | 18 | · | 1711 | 601 |
| VAN INJ HDI_SID801 258 | 1 | 1 | 1 | 13 | 10 | 3 | 2 | · | 205 | 316 |
| VAN INJ HDI_SID801 271 | · | · | · | 1 | · | 1 | 1 | 1 | · | 1 |
| VAN INJ HDI_SID801 473 | 1 | 1 | 1 | 18 | 10 | 3 | 2 | · | 205 | 552 |
| VAN INJ HDI_SID803 472 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ HDI_SID803 762 | 1 | 3 | 1 | 21 | 13 | 8 | 15 | · | 1247 | 300 |
| VAN INJ ME744 243 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ ME744 882 | 1 | 1 | 1 | 10 | 15 | 4 | 4 | · | 360 | 62 |
| VAN INJ ME745 732 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ ME745 884 | 1 | 1 | 1 | 12 | 11 | 3 | 3 | · | 242 | 86 |
| VAN INJ MM48P 165 | · | · | · | 1 | · | 1 | 1 | 1 | · | 1 |
| VAN INJ MM48P 97 | 1 | 1 | 1 | 10 | 20 | 3 | 3 | · | 285 | 136 |
| VAN INJ MM4MP2 216 | 1 | 1 | 1 | 11 | 20 | 2 | 4 | · | 363 | 164 |
| VAN INJ MM4MP2 333 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| VAN INJ MM6LP 242 | 1 | 2 | 1 | 10 | 22 | 3 | 7 | · | 856 | 74 |
| VAN INJ MM6LP 407 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ MM6LP 409 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| VAN INJ MM6LP 885 | 1 | 2 | 1 | 10 | 22 | 3 | 7 | · | 856 | 74 |
| VAN INJ S2000P 205 | 1 | 1 | 1 | 10 | 16 | 3 | 3 | · | 281 | 148 |
| VAN INJ S2000P 219 | · | · | · | 1 | · | 1 | 1 | 1 | · | 1 |
| VAN INJ S2000P 421 | · | · | · | 1 | · | 1 | 1 | 1 | · | 1 |
| VAN INJ S2000P 422 | 1 | 1 | 1 | 10 | 16 | 3 | 3 | · | 281 | 148 |
| VAN PORTEC MDP_CONDUCT 225 | 1 | 1 | · | 8 | · | · | · | · | 17 | 47 |
| VAN PORTEP MDP_PASSAG 226 | 1 | 1 | · | 5 | · | · | · | · | 21 | 28 |
| VAN TOUV TO_WEBASTO 213 | 1 | 1 | 1 | 3 | 12 | 1 | 4 | · | 21 | 20 |
| VAN TOUV_TEXTON 313 | 1 | 1 | 1 | 7 | 1 | 2 | 4 | · | 149 | 65 |
| VAN Vehículo | · | 1 | · | · | · | · | 6 | · | · | · |

### 3.2 307 CAN

| Centralita | ID | DEF | EFF | PAR | ACT | TEL | PROC | DESC | Averías | Parámetros |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CAN AAS 640 | · | · | · | 1 | · | · | · | 1 | · | 9 |
| CAN AAS 781 | 1 | 1 | 1 | 2 | 2 | 3 | · | · | 1 | 14 |
| CAN ABS ESP8.1 1028 | 1 | 1 | 1 | 8 | 15 | 4 | 7 | · | 159 | 74 |
| CAN ABS ESP_BOSCH8 773 | 1 | 1 | 1 | 7 | 16 | 4 | 4 | · | 153 | 42 |
| CAN ABS8.1 1027 | 1 | 1 | 1 | 6 | 14 | 4 | 6 | · | 153 | 36 |
| CAN ABS8_BOSCH 774 | 1 | 2 | 1 | 5 | 12 | 4 | 2 | · | 306 | 21 |
| CAN ADDITIVATION ADDGO2 710 | 1 | 1 | 1 | 2 | 1 | 7 | · | · | 35 | 7 |
| CAN AFFICHEUR EMF 766 | 1 | 1 | 1 | 5 | 3 | 12 | 1 | · | 1 | 28 |
| CAN AIRBAG SAC_GONFLABLE 705 | 1 | 1 | 1 | 3 | · | 4 | 1 | · | 2 | 40 |
| CAN ALARMES ALARME 709 | 1 | 1 | 1 | 3 | 2 | 5 | 1 | · | 1 | 76 |
| CAN AUTORADIO RD4 673 | 1 | 1 | 1 | 2 | 9 | 5 | · | · | 2 | 11 |
| CAN BOITEVIT BVA_AL4 513 | · | · | · | · | · | · | · | 1 | · | · |
| CAN BOITEVIT BVA_AL4 761 | · | 1 | 1 | 14 | 11 | 2 | 2 | · | 980 | 115 |
| CAN BOITEVIT BVA_AM6 512 | · | · | · | · | · | · | · | 1 | · | · |
| CAN BOITEVIT BVA_AM6 713 | · | 1 | 1 | 9 | 11 | 5 | · | · | 187 | 128 |
| CAN BSI 515 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN BSI 758 | 1 | 1 | 1 | 30 | 12 | 28 | 20 | · | 1 | 739 |
| CAN CHANGEURCD CCD 685 | 1 | 1 | 1 | 1 | 5 | 3 | · | · | 1 | 7 |
| CAN CLIM 742 | 1 | 1 | 1 | 4 | 8 | · | · | · | 1 | 51 |
| CAN COMBINE 760 | 1 | 1 | 1 | 2 | 12 | 3 | 1 | · | 1 | 19 |
| CAN CORPROD PROJECTEURD 542 | · | 1 | 1 | 2 | 1 | · | · | · | 41 | 12 |
| CAN CORPROG PROJECTEURG 541 | · | 1 | 1 | 2 | 1 | 3 | 1 | · | 41 | 18 |
| CAN CPL CDPL 686 | 1 | 1 | 1 | 1 | · | · | · | · | 1 | 8 |
| CAN CPL CDPL 722 | · | · | · | · | · | · | · | 1 | · | · |
| CAN DIRECTN GEP 228 | 1 | 1 | 1 | 3 | · | 3 | · | · | 21 | 29 |
| CAN DSG 671 | 1 | 1 | 1 | 10 | 1 | 1 | 18 | · | 83 | 76 |
| CAN DSG 678 | · | · | · | 1 | · | · | · | 1 | · | 9 |
| CAN ECOLE MAE 755 | 1 | 2 | · | 1 | 3 | · | · | · | 7 | 5 |
| CAN HDC COM2003 702 | 1 | 1 | 1 | 6 | 1 | · | 1 | · | 1 | 31 |
| CAN INJ DCM3.4 947 | 1 | 1 | 1 | 24 | 16 | 9 | 15 | · | 422 | 237 |
| CAN INJ DCM3.4 948 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| CAN INJ EDC15C2 162 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN INJ EDC15C2 302 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN INJ EDC15C2 712 | 1 | 1 | 1 | 68 | 11 | 3 | 3 | · | 418 | 890 |
| CAN INJ EDC16C3 634 | · | · | · | 1 | · | 1 | 3 | 1 | · | 12 |
| CAN INJ EDC16C3 756 | 1 | 3 | 1 | 80 | 11 | 8 | 17 | · | 1010 | 601 |
| CAN INJ HDI_SID803 628 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| CAN INJ HDI_SID803 762 | 1 | 2 | 1 | 21 | 14 | 8 | 14 | · | 900 | 300 |
| CAN INJ ME745 624 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| CAN INJ ME745 767 | 1 | 1 | 1 | 11 | 11 | 3 | 3 | · | 340 | 81 |
| CAN INJ ME749 1034 | 1 | 2 | 1 | 12 | 11 | 3 | 8 | · | 992 | 89 |
| CAN INJ ME749 1035 | · | · | · | 1 | · | 1 | · | 1 | · | 12 |
| CAN INJ MM6KP 1047 | 1 | 2 | 1 | 18 | 18 | 4 | 12 | · | 860 | 199 |
| CAN INJ MM6KP 1048 | · | · | · | 1 | · | 1 | 2 | 1 | · | 12 |
| CAN INJ MM6LP 584 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN INJ MM6LP 777 | 1 | 2 | 1 | 10 | 20 | 3 | 4 | · | 856 | 74 |
| CAN INJ MM6LPB 583 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN INJ MM6LPB 754 | 1 | 2 | 1 | 9 | 17 | 3 | 3 | · | 824 | 68 |
| CAN INJ MM6LPC 949 | 1 | 2 | 1 | 10 | 19 | 3 | 4 | · | 800 | 74 |
| CAN INJ MM6LPC 950 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN KML 811 | 1 | 1 | 1 | 3 | 2 | 3 | · | · | 1 | 16 |
| CAN KML 816 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN MDS RASTREADOR 1325 | 1 | 1 | 1 | 5 | 6 | 2 | · | · | 28 | 37 |
| CAN MDS RASTREADOR 1326 | · | · | · | 1 | · | · | · | 1 | · | 9 |
| CAN PADDITIVATION POMPE_MUX_MGI 864 | 1 | 1 | 1 | 2 | 1 | 2 | · | · | 2 | 6 |
| CAN PORTEC EDPC 598 | 1 | 1 | 1 | 4 | 5 | 1 | · | · | 35 | 23 |
| CAN PORTEP EDPP 599 | 1 | 1 | 1 | 4 | 5 | 1 | · | · | 35 | 17 |
| CAN TELEMAT BOITIER_TELEMATIQUE 812 | 1 | 1 | 1 | 11 | 11 | 14 | 2 | · | 1 | 74 |
| CAN TELEMAT RT3 805 | · | · | · | 1 | · | · | · | 1 | · | 12 |
| CAN TOIT_ESC BTE 751 | · | 1 | 1 | 7 | 1 | 2 | · | · | 62 | 55 |
| CAN TOUV 759 | · | 1 | 1 | 3 | 2 | · | 1 | · | 11 | 7 |
| CAN Vehículo | · | 1 | · | · | · | · | 15 | · | · | · |

---

## 4. Árboles no alcanzables o que no existen

### 4.1 307 VAN

- **Propios no alcanzables desde `menu0000`:** 1 de 40, `menu/CALCULATEUR/307/INJ/ME745/MENU__CALCULATEUR__307__INJ__ME745__PR.s` (solo por portal).
- **Tablas de `MENU_DEF` que no se alcanzan desde `menu0000`** (14): `MENUJJ00`…`MENUJJ13` (ABR5.3, AIDE_STAT, CHANGEUR_CD, CLIM_T5, COMBINE_SAGEM, EDC16C3 `8HZ`, ESP_BOSCH5.7, HDI_SID801, MDP_CONDUCT, MDP_PASSAG, MM4MP2, S2000P, TELEMAT, TO_WEBASTO). **HIPÓTESIS:** son solo tablas de textos para el test global (`LibelleDefaut_ctor`).
- **Celdas huérfanas** con llamadas: 8 en 6 árboles (`MENUA01U`, `MENUA01V`, `MENUA502`, `…__AFFICHEUR__RT3__DIAG`, `…__INJ__EDC15C2__PR`, `…__INJ__EDC16C3__DIAG`).
- **Enlaces a árboles que no existen:** 818 nombres. Casi todos son ayudas de `Doc/`: `D6J*` (ayudas de averías de la BSI, 278), `B1S0*`, `E7BZ*`, `B1R0*`, `B1H4*`, `C5K0*`. Lista completa con `--json`.
- **Cifrados (`MDTEP`):** 1 (`MDTEP/C5JZL010.s`), no se lee.
- `ECOLE_DAV` (221) no tiene tabla en `MENU_DEF` (`MENU` vacío); `TELEMAT` tiene tabla (`MENUJJ00`) pero no centralita en GPC.

### 4.2 307 CAN

- **Propios no alcanzables desde `menu0000`:** 144 de 179. `MENU0100` solo ofrece `MENU0200` y `MENU0306` al `T5_CAN`; las centralitas se abren por portal. De `menu0000` solo llegan la BSI (`MENU0350` → `…__BMF__BSI__ZIDIAG`) y la inyección (`MENU0353` → `MENUV007`).
- **Celdas huérfanas** con llamadas: 211 en 20 árboles. Las más grandes: `…__INJ__EDC16C3__DIAG` 48, `…__BMF__BSI__DIAG` 47, `…__INJ__DCM34__DIAG` 42, `…__INJ__HDI_SID803__DIAG` 37. Ejemplo: en `MENU__CALCULATEUR__T5_CAN__BMF__BSI__DIAG.s` el menú de actuadores (`<mlien>` en (73,12), línea 55, y `<act>` (73,16), línea 933, con `ACTALIM`…`ACTCOFFREREM`) no tiene ninguna flecha de entrada. Ver duda 1.
- **Enlaces a árboles que no existen:** 143 (`B1S0*`, `E7BZ*`, `B2C*`…).
- `MENU_DEF` sin centralita en GPC: `PADDGO` (GPC lo llama `POMPE_MUX_MGI`, 864) y `RT3` (solo como `PVN_TELEMAT`/`TELE_TELEMAT`). `MAE` sin tabla.

---

## 5. Dudas

1. **`<liaison>` dentro de `<mlien>`.** En los árboles CAN el `<mlien>` inicial lleva una `<liaison>` con una sola `<mitemcell>`, y muchas celdas sin flecha de entrada empiezan cada submenú (p. ej. (11,5), (19,5), (21,5) en `…__INJ__EDC16C3__DIAG`). **HIPÓTESIS:** `<liaison>` ofrece como opciones las celdas sin flecha de entrada. Se resuelve en `ActionReact_ReactToMenuItem` (0x44b110) o con una traza `DbgOut.txt`. Hasta entonces esas funciones van en la matriz con la nota «huérfanas».
2. **Contexto del 307 CAN:** que tenga a la vez `307` y `T5_CAN`. Se confirma con `Contexte_BuildDescriptorList` (0x5382c4) o con la traza `PileContexte::TraceContexte` de una sesión real.
3. **Modo portal:** el nombre calculado `MENU__CALCULATEUR__<veh>__<familia>__<$PT$>__DIAG` está visto con un `T8`, no con un 307. Falta saber qué árboles de `CALCULATEUR/<veh>` abre Diagbox (`ZIDIAG`, `ZIPR`, `TELE`…) y con qué `$PT$`.
4. **Poda por centralitas y motores de otros vehículos:** supone que GPC y `MENU_DEF` listan todo lo que PP2000 reconoce en un 307. Si el coche del usuario tiene un motor o centralita fuera de la lista, hay que repetir con `--sin-poda-ecu` / `--sin-poda-motor`.
5. **Qué BSI tiene el coche (224, 413 u 871):** la misma función sale una vez por tipo. `CAL871.dll` no exporta `LECTDEF`, pero `MENU_DEF` le da `MENUAGA1`: su lectura de averías no pasa por su CAL (**HIPÓTESIS** de cal.md: menús genéricos de GPC).
6. **Actuadores dentro del CAL:** `TESTACTIONNEURn` es un menú que monta el propio CAL (p. ej. 13 actuadores en `TESTACTIONNEUR1` de `CAL224`, cal.md §2.2). La fila es el menú; cada actuador irá a `db/` en la fase 5. Además, 127 de 559 exports `ACT*`/`TEL*`/`APPRENTISSAGE*`/`TESTACTIONNEUR*` de los CAL del VAN (104 de 480 en el CAN) no tienen fila: o los llama el propio CAL o no hay árbol que los pida. Los que más: BSI 413 (21), BSI 224 (18), ESP_BOSCH5.7 325 (14).
7. **Lecturas del antiarranque y del odómetro:** se dejan dentro (solo leen). Confirmar con el usuario si la regla 7 las excluye también.
8. **Aplicabilidad con país y opciones** (`PAYS*`, `OPT_*`, `TELECODABLE`): son condiciones reales pero no se pueden resolver sin el coche.
9. **`<sarbre>`:** se supone que vuelve a su `destc/destl` al terminar el subárbol (formato-arbdiag.md §3, **HIPÓTESIS**).
10. **Nombre visible:** la frase `@P` es la de la última opción de menú del camino; a veces es la del menú padre (p. ej. `TELECODAGE3` lleva la de «sustitución de la BSI»).
11. **Pantallas de GPC sin `<mpm>`** (VAN 293, CAN 176): se incluyen por completitud. Algunas (`VA1`…`VAn` de las EDC16C3) pueden ser internas.
12. **Test global** (`VAN Vehículo`, `TESTGLOBAL`): una fila para todo el vehículo; lee las averías de las familias de `<tgfamille>` con las tablas de `MENU_DEF`.

---

## 6. Qué queda para el recorrido manual en la VM (segunda vía)

Con la VM arrancada, la Lexia 3 y el 307 VAN del usuario:

1. **Activar la traza** antes de empezar: `EXE/Stream32.ini`, `FileOutput=yes` → `DbgOut.txt`. Sirve para:
   - los árboles que abre WINCAD («Open CAD File»), que se cruzan con `origen`;
   - el contexto real (`PileContexte::TraceContexte`): confirma las dudas 2 y 4;
   - el `$PT$` de cada centralita (duda 3).
2. **Identificar el coche:** motor, BSI (224/413/871), inyección, caja y opciones. Con eso se filtra `variante` y se marcan como `na` (motivo tras « || ») las filas que no aplican.
3. **Recorrer cada menú, centralita por centralita**, con captura de pantalla en `docs/02-mapa-funcional/` (sin VIN). En cada pantalla:
   - comprobar que la función tiene fila (buscar por `@P` en `db/local/paridad_textos.csv`);
   - si falta, añadirla a mano con la nota «solo en la VM || …» y avisar: hay algo sin entender en el recorrido.
4. **Puntos concretos:**
   - test global y lectura de averías de las centralitas con tabla `MENUJJxx` (¿se ven?);
   - los menús de actuadores `TESTACTIONNEURn` de la BSI: contar los actuadores de cada lista (duda 6);
   - las telecodificaciones y procedimientos: solo abrir el menú y capturar; **no ejecutar nada** (regla 6);
   - si da tiempo, un 307 CAN o su modo portal desde Diagbox para las dudas 1 y 3.
5. Marcar `encontrada` solo con lo que sale de los datos (ya está); el recorrido en la VM se anota en `notas` hasta que la fase 5 añada su columna.
