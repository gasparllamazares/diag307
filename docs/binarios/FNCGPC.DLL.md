# FNCGPC.DLL (consultas a GPC_PP2000.FDB)

| Campo | Valor |
|---|---|
| Ruta | `APP/OUTILREP/EXE/FNCGPC.DLL` |
| Nivel | A (propuesta: **B**, ver abajo) |
| Tipo | PE32 DLL i386, Borland C++ (`cw3230`), 131 KB, `CODE` 0x401000–0x414fff |
| Exports | 77 (clases `ConnexionFireBird`, `ContexteFDB`, `FDB_IEA`, `FDB_JDD`, `FDB_TCHGT`, `FDB_TLCDG`, `UnDefaut`, `InfosDefauts`, `FiltrageDefauts`) |
| Imports | `cw3230.DLL`, `KERNEL32`, `ActBD48F.DLL` (Firebird: `CDatabase_48F`, `CTable_48F`), `Stream32.DLL` (trazas) |
| La importan | `WINCAD.EXE`, `Servpsa.dll`, `DISTANCE.DLL` (búsqueda de la cadena `FncGPC` en `EXE/`) |
| Ghidra | `re_work/ghidra/fase1-motor/` (programa `FNCGPC.DLL`) |

## Qué hace

Envoltorio de consultas SQL sobre `EXE/COM/DATA/GPC_PP2000.FDB`. No interpreta tramas ni habla con la interfaz.
El SQL está **en claro** (fragmentos que se concatenan con los valores entre comillas simples; sin parámetros preparados).
Conexión: `ContexteFDB` (singleton con ruta, nombre, usuario y clave; los fija WINCAD desde `Setup.cad`: `PathFichierCBDParam`, `FichierCBDParam`,
`LoginCBDParam`, `MdpCBDParam`) y `ConnexionFireBird::ConnectBD` → `CDatabase_48F::Connect` (traza `DbgOut.txt_2018-03-27_18h49.txt` 95–103 y 3637–3646).
Acceso a resultados: `CTable_48F::ExecQuery`, `GetRecordCount`, `GetStringValueAt(buf, tam, "COLUMNA")`, `GetShortValueAt`.

## Funciones del camino

| Dirección | Nombre (export) | Prototipo | Qué hace / SQL | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x401aa6 / 0x401bac | `ContexteFDB::getInstance`, `setAttributes(string& ruta, string& base, string& usuario, string& clave)` | singleton | Parámetros de conexión | WINCAD (`ContexteCom`/arranque) | — | traza «ContextFDB::setAttributes … Path / Name / Login / Pwd» 96–103 |
| 0x401206 / 0x4015da | `ConnexionFireBird::ConnectBD()`, `DisconnectBD()` | `this` | Conecta con los datos de `ContexteFDB` | todas las consultas | `CDatabase_48F` | «ConnexionFireBird::ConnectBD, Chemin = » |
| 0x401fac | `FdbIea_CorrespondanceIEA` (`FDB_IEA::CorrespondanceIEA(const string& veh, const string& familia, const string& ecu)`) | `→ bool`; resultado con `getIEA()`/`getFamille()` | `SELECT distinct vehcomtype, famname, ecuname, ecuieacode FROM VEHICULE V, FAMILY F, FAMTYPE FT, ECU E, ECUTYPE ET WHERE V.vehid = F.vehid and F.famtyid = FT.famtyid and E.famid = F.famid and E.ecutyid = ET.ecutyid and ecuieacode is not null and ET.ECUNAME = '…' and FT.FAMNAME = '…' and v.VEHCOMTYPE = '…'` | WINCAD `RunLectPar`, `RunExecFuncAppli`, `RunLanceTelecodage` (8 llamadas) | `CTable_48F::ExecQuery/GetStringValueAt("ECUIEACODE")` | cadenas en la función |
| 0x4024b6 | `FDB_IEA::CorrespondanceNomFamille(const string& veh, const string& iea)` | `→ bool` | `SELECT distinct famname … and V.VEHCOMTYPE = '…' and E.ECUIEACODE = '…' and famname not like 'PVN$_%' escape '$' and famname not like 'TELE$_%' escape '$'` | WINCAD (1) | `CTable_48F` | cadenas |
| 0x402a7c | `FdbJdd_GetPhraseCodeDefautEx` (`FDB_JDD::getPhraseCodeDefautEx(ecuCode, veh, código, long&, bool, …)`) | `→ bool` | Texto (`FAULIB`) de un código de avería: `SELECT distinct fa.FAULIB FROM VEHICULE v, FAMILY f, ECU e, ECUTYPE et, I_ECUFAU i, FAULT fa WHERE … et.ECUFAUTYPE in ('00','01','02','03','04','05','10','12') and e.ECUISINJDD = 1 and e.ECUCODE = '…' and v.VEHCOMTYPE = '…' and fa.FAUCODEECU = '…' and fa.FAULIB is not null` + `UNION` con las de `ECU_BODYGENERIC` (si hay una ECU de tipo `ECUFAUTYPE = '11'`) | `FDB_JDD::getPhraseCodeDefaut` 0x4029f1, WINCAD (1) | `CTable_48F` | «FDB_JDD::getPhraseCodeDefaut», «Phrase code défaut : » |
| 0x403265 | `FDB_JDD::getFamilleCodeDefaut(ecuCode, veh)` | `→ bool` | `SELECT distinct ft.FAMNAME FROM VEHICULE v, FAMILY f, FAMTYPE ft, ECU e WHERE … e.ECUISINJDD = 1 and e.ECUCODE = '…' and v.VEHCOMTYPE = '…'` | WINCAD (2) | `CTable_48F` | cadenas |
| 0x40362b | `FDB_JDD::getFamilleFromVehicule(string& veh)` | `→ bool` | `SELECT distinct ft.FAMNAME … e.ECUISINJDD = 1 and v.VEHCOMTYPE = '…'` | WINCAD (2) | `CTable_48F` | cadenas |
| 0x4046c7 | `FDB_TLCDG::getTypeTelecodage(veh, familia, ecu)` | `→ string` | `SELECT distinct vehcomtype, famname, ecuname, ecutypetele FROM … ecutypetele is not null and ET.ECUNAME = '…' and FT.FAMNAME = '…' and v.VEHCOMTYPE = '…'` | WINCAD (1) | `CTable_48F` | cadenas |
| 0x403db6 / 0x403b15 | `FDB_TCHGT::getTypeTelechargement`, `getCalibration` | | `… ecutypetlch …`, `E.ECUTYPETLCH = 'CAL'` | WINCAD (telecarga) | `CTable_48F` | fuera de alcance |
| 0x405489 | `InfosDefauts::GetInfosDefauts(long ecuId, TArrayAsVector<UnDefaut>&)` | | Completa los `UnDefaut` (código, código de método, tipo, estado, texto) | `GetInfosDefautsAvecPCode` 0x4053c4, `…AvecCodeMethode` 0x4053e1 (WINCAD) | `InterrogerBD` | «libelles avec PCode non dispo» |
| 0x4082b2 | `InfosDefauts_InterrogerBD` (`InfosDefauts::InterrogerBD(const string& código, E_TypeCodeDefaut, bool)`) | | Ejecuta la consulta de `ConstruireRequete` y lee `FAUCODEECU`, `FAUCODEMETHOD`, `FAUTYPE`, `FAUSTAT`, `FAULIB` | `GetInfosDefauts`, `GetInfosDefautsGenerique` | `ConstruireRequete`, `CTable_48F` | «Recherche du code défaut : » |
| 0x408c1c | `InfosDefauts_ConstruireRequete` | `string (const string& código, E_TypeCodeDefaut) const` | `SELECT f.FAUCODEECU, f.FAUCODEMETHOD, f.FAUTYPE, f.FAUSTAT, f.FAULIB FROM FAULT f, I_ECUFAU i, ECU ecu WHERE ecu.ECUID = <id> AND ecu.ECUID = i.ECUID AND i.FAUID = f.FAUID AND f.<FAUCODEECU\|FAUCODEMETHOD> = '…'` (**HIPÓTESIS** del orden exacto de las uniones; las columnas y tablas son literales de la función) | `InterrogerBD` | `ConstruireListeCode` | «InfosDefauts::ConstruireRequete, requete = » |
| 0x4055f0 | `InfosDefauts::GetAllInfosDefauts(long ecuId, …)` | | Todas las averías de la ECU: `… AND FAUCODEECU NOT IN ('00Z','ZZZ')` | WINCAD | `CTable_48F` | cadenas |
| 0x406b63 / 0x40b611 / 0x40d287 | `GetAllInfosDefautsHabitacle`, `ConstruireRequeteHabitacle`, `GetLibellesHabitacle` | | Averías genéricas de habitáculo (`ECUTYPE.ECUNAME = 'ECU_BODYGENERIC'`); código de método no válido → `ZZZ` | WINCAD (1) | `CTable_48F` | «CODE METHODE KO (remplacé par ZZZ)» |
| 0x40dada | `FiltrageDefauts::Initialiser(const string& veh, const string& ecu)` | | Prepara el filtrado | WINCAD `AutomateRecupDef_Execute` 0x4e993c, `DeterminerTypeLectDef` 0x4ebefc | — | import en WINCAD |
| 0x40db0c | `FiltrageDefauts_ConstruireRequete` | `string (const string&, bool, …) const` | `SELECT DISTINCT D.FAUCODEECU, D.FAUCODEMETHOD, FT.FAMNAME FROM FAULT D, I_ECUFAU I, ECU E, FAMILY F, FAMTYPE FT, VEHICULE V WHERE E.ECUID=I.ECUID AND I.FAUID=D.FAUID AND E.FAMID=F.FAMID AND F.FAMTYID=FT.FAMTYID AND F.VEHID=V.VEHID …` (**HIPÓTESIS** del orden; nombres literales) | `FiltrerDefautSyst*` | — | cadenas |
| 0x410816 / 0x410483 / 0x410e57 | `FiltrerDefautSystHote`, `…Centralise`, `…Deportes` | | Separa averías de la BSI (sistema anfitrión), de un sistema centralizado (BECB) y de centralitas remotas que la BSI informa | WINCAD (2/2/—) | ConstruireRequete | «FiltrageDefauts::FiltrerDefautSystHote, echec requête» |
| 0x4111a5 | `FiltrageDefauts::EstSystemHote(TArrayAsVector<string>&)` | `→ bool` | `SELECT DISTINCT FT.FAMNAME …` | WINCAD (1) | `CTable_48F` | cadenas |

`UnDefaut` (0x401… exports `Get/SetPCode`, `Get/SetCodeMethode`, `Get/SetLibelle`, `Get/SetStatut`, `Get/SetType`): objeto de datos de una avería.

## Relevancia para el 307 VAN

- Las centralitas del 307 VAN tienen tablas de averías propias en los árboles (`<lecturedef>` + `<def>`, p. ej. `menu/AG/MENUAGA1.S`), así que FNCGPC
  no da los textos en ese caso. Interviene en: tablas `<lecturedefGPC>`, filtrado BSI/remotas (`FiltrageDefauts`) y código IEA (`FDB_IEA`) antes de
  `<mpm>`/telecodificación.
- **Propuesta de nivel: B.** Su comportamiento queda descrito por el SQL de esta tabla; el producto puede hacer las mismas consultas sobre un volcado de GPC.
  No hay algoritmo propio que documentar a nivel de instrucción.

## Pendiente

- Confirmar el orden de las uniones de `ConstruireRequete` y `FiltrageDefauts::ConstruireRequete` (se construyen por trozos).
- Qué significa cada `ECUFAUTYPE` ('00'…'12', '11' = genérico de habitáculo) y `ECUISINJDD`.
