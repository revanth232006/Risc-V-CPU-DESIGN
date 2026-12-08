#!/usr/bin/env python3
"""
memory_report.py - data and instruction memory used by Path_Planner_Dec.c, and which part
of the code uses it.

    python3 memory_report.py                              measures Path_Planner_Dec.c
    python3 memory_report.py other_version.c -o other_report.txt

What it does
  1. Builds the file with the same flags as generatehex.sh, plus a "bare" copy with both
     editable blocks (the ones marked "Add your code here") emptied: the boilerplate alone.
  2. Runs both on a small RV32I simulator with the task's memory map: all 1,296 plain
     moves (every start and goal, including start = goal) and 240 encrypted moves. The
     outputs of the full file are checked on every run.
  3. Records every data-memory byte each one reads or writes, and the instruction that
     did it. The debug info (-g3) maps each instruction address back to a line of the
     C file.
  4. Writes the full report to a text file and prints a short summary.

How data memory used is counted
    data memory used = bytes touched over all runs, except the bytes the bare
                       boilerplate also touches on its own
  A byte counts once, however often it is used. The bare boilerplate is measured with
  the same toolchain, because toolchains differ: with some, the start-up code that calls
  main saves 4 registers (16 bytes of stack) and the boilerplate alone touches 24 bytes;
  with others it saves none and the boilerplate alone touches 8.

Needs Python 3 and the RISC-V toolchain that generatehex.sh uses (gcc with picolibc,
objcopy, objdump, nm and size).
"""
import argparse, bisect, os, random, re, subprocess, sys, tempfile, time
from collections import defaultdict

# =============================================================================== settings
PREFIX = "riscv64-unknown-elf-"            # toolchain name; change it with --prefix
ROM_SIZE = 4096                            # instruction memory, bytes
RAM_BASE, RAM_SIZE = 0x02000000, 512       # data memory
STACK_SIZE = 184                           # the top 184 bytes of data memory
BASELINE = 24                              # used only if the bare copy can't be built
ENCRYPTED_TESTS = 240                      # change it with --enc

# the same flags as Task_3A/code/c_programs/generatehex.sh
CFLAGS = ["-march=rv32i", "-mabi=ilp32", "--specs=picolibc.specs", "-Os", "-g3", "-flto",
          "-DPICOLIBC_INTEGER_PRINTF_SCANF", "-Wall"]
LDFLAGS = ["-march=rv32i", "-mabi=ilp32", "--specs=picolibc.specs", "-Os", "-g3", "-flto",
           "-DPICOLIBC_INTEGER_PRINTF_SCANF",
           f"-Wl,--gc-sections,--defsym=__flash=0x00000000,--defsym=__flash_size={ROM_SIZE}",
           "--crt0=minimal",
           f"-Wl,--defsym=__ram={RAM_BASE:#010x},--defsym=__ram_size={RAM_SIZE},"
           f"--defsym=__stack_size={STACK_SIZE}",
           "-Tpicolibc.ld"]

# where the boilerplate's inputs and outputs live (offsets from 0x02000000)
IO = [(0x00, 4, "ENCRYPTED_HI"), (0x04, 4, "ENCRYPTED_LO"), (0x08, 1, "IS_ENCRYPTED"),
      (0x0C, 1, "NEXT_NODE"), (0x0D, 1, "CURRENT_NODE"),
      (0x10, 1, "MESSAGE_0"), (0x11, 1, "MESSAGE_1"), (0x12, 1, "MESSAGE_2"),
      (0x13, 1, "MESSAGE_3"), (0x14, 1, "MESSAGE_4"),
      (0x18, 1, "NODE_POINT"), (0x1C, 1, "CPU_DONE")]
NODE_POINT, CPU_DONE = 0x18, 0x1C
WORK_LO = 0x20                             # working memory: 0x02000020 ...
STACK_LO = RAM_SIZE - STACK_SIZE           # ... up to the stack, 0x02000148 .. 0x020001ff

# registers a function must give back unchanged (plus ra), so prologues save them
SAVED_REGS = {1: "ra", 8: "s0", 9: "s1", **{r: f"s{r - 16}" for r in range(18, 28)}}
MASK = 0xFFFFFFFF


def region(o):
    if o < 0x10: return "input"
    if o < WORK_LO: return "output"
    if o < STACK_LO: return "working memory"
    return "stack"


def io_register(o):
    """(name, first offset, size) of the I/O register at offset o."""
    for a, n, name in IO:
        if a <= o < a + n:
            return name, a, n
    return f"I/O byte {o:#04x}", o, 1


def addr(o):
    return f"{RAM_BASE + o:#010x}"


# ============================================================ the arena, to check paths
# (node, node, length) for all 37 lines of the arena
LINES = [(1, 5, 5), (2, 4, 5), (3, 6, 5), (7, 10, 5), (8, 11, 5), (9, 12, 5), (13, 14, 5),
         (14, 15, 5), (16, 17, 5), (18, 19, 5), (20, 21, 5), (22, 25, 5), (23, 26, 5),
         (24, 27, 5), (29, 32, 5), (28, 31, 5), (31, 34, 5), (30, 33, 5),
         (1, 4, 15), (1, 6, 15), (4, 14, 15), (28, 32, 15),
         (5, 7, 11), (5, 8, 11), (7, 15, 11), (8, 20, 11), (20, 27, 11), (27, 29, 11),
         (26, 29, 11), (9, 11, 7), (11, 19, 7), (16, 23, 7), (23, 25, 7),
         (13, 30, 19), (30, 35, 19), (31, 35, 19), (1, 36, 100)]
NODES = range(1, 37)
WEIGHT = {}
for _a, _b, _w in LINES:
    WEIGHT[_a, _b] = WEIGHT[_b, _a] = _w
DIST = {(a, b): 0 if a == b else WEIGHT.get((a, b), float("inf")) for a in NODES for b in NODES}
for _k in NODES:                           # Floyd-Warshall: shortest distance between every pair
    for _a in NODES:
        for _b in NODES:
            if DIST[_a, _k] + DIST[_k, _b] < DIST[_a, _b]:
                DIST[_a, _b] = DIST[_a, _k] + DIST[_k, _b]


def path_ok(p, s, t):
    """Is p a shortest path from s to t?"""
    if s == t:
        return p == [s]
    return (len(p) >= 2 and p[0] == s and p[-1] == t
            and all((a, b) in WEIGHT for a, b in zip(p, p[1:]))
            and sum(WEIGHT[a, b] for a, b in zip(p, p[1:])) == DIST[s, t])


# ================================================== PRESENT-80, to make encrypted inputs
SBOX = [0xC, 0x5, 0x6, 0xB, 0x9, 0x0, 0xA, 0xD, 0x3, 0xE, 0xF, 0x8, 0x4, 0x7, 0x1, 0x2]


def present_encrypt(plain, key):
    keys, reg = [], key
    for i in range(1, 33):
        keys.append(reg >> 16)                                   # round key = bits 79..16
        reg = ((reg << 61) | (reg >> 19)) & ((1 << 80) - 1)      # rotate left by 61
        reg = (SBOX[reg >> 76] << 76) | (reg & ((1 << 76) - 1))  # S-box on the top digit
        reg ^= (i & 31) << 15                                    # round counter into bits 19..15
    s = plain
    for i in range(31):
        s ^= keys[i]
        s = sum(SBOX[(s >> (4 * n)) & 0xF] << (4 * n) for n in range(16))
        s = sum(((s >> b) & 1) << (63 if b == 63 else (16 * b) % 63) for b in range(64))
    return s ^ keys[31]


def make_block(done, msg, pickup, drop):
    """The 64-bit plaintext: done flag, 5 message bytes, next pick-up, drop node."""
    v = done << 56
    for i, ch in enumerate(msg):
        v |= ord(ch) << (48 - 8 * i)
    return v | pickup << 8 | drop


def read_key(text):
    """The PRESENT key from the file's #defines, or the task's key if they aren't found."""
    parts = {}
    for name in ("HI", "MID", "LO"):
        m = re.search(rf"#define\s+PRESENT_KEY_{name}\s+(0x[0-9A-Fa-f]+)", text)
        if not m:
            return 0xA1B2C3D4E5F60718293A
        parts[name] = int(m.group(1), 16)
    return parts["HI"] << 48 | parts["MID"] << 16 | parts["LO"]


# ================================================================== the test moves
def make_tests(n_enc, key):
    tests = [("plain", s, t) for s in NODES for t in NODES]
    rng = random.Random(7)                 # always the same "random" encrypted moves
    for k in range(n_enc):
        done = 1 if k % 6 == 0 else 0      # every 6th one ends the trip
        msg = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 !?")
                      for _ in range(rng.randint(0, 5)))
        cur = rng.choice(list(NODES))
        drop = cur if k % 15 == 0 else rng.choice(list(NODES))
        pick = 0 if done else rng.choice(list(NODES))
        cipher = present_encrypt(make_block(done, msg, pick, drop), key)
        tests.append(("encrypted", cur, done, msg, pick, drop, cipher))
    return tests


def start_ram(test):
    """Data memory at start-up. Unused bytes hold junk (0xA5), like a CPU that ran before."""
    ram = bytearray([0xA5]) * RAM_SIZE
    if test[0] == "plain":
        cur, nxt, enc, hi, lo = test[1], test[2], 0, 0, 0
    else:
        cur, nxt, enc, hi, lo = test[1], 0xEE, 1, test[6] >> 32, test[6] & MASK
    ram[0:4] = hi.to_bytes(4, "little")
    ram[4:8] = lo.to_bytes(4, "little")
    ram[0x08], ram[0x0C], ram[0x0D] = enc, nxt, cur
    return ram


def describe_test(test):
    if test[0] == "plain":
        return f"plain move {test[1]} -> {test[2]}"
    _, cur, done, msg, pick, drop, _ = test
    return f"encrypted move from {cur}: done={done}, message {msg!r}, pick-up {pick}, drop {drop}"


def check(test, r, ram0):
    """None if the run's outputs are right, otherwise what is wrong."""
    ram = r["ram"]
    if r["err"]:
        return r["err"]
    if ram[CPU_DONE] != 1:
        return "CPU_DONE was not set to 1"
    if test[0] == "plain":
        return None if path_ok(r["nodes"], test[1], test[2]) else f"path {r['nodes']} is not a shortest path"
    _, cur, done, msg, pick, drop, _ = test
    if not path_ok(r["nodes"], cur, drop):
        return f"path {r['nodes']} is not a shortest path from {cur} to {drop}"
    if list(ram[0x10:0x15]) != [ord(ch) for ch in msg] + [0] * (5 - len(msg)):
        return f"message {list(ram[0x10:0x15])} is wrong"
    if (ram[0x08], ram[0x0C], ram[0x0D]) != ((0, pick, drop) if done == 0 else (1, 0xEE, cur)):
        return "IS_ENCRYPTED / NEXT_NODE / CURRENT_NODE for the next run are wrong"
    if ram[0:8] != ram0[0:8]:
        return "the encrypted block was changed"
    return None


# ===================================================================== the simulator
def sx(v, bits):
    """Sign-extend a bits-wide number."""
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def decode(image):
    """Split every instruction word into its fields once, so running is faster."""
    prog = []
    for pc in range(0, ROM_SIZE, 4):
        ins = int.from_bytes(image[pc:pc + 4], "little")
        op, rd, f3 = ins & 0x7F, (ins >> 7) & 31, (ins >> 12) & 7
        rs1, rs2, f7 = (ins >> 15) & 31, (ins >> 20) & 31, ins >> 25
        if op in (0x13, 0x03, 0x67):                     # I-type: addi, loads, jalr
            imm = sx(ins >> 20, 12)
        elif op == 0x23:                                 # S-type: stores
            imm = sx(((ins >> 25) << 5) | ((ins >> 7) & 31), 12)
        elif op == 0x63:                                 # B-type: branches
            imm = sx((((ins >> 31) & 1) << 12) | (((ins >> 7) & 1) << 11)
                     | (((ins >> 25) & 0x3F) << 5) | (((ins >> 8) & 0xF) << 1), 13)
        elif op in (0x37, 0x17):                         # U-type: lui, auipc
            imm = ins & 0xFFFFF000
        elif op == 0x6F:                                 # J-type: jal
            imm = sx((((ins >> 31) & 1) << 20) | (((ins >> 12) & 0xFF) << 12)
                     | (((ins >> 20) & 1) << 11) | (((ins >> 21) & 0x3FF) << 1), 21)
        else:
            imm = 0
        prog.append((op, rd, f3, rs1, rs2, f7, imm))
    return prog


class Trace:
    """What all the runs of one program did, added up."""
    def __init__(self, millicode):
        # 1 for each instruction word inside __riscv_save_N / __riscv_restore_N. These
        # library routines save and restore registers for whoever jumps to them, so their
        # memory accesses are charged to the instruction that jumped there (the "site").
        self.millicode = millicode
        self.access = defaultdict(int)     # (offset, size, "R"/"W", site, pc) -> times
        self.executed = set()              # addresses of instructions that ran
        self.touched = {"plain": bytearray(RAM_SIZE), "encrypted": bytearray(RAM_SIZE)}
        self.min_sp = RAM_BASE + RAM_SIZE  # the lowest the stack pointer went


def run(prog, ram, trace, max_steps=8_000_000):
    """Run one move from address 0 until main returns (the CPU then spins on 'j .')."""
    ram = bytearray(ram)
    touched = bytearray(RAM_SIZE)
    x = [0] * 32
    pc, steps, err, nodes, site_mc = 0, 0, None, [], 0
    mc, access, executed = trace.millicode, trace.access, trace.executed
    lo_ram, hi_ram = RAM_BASE, RAM_BASE + RAM_SIZE
    min_sp = hi_ram
    while steps < max_steps:
        steps += 1
        executed.add(pc)
        op, rd, f3, rs1, rs2, f7, imm = prog[pc >> 2]
        npc = pc + 4
        if op == 0x13:                                   # addi, slli, xori, ...
            a = x[rs1]
            if f3 == 0: r = (a + imm) & MASK
            elif f3 == 1: r = (a << (imm & 31)) & MASK
            elif f3 == 2: r = 1 if sx(a, 32) < imm else 0
            elif f3 == 3: r = 1 if a < (imm & MASK) else 0
            elif f3 == 4: r = a ^ (imm & MASK)
            elif f3 == 5: r = ((sx(a, 32) >> (imm & 31)) & MASK) if imm & 0x400 else a >> (imm & 31)
            elif f3 == 6: r = a | (imm & MASK)
            else: r = a & (imm & MASK)
            if rd:
                x[rd] = r
                if rd == 2 and r < min_sp: min_sp = r
        elif op == 0x33:                                 # add, sub, sll, ...
            a, b = x[rs1], x[rs2]
            if f7 not in (0, 0x20):
                err = f"instruction outside RV32I (multiply or divide?) at pc {pc:#x}"; break
            if f3 == 0: r = (a - b) & MASK if f7 else (a + b) & MASK
            elif f3 == 1: r = (a << (b & 31)) & MASK
            elif f3 == 2: r = 1 if sx(a, 32) < sx(b, 32) else 0
            elif f3 == 3: r = 1 if a < b else 0
            elif f3 == 4: r = a ^ b
            elif f3 == 5: r = ((sx(a, 32) >> (b & 31)) & MASK) if f7 else a >> (b & 31)
            elif f3 == 6: r = a | b
            else: r = a & b
            if rd:
                x[rd] = r
                if rd == 2 and r < min_sp: min_sp = r
        elif op == 0x03 or op == 0x23:                   # loads and stores
            load = op == 0x03
            ad = (x[rs1] + imm) & MASK
            n = (1, 2, 4, 0, 1, 2, 0, 0)[f3] if load else (1, 2, 4, 0, 0, 0, 0, 0)[f3]
            what = "load" if load else "store"
            if n == 0:
                err = f"unknown {what} at pc {pc:#x}"; break
            if not (lo_ram <= ad and ad + n <= hi_ram):
                where = "instruction memory, which loads can't reach" if ad < ROM_SIZE else "outside data memory"
                err = f"{what} at {ad:#010x} ({where}) by pc {pc:#x}"; break
            if ad % n:
                err = f"misaligned {what} at {ad:#010x} by pc {pc:#x}"; break
            o = ad - lo_ram
            for i in range(n):
                touched[o + i] = 1
            site = site_mc if mc[pc >> 2] else pc
            if load:
                access[o, n, "R", site, pc] += 1
                v = int.from_bytes(ram[o:o + n], "little")
                if f3 == 0: v = sx(v, 8) & MASK
                elif f3 == 1: v = sx(v, 16) & MASK
                if rd: x[rd] = v
            else:
                access[o, n, "W", site, pc] += 1
                ram[o:o + n] = (x[rs2] & ((1 << (8 * n)) - 1)).to_bytes(n, "little")
                if o == NODE_POINT and n == 1:
                    nodes.append(x[rs2] & 0xFF)
        elif op == 0x63:                                 # branches
            a, b = x[rs1], x[rs2]
            if f3 == 0: t = a == b
            elif f3 == 1: t = a != b
            elif f3 == 4: t = sx(a, 32) < sx(b, 32)
            elif f3 == 5: t = sx(a, 32) >= sx(b, 32)
            elif f3 == 6: t = a < b
            else: t = a >= b
            if t: npc = (pc + imm) & MASK
        elif op == 0x6F:                                 # jal
            if rd: x[rd] = npc
            if imm == 0: break                           # 'j .': main has returned
            npc = (pc + imm) & MASK
            if npc < ROM_SIZE and mc[npc >> 2] and not mc[pc >> 2]: site_mc = pc
        elif op == 0x67:                                 # jalr
            t = (x[rs1] + imm) & ~1 & MASK
            if rd: x[rd] = npc
            npc = t
            if npc < ROM_SIZE and mc[npc >> 2] and not mc[pc >> 2]: site_mc = pc
        elif op == 0x37:                                 # lui
            if rd: x[rd] = imm
        elif op == 0x17:                                 # auipc
            if rd: x[rd] = (pc + imm) & MASK
        elif op == 0x0F:                                 # fence
            pass
        else:
            err = f"unknown instruction at pc {pc:#x}"; break
        pc = npc
        if pc >= ROM_SIZE:
            err = f"pc left instruction memory ({pc:#x})"; break
    else:
        err = f"did not finish within {max_steps:,} instructions"
    trace.min_sp = min(trace.min_sp, min_sp)
    return {"nodes": nodes, "ram": ram, "touched": touched, "err": err}


def run_all(prog, tests, trace, checked):
    """Run every test, add up what each touched; return the failed tests if checked."""
    failures = []
    for test in tests:
        ram0 = start_ram(test)
        r = run(prog, ram0, trace)
        union = trace.touched[test[0]]
        for i, v in enumerate(r["touched"]):
            if v:
                union[i] = 1
        if checked:
            problem = check(test, r, ram0)
            if problem:
                failures.append((test, problem))
    return failures


# ============================================================ building and reading the ELF
def tool(name, *args):
    r = subprocess.run([PREFIX + name, *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{PREFIX + name} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def build(src_path, out_dir, name):
    """Compile and link like generatehex.sh. Returns the ELF's path."""
    obj, elf = os.path.join(out_dir, name + ".o"), os.path.join(out_dir, name + ".elf")
    tool("gcc", *CFLAGS, "-c", src_path, "-o", obj)
    tool("gcc", *LDFLAGS, "-o", elf, obj)
    return elf


def join_names(names):
    """'__riscv_save_0', '__riscv_save_1', ... at one address -> '__riscv_save_0..3'."""
    names = sorted(set(names))
    m = [re.match(r"^(.*?)(\d+)$", n) for n in names]
    if len(names) > 1 and all(m) and len({x.group(1) for x in m}) == 1:
        nums = sorted(int(x.group(2)) for x in m)
        return f"{m[0].group(1)}{nums[0]}..{nums[-1]}"
    return " / ".join(names)


class Elf:
    """The built program: its image, its functions, and its debug line table."""
    def __init__(self, path, tmp):
        binf = os.path.join(tmp, os.path.basename(path) + ".bin")
        tool("objcopy", "-O", "binary", path, binf)
        image = open(binf, "rb").read()
        self.size = len(image)
        if self.size > ROM_SIZE:
            raise RuntimeError(f"the program is {self.size} bytes, more than the {ROM_SIZE} "
                               f"bytes of instruction memory")
        self.prog = decode(image.ljust(ROM_SIZE, b"\0"))
        text, data, bss = (int(v) for v in tool("size", "-B", path).splitlines()[1].split()[:3])
        self.sizes = {"text": text, "data": data, "bss": bss}

        # functions: [(address, size, name)], from symbols that have a size
        code, data_syms = defaultdict(lambda: [0, []]), []
        for line in tool("nm", "-S", "-n", path).splitlines():
            p = line.split()
            if len(p) != 4:
                continue
            a, size, kind, name = int(p[0], 16), int(p[1], 16), p[2], p[3]
            if kind in "Tt" and a < ROM_SIZE:
                code[a][0] = max(code[a][0], size)
                code[a][1].append(name)
            elif kind in "bBdDsSgG" and RAM_BASE <= a < RAM_BASE + RAM_SIZE:
                data_syms.append((a - RAM_BASE, size, name))
        self.funcs = sorted((a, s, join_names(n)) for a, (s, n) in code.items())
        self.func_starts = [f[0] for f in self.funcs]
        self.globals = data_syms

        mc = bytearray(ROM_SIZE // 4)
        for a, s, name in self.funcs:
            if name.startswith(("__riscv_save", "__riscv_restore")):
                for w in range(a, a + s, 4):
                    mc[w >> 2] = 1
        self.millicode = mc

        # line table: instruction address -> (file, line). Where several rows share an
        # address, the last one describes the instruction there.
        rows = {}
        for L in tool("objdump", "--dwarf=decodedline", path).splitlines():
            m = re.match(r"^(\S+)\s+(\d+|-)\s+(0x[0-9a-fA-F]+|0)(\s|$)", L)
            if not m:
                continue
            f, ln, a = m.group(1), m.group(2), int(m.group(3), 16)
            if ln == "-":
                rows.setdefault(a, None)                 # end of a block of code
            else:
                rows[a] = (f, int(ln))
        self.line_addrs = sorted(rows)
        self.line_rows = [rows[a] for a in self.line_addrs]

    def func_at(self, pc):
        i = bisect.bisect_right(self.func_starts, pc) - 1
        if i >= 0:
            a, s, name = self.funcs[i]
            if a <= pc < a + max(s, 4):
                return name
        return None

    def line_at(self, pc):
        i = bisect.bisect_right(self.line_addrs, pc) - 1
        return self.line_rows[i] if i >= 0 else None

    def global_at(self, o):
        for a, s, name in self.globals:
            if a <= o < a + s:
                return name, a
        return None


# =================================================================== reading the C file
def blank_comments(text):
    """The text with comments, strings and character constants turned into spaces
    (newlines kept, so line numbers stay the same)."""
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i] and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
        else:
            out.append(text[i])
            i += 1
            continue
        out.append(re.sub(r"[^\n]", " ", text[i:j]))
        i = j
    return "".join(out)


def blank_preprocessor(lines):
    """Empty the #define / #ifdef / ... lines (with their '\\' continuations): a macro
    body with braces must not look like a function."""
    out, cont = [], False
    for L in lines:
        if cont or L.lstrip().startswith("#"):
            cont = L.rstrip().endswith("\\")
            out.append("")
        else:
            out.append(L)
    return out


def find_functions(code_lines):
    """[(name, first line, last line)] of every function body in the file."""
    code = "\n".join(code_lines)
    funcs, depth, start, line = [], 0, None, 1
    for i, c in enumerate(code):
        if c == "\n":
            line += 1
        elif c == "{":
            if depth == 0:
                start = None
                j = i - 1
                while j >= 0 and code[j].isspace():
                    j -= 1
                if j >= 0 and code[j] == ")":            # name(...) {  is a function
                    k, d = j, 0
                    while k >= 0:
                        d += {")": 1, "(": -1}.get(code[k], 0)
                        if d == 0:
                            break
                        k -= 1
                    m = re.search(r"([A-Za-z_]\w*)\s*$", code[:k])
                    if m and m.group(1) not in ("if", "for", "while", "switch", "return", "sizeof"):
                        start = (m.group(1), code.count("\n", 0, m.start(1)) + 1)
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0 and start:
                funcs.append((start[0], start[1], line))
                start = None
    return funcs


def find_blocks(lines):
    """[(first line, last line)] of what is inside each 'Add your code here' block."""
    blocks = []
    for i, L in enumerate(lines):
        if "Add your code here" in L and "#" in L:
            for j in range(i + 1, len(lines)):
                if re.match(r"^\s*//\s*#{10,}\s*$", lines[j]):
                    blocks.append((i + 2, j))
                    break
    return blocks


class Source:
    """The C file: its lines, the function each line is in, the 'Step N' comments inside
    functions, and the two 'Add your code here' blocks."""
    def __init__(self, path):
        self.path, self.base = path, os.path.basename(path)
        self.raw = open(path, encoding="utf-8", errors="replace").read()
        self.lines = self.raw.split("\n")
        self.code = blank_preprocessor(blank_comments(self.raw).split("\n"))
        self.functions = find_functions(self.code)
        self.blocks = find_blocks(self.lines)
        self.steps = {}
        for name, a, b in self.functions:
            marks = []
            for ln in range(a, b + 1):
                m = re.search(r"\bStep\s+(\d+)", self.lines[ln - 1])
                if m and not re.search(r"\bStep\s+\d+", self.code[ln - 1]):   # only in comments
                    marks.append((ln, m.group(1)))
            if marks:
                self.steps[name] = marks
        self.first_line = {}                             # part -> its first line, for ordering
        for ln in range(1, len(self.lines) + 1):
            self.first_line.setdefault(self.part(ln), ln)

    def in_block(self, ln):
        return any(a <= ln <= b for a, b in self.blocks)

    def part(self, ln):
        """Which part of the program line ln belongs to, e.g. 'plan(): step 1'."""
        for name, a, b in self.functions:
            if a <= ln <= b:
                if name == "main":                       # main is half boilerplate
                    return "main: added code" if self.in_block(ln) else "main: boilerplate"
                marks = [num for line, num in self.steps.get(name, []) if line <= ln]
                if name in self.steps:
                    return f"{name}(): step {marks[-1]}" if marks else f"{name}(): set-up"
                return f"{name}()"
        return "added code, outside functions" if self.in_block(ln) else "boilerplate, outside functions"

    def text(self, ln, width=64):
        t = self.lines[ln - 1].strip() if 0 < ln <= len(self.lines) else ""
        return t if len(t) <= width else t[:width - 3] + "..."

    def bare_copy(self):
        """The file with both blocks emptied: the boilerplate on its own."""
        return "\n".join(L for k, L in enumerate(self.lines, 1) if not self.in_block(k))


def library_label(name):
    if name in ("_start", "_cstart"):
        return f"start-up code ({name})"
    if name and name.startswith(("__riscv_save", "__riscv_restore")):
        return "library: saves/restores registers"
    return f"library ({name})" if name else "unknown code"


# ====================================================================== data memory
class Site:
    """Where an access came from: a line of the C file, or library / start-up code."""
    def __init__(self, line, part, text):
        self.line, self.part, self.text = line, part, text

    def key(self, src):
        return (0, self.line) if self.line else (1, self.part)


def make_site_finder(elf, src):
    cache = {}
    names = {f[0] for f in src.functions}

    def site(pc):
        if pc not in cache:
            fl = elf.line_at(pc)
            if fl and fl[0] == src.base:
                cache[pc] = Site(fl[1], src.part(fl[1]), src.text(fl[1]))
            else:
                f = elf.func_at(pc)
                label = f"{f} (no line info)" if f in names else library_label(f)
                cache[pc] = Site(None, label, "")
        return cache[pc]
    return site


def data_items(trace, bare_touched, elf, src, site):
    """Group the touched bytes into items: an I/O register, a variable, a block of saved
    registers... and collect which code touches each byte."""
    touched = [a | b for a, b in zip(trace.touched["plain"], trace.touched["encrypted"])]
    per_byte = {}
    for (o, n, kind, s, pc), times in trace.access.items():
        rs2 = elf.prog[pc >> 2][4]
        for b in range(o, o + n):
            d = per_byte.setdefault(b, {"R": set(), "W": set(), "saved": [], "other_write": False})
            d[kind].add(s)
            if kind == "W":
                if n == 4 and rs2 in SAVED_REGS and (b - o) == 0:
                    d["saved"].append(rs2)
                if not (n == 4 and rs2 in SAVED_REGS):
                    d["other_write"] = True

    def names_in(sites):
        """Array names in the code lines that touch a byte: path_planned[i] -> path_planned.
        Names from boilerplate lines come first: they are the variables' own names."""
        found = {}
        for s in sites:
            st = site(s)
            if st.line:
                for m in re.finditer(r"([A-Za-z_]\w*)\s*\[", src.code[st.line - 1]):
                    rank = 1 if src.in_block(st.line) else 0
                    found[m.group(1)] = min(found.get(m.group(1), 9), rank)
        return [n for n, r in sorted(found.items(), key=lambda kv: kv[1])]

    items, cur = [], None
    for o in range(RAM_SIZE):
        if not touched[o]:
            continue
        d = per_byte[o]
        sites = d["R"] | d["W"]
        ids = []
        free = bare_touched is not None and bool(bare_touched[o])
        if o < WORK_LO:
            key = ("io", io_register(o)[0], free)
        elif elf.global_at(o):
            key = ("global", elf.global_at(o)[0], free)
        elif d["W"] and not d["other_write"]:
            # only ever written by whole-word stores of ra/s0..s11: saved registers
            savers = sorted({elf.func_at(s) or "?" for s in d["W"]})
            key = ("saved", ", ".join(savers), free)
        else:
            key = ("data", region(o), free)
            ids = names_in(sites)
        new = (cur is None or key != cur["key"] or o != cur["hi"] + 1
               or (key[0] == "data" and cur["ids"] and ids and not set(ids) & set(cur["ids"])))
        if new:
            cur = {"key": key, "lo": o, "hi": o, "ids": list(ids), "regs": []}
            items.append(cur)
        else:
            cur["hi"] = o
            cur["ids"] += [i for i in ids if i not in cur["ids"]]
        cur["regs"] += [SAVED_REGS[r] for r in d["saved"] if SAVED_REGS[r] not in cur["regs"]]

    order = list(SAVED_REGS.values())
    for it in items:
        kind, what, _ = it["key"]
        rng = range(it["lo"], it["hi"] + 1)
        it["regs"].sort(key=order.index)
        if kind == "io":
            name, base, size = io_register(it["lo"])
            part = "" if (it["lo"], it["hi"]) == (base, base + size - 1) else \
                f" (bytes {it['lo'] - base}..{it['hi'] - base} of {size})"
            it["name"] = name + part
        elif kind == "global":
            it["name"] = what
        elif kind == "saved":
            it["name"] = "saved registers " + reg_list(it["regs"])
            it["saver"] = what
        elif it["ids"]:
            # named after the first array name in the lines that touch it; element numbers
            # when the array's start is known, e.g. path_planned[0..12]
            start = array_start(src, it["ids"][0], it["lo"])
            it["base"], it["elem"] = start if start else (None, 1)
            it["name"] = it["ids"][0]
            if start:
                a, b = (it["lo"] - start[0]) // start[1], (it["hi"] - start[0]) // start[1]
                it["name"] += f"[{a}]" if a == b else f"[{a}..{b}]"
        else:
            it["name"] = f"other {what} data (no array name found)"
        it["region"] = region(it["lo"])
        it["bytes"] = list(rng)
        it["counted"] = [b for b in rng if bare_touched is None or not bare_touched[b]]
        it["free"] = [b for b in rng if bare_touched is not None and bare_touched[b]]
        it["R"] = set().union(*(per_byte[b]["R"] for b in rng))
        it["W"] = set().union(*(per_byte[b]["W"] for b in rng))
        runs = [k for k in ("plain", "encrypted") if any(trace.touched[k][b] for b in rng)]
        it["runs"] = " + ".join(runs)
        it["boilerplate_only"] = kind != "saved" and all(
            site(s).line and not src.in_block(site(s).line) for s in it["R"] | it["W"])
    return items, per_byte, touched


def position(item, b):
    """(number, style) of byte b inside its item: an array element ('[3]') when the
    array's start is known, otherwise the byte's distance from the item's first byte."""
    if item["key"][0] == "io":
        return b - io_register(b)[1], "+"
    if item.get("base") is not None:
        return (b - item["base"]) // item["elem"], "[]"
    return b - item["lo"], "+"


def offset_in(item, b):
    """How a byte is named inside its item: '[3]', '[3] byte 1', '+3', or '' for 1 byte."""
    k, style = position(item, b)
    if style == "[]":
        extra = f" byte {(b - item['base']) % item['elem']}" if item["elem"] > 1 else ""
        return f"[{k}]{extra}"
    return f"+{k}" if len(item["bytes"]) > 1 or item["key"][0] == "io" and k else ""


def ranges_text(item, offsets):
    """Positions inside an item, as '[0..8], [12]' or '+0..+3'."""
    style = position(item, offsets[0])[1]
    ks = sorted({position(item, b)[0] for b in offsets})
    out, i = [], 0
    while i < len(ks):
        j = i
        while j + 1 < len(ks) and ks[j + 1] == ks[j] + 1:
            j += 1
        if style == "[]":
            out.append(f"[{ks[i]}]" if i == j else f"[{ks[i]}..{ks[j]}]")
        else:
            out.append(f"+{ks[i]}" if i == j else f"+{ks[i]}..+{ks[j]}")
        i = j + 1
    return ", ".join(out)


TYPE_SIZE = {"uint8_t": 1, "int8_t": 1, "char": 1, "uint16_t": 2, "int16_t": 2,
             "uint32_t": 4, "int32_t": 4, "int": 4, "unsigned": 4}


def array_start(src, name, lowest):
    """(offset of element 0, element size) of array `name`, or None if it can't be told.
    Two cases are known: an array at a fixed address, such as
        uint16_t *dist = (uint16_t *) 0x02000020;
    and path_planned, whose element 0 the boilerplate's output loop always reads."""
    code = "\n".join(src.code)
    m = re.search(rf"\b{re.escape(name)}\s*=\s*\(\s*(?:volatile\s+)?(\w+)\s*\*\s*\)\s*(0x[0-9a-fA-F]+)", code)
    if m and m.group(1) in TYPE_SIZE and RAM_BASE <= int(m.group(2), 16) < RAM_BASE + RAM_SIZE:
        return int(m.group(2), 16) - RAM_BASE, TYPE_SIZE[m.group(1)]
    if name == "path_planned":
        return lowest, 1
    return None


def short_name(item):
    """The item's name without its index range: path_planned[0..12] -> path_planned."""
    return item["ids"][0] if item["key"][0] == "data" and item.get("ids") else item["name"]


def reg_list(regs):
    """['ra', 's0', 's1', ..., 's9'] -> 'ra, s0..s9'."""
    out, i = [], 0
    while i < len(regs):
        j = i
        while (j + 1 < len(regs) and regs[j][0] == regs[j + 1][0] == "s"
               and int(regs[j + 1][1:]) == int(regs[j][1:]) + 1):
            j += 1
        out.append(regs[i] if j == i else f"{regs[i]}, {regs[j]}" if j == i + 1 else f"{regs[i]}..{regs[j]}")
        i = j + 1
    return ", ".join(out)


def parts_text(sites, site, src):
    """'plan(): set-up, step 1; main: boilerplate' for a set of access sites."""
    parts = sorted({site(s).part for s in sites},
                   key=lambda p: (0, src.first_line[p]) if p in src.first_line else (1, p))
    groups = []
    for p in parts:
        head, _, tail = p.partition(": ")
        if groups and tail and groups[-1][0] == head:
            groups[-1][1].append(tail)
        else:
            groups.append((head, [tail] if tail else []))
    return "; ".join(h + (": " + ", ".join(t) if t else "") for h, t in groups)


# ================================================================ instruction memory
def code_parts(elf, src, executed):
    """Bytes of instruction memory per part of the program and per C line."""
    part_bytes, part_run, line_bytes, line_run = (defaultdict(int) for _ in range(4))
    for a in range(0, elf.size, 4):
        fl = elf.line_at(a)
        if fl and fl[0] == src.base:
            part = src.part(fl[1])
            line_bytes[fl[1]] += 4
            line_run[fl[1]] += 4 * (a in executed)
        else:
            f = elf.func_at(a)
            part = library_label(f) if f else "constants or padding"
        part_bytes[part] += 4
        part_run[part] += 4 * (a in executed)
    return part_bytes, part_run, line_bytes, line_run


# ========================================================================= the report
def table(rows, aligns):
    """Columns padded to line up; aligns is a string of 'l'/'r' per column."""
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(aligns))]
    out = []
    for r in rows:
        cells = [str(c).rjust(w) if al == "r" else str(c).ljust(w)
                 for c, w, al in zip(r, widths, aligns)]
        out.append("  ".join(cells).rstrip())
    return out


def write_report(report_path, src, elf, trace, items, per_byte, touched, bare, failures, tests, site, n_runs):
    W = 92
    rule = "=" * W
    out = []
    add = out.append
    n_touched = sum(touched)
    # bytes not touched by the bare boilerplate (with the same toolchain)
    data_used = (sum(len(it["counted"]) for it in items) if bare is not None
                 else n_touched - BASELINE)
    counted = [it for it in items if it["counted"]]
    free = [it for it in items if not it["counted"]]
    n_plain = sum(t[0] == "plain" for t in tests)

    add(f"MEMORY REPORT: {src.base}")
    add(f"made by memory_report.py on {time.strftime('%Y-%m-%d %H:%M')}")
    add("")
    add("How this was measured")
    add(f"  {src.base} was built with the generatehex.sh flags (rv32i, -Os, -flto;")
    add(f"  {ROM_SIZE:,} bytes of instruction memory, {RAM_SIZE} bytes of data memory with the stack in")
    add(f"  the top {STACK_SIZE}). So was a bare copy with both editable blocks emptied.")
    add(f"  Both ran {n_plain:,} plain moves (every start and goal, including start = goal) and")
    add(f"  {n_runs - n_plain} encrypted moves. Every data-memory byte they read or wrote was recorded,")
    add("  with the instruction that did it, and the debug info traced each instruction back to")
    add(f"  its line in {src.base}.")
    add("")
    if failures:
        add(f"  FAILED RUNS: {len(failures)} of {n_runs:,} (listed at the end).")
        add("  The memory numbers below still describe what was touched.")
    else:
        add(f"  Outputs checked: all {n_runs:,} runs were correct.")
    add("")
    add("How to read it")
    add("  included  part of data memory used: the bare boilerplate never touches this byte")
    add("  excluded  not part of it: the bare boilerplate touches this byte too")
    add("  [k]       element k of an array")
    add("  +k        byte k of an item, counted from its first byte")
    add("")

    # ------------------------------------------------------------------ summary
    add(rule)
    add("SUMMARY")
    add(rule)
    add(f"Data memory used: {data_used} bytes")
    if bare is None:
        add(f"  (bytes touched over all runs minus {BASELINE}: the bare boilerplate failed to build)")
    add("")

    def item_rows(group):
        rows = [("bytes", "item", "where", "used by")]
        for it in sorted(group, key=lambda it: (-len(it["bytes"]), it["lo"])):
            where = f"{it['region']} " + (addr(it["lo"]) if it["lo"] == it["hi"]
                                         else f"{addr(it['lo'])}..{addr(it['hi'])}")
            mark = " *" if it["boilerplate_only"] and it["counted"] else ""
            used = (f"saved at the start of {it['saver']}" if it["key"][0] == "saved"
                    else parts_text(it["R"] | it["W"], site, src))
            rows.append((len(it["bytes"]), it["name"] + mark, where, used))
        return rows

    if counted:
        add("  Included")
        out.extend("    " + r for r in table(item_rows(counted), "rlll"))
        if any(it["boilerplate_only"] for it in counted):
            add("    * touched only by boilerplate code that the bare boilerplate never runs")
            add("      (the output loop writes NODE_POINT only when idx > 0)")
        add("")
    if free:
        add("  Excluded (the bare boilerplate touches these too)")
        out.extend("    " + r for r in table(item_rows(free), "rlll"))
        add("")

    part_bytes, part_run, line_bytes, line_run = code_parts(elf, src, trace.executed)
    used = elf.size
    add(f"Instruction memory used: {used:,} of {ROM_SIZE:,} bytes ({100 * used / ROM_SIZE:.0f}%), "
        f"{ROM_SIZE - used:,} free (not scored, but it must fit)")
    rows = [("bytes", "part")]
    for p, b in sorted(part_bytes.items(), key=lambda kv: -kv[1]):
        rows.append((b, p))
    out.extend("    " + r for r in table(rows, "rl"))
    add("")
    depth = RAM_BASE + RAM_SIZE - trace.min_sp
    add(f"Stack used: {depth} of {STACK_SIZE} bytes (at its deepest)")
    add("")

    # ------------------------------------------------------------ data in detail
    add(rule)
    add("1. DATA MEMORY IN DETAIL")
    add(rule)
    add("1a. Every item, with the code lines that read and write it")
    add("")

    def lines_block(sites, title):
        if not sites:
            return
        add(f"    {title}")
        seen, rows = set(), []
        for s in sorted(sites, key=lambda s: site(s).key(src)):
            st = site(s)
            k = st.line or st.part
            if k in seen:
                continue
            seen.add(k)
            if st.line:
                rows.append((st.part, f"line {st.line}", st.text))
            else:
                rows.append((st.part, "", ""))
        out.extend("      " + r for r in table(rows, "lrl"))

    for group, label in ((counted, "included"), (free, "excluded")):
        for it in sorted(group, key=lambda it: it["lo"]):
            where = addr(it["lo"]) if it["lo"] == it["hi"] else f"{addr(it['lo'])}..{addr(it['hi'])}"
            add(f"  {it['name']}  |  {len(it['bytes'])} byte{'s' * (len(it['bytes']) > 1)}  |  "
                f"{it['region']} {where}  |  {label}  |  {it['runs']} runs")
            if it["key"][0] == "saved":
                add(f"    saved on the stack when {it['saver']} starts, restored before it returns")
                if it["counted"]:
                    add(f"    not saved by the bare boilerplate's {it['saver']}")
            elif len(it.get("ids", [])) > 1:
                add(f"    names in the code: {', '.join(it['ids'])}")
            lines_block(it["W"], "written by")
            lines_block(it["R"], "read by")
            add("")

    add("1b. Byte by byte")
    add("")
    by_byte = {}
    for it in items:
        for b in it["bytes"]:
            by_byte[b] = it

    def line_nums(sites):
        nums = sorted({site(s).line for s in sites if site(s).line})
        other = sorted({site(s).part for s in sites if not site(s).line})
        return ", ".join([str(n) for n in nums] + other) or "-"

    rows = [("address", "item", "", "", "runs", "written by lines", "read by lines")]
    for b in range(RAM_SIZE):
        if touched[b]:
            it = by_byte[b]
            rows.append((addr(b), short_name(it), offset_in(it, b),
                         "included" if b in it["counted"] else "excluded",
                         " + ".join(k for k in ("plain", "encrypted") if trace.touched[k][b]),
                         line_nums(per_byte[b]["W"]), line_nums(per_byte[b]["R"])))
    out.extend("  " + r for r in table(rows, "llllll" + "l"))
    add("")

    add("1c. By code line: which bytes each line reads and writes")
    add("")
    per_site = defaultdict(lambda: {"R": set(), "W": set()})
    for (o, n, kind, s, pc), times in trace.access.items():
        st = site(s)
        k = (0, st.line) if st.line else (1, st.part)
        for b in range(o, o + n):
            per_site[k][kind].add(b)
    for k in sorted(per_site):
        if k[0] == 0:
            ln = k[1]
            add(f"  line {ln}  ({src.part(ln)})  {src.text(ln, 70)}")
        else:
            add(f"  {k[1]}")
        for kind, verb in (("W", "writes"), ("R", "reads ")):
            bs = per_site[k][kind]
            if not bs:
                continue
            grouped = defaultdict(list)
            for b in bs:
                grouped[id(by_byte[b])].append(b)
            pieces = []
            for g in sorted(grouped.values(), key=min):
                it = by_byte[g[0]]
                if len(it["bytes"]) == 1 or (len(g) == len(it["bytes"]) and it["key"][0] != "data"):
                    pieces.append(it["name"])
                elif it.get("base") is not None:
                    pieces.append(short_name(it) + ranges_text(it, g))       # path_planned[0..8]
                else:
                    pieces.append(f"{short_name(it)} {ranges_text(it, g)}")  # ENCRYPTED_HI +0..+1
            add(f"      {verb} {'; '.join(pieces)}")
    add("")

    # ----------------------------------------------------- instruction memory
    add(rule)
    add("2. INSTRUCTION MEMORY IN DETAIL")
    add(rule)
    add(f"  {used:,} bytes are loaded into instruction memory ('size' reports text {elf.sizes['text']:,}, "
        f"data {elf.sizes['data']:,}).")
    add(f"  {4 * len(trace.executed):,} of them ran at least once in these tests.")
    add("")
    add("2a. By part of the program")
    add("  The compiler mixes instructions from neighbouring lines, and pastes plan() and decrypt()")
    add("  into main, so the debug info is the only way to split the bytes. Treat the split as")
    add("  approximate; the total is exact.")
    add("")
    rows = [("bytes", "ran", "part")]
    for p in sorted(part_bytes, key=lambda p: (0, src.first_line[p]) if p in src.first_line else (1, p)):
        rows.append((part_bytes[p], part_run[p], p))
    rows.append((sum(part_bytes.values()), sum(part_run.values()), "total"))
    out.extend("    " + r for r in table(rows, "rrl"))
    add("")
    add("2b. By function (from the symbol table)")
    add("")
    symbol_names = {f[2] for f in elf.funcs}
    pasted = [name for name, a, b in src.functions
              if name not in symbol_names and any(a <= ln <= b for ln in line_bytes)]
    rows = [("address", "bytes", "ran", "function", "what it is")]
    for a, s, name in elf.funcs:
        ran = 4 * sum((w in trace.executed) for w in range(a, a + s, 4))
        if name == "main" and pasted:
            what = f"{src.base}; " + ", ".join(f"{p}()" for p in pasted) + " inlined into it"
        elif name in {f[0] for f in src.functions}:
            what = src.base
        else:
            what = library_label(name)
        rows.append((f"{a:#06x}", s, ran, name, what))
    out.extend("    " + r for r in table(rows, "lrrll"))
    add("")
    add(f"2c. Instruction bytes per line of {src.base}")
    add("")
    last_part = None
    for ln in sorted(line_bytes):
        p = src.part(ln)
        if p != last_part:
            add(f"  {p}")
            last_part = p
        never = line_bytes[ln] - line_run[ln]
        note = f"   ({never} bytes never ran)" if never else ""
        add(f"    line {ln:4d}  {line_bytes[ln]:4d} bytes  {src.text(ln, 60)}{note}")
    add("")
    add("2d. Code that never ran in these tests")
    add("")
    rows = [("bytes", "where")]
    for a, s, name in elf.funcs:
        never = 4 * sum((w not in trace.executed) for w in range(a, a + s, 4))
        if never:
            rows.append((never, f"{name} ({library_label(name) if name not in {f[0] for f in src.functions} else src.base})"))
    if len(rows) > 1:
        out.extend("    " + r for r in table(rows, "rl"))
    else:
        add("    none")
    add("")

    if failures:
        add(rule)
        add(f"FAILED RUNS ({len(failures)})")
        add(rule)
        for test, problem in failures[:100]:
            add(f"  {describe_test(test)}: {problem}")
        if len(failures) > 100:
            add(f"  ... and {len(failures) - 100} more")
        add("")

    with open(report_path, "w") as f:
        f.write("\n".join(out) + "\n")
    return data_used, counted, used


# ============================================================================== main
def main():
    global PREFIX
    ap = argparse.ArgumentParser(description="Measure how much memory Path_Planner_Dec.c uses, "
                                             "and which part of the code uses it.")
    ap.add_argument("source", nargs="?", default="Path_Planner_Dec.c", help="the C file to measure")
    ap.add_argument("-o", "--output", default="memory_report.txt", help="where to write the report")
    ap.add_argument("--enc", type=int, default=ENCRYPTED_TESTS, help="how many encrypted moves to run")
    ap.add_argument("--prefix", default=PREFIX, help="toolchain prefix, e.g. riscv32-unknown-elf-")
    args = ap.parse_args()
    PREFIX = args.prefix

    if not os.path.isfile(args.source):
        sys.exit(f"can't find {args.source}")
    src = Source(args.source)
    if len(src.blocks) != 2:
        print(f"warning: expected 2 editable blocks, found {len(src.blocks)}")
    tests = make_tests(args.enc, read_key(src.raw))

    with tempfile.TemporaryDirectory() as tmp:
        print(f"building {src.base} ...")
        try:
            elf = Elf(build(args.source, tmp, "program"), tmp)
        except RuntimeError as e:
            sys.exit(str(e))
        print(f"running {len(tests):,} moves ...")
        trace = Trace(elf.millicode)
        failures = run_all(elf.prog, tests, trace, checked=True)

        print("building and running the bare boilerplate ...")
        bare = None
        try:
            bare_path = os.path.join(tmp, "bare_" + src.base)
            with open(bare_path, "w") as f:
                f.write(src.bare_copy())
            belf = Elf(build(bare_path, tmp, "bare"), tmp)
            btrace = Trace(belf.millicode)
            run_all(belf.prog, tests, btrace, checked=False)
            bare = [a | b for a, b in zip(btrace.touched["plain"], btrace.touched["encrypted"])]
        except RuntimeError as e:
            print("  could not build the bare boilerplate:", str(e).splitlines()[0])

        site = make_site_finder(elf, src)
        items, per_byte, touched = data_items(trace, bare, elf, src, site)
        data_used, counted, used = write_report(args.output, src, elf, trace, items, per_byte, touched,
                                            bare, failures, tests, site, len(tests))

    print()
    print(f"{src.base}")
    print(f"  data memory used: {data_used} bytes")
    print(f"  instruction memory used: {used:,} of {ROM_SIZE:,} bytes")
    print(f"  stack used: {RAM_BASE + RAM_SIZE - trace.min_sp} of {STACK_SIZE} bytes")
    print("  outputs: " + (f"{len(failures)} of {len(tests):,} runs FAILED" if failures
                            else f"all {len(tests):,} runs correct"))
    print(f"report: {args.output}")


if __name__ == "__main__":
    main()