// Find code using protocol constants and callers of selected helper functions.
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
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.scalar.Scalar;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class TraceConstants extends GhidraScript {
    private static final long[] CONSTANTS = {
        0x206L, 0x207L, 0x80002000L, 0x80002004L, 0x80002008L, 0x8000200cL
    };
    private static final long[] CALLEES = {0x1400350c4L, 0x140034f44L};

    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 1) throw new IllegalArgumentException("usage: TraceConstants.java OUTPUT");
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            InstructionIterator instructions = currentProgram.getListing().getInstructions(true);
            while (instructions.hasNext()) {
                Instruction insn = instructions.next();
                for (int op = 0; op < insn.getNumOperands(); op++) {
                    for (Object object : insn.getOpObjects(op)) {
                        if (!(object instanceof Scalar)) continue;
                        long value = ((Scalar)object).getUnsignedValue();
                        for (long target : CONSTANTS) {
                            if (value == target) {
                                Function function = currentProgram.getFunctionManager().getFunctionContaining(insn.getAddress());
                                out.printf("CONST 0x%x at=%s instruction=%s function=%s%n", target, insn.getAddress(), insn, function);
                                if (function != null) functions.add(function);
                            }
                        }
                    }
                }
            }
            for (long calleeValue : CALLEES) {
                Address callee = toAddr(calleeValue);
                ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(callee);
                while (refs.hasNext()) {
                    Reference ref = refs.next();
                    Function function = currentProgram.getFunctionManager().getFunctionContaining(ref.getFromAddress());
                    out.printf("CALLER callee=%s from=%s function=%s%n", callee, ref.getFromAddress(), function);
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
