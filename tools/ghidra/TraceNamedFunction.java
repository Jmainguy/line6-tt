// Trace references to functions whose name contains a supplied string.
// Arguments: OUTPUT NAME_SUBSTRING
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import java.util.LinkedHashSet;
import java.util.Set;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class TraceNamedFunction extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 2) throw new IllegalArgumentException("usage: TraceNamedFunction.java OUTPUT NAME_SUBSTRING");
        Set<Function> callers = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            FunctionIterator functions = currentProgram.getFunctionManager().getFunctions(true);
            while (functions.hasNext()) {
                Function target = functions.next();
                if (!target.getName().toLowerCase().contains(args[1].toLowerCase())) continue;
                out.printf("===== TARGET %s %s =====%n", target.getEntryPoint(), target.getName());
                ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(target.getEntryPoint());
                while (refs.hasNext()) {
                    Reference ref = refs.next();
                    Function caller = currentProgram.getFunctionManager().getFunctionContaining(ref.getFromAddress());
                    out.printf("from=%s type=%s caller=%s%n", ref.getFromAddress(), ref.getReferenceType(), caller);
                    if (caller != null) callers.add(caller);
                }
            }
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (Function caller : callers) {
                out.printf("%n===== CALLER %s %s =====%n", caller.getEntryPoint(), caller.getName());
                DecompileResults result = decompiler.decompileFunction(caller, 120, monitor);
                out.println(result.decompileCompleted() ? result.getDecompiledFunction().getC() : "DECOMPILE FAILED: " + result.getErrorMessage());
            }
            decompiler.dispose();
        }
    }
}
