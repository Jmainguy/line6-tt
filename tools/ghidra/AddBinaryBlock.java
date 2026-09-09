// Add a binary image as an initialized memory block.
// Arguments: FILE BLOCK_NAME START_ADDRESS
// @category Line6

import java.io.File;
import java.io.FileInputStream;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.mem.MemoryBlock;

public class AddBinaryBlock extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 3) throw new IllegalArgumentException("usage: AddBinaryBlock.java FILE BLOCK_NAME START_ADDRESS");
        File file = new File(args[0]);
        Address start = toAddr(Long.parseUnsignedLong(args[2].replaceFirst("^0x", ""), 16));
        if (currentProgram.getMemory().getBlock(args[1]) != null) return;
        try (FileInputStream input = new FileInputStream(file)) {
            MemoryBlock block = currentProgram.getMemory().createInitializedBlock(
                args[1], start, input, file.length(), monitor, false);
            block.setRead(true);
            block.setWrite(false);
            block.setExecute(true);
        }
    }
}
