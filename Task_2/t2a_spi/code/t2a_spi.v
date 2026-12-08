/*
eYRC26-27: Logic Quest
Task 2A: SPI Master Module
Description : Parameterizable SPI master controller supporting all 4 SPI
              modes (via CPOL/CPHA), configurable bit order (MSB/LSB
              first), and configurable word length. Derives SCLK by
              dividing down the 50MHz input clock (HALF_PERIOD sets the
              divide ratio). On `start`, shifts tx_data out on MOSI while
              simultaneously shifting MISO into rx_data; `busy` is high
              for the duration and `cs_out` is driven low for the transfer.
Parameters:
  CPOL             - Clock polarity (0: idle low, 1: idle high)        [default: 0]
  CPHA             - Clock phase (0: sample leading edge,
                      1: sample trailing edge)                        [default: 0]
  LSB_FIRST        - Bit order (0: MSB first, 1: LSB first)           [default: 0]
  SPI_WORD_LENGTH  - Number of bits per transfer                      [default: 8]
  HALF_PERIOD      - clk_50MHz cycles per SCLK half-period.
                      SCLK freq = 50MHz / (2 x HALF_PERIOD)           [default: 25 -> 1MHz]
Ports:
  clk_50MHz    (in )  1 bit               - System clock (50MHz)
  rst_n        (in )  1 bit               - Active-low async reset
  start        (in )  1 bit               - Pulse high (sampled in IDLE) to begin transfer
  tx_data      (in )  SPI_WORD_LENGTH     - Data word to transmit on MOSI
  miso_input   (in )  1 bit               - Serial data in from SPI slave
  sclk_out     (out)  1 bit               - SPI serial clock, idles at CPOL
  cs_out       (out)  1 bit               - Chip select, active-low during transfer
  mosi_output  (out)  1 bit               - Serial data out to SPI slave
  rx_data      (out)  SPI_WORD_LENGTH     - Data received from MISO (valid once busy=0)
  busy         (out)  1 bit               - High for the duration of an active transfer
*/

module t2a_spi
#(
    parameter CPOL             = 1'b0,
    parameter CPHA             = 1'b0,
    parameter LSB_FIRST        = 1'b0,
    parameter SPI_WORD_LENGTH  = 8,
    parameter HALF_PERIOD      = 25   // clk_50MHz cycles per half sclk period
)
(
    input wire clk_50MHz,
    input wire rst_n,

    input wire start,
    input wire [SPI_WORD_LENGTH-1:0] tx_data,
    input wire miso_input,

    output reg sclk_out,
    output reg cs_out,
    output reg mosi_output,

    output reg [SPI_WORD_LENGTH-1:0] rx_data,
    output reg busy
);

//////////////////DO NOT MAKE ANY CHANGES ABOVE THIS LINE //////////////////

reg [SPI_WORD_LENGTH-1:0] tx_buffer, rx_buffer;
reg [1:0] state = 2'b00;
reg [($clog2(2*HALF_PERIOD + 1) - 1):0] clk_cycles; // clk_50MHz cycles within one SCLK period
reg [($clog2(SPI_WORD_LENGTH + 1) - 1):0] count;    // bits transferred so far

always@(posedge clk_50MHz or negedge rst_n) begin 
	if (!rst_n) begin
		cs_out <= 1;
		sclk_out <= 1'b0;
		busy <= 0;
		state <= 2'b00;
		clk_cycles <= 0;
		count      <= 0;
		state      <= 2'b00;
		mosi_output <= 1'b0;
		rx_data     <= 0;
	end
	else begin
	// States: 00 = IDLE, 01 = TRANSFER, 11 = DONE
		case (state)
			// IDLE: wait for start, then load tx_data, pull CS low and put the MSB on MOSI
			2'b00: begin
				count      <= 0;
				clk_cycles <= 0;
				if (start) begin
					cs_out <= 0;
					busy <= 1;
					tx_buffer <= tx_data;
					mosi_output <= tx_data[SPI_WORD_LENGTH-1];
				   state <= 2'b01;
				end
			end
			// TRANSFER: one SCLK period per bit
			2'b01: begin
				if (count == SPI_WORD_LENGTH)
					state <= 2'b11;
				else begin
						clk_cycles <= clk_cycles + 1'b1;
					if (clk_cycles == HALF_PERIOD) begin
						// rising edge: sample MISO into rx_buffer
						sclk_out <= 1'b1;
						rx_buffer <= {rx_buffer[SPI_WORD_LENGTH-2:0],miso_input};
					end
					else if(clk_cycles == 2*HALF_PERIOD) begin
						// falling edge: shift tx_buffer and put the next bit on MOSI
						sclk_out <= 1'b0;
						tx_buffer <= {tx_buffer[SPI_WORD_LENGTH-2:0],1'b0};
						mosi_output <= tx_buffer[SPI_WORD_LENGTH-2];
						count <= count + 1'b1;
						clk_cycles <= 1;
					end
				end
			end
			// DONE: release CS, clear busy, output the received word
			2'b11: begin
				cs_out <= 1;
				busy <= 0;
				rx_data <= rx_buffer;
				state <= 2'b00;
			end 
			default: state <= 2'b00;
		endcase
	end
	end

//////////////////DO NOT MAKE ANY CHANGES BELOW THIS LINE //////////////////

endmodule