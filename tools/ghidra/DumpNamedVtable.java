// Dump 32-bit function pointers from named vtable symbols.
// Arguments: OUTPUT SYMBOL [SYMBOL ...]
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.List;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Symbol;

public class DumpNamedVtable extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) {
            throw new IllegalArgumentException("usage: DumpNamedVtable.java OUTPUT SYMBOL [SYMBOL ...]");
        }
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int i = 1; i < args.length; i++) {
                List<Symbol> symbols = new ArrayList<>();
                for (Symbol candidate : currentProgram.getSymbolTable().getAllSymbols(true)) {
                    if (candidate.getName(true).contains(args[i])) {
                        symbols.add(candidate);
                    }
                }
                out.printf("===== %s (%d matches) =====%n", args[i], symbols.size());
                for (Symbol symbol : symbols) {
                    Address base = symbol.getAddress();
                    out.printf("symbol %s%n", base);
                    for (int offset = 0; offset < 0xc0; offset += 4) {
                        Address at = base.add(offset);
                        long raw = getInt(at) & 0xffffffffL;
                        Address target = toAddr(raw);
                        Function function = currentProgram.getFunctionManager().getFunctionAt(target);
                        out.printf("+%02x %s -> %08x %s%n", offset, at, raw,
                            function == null ? "" : function.toString());
                    }
                }
            }
        }
    }
}
