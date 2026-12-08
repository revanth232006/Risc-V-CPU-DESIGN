// pl_reg_de.v - Decode -> Execute pipeline register
// clr = flush: loads a bubble

module pl_reg_de (
    input             clk, clr,
    input             RegWriteD, MemWriteD, JumpD, BranchD, AluSrcD, JalrD, sltflagD,
    input      [1:0]  ResultSrcD,
    input      [2:0]  AluControlD,
    input      [31:0] PCD, Rd1D, Rd2D, ImmExtD,
    input      [4:0]  Rs1D, Rs2D, rdD,
    input      [2:0]  instr14_12D,
    input             instr5D, instr30D,
    output reg        RegWriteE, MemWriteE, JumpE, BranchE, AluSrcE, JalrE, sltflagE,
    output reg [1:0]  ResultSrcE,
    output reg [2:0]  AluControlE,
    output reg [31:0] PCE, Rd1E, Rd2E, ImmExtE,
    output reg [4:0]  Rs1E, Rs2E, rdE,
    output reg [2:0]  instr14_12E,
    output reg        instr5E, instr30E
);
initial begin
    RegWriteE = 0; MemWriteE = 0; JumpE = 0; BranchE = 0; AluSrcE = 0; JalrE = 0; sltflagE = 0;
    ResultSrcE = 0; AluControlE = 0; PCE = 0; Rd1E = 0; Rd2E = 0; ImmExtE = 0;
    Rs1E = 0; Rs2E = 0; rdE = 0; instr14_12E = 0; instr5E = 0; instr30E = 0;
end
always @(posedge clk) begin
    if (clr) begin
        RegWriteE <= 0; 
		  MemWriteE <= 0; 
		  JumpE <= 0; 
		  BranchE <= 0; 
		  AluSrcE <= 0; 
		  JalrE <= 0; 
		  sltflagE <= 0;
        ResultSrcE <= 0; 
		  AluControlE <= 0; 
		  PCE <= 0; 
		  Rd1E <= 0; 
		  Rd2E <= 0; 
		  ImmExtE <= 0;
        Rs1E <= 0; 
		  Rs2E <= 0; 
		  rdE <= 0; 
		  instr14_12E <= 0; 
		  instr5E <= 0; 
		  instr30E <= 0;
    end else begin
        RegWriteE <= RegWriteD; 
		  MemWriteE <= MemWriteD; 
		  JumpE <= JumpD; 
		  BranchE <= BranchD;
        AluSrcE <= AluSrcD; 
		  JalrE <= JalrD; 
		  sltflagE <= sltflagD;
        ResultSrcE <= ResultSrcD; 
		  AluControlE <= AluControlD; 
		  PCE <= PCD;
        Rd1E <= Rd1D; 
		  Rd2E <= Rd2D; 
		  ImmExtE <= ImmExtD;
        Rs1E <= Rs1D; 
		  Rs2E <= Rs2D; 
		  rdE <= rdD;
        instr14_12E <= instr14_12D; 
		  instr5E <= instr5D; 
		  instr30E <= instr30D;
    end
end
endmodule

