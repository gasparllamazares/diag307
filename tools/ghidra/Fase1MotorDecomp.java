// Fase 1 (motor): descompila funciones concretas y escribe un .c por función en un directorio
// (para leerlo en local; el resultado NO se sube al repositorio, que es público).
// Uso (headless): -postScript Fase1MotorDecomp.java <dir_salida> <dir1> [<dir2> ...]
//   cada <dirN> es una dirección hexadecimal (p. ej. 004b69a6) o "@fichero" con una dirección por línea.
// Solo lectura.
//@category Fase1Motor
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public class Fase1MotorDecomp extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) { println("uso: <dir_salida> <direcciones...>"); return; }
        File out = new File(args[0]);
        out.mkdirs();
        List<String> addrs = new ArrayList<>();
        for (int i = 1; i < args.length; i++) {
            if (args[i].startsWith("@")) {
                for (String l : Files.readAllLines(Paths.get(args[i].substring(1)))) {
                    l = l.trim();
                    if (!l.isEmpty() && !l.startsWith("#")) addrs.add(l.split("\\s+")[0]);
                }
            } else addrs.add(args[i]);
        }
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        String prog = currentProgram.getName();
        for (String s : addrs) {
            Address a = toAddr(s);
            Function f = getFunctionContaining(a);
            if (f == null) { println("sin función en " + s); continue; }
            DecompileResults r = di.decompileFunction(f, 120, monitor);
            String c = r.decompileCompleted() ? r.getDecompiledFunction().getC() : ("/* error: " + r.getErrorMessage() + " */");
            File fo = new File(out, prog + "_" + f.getEntryPoint() + ".c");
            try (PrintWriter pw = new PrintWriter(fo, "UTF-8")) {
                pw.println("// " + prog + " " + f.getEntryPoint() + " " + f.getName(true));
                pw.print(c);
            }
        }
        di.dispose();
        println("Fase1MotorDecomp: " + addrs.size() + " funciones en " + out);
    }
}
