// Fase 1 (CAL): renombra funciones del camino y propaga los nombres a otros CAL por huella.
// Uso headless (dos pasadas):
//   1) en CAL224.dll:  -postScript Fase1CalRename.java name  <fichero_huellas>
//      aplica los nombres de MAP (direcciones de CAL224) y escribe la huella de cada una;
//   2) en los demás:   -postScript Fase1CalRename.java apply <fichero_huellas>
//      busca funciones con la misma huella exacta y, si la coincidencia es única, las renombra.
// Huella = nº de instrucciones + hash de la secuencia de mnemónicos (sin operandos) + secuencia de
// llamadas a imports. Los CAL salen de fuentes comunes, así que las funciones de biblioteca coinciden.
//@category Fase1Cal

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import java.io.*;
import java.util.*;

public class Fase1CalRename extends GhidraScript {
    // dirección en CAL224.dll -> nombre
    static final String[][] MAP = {
        {"0x461945", "Cal_ReadFaultsLidPair"},
        {"0x45d25e", "Cal_LoadFaultCodeMap"},
        {"0x45d15c", "Cal_SetFaultMapEntry"},
        {"0x4a07b4", "Cal_GetLidParamTable"},
        {"0x497cf1", "Cal_ReadLidParams"},
        {"0x4984f9", "Cal_ReadLidParams2"},
        {"0x4977d4", "Cal_FindParamInList"},
        {"0x4979d9", "Cal_ParamToFloat"},
        {"0x49943a", "Cal_ConvertRawToPhys"},
        {"0x4999d6", "Cal_RawToLong"},
        {"0x499aab", "Cal_RawToByte"},
        {"0x43bfd0", "Act_Init"},
        {"0x43c079", "Act_SetCommands"},
        {"0x43c2a0", "Act_Run"},
        {"0x464d8e", "Act_CountItems"},
        {"0x464ec3", "Act_SelectItem"},
        {"0x47deb0", "Cal_DefineListItem"},
        {"0x47dd5c", "Act_DefineLabel"},
        {"0x44de53", "Cal_ShowClearFaultsError"},
        {"0x4a1014", "bcc_InitExceptBlock"},
    };

    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        String mode = a.length > 0 ? a[0] : "name";
        File f = new File(a.length > 1 ? a[1] : "/tmp/fase1cal_fp.tsv");
        if (mode.equals("name")) {
            PrintWriter pw = new PrintWriter(new FileWriter(f));
            for (String[] m : MAP) {
                Address ad = toAddr(m[0]);
                Function fn = getFunctionAt(ad);
                if (fn == null) fn = createFunction(ad, m[1]);
                if (fn == null) { println("sin función en " + m[0]); continue; }
                fn.setName(m[1], SourceType.USER_DEFINED);
                pw.println(m[1] + "\t" + fp(fn));
            }
            pw.close();
            println("Fase1CalRename: " + MAP.length + " nombres en " + currentProgram.getName());
        } else {
            Map<String, String> want = new HashMap<>();
            BufferedReader br = new BufferedReader(new FileReader(f));
            String l;
            while ((l = br.readLine()) != null) {
                String[] p = l.split("\t", 2);
                if (p.length == 2) want.put(p[1], p[0]);
            }
            br.close();
            Map<String, List<Function>> found = new HashMap<>();
            for (Function fn : currentProgram.getFunctionManager().getFunctions(true)) {
                String k = fp(fn);
                if (want.containsKey(k)) found.computeIfAbsent(k, x -> new ArrayList<>()).add(fn);
            }
            int n = 0;
            for (Map.Entry<String, List<Function>> e : found.entrySet()) {
                String nm = want.get(e.getKey());
                if (e.getValue().size() == 1) {
                    Function fn = e.getValue().get(0);
                    fn.setName(nm, SourceType.USER_DEFINED);
                    println("FASE1CAL " + currentProgram.getName() + " " + fn.getEntryPoint() + " " + nm);
                    n++;
                } else {
                    println("FASE1CAL " + currentProgram.getName() + " ambiguo " + nm + " x" + e.getValue().size());
                }
            }
            println("Fase1CalRename: " + n + " de " + want.size() + " propagados a " + currentProgram.getName());
        }
    }

    private String fp(Function fn) {
        Listing lst = currentProgram.getListing();
        StringBuilder mn = new StringBuilder();
        StringBuilder calls = new StringBuilder();
        int n = 0;
        InstructionIterator it = lst.getInstructions(fn.getBody(), true);
        while (it.hasNext()) {
            Instruction ins = it.next();
            n++;
            mn.append(ins.getMnemonicString()).append(' ');
            if (ins.getFlowType().isCall()) {
                for (Reference r : ins.getReferencesFrom()) {
                    Function g = getFunctionAt(r.getToAddress());
                    if (g != null && (g.isThunk() || g.isExternal())) {
                        Function t = g.isThunk() ? g.getThunkedFunction(true) : g;
                        calls.append(t.getName()).append(',');
                    }
                }
            }
        }
        return n + ":" + Integer.toHexString(mn.toString().hashCode()) + ":" + Integer.toHexString(calls.toString().hashCode());
    }
}
