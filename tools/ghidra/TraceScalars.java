// Find instructions containing supplied scalar values and decompile functions.
// Arguments: OUTPUT HEX_VALUE [HEX_VALUE ...]
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import java.util.LinkedHashSet;
import java.util.Set;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.scalar.Scalar;

public class TraceScalars extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) throw new IllegalArgumentException("usage: TraceScalars.java OUTPUT HEX_VALUE...");
        Set<Long> targets = new LinkedHashSet<>();
        for (int i = 1; i < args.length; i++) targets.add(Long.parseUnsignedLong(args[i].replaceFirst("^0x", ""), 16));
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            InstructionIterator instructions = currentProgram.getListing().getInstructions(true);
            while (instructions.hasNext()) {
                Instruction insn = instructions.next();
                for (int op = 0; op < insn.getNumOperands(); op++) {
                    for (Object object : insn.getOpObjects(op)) {
                        if (object instanceof Scalar && targets.contains(((Scalar)object).getUnsignedValue())) {
                            Function function = currentProgram.getFunctionManager().getFunctionContaining(insn.getAddress());
                            out.printf("at=%s instruction=%s function=%s%n", insn.getAddress(), insn, function);
                            if (function != null) functions.add(function);
                        }
                    }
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
