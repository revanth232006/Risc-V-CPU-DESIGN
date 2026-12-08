// branching_unit.v - decides whether a branch is taken (Execute stage)
module branching_unit (
    input [2:0] funct3,
    input       Zero, lt_flag,
    output reg  Branch
);

initial begin
    Branch = 1'b0;
end

always @(*) begin
	case (funct3)
		3'b000: Branch = Zero; //beq
		3'b001: Branch = ~Zero; //bne
		3'b100, 3'b110: Branch = ~lt_flag; //blt, bltu
		3'b101, 3'b111: Branch = lt_flag; //bge, bgeu
		default: Branch = 1'bx; 
	endcase
end

endmodule