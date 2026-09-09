// Trace references to supplied addresses and decompile containing functions.
// Arguments: OUTPUT ADDRESS [ADDRESS ...]
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import java.util.LinkedHashSet;
import java.util.Set;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class TraceAddress extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) throw new IllegalArgumentException("usage: TraceAddress.java OUTPUT ADDRESS...");
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int i = 1; i < args.length; i++) {
                Address target = toAddr(Long.parseUnsignedLong(args[i].replaceFirst("^0x", ""), 16));
                out.printf("===== REFERENCES TO %s =====%n", target);
                ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(target);
                while (refs.hasNext()) {
                    Reference ref = refs.next();
                    Function function = currentProgram.getFunctionManager().getFunctionContaining(ref.getFromAddress());
                    out.printf("from=%s type=%s function=%s%n", ref.getFromAddress(), ref.getReferenceType(), function);
                    if (function != null) functions.add(function);
                }
            }
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (Function function : functions) {
                out.printf("%n===== FUNCTION %s %s =====%n", function.getEntryPoint(), function.getName());
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(result.decompileCompleted() ? result.getDecompiledFunction().getC() : "DECOMPILE FAILED: " + result.getErrorMessage());
            }
            decompiler.dispose();
        }
    }
}
