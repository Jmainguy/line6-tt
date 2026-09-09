// Trace caller-selected ASCII strings and decompile their referring functions.
// Arguments: OUTPUT STRING [STRING ...]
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

public class TraceSelectedStrings extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) {
            throw new IllegalArgumentException("usage: TraceSelectedStrings.java OUTPUT STRING...");
        }
        Memory memory = currentProgram.getMemory();
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int index = 1; index < args.length; index++) {
                String target = args[index];
                byte[] needle = target.getBytes(StandardCharsets.US_ASCII);
                Address found = memory.findBytes(memory.getMinAddress(), needle, null, true, monitor);
                out.printf("STRING %s address=%s%n", target, found);
                if (found == null) continue;
                for (int offset = 0; offset < needle.length; offset++) {
                    ReferenceIterator refs = currentProgram.getReferenceManager()
                        .getReferencesTo(found.add(offset));
                    while (refs.hasNext()) {
                        Reference ref = refs.next();
                        Function function = currentProgram.getFunctionManager()
                            .getFunctionContaining(ref.getFromAddress());
                        out.printf("  REF from=%s type=%s function=%s%n",
                            ref.getFromAddress(), ref.getReferenceType(), function);
                        if (function != null) functions.add(function);
                    }
                }
            }
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (Function function : functions) {
                out.printf("%n===== FUNCTION %s %s =====%n",
                    function.getEntryPoint(), function.getName());
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(result.decompileCompleted()
                    ? result.getDecompiledFunction().getC()
                    : "DECOMPILE FAILED: " + result.getErrorMessage());
            }
            decompiler.dispose();
        }
    }
}
