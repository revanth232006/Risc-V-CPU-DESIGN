# Logic Quest · e-Yantra 2026–27

Verilog and C code for the e-Yantra 2026–27 Logic Quest competition on a Cyclone IV FPGA. It builds a 5-stage pipelined RV32I processor (with hazard handling, block RAM memories, and an SPI master) and a C program that runs on it to decrypt PRESENT-80 codes and find shortest paths across a 36-node grid.

## Key Features

- **5-Stage Pipelined RV32I CPU:** Implements the RV32I base integer instruction set across IF, ID, EX, MEM, and WB stages with forwarding, stalls, flushes, and reset recovery.
- **Block RAM & SPI Master:** Maps register file and data memory to block RAM (with read-modify-write sub-word stores and bypasses) alongside a Mode 0 SPI master and clock/PWM blocks.
- **PRESENT-80 & Path Planner (C):** Decrypts 64-bit codes with PRESENT-80 and plans shortest paths across a 36-node arena using a spanning-tree algorithm in 23 bytes of data memory.

## Project Structure

- `Task_0/` – Environment setup and verification output (`result.json`).
- `Task_1/` – Frequency scaling, PWM, and single-cycle RV32I CPU (`t1_riscv_cpu`).
- `Task_2/` – SPI Mode 0 master (`t2a_spi`) and 5-stage pipelined RV32I CPU (`pl_riscv_cpu`).
- `Task_3/` – C decryption and path-planning code (`Task_3A`) and full CPU simulation (`Task_3B`).
- `docs/images/` – Diagrams used in documentation.
