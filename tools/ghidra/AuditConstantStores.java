// Report decompiler-resolved constant store addresses in an inclusive range.
// Unresolved stores and failed functions are explicit; absence is not non-use proof.
// @category Line6
import java.io.File;
import java.io.PrintWriter;
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.Function;
import ghidra.program.model.pcode.PcodeOp;
import ghidra.program.model.pcode.PcodeOpAST;
import ghidra.program.model.pcode.Varnode;
import java.util.Iterator;

public class AuditConstantStores extends GhidraScript {
    private Long constant(Varnode node, int depth) {
        if (node == null || depth > 12) return null;
        if (node.isConstant()) return node.getOffset();
        PcodeOp def = node.getDef();
        if (def == null) return null;
        int op = def.getOpcode();
        if (op == PcodeOp.COPY || op == PcodeOp.CAST)
            return constant(def.getInput(0), depth + 1);
        if (op != PcodeOp.INT_ADD && op != PcodeOp.INT_SUB) return null;
        Long a = constant(def.getInput(0), depth + 1);
        Long b = constant(def.getInput(1), depth + 1);
        if (a == null || b == null) return null;
        return (op == PcodeOp.INT_ADD ? a + b : a - b) & 0xffffffffL;
    }
    @Override public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) throw new IllegalArgumentException("OUTPUT START END");
        long start = Long.parseUnsignedLong(args[1], 16);
        long end = Long.parseUnsignedLong(args[2], 16);
        if (end < start) throw new IllegalArgumentException("reversed range");
        DecompInterface decompiler = new DecompInterface();
        decompiler.openProgram(currentProgram);
        int functions = 0, failed = 0, stores = 0, unresolved = 0, hits = 0;
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (Function function : currentProgram.getFunctionManager().getFunctions(true)) {
                monitor.checkCancelled();
                functions++;
                DecompileResults result = decompiler.decompileFunction(function, 10, monitor);
                if (!result.decompileCompleted() || result.getHighFunction() == null) {
                    failed++;
                    out.printf("FAILED function=%s error=%s%n", function.getEntryPoint(), result.getErrorMessage());
                    continue;
                }
                Iterator<PcodeOpAST> ops = result.getHighFunction().getPcodeOps();
                while (ops.hasNext()) {
                    PcodeOpAST op = ops.next();
                    if (op.getOpcode() != PcodeOp.STORE) continue;
                    stores++;
                    Long address = constant(op.getInput(1), 0);
                    if (address == null) {
                        unresolved++;
                        if (unresolved <= 12) out.printf("UNRESOLVED function=%s instruction=%s pointer=%s definition=%s%n",
                            function.getEntryPoint(), op.getSeqnum().getTarget(), op.getInput(1), op.getInput(1).getDef());
                        continue;
                    }
                    int size = op.getInput(2).getSize();
                    if (address <= end && address + size > start) {
                        hits++;
                        out.printf("STORE function=%s instruction=%s address=%08x size=%d%n",
                            function.getEntryPoint(), op.getSeqnum().getTarget(), address, size);
                    }
                }
            }
            out.printf("functions=%d failed=%d stores=%d unresolved=%d hits=%d%n",
                functions, failed, stores, unresolved, hits);
            out.println("Not exhaustive: missing functions, indirect calls, unresolved stores, aliases and other images remain outside proof.");
        } finally { decompiler.dispose(); }
    }
}
