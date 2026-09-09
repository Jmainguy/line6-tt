// Inspect byte-scan candidates without interpreting instruction bytes as pointers.
// Arguments: OUTPUT ADDRESS [ADDRESS ...]
// @category Line6
import java.io.File;
import java.io.PrintWriter;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.symbol.Reference;

public class ClassifyLiteralSites extends GhidraScript {
    @Override public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) throw new IllegalArgumentException("OUTPUT ADDRESS...");
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int i = 1; i < args.length; i++) {
                Address at = toAddr(Long.parseUnsignedLong(args[i], 16));
                out.printf("SITE %s value=%08x%n", at, getInt(at));
                for (int b = 0; b < 4; b++) {
                    Address byteAt = at.add(b);
                    Instruction ins = getInstructionContaining(byteAt);
                    out.printf("  byte=%s instruction=%s %s%n", byteAt,
                        ins == null ? "none" : ins.getAddress(), ins);
                    for (Reference ref : currentProgram.getReferenceManager().getReferencesTo(byteAt))
                        out.printf("  REF to=%s from=%s type=%s%n", byteAt,
                            ref.getFromAddress(), ref.getReferenceType());
                }
            }
            out.println("Candidates only: instruction overlap does not exclude computed code-as-data reads.");
        }
    }
}
