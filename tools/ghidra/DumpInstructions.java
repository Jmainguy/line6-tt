// Export existing instructions and raw bytes in a bounded half-open range.
// @category Line6
import java.io.File;
import java.io.PrintWriter;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Instruction;

public class DumpInstructions extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) throw new IllegalArgumentException("OUTPUT START END");
        Address start = toAddr(Long.parseUnsignedLong(args[1].replaceFirst("^0x", ""), 16));
        Address end = toAddr(Long.parseUnsignedLong(args[2].replaceFirst("^0x", ""), 16));
        if (end.subtract(start) <= 0 || end.subtract(start) > 4096)
            throw new IllegalArgumentException("range must be 1..4096 bytes");
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (Address at = start; at.compareTo(end) < 0;) {
                Instruction ins = getInstructionAt(at);
                if (ins == null) {
                    out.printf("%s: %02x [not an instruction start]%n", at, getByte(at) & 255);
                    at = at.add(1);
                } else {
                    out.printf("%s:", at);
                    for (byte b : ins.getBytes()) out.printf(" %02x", b & 255);
                    out.printf("  %s%n", ins);
                    at = at.add(ins.getLength());
                }
            }
        }
    }
}
