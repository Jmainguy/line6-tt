// Correct one falsely classified no-return helper, then decompile named addresses.
// Arguments: OUTPUT THUNK_ADDRESS FUNCTION_ADDRESS [FUNCTION_ADDRESS ...]
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import java.util.HashSet;
import java.util.Set;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.FlowOverride;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class FixNoReturnAndDecompile extends GhidraScript {
    private Address hexAddress(String text) {
        return toAddr(Long.parseUnsignedLong(text.replaceFirst("^0x", ""), 16));
    }

    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 3) {
            throw new IllegalArgumentException(
                "usage: FixNoReturnAndDecompile.java OUTPUT THUNK_ADDRESS FUNCTION_ADDRESS..."
            );
        }
        Address thunkAddress = hexAddress(args[1]);
        Function thunk = currentProgram.getFunctionManager().getFunctionContaining(thunkAddress);
        if (thunk == null) {
            throw new IllegalArgumentException("no function contains thunk " + thunkAddress);
        }
        thunk.setNoReturn(false);

        // Ghidra can bake a CALL_RETURN override into callers when analysis
        // initially believes a callee is no-return.  Clearing the function
        // flag alone does not remove those per-instruction overrides, so the
        // decompiler still truncates every PIC function immediately after its
        // get-PC thunk.  Repair every direct caller before decompiling.
        int repairedCallers = 0;
        Set<Address> picFunctionEntries = new HashSet<>();
        ReferenceIterator references = currentProgram.getReferenceManager()
            .getReferencesTo(thunk.getEntryPoint());
        while (references.hasNext()) {
            Reference reference = references.next();
            if (!reference.getReferenceType().isCall()) {
                continue;
            }
            Instruction instruction = currentProgram.getListing()
                .getInstructionAt(reference.getFromAddress());
            if (instruction == null) {
                continue;
            }
            instruction.setFlowOverride(FlowOverride.NONE);
            Function caller = currentProgram.getFunctionManager()
                .getFunctionContaining(reference.getFromAddress());
            if (caller != null) {
                caller.setNoReturn(false);
                picFunctionEntries.add(caller.getEntryPoint());
            }
            repairedCallers++;
        }

        // The bad thunk classification propagated its no-return property to
        // the PIC functions which call it, and CALL_RETURN overrides were in
        // turn placed at callers of those functions.  Remove that second-order
        // damage as well.  This is bounded to functions proven to call the
        // get-PC thunk; it does not blanket-change genuine termination APIs.
        int repairedSecondOrderCalls = 0;
        for (Address entry : picFunctionEntries) {
            ReferenceIterator callers = currentProgram.getReferenceManager().getReferencesTo(entry);
            while (callers.hasNext()) {
                Reference reference = callers.next();
                if (!reference.getReferenceType().isCall()) {
                    continue;
                }
                Instruction instruction = currentProgram.getListing()
                    .getInstructionAt(reference.getFromAddress());
                if (instruction == null) {
                    continue;
                }
                instruction.setFlowOverride(FlowOverride.NONE);
                repairedSecondOrderCalls++;
            }
        }

        DecompInterface decompiler = new DecompInterface();
        decompiler.openProgram(currentProgram);
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            out.printf(
                "corrected_noreturn=%s function=%s repaired_callers=%d repaired_pic_functions=%d repaired_second_order_calls=%d%n",
                thunkAddress,
                thunk.getName(),
                repairedCallers,
                picFunctionEntries.size(),
                repairedSecondOrderCalls
            );
            for (int i = 2; i < args.length; i++) {
                Address address = hexAddress(args[i]);
                Function function = currentProgram.getFunctionManager().getFunctionContaining(address);
                if (function == null) {
                    function = currentProgram.getFunctionManager().getFunctionAt(address);
                }
                out.printf("===== REQUEST %s FUNCTION %s =====%n", address, function);
                if (function == null) {
                    continue;
                }
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                out.println(
                    result.decompileCompleted()
                        ? result.getDecompiledFunction().getC()
                        : "DECOMPILE FAILED: " + result.getErrorMessage()
                );
            }
        } finally {
            decompiler.dispose();
        }
    }
}
