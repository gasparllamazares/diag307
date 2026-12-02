// Fase 1 (motor): vuelca, para el programa abierto, funciones, referencias a cadenas,
// llamadas a imports y llamadas internas, en ficheros TSV de un directorio de salida.
// Uso (headless): -postScript Fase1MotorDump.java <dir_salida>
// Solo lectura: no modifica el programa.
//@category Fase1Motor
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import ghidra.program.model.mem.*;
import java.io.*;
import java.util.*;

public class Fase1MotorDump extends GhidraScript {
    private String clean(String s) {
        if (s == null) return "";
        return s.replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r");
    }

    private String readAscii(Address a, int max) {
        try {
            StringBuilder sb = new StringBuilder();
            Memory mem = currentProgram.getMemory();
            for (int i = 0; i < max; i++) {
                byte b = mem.getByte(a.add(i));
                if (b == 0) break;
                int c = b & 0xff;
                if (c < 0x20 && c != 9 && c != 10 && c != 13) return null;
                sb.append((char) c);
            }
            return sb.length() >= 3 ? sb.toString() : null;
        } catch (Exception e) {
            return null;
        }
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        File out = new File(args.length > 0 ? args[0] : ".");
        out.mkdirs();
        String base = currentProgram.getName();
        Listing listing = currentProgram.getListing();
        FunctionManager fm = currentProgram.getFunctionManager();
        ReferenceManager rm = currentProgram.getReferenceManager();

        try (PrintWriter pw = new PrintWriter(new File(out, base + ".functions.tsv"), "UTF-8")) {
            for (Function f : fm.getFunctions(true)) {
                int ncallers = f.getCallingFunctions(monitor).size();
                pw.println(f.getEntryPoint() + "\t" + clean(f.getName(true)) + "\t" + f.getBody().getNumAddresses() + "\t" + ncallers);
            }
        }

        // Referencias desde instrucciones a cadenas (definidas o no).
        try (PrintWriter pw = new PrintWriter(new File(out, base + ".strrefs.tsv"), "UTF-8")) {
            InstructionIterator it = listing.getInstructions(true);
            while (it.hasNext() && !monitor.isCancelled()) {
                Instruction ins = it.next();
                for (Reference r : ins.getReferencesFrom()) {
                    Address to = r.getToAddress();
                    if (!to.isMemoryAddress()) continue;
                    MemoryBlock blk = currentProgram.getMemory().getBlock(to);
                    if (blk == null || blk.isExecute()) continue;
                    String s = null;
                    Data d = listing.getDataAt(to);
                    if (d != null && d.hasStringValue()) {
                        Object v = d.getValue();
                        s = v == null ? null : v.toString();
                    }
                    if (s == null) s = readAscii(to, 400);
                    if (s == null) continue;
                    Function f = fm.getFunctionContaining(ins.getAddress());
                    String fe = f == null ? "-" : f.getEntryPoint().toString();
                    String fn = f == null ? "-" : f.getName(true);
                    pw.println(fe + "\t" + clean(fn) + "\t" + ins.getAddress() + "\t" + to + "\t" + clean(s));
                }
            }
        }

        // Llamadas a funciones externas (imports) y a funciones internas.
        try (PrintWriter pi = new PrintWriter(new File(out, base + ".importcalls.tsv"), "UTF-8");
             PrintWriter pc = new PrintWriter(new File(out, base + ".calls.tsv"), "UTF-8")) {
            for (Function f : fm.getFunctions(true)) {
                for (Function callee : f.getCalledFunctions(monitor)) {
                    if (callee.isExternal() || callee.isThunk()) {
                        Function t = callee.isThunk() ? callee.getThunkedFunction(true) : callee;
                        String lib = "";
                        if (t != null && t.isExternal()) {
                            ExternalLocation el = t.getExternalLocation();
                            if (el != null) lib = el.getLibraryName();
                        }
                        pi.println(f.getEntryPoint() + "\t" + clean(f.getName(true)) + "\t" + lib + "\t" + clean(t == null ? callee.getName(true) : t.getName(true)));
                    } else {
                        pc.println(f.getEntryPoint() + "\t" + clean(f.getName(true)) + "\t" + callee.getEntryPoint() + "\t" + clean(callee.getName(true)));
                    }
                }
            }
        }

        // Exports
        try (PrintWriter pw = new PrintWriter(new File(out, base + ".exports.tsv"), "UTF-8")) {
            SymbolTable st = currentProgram.getSymbolTable();
            AddressIterator ai = st.getExternalEntryPointIterator();
            while (ai.hasNext()) {
                Address a = ai.next();
                Symbol s = st.getPrimarySymbol(a);
                pw.println(a + "\t" + clean(s == null ? "" : s.getName(true)));
            }
        }
        println("Fase1MotorDump: hecho en " + out);
    }
}
