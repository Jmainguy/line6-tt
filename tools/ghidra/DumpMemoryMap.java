// Dump memory blocks and image metadata for reproducible address mapping.
// Arguments: OUTPUT
// @category Line6

import java.io.File;
import java.io.PrintWriter;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.mem.MemoryBlock;

public class DumpMemoryMap extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 1) throw new IllegalArgumentException("usage: DumpMemoryMap.java OUTPUT");
        try (PrintWriter out = new PrintWriter(new File(args[0]))) {
            out.printf("program=%s language=%s compiler=%s imageBase=%s%n",
                currentProgram.getName(), currentProgram.getLanguageID(),
                currentProgram.getCompilerSpec().getCompilerSpecID(), currentProgram.getImageBase());
            for (MemoryBlock block : currentProgram.getMemory().getBlocks()) {
                out.printf("block=%s start=%s end=%s size=%d initialized=%s execute=%s%n",
                    block.getName(), block.getStart(), block.getEnd(), block.getSize(),
                    block.isInitialized(), block.isExecute());
            }
        }
    }
}
