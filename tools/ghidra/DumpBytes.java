// Dump memory bytes at an address.
// Arguments: OUTPUT ADDRESS LENGTH
// @category Line6

import java.io.File;
import java.io.PrintWriter;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;

public class DumpBytes extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) throw new IllegalArgumentException("usage: DumpBytes.java OUTPUT ADDRESS LENGTH");
        Address address = toAddr(Long.parseUnsignedLong(args[1].replaceFirst("^0x", ""), 16));
        int length = Integer.decode(args[2]);
        byte[] data = new byte[length];
        currentProgram.getMemory().getBytes(address, data);
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            for (int offset = 0; offset < data.length; offset += 16) {
                out.printf("%s:", address.add(offset));
                for (int index = offset; index < Math.min(offset + 16, data.length); index++) {
                    out.printf(" %02x", data[index] & 0xff);
                }
                out.println();
            }
        }
    }
}
