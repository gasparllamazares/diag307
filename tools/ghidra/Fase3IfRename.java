// Fase 3 (interfaz Lexia 3): aplica los nombres de tools/ghidra/fase3_if_nombres.csv
// (columnas: programa,direccion,nombre,comentario) al programa abierto.
// "programa" es la ruta del programa dentro del proyecto (p. ej. /x86/VCommUsb.dll o /GestProt.dll):
// así se distinguen los dos VCommUsb.dll (x86 y x64), que tienen el mismo nombre.
// Crea la función si no existe; pone el comentario como comentario de cabecera (plate).
// Uso (headless): analyzeHeadless re_work/ghidra/fase3-interfaz fase3-interfaz[/x86|/x64] \
//   -process <PROG> -noanalysis -scriptPath tools/ghidra -postScript Fase3IfRename.java <ruta_csv>
//@category Fase3If

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.CodeUnit;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

public class Fase3IfRename extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String csv = getScriptArgs()[0];
        String prog = currentProgram.getDomainFile().getPathname();
        int ok = 0, miss = 0;
        try (BufferedReader br = new BufferedReader(new InputStreamReader(new FileInputStream(csv), StandardCharsets.UTF_8))) {
            String line = br.readLine(); // cabecera
            while ((line = br.readLine()) != null) {
                String[] p = line.split(",", 4);
                if (p.length < 3 || !p[0].equalsIgnoreCase(prog)) {
                    continue;
                }
                Address a = toAddr(Long.parseLong(p[1], 16));
                Function f = getFunctionAt(a);
                if (f == null) {
                    f = createFunction(a, null);
                }
                if (f == null) {
                    println("sin función en " + a);
                    miss++;
                    continue;
                }
                f.setName(p[2], SourceType.USER_DEFINED);
                if (p.length > 3 && !p[3].isEmpty()) {
                    currentProgram.getListing().setComment(a, CodeUnit.PLATE_COMMENT, "Fase3If: " + p[3]);
                }
                ok++;
            }
        }
        println(prog + ": renombradas " + ok + ", fallos " + miss);
    }
}
