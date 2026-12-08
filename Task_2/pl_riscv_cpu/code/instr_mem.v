module instr_mem #(parameter DATA_WIDTH = 32, ADDR_WIDTH = 32, MEM_SIZE = 512) (
    input  [ADDR_WIDTH-1:0] instr_addr,
    output [DATA_WIDTH-1:0] instr
);

// Encourage Quartus to use MLAB ROM resources.

reg [DATA_WIDTH-1:0] instr_ram [0:MEM_SIZE-1];

initial begin
    $readmemh("rv32i_test.hex", instr_ram);
end

// Preserve asynchronous, word-aligned instruction reads.
assign instr = instr_ram[instr_addr[31:2]];

endmodule
