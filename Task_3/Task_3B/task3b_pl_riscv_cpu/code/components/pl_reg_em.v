// pl_reg_em.v - Execute -> Memory pipeline register
module pl_reg_em (
    input             clk,
    input             RegWriteE, MemWriteE, isLoadE,
    input      [31:0] AluResultE, WriteDataE, PCE,
    input      [4:0]  RdE,
    input      [2:0]  func3E,
    output reg        RegWriteM, MemWriteM, isLoadM,
    output reg [31:0] AluResultM, WriteDataM, PCM,
    output reg [4:0]  RdM,
    output reg [2:0]  func3M,
	 input             reset
);
initial begin
    RegWriteM = 0; MemWriteM = 0; isLoadM = 0; AluResultM = 0; WriteDataM = 0; PCM = 0; RdM = 0; func3M = 0;
end
always @(posedge clk) begin
	if (reset) begin
		 RegWriteM <= 0; MemWriteM <= 0; isLoadM <= 0; AluResultM <= 0; WriteDataM <= 0; PCM <= 0; RdM <= 0; func3M <= 0;
	end
	else begin
		RegWriteM <= RegWriteE; MemWriteM <= MemWriteE; isLoadM <= isLoadE;
		 AluResultM <= AluResultE; WriteDataM <= WriteDataE; PCM <= PCE;
		 RdM <= RdE; func3M <= func3E;
	end
end
endmodule
