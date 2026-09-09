// List and decompile functions with instruction references into an address range.
// Arguments: OUTPUT START END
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
import ghidra.program.model.symbol.Reference;

public class TracePeripheralReferences extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) {
            throw new IllegalArgumentException("usage: TracePeripheralReferences.java OUTPUT START END");
        }
        Address start = toAddr(Long.parseUnsignedLong(args[1].replaceFirst("^0x", ""), 16));
        Address end = toAddr(Long.parseUnsignedLong(args[2].replaceFirst("^0x", ""), 16));
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            InstructionIterator instructions = currentProgram.getListing().getInstructions(true);
            while (instructions.hasNext()) {
                Instruction instruction = instructions.next();
                for (Reference reference : instruction.getReferencesFrom()) {
                    Address target = reference.getToAddress();
                    if (target.compareTo(start) < 0 || target.compareTo(end) > 0) continue;
                    Function function = currentProgram.getFunctionManager()
                        .getFunctionContaining(instruction.getAddress());
                    out.printf("to=%s from=%s type=%s instruction=%s function=%s%n",
                        target, instruction.getAddress(), reference.getReferenceType(), instruction, function);
                    if (function != null) functions.add(function);
                }
            }
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (Function function : functions) {
                out.printf("%n===== FUNCTION %s %s =====%n", function.getEntryPoint(), function.getName());
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(result.decompileCompleted()
                    ? result.getDecompiledFunction().getC()
                    : "DECOMPILE FAILED: " + result.getErrorMessage());
            }
            decompiler.dispose();
            out.printf("%nfunction_count=%d range=%s-%s%n", functions.size(), start, end);
        }
    }
}
