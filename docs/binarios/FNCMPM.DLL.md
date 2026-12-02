# FNCMPM.DLL: pantallas de medidas de parámetros (MPM)

| Campo | Valor |
|---|---|
| Ruta | `APP/OUTILREP/EXE/FNCMPM.DLL` (151 552 bytes) |
| Tipo | PE32 DLL, Borland C++ (`../Src/BdParam.cpp`, `BdParam2.cpp`…) |
| Exports | 156 (incl. `__DebuggerHookData`): clases `MesureParametre`, `MPMEcran`, `MPMCalculateur`, `MPUCalculateur`, `MpEcu`, `MpKon`, `C_BdScreen`, `C_BdParam`, `C_BdValDisc`, `FDB_PARAM`, `ContexteMpm`, `TParam`, `ListeParametres`, `ValeurDiscrete`, `CEcranMPM`, `CParamMPM` |
| Imports | `FncCOM.DLL` (57: `CmdComOuvertureSessionParam`, `CmdComFermetureSessionParam`, `CmdComValeursParametres`, `CmdComIdEcran`, `CmdComMnemoActia`, `CmdComIdECU`, `CmdComExecFonction`, `ExFncKONExtractParameters`, `ValeurParam`, `StringVectorFncCom`, `ContexteCom`), `ActBD48F.DLL` (19: `CDatabase_48F`, `CTable_48F`), `cw3230`, `Stream32` |
| Lo importa | Solo `WINCAD.EXE` |
| Nivel | A (se mantiene, como lector de un formato de datos: `SCREEN`/`PARAM`/`DISCVAL`). Para la BSI del 307 VAN no interviene (ver §4) |
| Ghidra | `re_work/ghidra/fase1-cal/`, programa `FNCMPM.DLL` (382 funciones) |

## 1. Papel

FNCMPM monta las **pantallas de medidas** (`<mpm><valeur classe="MESUREPARAMETREn">`) a partir del catálogo de GPC.

- La lista de parámetros sale de la base.
- Los valores se piden a la centralita con los comandos de FNCCOM.
- Después se convierten y se formatean para la pantalla.

## 2. Datos que lee (GPC_PP2000.FDB, por SQL)

Consultas en claro en las cadenas (`C_BdParam::InitEcran` 0x004015b9, `C_BdScreen::InitTableScreen` 0x00406c3f, `FDB_PARAM::GetParamList` 0x00404c5a):

- `SELECT PARAM.*, I_SCRPAR.SCRID, I_SCRPAR.PARPOS FROM PARAM, I_SCRPAR WHERE (I_SCRPAR.SCRID = …) AND I_SCRPAR.PARID = PARAM.PARID ORDER BY I_SCRPAR.PARPOS ASC`: parámetros de una pantalla, en orden.
- `SELECT distinct S.SCRNAME, S.SCRTITRE, P.PARNAME, P.PARLIBMP FROM PARAM P, I_SCRPAR I, SCREEN S WHERE SCREEN.ECUID = '…' and S.SCRNAME <> 'MESUREPARAMETRES' and S.SCRNAME not like 'IDENTIFICATION%' and S.SCRNAME not like 'VA%' and S.SCRID = I.SCRID and I.PARID = P.PARID`: pantallas de una centralita; filtra también por `ET.ECUNAME`, `FT.FAMNAME` y `v.VEHCOMTYPE`.
- Valores discretos: `… AND I_SCRPAR.PARID=PARAM.PARID AND PARAM.PARID=I_PARDIS.PARID AND I_PARDIS.DISCID=DISCVAL.DISCID`. Columnas `DISCVAL`, `DISCVALLIB`, `DISCVALCOM`, `DISCINF`, `DISCSUP`, `DISCDEFAULT`, `DISCAIDEVALDEF`.
- Columnas de `PARAM` que usa: `PARID`, `PARNAME`, `PARLIBMP`, `PARLIBUNIT`, `PARFORMAT`, `PARVALMIN`, `PARVALMAX`, `PARDISC`, `PARIDCONF`, `PARAIDE`, `PARAIDEVAL`. De `SCREEN`: `SCRNAME`, `SCRTITRE`, `SCRCOND`, `SCRREFRESH`, `SCRAIDE`.

Conexión: `ContexteMpm::ConnectBD` (0x0040acac), con ruta, usuario y contraseña configurables (`SetPathBase`, `SetLoginBase`, `SetMdpBase`).

## 3. Flujo

| Paso | Función (dirección) | Qué hace |
|---|---|---|
| 1 | `MPMEcran::chargerEcran` (0x00414439) / `MPMCalculateur::chargerParametres` | Resuelve la pantalla (`SCRNAME`, p. ej. `MESUREPARAMETRE1`) y su lista de parámetros desde GPC |
| 2 | `MesureParametre::chargerParametres` (0x0040cea5) | Rellena `ListeParametres` / `TParam` con etiqueta, unidad, formato y límites |
| 3 | `MpEcu::ouvrirSession` (0x00410990) | `CmdComOuvertureSessionParam::initialiser` + `executerRequete` (FNCCOM → `_COM_OpenSessionParam`), con la lista de mnemónicos |
| 4 | `MesureParametre::rafraichirValeurs` (0x0040e891) → `MpEcu::rafraichirValeurs` (0x00410ce8) → `MpEcu::ChargeValeursCom` (0x00410bf9) | Pide los valores (`CmdComValeursParametres` → `_COM_GetValParam`) y los vuelca en `ValeurParam` |
| 5 | `MesureParametre::chargerValeurs` / `chargerValeurDiscrete`, `C_BdValDisc::GetValDisc` (0x00408a34), `TParam::round` | Formato decimal, valores discretos (texto por intervalo) y redondeo |
| 6 | `MpEcu::fermerSession` | `CmdComFermetureSessionParam` |

- `MpKon` es una variante que lee los parámetros de un fichero KON (`SetKonFilemane`, `ExFncKONExtractParameters`) en lugar de GPC.
- `MesureParametre::configurerSimulation` usa `CmdComValeursParametres::fournirMnemosSimules` (modo simulado de FNCCOM).

## 4. Relación con los CAL del 307 VAN

- **BSI VAN (CAL224/413):** no exporta `MESUREPARAMETREn`. Sus medidas son exports por nombre (`_TENSIONBATTERIE3729`…) y la decodificación está en el propio CAL ([cal.md §4.1](../01-arquitectura/cal.md)). FNCMPM **no interviene**.
- **Inyección y otras VAN** (**HIPÓTESIS**): CAL207 (EDC15C2) tampoco exporta `MESUREPARAMETREn`, pero tiene en `COMMAND` los comandos `LECTURE_PARAM_<LID>` y exports `TRAMExx`. Lo más probable es que las pantallas `MESUREPARAMETREn` de la familia `INJ` las resuelva FNCMPM con GPC `SCREEN`/`PARAM`. Falta ver en COMMVEH cómo `_COM_GetValParam` obtiene cada valor (¿llamando al `TRAMExx` del CAL?). Frontera con el agente de comunicación.

## 5. Para el producto

El formato `SCREEN` → `I_SCRPAR` → `PARAM` → `I_PARDIS` → `DISCVAL` de GPC es la fuente de las pantallas de parámetros. Hay que convertirlo a `db/` (fase 5). Los campos de formato (`PARFORMAT` p. ej. `1.2`), los límites y los valores discretos ya tienen aquí su significado.

## 6. Pendiente

- Semántica exacta de `SCRCOND` (condición de visibilidad) y `PARIDCONF`.
- Qué mnemónicos manda `CmdComOuvertureSessionParam` y cómo los traduce COMMVEH.
