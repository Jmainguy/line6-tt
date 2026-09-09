// Decompile functions containing the supplied hexadecimal addresses.
// First argument is output path, remaining arguments are addresses.
// @category Line6

import java.io.File;
import java.io.PrintWriter;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;

public class DecompileAt extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) throw new IllegalArgumentException("usage: DecompileAt.java OUTPUT ADDRESS...");
        DecompInterface decompiler = new DecompInterface();
        decompiler.openProgram(currentProgram);
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int i = 1; i < args.length; i++) {
                Address address = toAddr(Long.parseUnsignedLong(args[i].replaceFirst("^0x", ""), 16));
                Function function = currentProgram.getFunctionManager().getFunctionContaining(address);
                if (function == null) function = currentProgram.getFunctionManager().getFunctionAt(address);
                out.printf("===== REQUEST %s FUNCTION %s =====%n", address, function);
                if (function == null) continue;
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(result.decompileCompleted() ? result.getDecompiledFunction().getC() : "DECOMPILE FAILED: " + result.getErrorMessage());
            }
        }
        decompiler.dispose();
    }
}
