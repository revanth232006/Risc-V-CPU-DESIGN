// riscv_cpu.v - 5-stage pipelined RISC-V CPU: controller (Decode) + datapath

module riscv_cpu (
    input         clk, reset,
    output [31:0] PC,
    input  [31:0] Instr,
    output        MemWriteM,
    output [31:0] Mem_WrAddr, Mem_WrData,
    input  [31:0] ReadData,
    output [31:0] Result,
    output [ 2:0] funct3M,
    output [31:0] PCW, ALUResultW, WriteDataW
);

wire        ALUSrc, RegWrite, Branch, Jump, Jalr, sltflag, MemwriteD;
wire [1:0]  ResultSrc;
wire [2:0]  ALUControl, ImmSrc;
wire [31:0] InstrD;

// decodes the instruction in Decode; its outputs are piped down by the datapath
controller  c   (InstrD[6:0], InstrD[14:12], InstrD[30],
                ResultSrc, MemwriteD, ALUSrc,
                RegWrite, Jalr, Branch, Jump, ImmSrc, ALUControl, sltflag);

datapath    dp  (clk, reset, ResultSrc,
                ALUSrc, RegWrite, ImmSrc, ALUControl, Branch, Jump, Jalr,
                PC, Instr, Mem_WrAddr, Mem_WrData, ReadData, Result, sltflag, PCW, ALUResultW, WriteDataW, 
					 InstrD, MemwriteD, MemWriteM, funct3M);

endmodule
