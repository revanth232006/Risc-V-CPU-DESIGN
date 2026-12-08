# Task 3A: Path Planner with Decryption

Our C program for Task 3A of the Logic Quest theme (eYRC 2026-27). Each run plans one move of the bot:

- With an encrypted code, it decrypts the code (PRESENT-80) into a message, a drop node, the next pick-up node and a done flag.
- It then plans the shortest path across the 36-node arena.

The same file builds with `gcc` for a PC and with the RISC-V GCC for our CPU in Task 3B. How our code works, with diagrams, is in the [main README](../../README.md#task-3a-path-planner-with-decryption-c).

## Inputs and outputs

On the CPU, each input and output sits at a fixed address in data memory. On a PC they are ordinary variables, and `c_simulator.sh` fills the inputs from its options.

| Name | Address | Direction | What it holds |
|---|---|---|---|
| `ENCRYPTED_HI` | `0x02000000` | input | Encrypted code, first 8 hex digits |
| `ENCRYPTED_LO` | `0x02000004` | input | Encrypted code, last 8 hex digits |
| `IS_ENCRYPTED` | `0x02000008` | input | 1: an encrypted code is given. 0: `NEXT_NODE` is the goal |
| `NEXT_NODE` | `0x0200000C` | input | The node to go to, when `IS_ENCRYPTED` is 0 |
| `CURRENT_NODE` | `0x0200000D` | input | The node the bot is at, where the path starts |
| `MESSAGE_0` to `MESSAGE_4` | `0x02000010` to `0x02000014` | output | The decrypted message, one character per byte (encrypted codes only) |
| `NODE_POINT` | `0x02000018` | output | Every node of the path, written one after another |
| `CPU_DONE` | `0x0200001C` | output | Set to 1 when the program has finished |

- **Decrypted code.** 8 bytes: a done flag, 5 message bytes, the next pick-up node and the drop node. The path goes to the drop node.
- **The next move.** With done flag 0, the program also writes the next move's inputs: `IS_ENCRYPTED` = 0, `CURRENT_NODE` = the drop node and `NEXT_NODE` = the next pick-up node. With done flag 1 it leaves them alone.
- **The arena.** 36 nodes and 37 lines, each with a weight. The full list is `LINES` in `tools/choose_tree.py`.
- **Rules for the CPU.** No multiply, divide or remainder (the CPU has no instructions for them), no floating point and no `malloc`. No `const` tables or variables with starting values either: they would sit in instruction memory, which loads can't reach.

## What's in this folder

```text
Task_3A/
├── .gitattributes          keeps LF line endings for the .sh scripts, even on Windows
├── readme.md               this file
└── code/
    ├── program.hex         Path_Planner_Dec_Spanning_Tree.c built for the CPU (generatehex.sh)
    ├── program.lss         readable listing of program.hex: each C line next to its instructions
    └── c_programs/
        ├── Path_Planner_Dec_Spanning_Tree.c   our planner (the one we submitted)
        ├── Path_Planner_Dec_Bellman_Ford.c    our second planner
        ├── c_simulator.sh  encrypt.sh  test.sh  generatehex.sh    e-Yantra's scripts
        └── tools/                             our Python tools, each with the file it writes
            ├── choose_tree.py    →  choose_tree_report.txt
            ├── lookup_table.py   →  lookup_table.txt
            └── memory_usage.py   →  memory_report.txt
```

## The two planners

In both files, our code is inside the boilerplate's `Add your code here` blocks. The empty boilerplate, `Path_Planner_Dec.c`, is in e-Yantra's [public repository](https://github.com/eYantra-Robotics-Competition/eYRC_26-27_Logic-Quest/blob/main/Task_3/Task_3A/code/c_programs/Path_Planner_Dec.c). Both decrypt PRESENT-80 without any table in memory: the S-box and its inverse are packed into constants.

| | `Path_Planner_Dec_Spanning_Tree.c` | `Path_Planner_Dec_Bellman_Ford.c` |
|---|---|---|
| Path planning | Leaves out lines N1–N4 and N31–N35 so the arena becomes a tree hung from N8. The shortest path is the best of 5 routes: the tree path, or a route through one of the two left-out lines | Bellman-Ford from the goal over all 37 lines, then a walk from the start towards the goal |
| Data memory used | 23 bytes | 123 bytes, 36 of them for the distance array |
| Instruction memory | 2,880 of 4,096 bytes | 2,144 of 4,096 bytes |
| `test.sh` | 8/8 | 8/8 |

The memory figures come from `tools/memory_usage.py`, with the program built by GCC 10.2, the RISC-V GCC that Ubuntu 22.04 installs. Newer versions give different instruction sizes. Both planners also gave the right output on all 1,296 plain moves and 240 encrypted moves in that run.

## Running the scripts

You need `gcc` and the RISC-V GCC with picolibc (set up in Task 0), in a WSL Ubuntu terminal on Windows or a terminal on Ubuntu. Run everything from `code/c_programs`:

| Script | What it does |
|---|---|
| `c_simulator.sh` | Compiles a program with `gcc` and runs one move |
| `encrypt.sh` | Makes an encrypted code from a done flag, message, pick-up node and drop node |
| `test.sh` | Runs a program on 8 fixed moves and checks every line it prints |
| `generatehex.sh` | Builds a program for the RISC-V CPU and writes `program.hex` and `program.lss` into `code/` |

```sh
bash c_simulator.sh -f Path_Planner_Dec_Spanning_Tree.c -c 35 -n 7 -e 0   # one move: N35 to N7
bash encrypt.sh -f 0 -m HELLO -p 12 -d 26                                 # make an encrypted code
bash c_simulator.sh -f Path_Planner_Dec_Spanning_Tree.c -c 7 -n E3399C2AAF0E5CA0 -e 1
bash test.sh -f Path_Planner_Dec_Spanning_Tree.c                          # the 8 fixed moves
bash generatehex.sh Path_Planner_Dec_Spanning_Tree.c                      # program.hex for the CPU
```

- **Give the file name.** `test.sh` and `generatehex.sh` look for `Path_Planner_Dec.c` when you don't name a file, and this folder has none.
- **Start scripts with `bash`.** Always type `bash script.sh`, not `./script.sh`. If a script has Windows (CRLF) line endings, starting it with `bash` fixes them. `.gitattributes` stops Git from adding them on checkout.
- **More options.** Add `-h` to a script to see all its options.

## The Python tools

They need only Python 3, except `memory_usage.py`, which also needs the RISC-V GCC.

| Tool | What it does |
|---|---|
| `choose_tree.py` | Tries all 666 ways to leave 2 of the arena's 37 lines out, and every node as the root. It keeps the choices that leave a tree, where the 5 routes always find a shortest path and every depth fits in 7 bits (75, then 24, then 15 choices). It ranks them, and the winner is N1–N4 and N31–N35, hung from N8. Full results go to `choose_tree_report.txt` |
| `lookup_table.py` | Hangs that tree from N8 and writes every node's parent and depth to `lookup_table.txt`: the numbers written into the spanning-tree planner's code |
| `memory_usage.py` | Builds a planner the way `generatehex.sh` does, then runs it on an RV32I simulator with the Task 3B memory map: all 1,296 plain moves and 240 encrypted moves. It checks every output and records every data-memory byte the program touches, and which C line touched it. Data memory used is every byte the program reads or writes, leaving out the bytes the empty boilerplate touches on its own. The report, `memory_report.txt`, also breaks down the stack and the instruction memory |

```sh
cd tools
python3 choose_tree.py      # writes choose_tree_report.txt
python3 lookup_table.py     # writes lookup_table.txt
cd ..
python3 tools/memory_usage.py Path_Planner_Dec_Spanning_Tree.c -o tools/memory_report.txt
```

The help text inside `lookup_table.py` and `memory_usage.py` still uses their first names, `make_lookup.py` and `memory_report.py`.

## For Task 3B

Task 3B runs this program on our pipelined CPU: copy `code/program.hex` into the Task 3B project's `code/` folder before simulating. The CPU, and the changes it needed, are in [`Task_3/Task_3B`](../Task_3B/task3b_pl_riscv_cpu) and the [main README](../../README.md#task-3b-the-program-on-the-pipelined-cpu).
