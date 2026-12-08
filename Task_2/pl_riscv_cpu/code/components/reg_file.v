// reg_file.v - 32 x 32 register file: 2 read ports, 1 write port, x0 = 0
//
// Built as block RAM: reads are synchronous, so rd_addr1/2 are given one cycle early (by the instruction in Fetch)
// byp1,byp2/byp_data :     written on the same edge as the read 
// hitW1,hitW2            : data being writtern when the data at same addr is being read at decode stage


module reg_file #(parameter DATA_WIDTH = 32) (
    input       clk,
    input       wr_en,
    input       [4:0] rd_addr1, rd_addr2, wr_addr,
    input       [DATA_WIDTH-1:0] wr_data,
    output      [DATA_WIDTH-1:0] rd_data1, rd_data2
);
reg [DATA_WIDTH-1:0] mem [0:31];
reg [DATA_WIDTH-1:0] ram1, ram2;          // synchronous read outputs (inside the RAM)
reg [DATA_WIDTH-1:0] byp_data;            
reg [4:0]            raddr1_d, raddr2_d;  // address of the instruction now in Decode
reg                  byp1, byp2;          

/*
reg [DATA_WIDTH-1:0] reg_file_arr [0:31];

initial begin
    reg_file_arr[0] = 0; // hardwired x0 - 0
end
initial begin
   for (i = 0; i < 32; i = i + 1) reg_file_arr[i] = 0;
end
// register file write logic (synchronous)
always @(negedge clk) begin
    if (wr_en) reg_file_arr[wr_addr] <= wr_data;
end

// register file read logic (combinational)
assign rd_data1 = ( rd_addr1 != 0 ) ? reg_file_arr[rd_addr1] : 0;
assign rd_data2 = ( rd_addr2 != 0 ) ? reg_file_arr[rd_addr2] : 0;

endmodule
*/
wire wen = wr_en && (wr_addr != 5'd0);
 
integer i;
initial begin
    for (i = 0; i < 32; i = i + 1) mem[i] = 0;
    ram1 = 0; ram2 = 0; byp_data = 0; raddr1_d = 0; raddr2_d = 0; byp1 = 0; byp2 = 0;
end
 
always @(posedge clk) begin
    if (wen) mem[wr_addr] <= wr_data;
    ram1 <= mem[rd_addr1];
    ram2 <= mem[rd_addr2];
    raddr1_d <= rd_addr1;
    raddr2_d <= rd_addr2;
    byp1 <= wen && (wr_addr == rd_addr1);   // at this edge: did Instr1 write the register being read for Instr2?
    byp2 <= wen && (wr_addr == rd_addr2);
    byp_data <= wr_data;
end
 
// write in progress to a register that is being read at decode stage
wire hitW1 = wen && (wr_addr == raddr1_d);   
wire hitW2 = wen && (wr_addr == raddr2_d);

assign rd_data1 = hitW1 ? wr_data : (byp1 ? byp_data : ram1);
assign rd_data2 = hitW2 ? wr_data : (byp2 ? byp_data : ram2);
 
endmodule


