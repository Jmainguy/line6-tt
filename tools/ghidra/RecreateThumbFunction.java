// Remove a bad overlapping function, create a Thumb function at START, and decompile it.
// Arguments: OUTPUT START
// @category Line6

import java.io.File;
import java.io.PrintWriter;

import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.lang.Register;

public class RecreateThumbFunction extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 2) throw new IllegalArgumentException("usage: RecreateThumbFunction.java OUTPUT START");
        Address start = toAddr(Long.parseUnsignedLong(args[1].replaceFirst("^0x", ""), 16));
        Function overlapping = getFunctionContaining(start);
        if (overlapping != null) {
            currentProgram.getFunctionManager().removeFunction(overlapping.getEntryPoint());
        }
        Address end = start.add(0xf3);
        clearListing(start, end);
        Register tmode = currentProgram.getRegister("TMode");
        if (tmode != null) {
            currentProgram.getProgramContext().setValue(tmode, start, end, java.math.BigInteger.ONE);
        }
        new DisassembleCommand(start, null, true).applyTo(currentProgram, monitor);
        Function function = getFunctionAt(start);
        if (function == null) function = createFunction(start, null);
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            out.printf("===== FUNCTION %s %s =====%n", start, function);
            if (function == null) {
                out.println("CREATE FAILED");
                return;
            }
            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
            out.println(result.decompileCompleted() ? result.getDecompiledFunction().getC() :
                "DECOMPILE FAILED: " + result.getErrorMessage());
            decompiler.dispose();
        }
    }
}
