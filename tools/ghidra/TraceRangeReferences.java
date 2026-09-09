// List all references whose destination lies in an inclusive address range.
// Arguments: OUTPUT START END
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;

public class TraceRangeReferences extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) throw new IllegalArgumentException("usage: TraceRangeReferences.java OUTPUT START END");
        Address start = toAddr(Long.parseUnsignedLong(args[1].replaceFirst("^0x", ""), 16));
        Address end = toAddr(Long.parseUnsignedLong(args[2].replaceFirst("^0x", ""), 16));
        int count = 0;
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            AddressIterator destinations = currentProgram.getReferenceManager()
                .getReferenceDestinationIterator(start, true);
            while (destinations.hasNext()) {
                Address destination = destinations.next();
                if (destination.compareTo(end) > 0) break;
                if (destination.compareTo(start) < 0) continue;
                for (Reference ref : currentProgram.getReferenceManager().getReferencesTo(destination)) {
                    Function source = currentProgram.getFunctionManager().getFunctionContaining(ref.getFromAddress());
                    out.printf("to=%s from=%s type=%s function=%s%n", destination, ref.getFromAddress(), ref.getReferenceType(), source);
                    count++;
                }
            }
            out.printf("count=%d range=%s-%s%n", count, start, end);
        }
    }
}
