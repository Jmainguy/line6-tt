// Dump pointer-sized values and resolved functions in inclusive address ranges.
// Arguments: OUTPUT START END [START END ...]
// @category Line6

import java.io.File;
import java.io.PrintWriter;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;

public class DumpPointerTable extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 3 || args.length % 2 != 1) {
            throw new IllegalArgumentException("usage: DumpPointerTable.java OUTPUT START END [START END ...]");
        }
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int i = 1; i < args.length; i += 2) {
                Address start = toAddr(Long.parseUnsignedLong(args[i].replaceFirst("^0x", ""), 16));
                Address end = toAddr(Long.parseUnsignedLong(args[i + 1].replaceFirst("^0x", ""), 16));
                out.printf("===== %s..%s =====%n", start, end);
                for (Address at = start; at.compareTo(end) <= 0; at = at.add(8)) {
                    try {
                        long raw = getLong(at);
                        Address target = toAddr(raw);
                        Function function = currentProgram.getFunctionManager().getFunctionAt(target);
                        out.printf("%s  %016x  %s%n", at, raw, function == null ? "" : function.toString());
                    } catch (Exception error) {
                        out.printf("%s  <unreadable>%n", at);
                    }
                }
            }
        }
    }
}
