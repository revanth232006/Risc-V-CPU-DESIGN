// hazard_unit.v - forwarding, load-use stall and branch/jump flush
module hazard_unit(
input  [4:0] Rs1D, Rs2D, Rs1E, Rs2E, RdE, RdM, RdW,
input  PCSrcE, RegWriteM, RegWriteW,
input  [1:0] ResultSrcE, 
output stallF, stallD, flushD, flushE, 
output reg [1:0] forwardAE, forwardBE
);

// 1) Forwarding: 10 = from Memory stage, 01 = from Writeback stage, 00 = register file
always @(*) begin
    if      (RegWriteM && (RdM != 0) && (RdM == Rs1E)) forwardAE = 2'b10;
    else if (RegWriteW && (RdW != 0) && (RdW == Rs1E)) forwardAE = 2'b01;
    else                                               forwardAE = 2'b00;

    if      (RegWriteM && (RdM != 0) && (RdM == Rs2E)) forwardBE = 2'b10;
    else if (RegWriteW && (RdW != 0) && (RdW == Rs2E)) forwardBE = 2'b01;
    else                                               forwardBE = 2'b00;
end

// 2) Load-use stall: instruction in E is a load and D needs its result next cycle

wire lwStall = (ResultSrcE == 2'b01) & (RdE != 5'd0) & ((Rs1D == RdE) | (Rs2D == RdE));
 
assign stallF = lwStall;
assign stallD = lwStall;

// 3) Control hazard: taken branch/jump resolved in E -> kill the 2 wrong-path instrs
assign flushD = PCSrcE;
assign flushE = lwStall | PCSrcE;

endmodule

