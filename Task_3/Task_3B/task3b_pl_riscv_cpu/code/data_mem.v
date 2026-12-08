// data_mem.v - 128 x 32-bit words (512 bytes) of data memory, in block RAM.
// The RAM is written only whole words, so sb / sh are read-modify-write: the word is read
// while the store is in Memory, and written back with the new byte(s) one cycle later.
module data_mem #(parameter DATA_WIDTH = 32, ADDR_WIDTH = 32, MEM_SIZE = 128) (
    input       clk, wr_en,
    input       [2:0] Instr,                 // funct3 of the store
    input       [ADDR_WIDTH-1:0] wr_addr,
    input       [ADDR_WIDTH-1:0] wr_data,
    output      [DATA_WIDTH-1:0] rd_data_mem   // whole word, valid in Writeback
);

integer k;
reg [DATA_WIDTH-1:0] data_ram [0:MEM_SIZE-1];

wire [ADDR_WIDTH-1:0] idx = wr_addr[ADDR_WIDTH-1:2] % MEM_SIZE;   // word index (wraps at 128)

// last cycle's store, written back this cycle
reg                  st_en;
reg [ADDR_WIDTH-1:0] st_idx;
reg [1:0]            st_off;      // byte offset in the word
reg [2:0]            st_funct3;
reg [DATA_WIDTH-1:0] st_data;

reg [DATA_WIDTH-1:0] ram_word;    // RAM read, one clock after idx
reg                  byp;         // ram_word is old: its word was written on the same edge
reg [DATA_WIDTH-1:0] byp_word;    // the word written on that edge

initial begin
    for (k = 0; k < MEM_SIZE; k = k + 1) data_ram[k] = 0;
    st_en = 0; st_idx = 0; st_off = 0; st_funct3 = 0; st_data = 0;
    ram_word = 0; byp = 0; byp_word = 0;
end

// current contents of the word read last cycle
wire [DATA_WIDTH-1:0] cur_word = byp ? byp_word : ram_word;

// that word with the waiting store's byte / half-word put in
reg [DATA_WIDTH-1:0] new_word;
always @(*) begin
    new_word = cur_word;
    case (st_funct3)
        3'b000: case (st_off)                                       // sb
                    2'b00: new_word[7:0]   = st_data[7:0];
                    2'b01: new_word[15:8]  = st_data[7:0];
                    2'b10: new_word[23:16] = st_data[7:0];
                    2'b11: new_word[31:24] = st_data[7:0];
                endcase
        3'b001: if (st_off[1]) new_word[31:16] = st_data[15:0];     // sh
                else           new_word[15:0]  = st_data[15:0];
        default: new_word = st_data;                                // sw
    endcase
end

// block RAM: whole-word write port, synchronous read port
always @(posedge clk) begin
    if (st_en) data_ram[st_idx] <= new_word;
    ram_word <= data_ram[idx];
end

always @(posedge clk) begin
    // same word written and read on this edge: the read gets the old word, so keep the new one
    byp      <= st_en && (st_idx == idx);
    byp_word <= new_word;

    // this cycle's access; a store is written back next cycle
    st_en     <= wr_en;
    st_idx    <= idx;
    st_off    <= wr_addr[1:0];
    st_funct3 <= Instr;
    st_data   <= wr_data;
end

assign rd_data_mem = cur_word;

endmodule