// Fase 1 (comunicación): exporta el pseudocódigo de todas las funciones de un programa
// a un fichero de texto para análisis local (NO se versiona: va al scratchpad).
// Uso (headless):
//   analyzeHeadless <proyecto> <nombre> -process <PROG> -noanalysis \
//     -postScript Fase1ComExport.java <fichero_salida> [timeout_s]
// Solo lee el programa; no modifica nada.
//@category Fase1Com

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.symbol.Reference;

import java.io.FileWriter;
import java.io.PrintWriter;

public class Fase1ComExport extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        String out = args.length > 0 ? args[0] : "/tmp/decomp.c";
        int timeout = args.length > 1 ? Integer.parseInt(args[1]) : 60;
        DecompInterface di = new DecompInterface();
        di.setOptions(new DecompileOptions());
        di.openProgram(currentProgram);
        try (PrintWriter pw = new PrintWriter(new FileWriter(out))) {
            FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
            while (it.hasNext() && !monitor.isCancelled()) {
                Function f = it.next();
                if (f.isThunk() || f.isExternal()) {
                    continue;
                }
                pw.println("//==== FUNC " + f.getEntryPoint() + " " + f.getName(true));
                StringBuilder callers = new StringBuilder();
                for (Reference r : getReferencesTo(f.getEntryPoint())) {
                    Function c = getFunctionContaining(r.getFromAddress());
                    callers.append(c == null ? r.getFromAddress().toString() : c.getName()).append(' ');
                }
                pw.println("//     callers: " + callers);
                DecompileResults res = di.decompileFunction(f, timeout, monitor);
                if (res != null && res.decompileCompleted()) {
                    pw.println(res.getDecompiledFunction().getC());
                } else {
                    pw.println("// decompile failed");
                }
            }
        }
        di.dispose();
        println("exported to " + out);
    }
}
