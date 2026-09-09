// Create missing Thumb functions at supplied addresses and decompile them.
// Arguments: OUTPUT ADDRESS [ADDRESS ...]
// @category Line6

import java.io.File;
import java.io.PrintWriter;

import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;

public class CreateAndDecompile extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) throw new IllegalArgumentException("usage: CreateAndDecompile.java OUTPUT ADDRESS...");
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (int i = 1; i < args.length; i++) {
                Address address = toAddr(Long.parseUnsignedLong(args[i].replaceFirst("^0x", ""), 16));
                new DisassembleCommand(address, null, true).applyTo(currentProgram, monitor);
                Function function = getFunctionAt(address);
                if (function == null) function = createFunction(address, null);
                out.printf("===== FUNCTION %s %s =====%n", address, function);
                if (function == null) {
                    out.println("CREATE FAILED");
                    continue;
                }
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(result.decompileCompleted() ? result.getDecompiledFunction().getC() : "DECOMPILE FAILED: " + result.getErrorMessage());
            }
            decompiler.dispose();
        }
    }
}
