// Fase 1 (CAL): vuelca, para el programa abierto, el grafo de llamadas y el pseudocódigo
// de todas las funciones a un directorio de trabajo FUERA del repositorio (el pseudocódigo
// de PSA/Actia no se publica). Uso headless:
//   analyzeHeadless re_work/ghidra/fase1-cal cal -process CAL224.dll -noanalysis \
//       -scriptPath tools/ghidra -postScript Fase1CalDump.java <dir_salida> [decomp=1|0]
// Salida: <dir>/<programa>/calls.tsv  (llamador, llamado, dirección de la llamada)
//         <dir>/<programa>/funcs.tsv  (dirección, nombre, tamaño, export?, nº instrucciones)
//         <dir>/<programa>/strings.tsv (función, dirección de la cadena, cadena)
//         <dir>/<programa>/decomp.c   (pseudocódigo, solo si decomp=1)
//@category Fase1Cal

import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import ghidra.program.model.data.*;
import java.io.*;
import java.util.*;

public class Fase1CalDump extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        File base = new File(args.length > 0 ? args[0] : "/tmp/fase1cal");
        boolean decomp = args.length > 1 ? args[1].equals("1") : true;
        File out = new File(base, currentProgram.getName());
        out.mkdirs();
        Listing listing = currentProgram.getListing();
        SymbolTable st = currentProgram.getSymbolTable();
        Set<Address> exports = new HashSet<>();
        for (Symbol s : st.getAllSymbols(true)) {
            if (s.isExternalEntryPoint()) exports.add(s.getAddress());
        }
        PrintWriter calls = new PrintWriter(new FileWriter(new File(out, "calls.tsv")));
        PrintWriter funcs = new PrintWriter(new FileWriter(new File(out, "funcs.tsv")));
        PrintWriter strs = new PrintWriter(new FileWriter(new File(out, "strings.tsv")));
        FunctionIterator it = listing.getFunctions(true);
        List<Function> all = new ArrayList<>();
        while (it.hasNext()) all.add(it.next());
        for (Function f : all) {
            if (monitor.isCancelled()) break;
            long ninstr = 0;
            InstructionIterator ii = listing.getInstructions(f.getBody(), true);
            while (ii.hasNext()) {
                Instruction ins = ii.next();
                ninstr++;
                for (Reference r : ins.getReferencesFrom()) {
                    RefType rt = r.getReferenceType();
                    Address to = r.getToAddress();
                    if (rt.isCall()) {
                        Function g = getFunctionAt(to);
                        String gn = g != null ? g.getName(true) : to.toString();
                        if (g == null) {
                            Symbol sy = st.getPrimarySymbol(to);
                            if (sy != null) gn = sy.getName(true);
                        }
                        calls.println(f.getEntryPoint() + "\t" + f.getName() + "\t" + to + "\t" + gn + "\t" + ins.getAddress());
                    } else if (rt.isData() || rt.isIndirect()) {
                        // llamada indirecta a import: CALL dword ptr [IAT]
                        if (ins.getFlowType().isCall()) {
                            Symbol sy = st.getPrimarySymbol(to);
                            String gn = sy != null ? sy.getName(true) : to.toString();
                            Data dd = getDataAt(to);
                            if (dd != null && dd.isPointer()) {
                                Object v = dd.getValue();
                                if (v instanceof Address) {
                                    Symbol s2 = st.getPrimarySymbol((Address) v);
                                    if (s2 != null) gn = s2.getName(true);
                                }
                            }
                            calls.println(f.getEntryPoint() + "\t" + f.getName() + "\t" + to + "\t" + gn + "\t" + ins.getAddress());
                        } else {
                            Data dd = getDataAt(to);
                            String sv = null;
                            if (dd != null && dd.hasStringValue()) {
                                sv = String.valueOf(dd.getValue());
                            } else if (dd == null || !dd.isDefined()) {
                                sv = readCString(to);
                            }
                            if (sv != null && sv.length() >= 2) {
                                strs.println(f.getEntryPoint() + "\t" + to + "\t" + sv.replace("\t", " ").replace("\n", "\\n"));
                            }
                        }
                    }
                }
            }
            funcs.println(f.getEntryPoint() + "\t" + f.getName() + "\t" + f.getBody().getNumAddresses() + "\t" + (exports.contains(f.getEntryPoint()) ? "E" : "-") + "\t" + ninstr);
        }
        calls.close(); funcs.close(); strs.close();
        if (!decomp) return;
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        PrintWriter dc = new PrintWriter(new FileWriter(new File(out, "decomp.c")));
        for (Function f : all) {
            if (monitor.isCancelled()) break;
            if (f.isThunk() || f.isExternal()) continue;
            DecompileResults res = di.decompileFunction(f, 60, monitor);
            dc.println("//==== " + f.getEntryPoint() + " " + f.getName() + (exports.contains(f.getEntryPoint()) ? " [EXPORT]" : ""));
            if (res != null && res.decompileCompleted()) {
                dc.println(res.getDecompiledFunction().getC());
            } else {
                dc.println("// decompile failed");
            }
        }
        dc.close();
        di.dispose();
    }

    private String readCString(Address a) {
        try {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < 200; i++) {
                byte b = getByte(a.add(i));
                if (b == 0) break;
                if (b < 0x20 || b > 0x7e) return null;
                sb.append((char) b);
            }
            return sb.length() >= 2 ? sb.toString() : null;
        } catch (Exception e) {
            return null;
        }
    }
}
