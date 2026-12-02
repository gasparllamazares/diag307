// Fase 1 (motor): renombra funciones a partir de un TSV "programa<TAB>dirección<TAB>nombre<TAB>comentario".
// Solo aplica las filas cuyo programa coincide con el abierto. Crea la función si no existe.
// Uso (headless): -postScript Fase1MotorRename.java <fichero.tsv>
//@category Fase1Motor
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.*;

public class Fase1MotorRename extends GhidraScript {
    @Override
    public void run() throws Exception {
        String prog = currentProgram.getName();
        int n = 0;
        for (String line : Files.readAllLines(Paths.get(getScriptArgs()[0]))) {
            if (line.isBlank() || line.startsWith("#")) continue;
            String[] p = line.split("\t");
            if (p.length < 3 || !p[0].equalsIgnoreCase(prog)) continue;
            Address a = toAddr(p[1]);
            Function f = getFunctionAt(a);
            if (f == null) f = createFunction(a, null);
            if (f == null) { println("sin función en " + p[1]); continue; }
            f.setName(p[2], SourceType.USER_DEFINED);
            if (p.length > 3 && !p[3].isBlank()) f.setComment(p[3]);
            n++;
        }
        println("Fase1MotorRename: " + n + " funciones renombradas en " + prog);
    }
}
