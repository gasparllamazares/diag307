// Fase 1 (comunicación): lista las tablas virtuales (símbolos "vftable" que crea el
// analizador RTTI de Ghidra) con el índice, el desplazamiento y la función de cada entrada.
// Uso (headless): -postScript Fase1ComVtables.java <fichero_salida>
// Solo lee el programa.
//@category Fase1Com

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Symbol;
import ghidra.program.model.symbol.SymbolIterator;

import java.io.FileWriter;
import java.io.PrintWriter;

public class Fase1ComVtables extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        String out = args.length > 0 ? args[0] : "/tmp/vtables.txt";
        try (PrintWriter pw = new PrintWriter(new FileWriter(out))) {
            SymbolIterator it = currentProgram.getSymbolTable().getAllSymbols(true);
            while (it.hasNext()) {
                Symbol s = it.next();
                if (!s.getName().equals("vftable")) {
                    continue;
                }
                pw.println("== " + s.getName(true) + " @ " + s.getAddress());
                Address a = s.getAddress();
                for (int i = 0; i < 64; i++) {
                    Address slot = a.add(i * 4L);
                    if (i > 0 && getSymbolAt(slot) != null && getSymbolAt(slot).getName().equals("vftable")) {
                        break;
                    }
                    long v = getInt(slot) & 0xffffffffL;
                    Address t = toAddr(v);
                    Function f = getFunctionAt(t);
                    if (f == null) {
                        if (getMemoryBlock(t) == null || !getMemoryBlock(t).isExecute()) {
                            break;
                        }
                    }
                    pw.println(String.format("  [%2d] +0x%02x %s %s", i, i * 4, t, f == null ? "?" : f.getName(true)));
                }
            }
        }
        println("vtables -> " + out);
    }
}
