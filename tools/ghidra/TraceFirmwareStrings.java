// Trace selected AMPLIFi firmware strings to their referring functions.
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

public class TraceFirmwareStrings extends GhidraScript {
    private static final String[] TARGETS = {
        "AMPLIFi_TT", "ToneMatchMain", "ToneMatchDesktopMain",
        "USB Control", "USB Device", "Bluetooth", "RFCOMM",
        "Firmware", "Update", "Router", "MsgPort", "Stream"
    };

    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 1) throw new IllegalArgumentException("usage: TraceFirmwareStrings.java OUTPUT");
        Memory memory = currentProgram.getMemory();
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (String target : TARGETS) {
                Address cursor = memory.getMinAddress();
                byte[] needle = target.getBytes(StandardCharsets.US_ASCII);
                while (cursor != null) {
                    Address found = memory.findBytes(cursor, needle, null, true, monitor);
                    if (found == null) break;
                    out.printf("STRING %s address=%s%n", target, found);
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
