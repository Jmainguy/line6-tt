// Find all occurrences of requested ASCII strings and decompile referring functions.
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashSet;
import java.util.Set;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class TraceTextArgs extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) throw new IllegalArgumentException("usage: TraceTextArgs.java OUTPUT STRING...");
        Set<Function> functions = new LinkedHashSet<>();
        Memory memory = currentProgram.getMemory();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int n = 1; n < args.length; n++) {
                byte[] needle = args[n].getBytes(StandardCharsets.US_ASCII);
                Address cursor = memory.getMinAddress();
                while (cursor != null) {
                    Address found = memory.findBytes(cursor, needle, null, true, monitor);
                    if (found == null) break;
                    out.printf("STRING %s address=%s%n", args[n], found);
                    ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(found);
                    while (refs.hasNext()) {
                        Reference ref = refs.next();
                        Function function = currentProgram.getFunctionManager().getFunctionContaining(ref.getFromAddress());
                        out.printf("  REF from=%s type=%s function=%s%n", ref.getFromAddress(), ref.getReferenceType(), function);
                        if (function != null) functions.add(function);
                    }
                    cursor = found.next();
                }
            }
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (Function function : functions) {
                out.printf("%n===== FUNCTION %s %s =====%n", function.getEntryPoint(), function.getName());
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(result.decompileCompleted() ? result.getDecompiledFunction().getC() :
                    "DECOMPILE FAILED: " + result.getErrorMessage());
            }
            decompiler.dispose();
        }
    }
}
