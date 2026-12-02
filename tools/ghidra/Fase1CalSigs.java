// Fase 1 (CAL): pone firmas a las funciones importadas con nombre decorado de Borland C++
// (@Clase@metodo$q<args> / @funcion$q<args>) para que el descompilador muestre los argumentos.
// - $q   -> __cdecl; si es método de clase se añade 'this' como primer parámetro.
// - $qqr -> registro de Borland (EAX, EDX, ECX): no se toca (Ghidra no trae esa convención).
// Tipos: p=puntero, r=referencia, x=const, u=unsigned, z=signed; c,s,i,l,v,f,d,g,j; clases <n><Nombre>;
// t<n> = mismo tipo que el parámetro n. Todo se modela como 4 bytes salvo d (8) y g (12).
// Uso: -postScript Fase1CalSigs.java
//@category Fase1Cal

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import ghidra.program.model.listing.Function.FunctionUpdateType;
import java.util.*;

public class Fase1CalSigs extends GhidraScript {
    @Override
    public void run() throws Exception {
        int n = 0;
        List<Function> fs = new ArrayList<>();
        for (Function f : currentProgram.getFunctionManager().getExternalFunctions()) fs.add(f);
        for (Function f : fs) {
            String name = f.getName();
            Symbol s = f.getSymbol();
            ExternalLocation el = currentProgram.getExternalManager().getExternalLocation(s);
            String orig = el != null && el.getOriginalImportedName() != null ? el.getOriginalImportedName() : name;
            if (!orig.startsWith("@") || !orig.contains("$q")) continue;
            int q = orig.indexOf("$q");
            String head = orig.substring(1, q);
            String rest = orig.substring(q + 2);
            if (rest.startsWith("qr") || rest.startsWith("qs")) continue;
            boolean member = head.contains("@") && !head.startsWith("@");
            List<DataType> ps = parse(rest);
            if (ps == null) continue;
            List<ParameterImpl> params = new ArrayList<>();
            int k = 0;
            if (member) params.add(new ParameterImpl("this", new PointerDataType(), currentProgram));
            if (orig.contains("$bdtr")) {
                // los destructores de Borland reciben además un entero de control
                ps = new ArrayList<>(); ps.add(IntegerDataType.dataType);
            }
            for (DataType dt : ps) params.add(new ParameterImpl("p" + (k++), dt, currentProgram));
            try {
                f.setCallingConvention("__cdecl");
                f.updateFunction("__cdecl", new ReturnParameterImpl(IntegerDataType.dataType, currentProgram), params,
                        FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS, true, SourceType.USER_DEFINED);
                n++;
            } catch (Exception e) {
                println("fallo " + orig + ": " + e);
            }
        }
        println("Fase1CalSigs: firmas aplicadas a " + n + " imports");
    }

    private List<DataType> parse(String s) {
        List<DataType> out = new ArrayList<>();
        int i = 0;
        if (s.equals("v")) return out;
        while (i < s.length()) {
            char c = s.charAt(i);
            boolean ptr = false;
            while (c == 'p' || c == 'r' || c == 'x' || c == 'w' || c == 'u' || c == 'z') {
                if (c == 'p' || c == 'r') ptr = true;
                i++;
                if (i >= s.length()) return null;
                c = s.charAt(i);
            }
            if (Character.isDigit(c)) {
                int j = i;
                while (j < s.length() && Character.isDigit(s.charAt(j))) j++;
                int len = Integer.parseInt(s.substring(i, j));
                i = j + len;
                out.add(ptr ? new PointerDataType() : (DataType) new DWordDataType());
                continue;
            }
            if (c == 't') { // t<n>: repite el tipo del parámetro n
                i += 2;
                out.add(new DWordDataType());
                continue;
            }
            if (c == 'q' || c == '$') return out; // puntero a función u otro caso raro: se corta
            i++;
            if (ptr) { out.add(new PointerDataType()); continue; }
            switch (c) {
                case 'd': out.add(DoubleDataType.dataType); break;
                case 'g': out.add(new ArrayDataType(ByteDataType.dataType, 12, 1)); break;
                case 'v': break;
                default: out.add(new DWordDataType());
            }
        }
        return out;
    }
}
