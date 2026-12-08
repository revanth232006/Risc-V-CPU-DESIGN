// 64 x 32-bit words, word addressed (low 2 address bits ignored).
// Synchronous Read so it maps to block RAM
module data_mem #(parameter DATA_WIDTH = 32, ADDR_WIDTH = 32, MEM_SIZE = 64) (
    input       clk, wr_en,
	 input 		 [2:0] Instr,
    input       [ADDR_WIDTH-1:0] wr_addr,
	 input       [ADDR_WIDTH-1:0] wr_data,
    output   reg [DATA_WIDTH-1:0] rd_data_mem
);

integer k;
reg [DATA_WIDTH-1:0] data_ram [0:MEM_SIZE-1];
reg [ADDR_WIDTH-1:0] wr_data_reg ;

// word-aligned memory access
initial begin
    for (k = 0; k < MEM_SIZE; k = k + 1) data_ram[k] = 0;
end
//wire [DATA_WIDTH-1:0] read_word = data_ram[wr_addr[DATA_WIDTH-1:2] % MEM_SIZE];

//store word logic
always @(*) begin
    case (Instr)
        3'b000:  wr_data_reg = {{24{wr_data[31]}}, wr_data[7:0]};   // sb
        3'b001:  wr_data_reg = {{16{wr_data[31]}}, wr_data[15:0]};  // sh
        default: wr_data_reg = wr_data;                              // sw
    endcase
end

// one write port and one synchronous read port, same address
always @(posedge clk) begin
    if (wr_en) data_ram[wr_addr[DATA_WIDTH-1:2] % MEM_SIZE] <= wr_data_reg;
	 rd_data_mem <= data_ram[wr_addr[DATA_WIDTH-1:2] % MEM_SIZE];
end

endmodule