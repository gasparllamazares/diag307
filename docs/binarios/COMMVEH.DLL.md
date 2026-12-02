# `APP/OUTILREP/EXE/COMMVEH.DLL` (nivel A)

- **Qué es:** capa «vehículo/centralita» de PP2000 (Borland C++Builder 5 + BIDS, x86, 495 616 B, 2018; fuentes `../Src/CMCAL.CPP`, `cmcal2.cpp`, `CBDCOM.CPP`, `CMCONTXT.CPP`, `CMDLLAPP.CPP`, `CLASSBUF.CPP`, `CommCal.cpp`, `tablelid.cpp`). 416 exports.
- **Quién la carga:** `FNCCOM.DLL` según `FncCom.ini` (`NomDllCom=CommVeh.dll`); DbgOut: `DllComDynamique::ChargerDll`. Los 726 `com\CAL<n>.dll` la importan estáticamente.
- **Carga a su vez:** `CommCAL.dll` (dinámica), `com\cal<ECUTYID>.dll` (dinámica), `XMLTrace.dll` (traza), y estáticamente `ActBD48F.DLL` (Firebird: GPC/QUICKDEF), `Stream32.DLL` (DbgOut), `Decode32.DLL` (`@Decodage$qpuci`, TEP), `Actdial.DLL`.
- **Proyecto de Ghidra:** `re_work/ghidra/fase1-comunicacion/` (programa `COMMVEH.DLL`). Las cadenas de Borland se referencian por dirección absoluta en el código; para localizarlas se buscó el VA de la cadena en `.text` (ver `docs/01-arquitectura/comunicacion.md`).

## 1. API que expone

### 1.1 A WINCAD/FNCCOM (exports C)

| Grupo | Exports | Uso |
|---|---|---|
| Sesión y placa | `_COM_OpenSession`, `_COM_CloseSession`, `_COM_Init`, `_COM_Reset`, `_COM_BoardGetInfo`, `_COM_GetVersion`, `_COM_GetStatus`, `_COM_GetResult`, `_COM_ReadVoltage`, `_COM_SetPlusVBAT`, `_Test_Tension_Batterie`, `_Test_Tension_Plus_APC` | Inicializar la VCI y medir tensiones (DbgOut `EtablirSessionCalculo ==> TestPlusAPC`) |
| Vehículo y centralita | `_COM_VehiculeOpen/Close`, `_COM_VehGetInfo`, `_COM_CalcOpen(handle, familia, nombre)`, `_COM_LoadCalcProtocole`, `_COM_CalcClose`, `_COM_CalcExecFunc`, `_COM_CalcExecCmd`, `_COM_CalcGetInfo`, `_COM_FamilyGetList`, `_COM_FamilyGetCalc`, `_COM_GetScreenIdent`, `_COM_GetMnemoActia` | Abrir una centralita por familia (DbgOut `COM_CalcOpen P:handle : 1 P:family : INJ`) y ejecutar funciones del CAL |
| Parámetros | `_COM_OpenSessionParam`, `_COM_GetValParam`, `_COM_CloseSessionParam` | Medidas |
| Averías «DVA» | `_DVA_Initialise`, `_DVA_Ouvre_Session/_Ferme_Session/_Est_Ouverte`, `_DVA_Donne_Nb_Defauts`, `_DVA_Donne_Defaut`, `_DVA_Donne_CodeDefaut/_LocalisationDefaut/_StatutDefaut`, `_DVA_Defaut_Possede_VA`, `_DVA_Donne_Nb_VA`, `_DVA_Donne_VA` | Lista de averías con «valeurs associées» (**HIPÓTESIS**: contexto de avería) |
| Catálogo GPC | `_Donner_Liste_Vehicule/_Famille/_Calculateur/_Fonction/_Commande/_Mnemonique/_Screen`, `_Donner_Nom_Calculateurs`, `_Donner_Id_Screen`, `_Possede_prise_16voie`, `_Envoyer_Cmd`, `_Detruire_Les_Donnees` | Consultas a `GPC_PP2000.FDB` y envío de un comando suelto |

### 1.2 A los `CAL<n>.dll` (clases C++ exportadas)

`CAL224.dll` (BSI del 307 VAN) importa de COMMVEH, entre otras: `@Buf@com$qpcp3Buf` (comando por nombre), `@Buf@set/get/move/concat/clear`, `@Buf@ExecuteFnc$qpxcr5Stock`, `@Buf@ReadVoltage`, `@Buf@CalculCRC`, `@TableLID@RemplirTableLID/GetECUFrame/GetParamValue/DecodeData/GetListDef/GetListFamLID`, `@Sort_Faults$qr3Buf`, `@Stock@SetContexteTEP/GetContexteTEP`, `@Temporisation$qul`, `@C_CTX_ComContext@mGetCommDataFilePath$qv` (`tools/drivers_usb_pe.py -i`). Es decir: **el CAL decide qué pedir; COMMVEH lo envía y ofrece decodificadores comunes.**

## 2. Carga de `com\CAL<n>.dll`

- `<n>` = **`ECUTYPE.ECUTYID`** de la centralita elegida: DbgOut `C_Cal::Charger : id=390 id_type=772 nom=GENERIC_CAN …` seguido de `LoadLibrary D : C:\APP\OUTILREP\EXE\com\cal772.dll`.
- Ruta y nombre: `COMMVEH.INI [COMMFC] FuncDLLPath=com`, `FuncDLLName=cal` + `%ld.dll` (cadena +0x5fc09) en `C_DAP_DLLAppContext_LoadAppFuncDLL` (0x00427bc9). Hay variantes antiguas `00.DLL`/`NbOfDLL` («Anciennes DLLs de fonctions applicatives»).
- Las funciones se buscan como `<FUNCNAME><FUNCID>` (`Exefnc avec = INITDIAG9286`, `2 GetProcAddress('INITDIAG9286') returns: OK`). `C_Cal_ExeFnc` (0x004171ee) primero mira la base (`La FA est trouvee dans la base`, tabla `FUNC`/`I_ECUFUN`) y luego la DLL (`La FA est trouvee dans la DLL`).

## 3. Funciones del camino (abrir centralita y enviar comandos)

| Dirección | Nombre | Prototipo (Borland) | Qué hace | Quién la llama | A quién llama | Evidencia |
|---|---|---|---|---|---|---|
| 0x004254e0 | `@C_CTX_ComContext@$bctr$qp11HINSTANCE__` | constructor | Lee `COMMVEH.INI [COMMECU]` (Product, rutas, Trace), carga `CommCAL.dll` («DLLShared») | `DllMain` | `C_CommCal_LoadFuncCommCAL`, `mLoadTraceDLL` | cadenas +0x5f0af…+0x5f4ea |
| 0x004300f8 | `C_CommCal_LoadFuncCommCAL` | `bool (C_CommCal*)` | 61 `GetProcAddress(CommCALHinstance32, "_COM_…")` | contexto | — | +0x61d90 `Entering in C_CommCal::LoadFuncCommCAL()` |
| 0x0042fce8 | `C_CommCal_GetInstance` | `C_CommCal* (void)` | *Singleton* (0xDC B) | ~70 sitios | — | `DAT_004628bc` |
| 0x00416752 | `C_Cal_Charger` | método de `C_Cal` | Carga la centralita de GPC: `ECUID`, `ECUTYID`, nombre, `PROTID`, `ECUINGLOBTST`, `ECUKLINVERT`, `ECUP2TIMEOUT`, `ECUP3TIMEOUT`, `ECUSTMIN`, `ECUTYPEINIT`, `ECUTYPETLCH/TELE`, `ECUIEACODE` | `COM_CalcOpen` | `CBDCom` | log `C_Cal::Charger : id=%ld id_type=%ld nom=%s prot_id=%ld in_tg=%d inv_KL=%d ecuP2Timeout=%d …` (+0x5cbd7); SQL +0x54e55 |
| 0x00408368 | `CBDCom_GetProtocol` | `bool (CBDCom*, …, PROTID, 5 nombres, 5 blobs, 5 códigos, headerSize…)` | `select * from protocol p, prottype pt where …` → `PROTFILE1..5`, `PROTCMD1..5`, `PROTNBFILES`, `PROTHEADEROFFSET` | `C_Cal_OpenComm` | `ActBD48F` | SQL +0x552d5; avisos `----------RF_nom_cmd_2..5 is null` (+0x5934f…) |
| 0x00416d79 | `C_Cal_OpenComm` | `bool (C_Cal*, T_Status*)` | Lee protocolo; tipo de enlace (+0x5F) = 1 CAN / 2 K/L; `C_Cal_RouteECU`; `C_CommCal_ChargeProtocolFile` con los ficheros y códigos (en test global evita recargar) | 0x00415bac, 0x00422e19, 0x00434bdd | `CBDCom_GetProtocol`, `C_Cal_RouteECU`, `C_CommCal_GetInstance`, `C_CommCal_ChargeProtocolFile` | cadenas `Header Size %d`, `ROUTEECU OK : %s`, `Avant ChargeProtocolFile …` (+0x5cce4…+0x5cd8f) |
| 0x004196e6 | `C_Cal_RouteECU` | `bool (C_Cal*)` | Pide la ruta a la VCI | `C_Cal_OpenComm` | `C_CommCal_RouteECU` | — |
| 0x004313e5 | `C_CommCal_RouteECU` | `bool (C_CommCal*, int driverType, u16 ecuId, T_Status*)` | → `_COM_RouteECU` | `C_Cal_RouteECU` | CommCAL | log +0x64dc0 `C_CommCal::RouteECU(DriverType: %d, EcuID: %d) …` |
| 0x004314ae | `C_CommCal_ChargeProtocolFile` | `bool (C_CommCal*, u16 ecuId, …)` | → `_COM_ChargeProtocolFile` | `C_Cal_OpenComm` | CommCAL | log +0x64e69 |
| 0x004171ee | `C_Cal_ExeFnc` | `bool (C_Cal*, const char *func, long funcId, Buf *res)` | Ejecuta `<FUNC><ID>`: base o DLL; copia el búfer resultado | `_COM_CalcExecFunc` | `C_DAP_DLLAppContext_*`, CAL | logs `Exefnc avec = %s%d`, `C_Cal::ExeFnc Def-A/B/C` |
| 0x00427bc9 | `C_DAP_DLLAppContext_LoadAppFuncDLL` | — | `LoadLibrary com\cal%ld.dll` | `C_Cal` | `LoadLibraryA` | +0x5fbe8, +0x5fc09 |
| 0x004102e0 | `@Buf@com$qpcp3Buf` | `Buf::com(char *cmd, Buf *params)` | Punto de entrada de los CAL para enviar un comando por mnemónico (`INIT`, `IDENTIFICATION`, `LECTURE_DEFAUTS`, `GENERIQUE`…) | CAL (import), `DefautPSA2000`, `Buf::BUFSAL` | `C_CommCal_GetInstance`, `C_Cal_Com` | export 82; log `Buf::com(Cmd: '%s')` |
| 0x00418265 | `C_Cal_Com` | `bool (C_Cal*, const char *cmd, Buf *in, Buf *out)` | Busca el comando de la centralita y lo ejecuta | `Buf::com`, `Buf::com_fichier_externe`, 0x00435539 | `C_Cal_SendGpcCommand`, 0x0041accb | — |
| 0x004182f0 | `C_Cal_SendGpcCommand` | — | Comando de la tabla GPC `COMMAND` (`COMECU`=`Code cal`, `COMCODE`=`Code Com`, `COMDATATYPE`: `D` datos fijos `COMDATA`, `+` datos del llamante) → envía y recoge | `C_Cal_Com` | `C_CommCal_SendAndGetResult` | carácter `'+'` en +0x23 de la entrada; SQL `select * from ecu e,ecutype et,command c …` (+0x55212) |
| 0x004325c7 | `C_CommCal_SendAndGetResult` | — | `SendCommand` + `GetResult` | `C_Cal_SendGpcCommand`, `_Envoyer_Cmd`, otros | `C_CommCal_SendCommand`, `C_CommCal_GetResult` | — |
| 0x004315bb | `C_CommCal_SendCommand` | `bool (C_CommCal*, u16 ecuId, T_VciCmd*, u32 *resultSize)` | → `_COM_SendCommand` | `C_CommCal_SendAndGetResult`, `C_Cal_SendCommandDirect` | CommCAL | log +0x64f06 `C_CommCal::SendCommand(EcuID: %d, ...) returns %d with ResultSize: %d` |
| 0x00431685 | `C_CommCal_GetResult` | `bool (C_CommCal*, u16 ecuId, u32 size, u8*)` | → `_COM_GetResult` | ídem | CommCAL | log +0x64fe0 |
| 0x00421e91 | `Buf_FindCommand` | — | Camino DSD: busca el comando por mnemónico (`recherche commande : %s`) para la cabecera VCI | `Buf::executeServiceUnit` | — | +0x5ebf9; DbgOut `recherche commande : GENERIQUE_HN` |
| 0x00431ff8 | `C_CommCal_ExecuteServiceUnit` | — | → `_COM_executeServiceUnit` | 0x0043bff3 | CommCAL | log +0x64c94 |
| 0x004232ce | `C_Cal_SendCommandDirect` | — | **HIPÓTESIS:** envío directo (OBD1OnGround y otros) | 0x00414da5, 0x00416624, 0x0041629b | `C_CommCal_SendCommand` | — |
| 0x00430f08 / 0x0043146c / 0x00431221 | `C_CommCal_OpenCommSession` / `_RemoveECU` / `_MesureTension` | — | Pasarelas a CommCAL con log | contexto / `C_Cal` | CommCAL | logs +0x63c19, +0x64e2a, +0x63e7c |

## 4. Decodificación y otros servicios para los CAL (solo API; prioridad baja)

| Clase / función | Qué es | Evidencia |
|---|---|---|
| `TableLID` / `OneTableLID` / `ParamLID` (`tablelid.cpp`) | Tablas de LID (Local IDentifier) de la BSI: familias `FamillesLID` de `COM/DATA/Bsi.ini` (`C0,B0,D0,A0,83`) y `listeini.ini`; por LID, parámetros con posición absoluta/relativa, tipo, máscara y *mapping*. `GetECUFrame`, `RemplirTableLID`, `GetParamValue`, `DecodeData`, `GetListDef` (averías a partir de LID) | cadenas +0x6c8df `listeini.ini`, +0x6c959 `Bsi.ini`, +0x6c98b `FamillesLID`; imports de CAL224 |
| `Defaut_PSA2` (0x004535d5, 0x00453860), `Defaut_PSA2_LEXIA`, `Sort_Faults` | Decodificación de códigos de avería PSA2 (`code_2_PSA`) a partir de la respuesta | exports; cadenas `Codef PSA2:error TABLE_DEFAUT_VIDE` (+0x6ed39) |
| `C_DefautPSA2000`, `C_TableDefautPSA2000::mAnalyseTrame` (0x00426682), `DefautPSA2000` (0x00453f63) | Tabla de averías KWP2000 PSA (permanentes/fugitivas, filtrado `T_CMDF2000_Filtrage`); `DefautPSA2000` llama a `Buf::com` para leerlas | exports y llamadores de `Buf::com` |
| `Defaut_BOSCH_CNTXT_5_Bits`, `Defaut_Bosch_ABR_5` | Averías Bosch (ABR5) | exports |
| `ObjetTep` (129 exports: `LDA8`, `JUMP`, `SETBIT`, `AFFMES`…, `LoadEDFile` 0x0044ae86, `LoadTTFile` 0x0044a660) | Intérprete de programas TEP (`RTEP/<NUMCAL>/*.ED`, `NTEST/*.TT`, textos cifrados `DICORTEP` vía `Decode32`) | cadenas `NUMCAL\`, `NTEST\` (+0x6e022) |
| `BDOpcodes` | Tabla de *opcodes* de TEP | exports |
| `Stock` | Contexto de ejecución de funciones del CAL / TEP | exports |

**HIPÓTESIS:** el TEP no se usa en el 307 (directorios `RTEP` de centralitas antiguas); confirmar en la fase 2 si algún menú del 307 lo invoca.

## Pendiente

- Prototipos exactos de `C_Cal_*` (Borland *register*; Ghidra no recupera bien los parámetros).
- De dónde sale el timeout de `T_VciCmd` para comandos de centralita (**HIPÓTESIS**: 3.ª columna del `.PC`).
- Detalle de `TableLID` y `C_TableDefautPSA2000::mAnalyseTrame` para la decodificación de averías del 307 VAN (fase 4/5, junto con el agente de CAL).
