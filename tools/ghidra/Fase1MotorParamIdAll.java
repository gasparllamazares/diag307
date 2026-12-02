// Fase 1 (motor): ejecuta "Decompiler Parameter ID" sobre TODAS las funciones del programa
// (el analizador automático solo lo aplica a las funciones nuevas). Mejora los prototipos
// cdecl de Borland para que el descompilador muestre los argumentos.
// Uso (headless): -postScript Fase1MotorParamIdAll.java
//@category Fase1Motor
import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.function.DecompilerParameterIdCmd;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.SourceType;

public class Fase1MotorParamIdAll extends GhidraScript {
    @Override
    public void run() throws Exception {
        AddressSet set = new AddressSet();
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            if (!f.isExternal() && !f.isThunk()) set.add(f.getEntryPoint());
        }
        DecompilerParameterIdCmd cmd = new DecompilerParameterIdCmd("Fase1MotorParamIdAll", set,
            SourceType.ANALYSIS, false, false, 60);
        boolean ok = cmd.applyTo(currentProgram, monitor);
        println("ParamIdAll sobre " + set.getNumAddresses() + " funciones: " + ok);
    }
}
