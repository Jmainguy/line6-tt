// Trace selected protocol strings to their referring functions and decompile them.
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

public class TraceStrings extends GhidraScript {
    private static final String[] TARGETS = {
        "IM_BRANDI_RAWUSB",
        "IM_USB_CONTROL_PACKET",
        "L6_IOCTL_MESSAGE",
        "L6_IOCTL_DEV_CAPS",
        "L6_IOCTL_CALLBACK",
        "L6_IOCTL_GET_APP_CONTEXT",
        "L6_INTERNAL_IOCTL_MIDI_ACTIVATE",
        "L6_INTERNAL_IOCTL_MIDI_RETRIEVE",
        "L6_USBLIB_IOCTL_GET_DEVICE_DESCRIPTOR",
        "L6_USBLIB_IOCTL_GET_DEVICE_STATUS",
        "kUsbControlEndpointMode",
        "kUsbBulkEndpointMode",
        "CtrlPipe",
        "MsgPipe"
    };

    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 1) {
            throw new IllegalArgumentException("usage: TraceStrings.java OUTPUT");
        }
        Memory memory = currentProgram.getMemory();
        Set<Function> functions = new LinkedHashSet<>();
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (String target : TARGETS) {
                byte[] needle = target.getBytes(StandardCharsets.US_ASCII);
                Address found = memory.findBytes(memory.getMinAddress(), needle, null, true, monitor);
                out.printf("STRING %s address=%s%n", target, found);
                if (found == null) continue;
                for (int i = 0; i < needle.length; i++) {
                    Address byteAddress = found.add(i);
                    ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(byteAddress);
                    while (refs.hasNext()) {
                        Reference ref = refs.next();
                        Function function = currentProgram.getFunctionManager().getFunctionContaining(ref.getFromAddress());
                        out.printf("  REF from=%s type=%s function=%s%n", ref.getFromAddress(), ref.getReferenceType(), function);
                        if (function != null) functions.add(function);
                    }
                }
            }

            DecompInterface decompiler = new DecompInterface();
            decompiler.openProgram(currentProgram);
            for (Function function : functions) {
                out.printf("%n===== FUNCTION %s %s =====%n", function.getEntryPoint(), function.getName());
                DecompileResults result = decompiler.decompileFunction(function, 120, monitor);
                if (result.decompileCompleted()) {
                    out.println(result.getDecompiledFunction().getC());
                } else {
                    out.println("DECOMPILE FAILED: " + result.getErrorMessage());
                }
            }
            decompiler.dispose();
        }
    }
}
