// datapath.v
module datapath (
    input         clk, reset,
    input [1:0]   ResultSrcD,    // 00 ALU, 01 load word, 10 PC+4, 11 lui/auipc
    input         AluSrcD, RegWriteD,
    input [2:0]   ImmSrcD,
    input [2:0]   AluControlD,
    input         BranchD, JumpD, JalrD,
    output [31:0] PC,
    input  [31:0] Instr,
    output [31:0] Mem_WrAddr, Mem_WrData,
    input  [31:0] ReadDataM,     // raw word from data_mem; registered in the RAM, so valid in Writeback
    output [31:0] ResultW,       
	 input         sltflagD,
    output [31:0] PCW, AluResultW, WriteDataW,
	 output [31:0] InstrD,
	 input         MemWriteD,
	 output        MemWriteM,
	 output [2:0]  func3M        // funct3 of the instruction in Memory (to data_mem)
);

wire [31:0] PCNext, PCJalr, PCPlus4, PCTargetE, PCPlus4E, lAuiPCE, ALUResultE;
wire [31:0] PCD, PCE, ImmExtD, ImmExtE, Rd1D, Rd2D, Rd1E, Rd2E;
wire [31:0] SrcAE, SrcBE, WriteDataE, AluSumE;
wire [31:0] AluResultM, WriteDataM, PCM, ReadDataW;
wire [4:0]  Rs1D, Rs2D, Rs1E, Rs2E, rdE, RdM, RdW;
wire [2:0]  AluControlE, instr14_12E, func3W;
wire [1:0]  ResultSrcE, forwardAE, forwardBE;
wire        ZeroE, TakeBranchE, lt_flagE, PCSrcE;
wire        RegWriteE, MemWriteE, JumpE, BranchE, JalrE, AluSrcE, sltflagE, instr5E, instr30E;
wire        RegWriteM, isLoadM, RegWriteW, isLoadW;
wire        stallF, stallD, flushD, flushE;


// ---------------- Fetch ----------------
// next PC: PC+4 or branch/jal target
assign PCSrcE = ((BranchE & TakeBranchE) || JumpE || JalrE) ? 1'b1 : 1'b0;
mux2 #(32)     pcmux(PCPlus4, PCTargetE, PCSrcE, PCNext);
mux2 #(32) jalrmux (PCNext, {AluSumE[31:1], 1'b0}, JalrE, PCJalr);

// stallF - should be wired from hazard unit
//wire stallF = 0; // remove it after adding hazard unit.

reset_ff #(32) pcreg(clk, reset, stallF, PCJalr, PC);
adder          pcadd4(PC, 32'd4, PCPlus4);
 
//wire flushD = 0; // remove it after adding hazard unit
//wire stallD = 0; // remove it after adding hazard unit
// FlushD - should be wired from hazard unit

// Pipeline Register 1 -> Fetch | Decode
pl_reg_fd plfd (clk, stallD, flushD | reset , Instr, PC,
               InstrD, PCD);

//// Execute-stage adders: branch/jal target/AUIPC value and jal/jalr return address
adder pcaddbranch(PCE, ImmExtE, PCTargetE);
adder pcadd4e(PCE, 32'd4, PCPlus4E);



// ---------------- Decode ----------------
assign Rs1D = InstrD[19:15];
assign Rs2D = InstrD[24:20];

// the register file reads synchronously (block RAM), so it is addressed one stage early 
// with the fetched instruction, or with the one held in Decode during a stall
wire [4:0] RdAddr1 = stallD ? InstrD[19:15] : Instr[19:15];
wire [4:0] RdAddr2 = stallD ? InstrD[24:20] : Instr[24:20];

reg_file   rf  (clk, RegWriteW, RdAddr1, RdAddr2, RdW, ResultW, Rd1D, Rd2D);
imm_extend     ext (InstrD[31:7], ImmSrcD, ImmExtD);

// Pipeline Register 2 -> Decode | Execute

pl_reg_de plde (
    clk, flushE | reset,
    RegWriteD, MemWriteD, JumpD, BranchD, AluSrcD,
    JalrD, sltflagD, ResultSrcD, AluControlD, PCD, Rd1D, Rd2D, ImmExtD,
    Rs1D, Rs2D, InstrD[11:7],
    InstrD[14:12], InstrD[5], InstrD[30],
    RegWriteE, MemWriteE, JumpE, BranchE, AluSrcE,
    JalrE, sltflagE, ResultSrcE, AluControlE, PCE, Rd1E, Rd2E, ImmExtE, Rs1E, Rs2E, rdE,
    instr14_12E, instr5E, instr30E);

//wire [1:0]  forwardAE = 2'b00 ; // remove it after adding hazard unit
//wire [1:0]  forwardBE = 2'b00 ; // remove it after adding hazard unit

// ForwardAE,BE mux
mux3 #(32)      forwardAEmux(Rd1E, ResultW, AluResultM, forwardAE, SrcAE);
mux3 #(32)      forwardBEmux(Rd2E, ResultW, AluResultM, forwardBE, WriteDataE);

// ALU logic
mux2 #(32)     srcbmux(WriteDataE, ImmExtE, AluSrcE, SrcBE);
alu            alu (SrcAE, SrcBE, AluControlE, sltflagE, AluSumE, ZeroE, lt_flagE);

branching_unit bu (instr14_12E, ZeroE, lt_flagE, TakeBranchE);
mux2 #(32) lAuiPCEmux (PCTargetE, ImmExtE, instr5E, lAuiPCE);  // lui: imm, auipc: PC + imm 
assign ALUResultE = ResultSrcE[1] ? (ResultSrcE[0] ? lAuiPCE : PCPlus4E) : AluSumE;

 
// ---------------- Memory ----------------
// Pipeline Register 3 -> Execute | Memory
pl_reg_em  plem(clk,RegWriteE, MemWriteE, (ResultSrcE == 2'b01) , ALUResultE, WriteDataE, PCE, rdE, instr14_12E, 
						RegWriteM, MemWriteM, isLoadM, AluResultM, WriteDataM, PCM, RdM, func3M, reset);

assign Mem_WrData = WriteDataM;
assign Mem_WrAddr = AluResultM;


// ---------------- Writeback ----------------
// Pipeline Register 4 -> Memory | Writeback

pl_reg_mw plmw (
    clk, RegWriteM, isLoadM, AluResultM, WriteDataM, PCM, RdM, func3M, RegWriteW, isLoadW,
	 AluResultW, WriteDataW, PCW, RdW, func3W, reset);

reg [31:0] ReadDataW_r;
//ReadDataM is actually ReadDataW as now data_mem is sync
// move the addressed byte / half-word down to bits [7:0] / [15:0] (offset = address bits 1:0)
wire [31:0] LoadWordW = ReadDataM >> {AluResultW[1:0], 3'b000};
always @(*) begin
    case (func3W)
        3'b000:  ReadDataW_r = {{24{LoadWordW[7]}},  LoadWordW[7:0]};    // lb
        3'b001:  ReadDataW_r = {{16{LoadWordW[15]}}, LoadWordW[15:0]};   // lh
        3'b100:  ReadDataW_r = {24'b0, LoadWordW[7:0]};                  // lbu
        3'b101:  ReadDataW_r = {16'b0, LoadWordW[15:0]};                 // lhu
        default: ReadDataW_r = ReadDataM;                                // lw
    endcase
end
assign ReadDataW = ReadDataW_r;

// Result Source
mux2 #(32) resultmux (AluResultW, ReadDataW, isLoadW, ResultW); // load data or Aluresult value

// Hazard Unit
hazard_unit hazard(InstrD[19:15], InstrD[24:20], Rs1E, Rs2E, rdE, RdM, RdW, PCSrcE, RegWriteM, RegWriteW, ResultSrcE,
							stallF, stallD, flushD, flushE, forwardAE, forwardBE);
endmodule
