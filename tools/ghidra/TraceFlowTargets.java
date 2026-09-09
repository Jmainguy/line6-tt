// List instructions whose computed flow destination lies in an address range.
// This catches direct Thumb calls even when no function/reference was created.
// Arguments: OUTPUT START END
// @category Line6

import java.io.File;
import java.io.PrintWriter;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSetView;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;

public class TraceFlowTargets extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) {
            throw new IllegalArgumentException("usage: TraceFlowTargets.java OUTPUT START END");
        }
        Address start = toAddr(Long.parseUnsignedLong(args[1].replaceFirst("^0x", ""), 16));
        Address end = toAddr(Long.parseUnsignedLong(args[2].replaceFirst("^0x", ""), 16));
        AddressSetView executable = currentProgram.getMemory().getExecuteSet();
        InstructionIterator instructions = currentProgram.getListing().getInstructions(executable, true);
        int count = 0;
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            while (instructions.hasNext()) {
                Instruction instruction = instructions.next();
                for (Address destination : instruction.getFlows()) {
                    if (destination.compareTo(start) < 0 || destination.compareTo(end) > 0) {
                        continue;
                    }
                    Function function = getFunctionContaining(instruction.getAddress());
                    out.printf("to=%s from=%s instruction=%s function=%s%n",
                        destination, instruction.getAddress(), instruction, function);
                    count++;
                }
            }
            out.printf("count=%d range=%s-%s%n", count, start, end);
        }
    }
}
