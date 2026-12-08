// pipeline registers -> memory | writeback
module pl_reg_mw (
    input             clk,
    input             RegWriteM, isLoadM,
    input      [31:0] AluResultM, WriteDataM, PCM,
    input      [4:0]  RdM,
    input      [2:0]  func3M,
    output reg        RegWriteW, isLoadW,
    output reg [31:0] AluResultW, WriteDataW, PCW,
    output reg [4:0]  RdW,
    output reg [2:0]  func3W,
	 input             reset
);
initial begin
    RegWriteW = 0; isLoadW = 0; AluResultW = 0; WriteDataW = 0; PCW = 0; RdW = 0; func3W = 0;
end
always @(posedge clk) begin
	if (reset) begin
		RegWriteW <= 0; isLoadW <= 0; AluResultW <= 0; WriteDataW <= 0; PCW <= 0; RdW <= 0; func3W <= 0;
   end
	else begin
		RegWriteW <= RegWriteM; isLoadW <= isLoadM;
		AluResultW <= AluResultM; WriteDataW <= WriteDataM; PCW <= PCM;
		RdW <= RdM; func3W <= func3M;
	end
end
endmodule
