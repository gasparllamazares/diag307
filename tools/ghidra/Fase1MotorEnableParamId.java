// Fase 1 (motor): activa el analizador "Decompiler Parameter ID" (desactivado por defecto)
// para que Ghidra deduzca los parámetros cdecl de las funciones Borland.
// Uso (headless, como -preScript antes del análisis).
//@category Fase1Motor
import ghidra.app.script.GhidraScript;

public class Fase1MotorEnableParamId extends GhidraScript {
    @Override
    public void run() throws Exception {
        setAnalysisOption(currentProgram, "Decompiler Parameter ID", "true");
        println("Decompiler Parameter ID activado en " + currentProgram.getName());
    }
}
