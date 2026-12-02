// Fase 1 (motor): mejora la cobertura de funciones en binarios Borland C++ (x86).
// 1) Punteros reubicados (tabla .reloc) que apuntan a código no desensamblado (vtables, tablas de eventos OWL).
// 2) Prólogos "push ebp; mov ebp,esp" (55 8B EC) fuera de instrucciones existentes.
// Desensambla y crea funciones en esos puntos. Después conviene relanzar el análisis.
// Uso (headless): -postScript Fase1MotorFindFuncs.java
//@category Fase1Motor
import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.reloc.*;
import java.util.*;

public class Fase1MotorFindFuncs extends GhidraScript {
    private int created = 0;

    private boolean tryCreate(Address a) {
        Listing l = currentProgram.getListing();
        if (l.getInstructionContaining(a) != null) {
            if (l.getInstructionAt(a) != null && getFunctionAt(a) == null && getFunctionContaining(a) == null) {
                CreateFunctionCmd c = new CreateFunctionCmd(a);
                if (c.applyTo(currentProgram, monitor)) { created++; return true; }
            }
            return false;
        }
        if (l.getDefinedDataContaining(a) != null) return false;
        DisassembleCommand dc = new DisassembleCommand(a, null, true);
        if (!dc.applyTo(currentProgram, monitor)) return false;
        if (l.getInstructionAt(a) == null) return false;
        if (getFunctionContaining(a) != null) return false;
        CreateFunctionCmd c = new CreateFunctionCmd(a);
        if (c.applyTo(currentProgram, monitor)) { created++; return true; }
        return false;
    }

    @Override
    public void run() throws Exception {
        Memory mem = currentProgram.getMemory();
        MemoryBlock code = null;
        for (MemoryBlock b : mem.getBlocks()) {
            if (b.isExecute() && (code == null || b.getSize() > code.getSize())) code = b;
        }
        if (code == null) { println("sin bloque ejecutable"); return; }
        println("Bloque de código: " + code.getName() + " " + code.getStart() + "-" + code.getEnd());

        // 1) Reubicaciones fuera del código que apuntan al código
        TreeSet<Address> targets = new TreeSet<>();
        RelocationTable rt = currentProgram.getRelocationTable();
        Iterator<Relocation> it = rt.getRelocations();
        while (it.hasNext()) {
            Relocation r = it.next();
            Address src = r.getAddress();
            if (code.contains(src)) continue;
            try {
                long v = mem.getInt(src) & 0xffffffffL;
                Address t = currentProgram.getAddressFactory().getDefaultAddressSpace().getAddress(v);
                if (code.contains(t)) targets.add(t);
            } catch (Exception e) { }
        }
        println("Destinos de reubicación en código: " + targets.size());
        for (Address t : targets) {
            if (monitor.isCancelled()) break;
            tryCreate(t);
        }
        println("Funciones creadas (reloc): " + created);

        // 2) Prólogos 55 8B EC
        int before = created;
        Address a = code.getStart();
        byte[] pat = new byte[] { 0x55, (byte) 0x8b, (byte) 0xec };
        while (a != null && a.compareTo(code.getEnd()) < 0 && !monitor.isCancelled()) {
            Address f = mem.findBytes(a, code.getEnd(), pat, null, true, monitor);
            if (f == null) break;
            if (currentProgram.getListing().getInstructionContaining(f) == null) tryCreate(f);
            a = f.add(1);
        }
        println("Funciones creadas (prólogo): " + (created - before));
    }
}
