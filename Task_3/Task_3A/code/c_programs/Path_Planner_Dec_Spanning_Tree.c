/*
* Logic Quest (LQ): Task 3A Path Planner with Decryption
*
* Computes the shortest path on the Logic Quest arena (nodes N1..N36), with the
* line weights of Figure 1 on the Task 3A page: straight line 5, ring arcs
* 7 / 11 / 15 / 19 (inner ring to outermost ring), wavy line N1-N36 100.
*
* Inputs : current_node, next_node, is_encrypted
*   current_node     : where the bot is, 1..36. The path starts here.
*                      At the first location the bot is in the start box, N35.
*   is_encrypted = 0 : next_node is a node number.
*                      Path: current_node -> next_node.
*   is_encrypted = 1 : next_node is the 8-byte encrypted code, encrypted with
*                      PRESENT-80.
*                      Path: current_node -> the drop node in the block.
*
* Decrypted code (8 bytes, byte 0 first):
*   byte 0     : done flag (1 = last block: no pick-up after this drop)
*   byte 1..5  : message, 5 ASCII characters (0x00 = no character)
*   byte 6     : next pick-up node 1..36 (not used when the done flag is 1)
*   byte 7     : drop node 1..36 for this block
*   e.g. message "HELLO", drop at N26, then pick up at N12
*        -> 00 48 45 4C 4C 4F 0C 1A = 0048454C4C4F0C1A
*
* Outputs:
*   is_encrypted = 0 : the path from current_node to next_node.
*   is_encrypted = 1 : the message (message[]) and the path from current_node
*                      to the drop node. When the done flag is 0, the inputs
*                      for the next run are written too:
*                          IS_ENCRYPTED = 0
*                          CURRENT_NODE = the drop node
*                          NEXT_NODE    = the next pick-up node
*                      When the done flag is 1, the inputs are left as they are.
*
* Output (PC), read by test.sh line by line:
*   is_encrypted = 0     is_encrypted = 1, done = 0     is_encrypted = 1, done = 1
*   35                   Message : HELLO                Message : BYE
*   ...                  7                              7
*   7                    ...                            ...
*                        26                             26
*                        Next current_node : 26         Done
*                        Next next_node : 12
*   The path is one node per line, first node first. The message line shows
*   the non-zero message bytes as characters. The code at the end of main
*   prints all of this from message[], path_planned[], idx and the inputs
*   written for the next run.
*
* Debug prints: start every debug line with "dbg:" (see Functions Usage
*   below). test.sh and the evaluator skip the lines that start with "dbg:".
*   Any other extra line counts as part of your output and makes it wrong.
*
* PRESENT-80 (the cipher used for the encrypted codes):
*   block 64 bits, key 80 bits = A1 B2 C3 D4 E5 F6 07 18 29 3A (PRESENT_KEY_* below),
*   31 rounds. See the Task 3A page for the full description of the encryption;
*   your program has to do the reverse.
*
* Data memory ranges (used on the RISC-V CPU, Task 3B):
*   0x02000000 .. 0x0200000F : inputs
*   0x02000010 .. 0x0200001F : outputs (0x0200001C = CPU_DONE)
*   0x02000020 and up        : working memory, stack at the top
*
* Inputs  : ENCRYPTED_HI (0x02000000)  encrypted block, bytes 0..3 (first 8 hex digits)
*           ENCRYPTED_LO (0x02000004)  encrypted block, bytes 4..7 (last 8 hex digits)
*           IS_ENCRYPTED (0x02000008)  0 or 1                            } written for
*           NEXT_NODE    (0x0200000C)  next node, when IS_ENCRYPTED = 0   } the next run
*           CURRENT_NODE (0x0200000D)  current node (where the bot is)    } when done = 0
* Outputs : MESSAGE_0..4 (0x02000010 .. 0x02000014)  message, block bytes 1..5
*           NODE_POINT   (0x02000018)  every node of the path, written in order
*           CPU_DONE     (0x0200001C)  = 1 when finished
*
* Make sure you don't change anything outside the "Add your code here" sections.
*/

#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include <limits.h>

// PRESENT-80 key: A1 B2 C3 D4 E5 F6 07 18 29 3A
#define PRESENT_KEY_HI  0xA1B2C3D4   // key bits 79..48
#define PRESENT_KEY_MID 0xE5F60718   // key bits 47..16
#define PRESENT_KEY_LO  0x293A       // key bits 15..0

#ifdef __linux__ // for host pc

    #include <stdio.h>

    void _put_byte(char c) { putchar(c); }

    void _put_str(char *str) {
        while (*str) {
            _put_byte(*str++);
        }
    }

    void print_output(uint8_t num) {
        if (num == 0) {
            putchar('0'); // if the number is 0, directly print '0'
            _put_byte('\n');
            return;
        }

        // convert the integer to a string
        char buffer[20];
        uint8_t index = 0;

        while (num > 0) {
            buffer[index++] = '0' + num % 10; // convert the last digit to its character representation
            num /= 10;                        // move to the next digit
        }
        // print the characters in reverse order (from right to left)
        while (index > 0) { putchar(buffer[--index]); }
        _put_byte('\n');
    }

    void _put_value(uint8_t val) { print_output(val); }

    // print a 32-bit value as 8 hex digits and a newline (e.g. the decrypted block)
    void _put_hex(uint32_t val) { printf("%08X\n", (unsigned int)val); }

    // read 16 hex digits into two 32-bit words, returns 0 if the text is not 16 hex digits
    int read_block(const char *hex, uint32_t *hi, uint32_t *lo) {
        uint32_t word[2] = { 0, 0 };
        if (hex[0] == '0' && (hex[1] == 'x' || hex[1] == 'X')) hex += 2;
        for (int n = 0; n < 16; n++) {
            char c = hex[n];
            uint32_t d;
            if      (c >= '0' && c <= '9') d = c - '0';
            else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
            else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
            else return 0;
            word[n >> 3] = (word[n >> 3] << 4) | d;
        }
        if (hex[16] != '\0') return 0;
        *hi = word[0];
        *lo = word[1];
        return 1;
    }

    /*
     * On the PC there is no data memory at 0x02000000, so MEM32(address) is a
     * normal array (one entry per 32-bit word). On the CPU it is the real
     * data memory. Either way, MEM32(0x02000020) reads the same place.
     */
    static uint32_t pc_data_mem[128];
    #define MEM32(addr)  (pc_data_mem[((addr) - 0x02000000u) >> 2])

#else  // for the test device

    void _put_byte(char c) { }
    void _put_value(uint8_t val) { }
    void _put_hex(uint32_t val) { }
    void _put_str(char *str) { }

    #define MEM32(addr)  (*(volatile uint32_t *)(addr))

#endif

/*
Functions Usage

To print while debugging, use the functions below, not printf().
On the PC they print. On the CPU they are empty, so they cost nothing there
and the same file still builds with generatehex.sh.

for a character: _put_byte('A');                        (putchar() on the PC)
for newline:     _put_byte('\n');
for string:      _put_str("your string here");
for number:      _put_value(your_number_here);           0 to 255, then a newline
for 32 bits:     _put_hex(your_32_bit_value_here);       8 hex digits, then a newline

Start every debug line with "dbg:" and end it with a newline (_put_value
and _put_hex end the line for you). test.sh and the evaluator skip the
lines that start with "dbg:", so these prints can stay in the file you
submit. Any other line you print counts as part of your output (see
"Output (PC)" at the top) and makes it wrong.

Examples:
        _put_str("dbg: start_point = ");     _put_value(start_point);
        _put_str("dbg: end_point = ");       _put_value(end_point);
        _put_str("dbg: ENCRYPTED_HI = ");    _put_hex(ENCRYPTED_HI);    // encrypted block, bytes 0..3
        _put_str("dbg: ENCRYPTED_LO = ");    _put_hex(ENCRYPTED_LO);    // encrypted block, bytes 4..7
        _put_str("dbg: first character = "); _put_byte(message[0]); _put_byte('\n');
        _put_str("dbg: Hello World!\n");

*/

// Custom Functions

// ############# Add your code here #############

/* Data memory: every byte read or written counts, the stack included. Besides the inputs
   and outputs, this code touches only path_planned[0..12] (the longest path has 13 nodes):
   - no arrays: the arena and the S-boxes are numbers in the code, so they sit in
     instruction memory, which doesn't count;
   - no calls: decrypt() and plan() are called once, so they are pasted into main(), and
     the helpers are macros (a call would save registers on the stack);
   - main() can use 15 registers without saving them and never needs more at once,
     so no register is ever saved on the stack. */

/* A 64-bit block is two words: hi = bits 63..32, lo = bits 31..0. The 80-bit key
   register is three, split like PRESENT_KEY_*: key_hi = bits 79..48, key_mid = 47..16,
   key_lo = 15..0. Round key K(i) is bits 79..16, so it is (key_hi, key_mid). */

/* The S-box (Table 8) and its inverse as 64-bit numbers: hex digit x (from the right,
   starting at 0) is entry x.
       x          F E D C B A 9 8 7 6 5 4 3 2 1 0
       S[x]       2 1 7 4 8 F E 3 D A 0 9 B 6 5 C
       S^-1[x]    A 9 7 0 3 6 4 B D 2 1 C 8 F E 5      */
#define SBOX_HI      0x21748FE3u
#define SBOX_LO      0xDA09B65Cu
#define SBOX_INV_HI  0xA970364Bu
#define SBOX_INV_LO  0xD21C8FE5u

/* hex digit x (0..15) of the 64-bit number hi:lo */
#define HEX_DIGIT(hi, lo, x)  (((((x) & 8u) ? (hi) : (lo)) >> (((x) & 7u) << 2)) & 0xFu)
#define SBOX(x)               HEX_DIGIT(SBOX_HI, SBOX_LO, x)
#define SBOX_INV(x)           HEX_DIGIT(SBOX_INV_HI, SBOX_INV_LO, x)

#define BIT(w, k)  (((w) >> (k)) & 1u)

/* w with its hex digit at bit k (k = 0, 4, ..., 28) set to d:
   XOR with (old digit ^ d) flips only the bits that differ */
#define SET_DIGIT(w, k, d)  ((w) ^ (((((w) >> (k)) & 0xFu) ^ (d)) << (k)))

typedef struct { uint32_t hi, lo; } Block;      /* a 64-bit value as two words */

static Block decrypt(uint32_t c_hi, uint32_t c_lo) {
    uint32_t key_hi = PRESENT_KEY_HI, key_mid = PRESENT_KEY_MID;
    uint16_t key_lo = PRESENT_KEY_LO;    /* 16 bits: a store keeps only bits 15..0 */
    uint32_t s_hi, s_lo, o_hi, o_lo, round, i, digit, new_hi;
    Block d;

    /* 1. Key schedule from K1 (the key) to K32. Each step: rotate left by 61 (= right
          by 19), S-box on the top hex digit (bits 79..76), XOR the step number into bits 19..15. */
    for (round = 1; round <= 31; round++) {
        new_hi  = (key_hi >> 19) | ((uint32_t) key_lo << 13) | (key_mid << 29);  /* bits 79..48 */
        key_lo  = key_mid >> 3;                                                   /* bits 15..0  */
        key_mid = (key_mid >> 19) | (key_hi << 13);                               /* bits 47..16 */
        key_hi  = SET_DIGIT(new_hi, 28, SBOX(new_hi >> 28));
        key_mid ^= round >> 1;               /* step bits 4..1 go to register bits 19..16 */
        key_lo  ^= (round & 1u) << 15;       /* step bit 0 goes to register bit 15        */
    }

    /* 2. Undo encryption's last step, the XOR with K32 */
    s_hi = c_hi ^ key_hi;
    s_lo = c_lo ^ key_mid;

    /* 3. Undo rounds 31 down to 1. A round is XOR with K(round), S-box on all 16 hex
          digits, then the bit permutation: undo them in the opposite order. */
    for (round = 31; round >= 1; round--) {
        /* Undo the permutation and the S-box, one hex digit at a time. Bit b of digit i
           was moved to bit 16 b + i, so digit i comes back from bits i, 16 + i, 32 + i
           and 48 + i, then goes through S^-1. Digits 15..0 are shifted in at the bottom
           of o_hi:o_lo, so digit 15 ends up on top. */
        o_hi = 0;
        o_lo = 0;
        i = 16;
        do {
            i--;                                      /* digit i: 15, 14, ..., 0 */
            digit = BIT(s_lo, i) | (BIT(s_lo, i + 16) << 1) | (BIT(s_hi, i) << 2) | (BIT(s_hi, i + 16) << 3);
            o_hi = (o_hi << 4) | (o_lo >> 28);
            o_lo = (o_lo << 4) | SBOX_INV(digit);
        } while (i != 0);

        /* Key register back from K(round + 1) to K(round): undo the XOR, S-box, rotation */
        key_mid ^= round >> 1;
        key_lo  ^= (round & 1u) << 15;
        key_hi   = SET_DIGIT(key_hi, 28, SBOX_INV(key_hi >> 28));
        new_hi   = (key_hi << 19) | (key_mid >> 13);                       /* rotate left by 19 */
        key_mid  = (key_mid << 19) | ((uint32_t) key_lo << 3) | (key_hi >> 29);
        key_lo   = key_hi >> 13;
        key_hi   = new_hi;

        /* Undo the XOR with K(round) */
        s_hi = o_hi ^ key_hi;
        s_lo = o_lo ^ key_mid;
    }

    d.hi = s_hi;
    d.lo = s_lo;
    return d;
}

/* =========================================================================
 * The arena has 36 nodes and 37 lines, so two loops. Leaving out one line of
 * each, N1-N4 and N31-N35, makes it a tree: one path between any two nodes.
 * Hung from N8, node n has a parent P(n), the next node towards N8, and a
 * depth D(n), its distance from N8 along the tree.
 *
 * Tree path u -> v: climb from both ends, always moving the deeper one, until
 * they meet. It runs from u up to the meeting point and down to v, and its
 * length is D(u) + D(v) - 2 x D(meeting point).
 *
 * No shortest path needs both left-out lines (checked for all 1,296 start/goal
 * pairs), so it is the shortest of these 5 routes:
 *     route 0:  start -> goal along the tree
 *     route 1:  start -> N1,   line N1-N4,    N4  -> goal
 *     route 2:  start -> N4,   line N4-N1,    N1  -> goal
 *     route 3:  start -> N31,  line N31-N35,  N35 -> goal
 *     route 4:  start -> N35,  line N35-N31,  N31 -> goal
 * Every route's length has D(start) + D(goal) once, so routes are compared by
 *     score = 512 + line part - 2 x (depths of its meeting points)
 * Line part: 0 for route 0, D(N1) + D(N4) + 15 = 84 for routes 1-2, and
 * D(N31) + D(N35) + 19 = 158 for routes 3-4. The 512 keeps scores positive
 * (a score loses at most 2 x 116).
 *
 * Parent and depth of every node (from Figure 1):
 *     node  parent  depth      node  parent  depth      node  parent  depth
 *     N1    N5         16      N13   N14        43      N25   N23        56
 *     N2    N4         58      N14   N15        38      N26   N29        44
 *     N3    N6         36      N15   N7         33      N27   N20        22
 *     N4    N14        53      N16   N23        56      N28   N32        53
 *     N5    N8         11      N17   N16        61      N29   N27        33
 *     N6    N1         31      N18   N19        17      N30   N13        62
 *     N7    N5         22      N19   N11        12      N31   N28        58
 *     N8    -           0      N20   N8         11      N32   N29        38
 *     N9    N11        12      N21   N20        16      N33   N30        67
 *     N10   N7         27      N22   N25        61      N34   N31        63
 *     N11   N8          5      N23   N26        49      N35   N30        81
 *     N12   N9         17      N24   N27        27      N36   N1        116
 * ========================================================================= */

/* A record packs node (bits 0..5), parent (bits 6..11) and depth (bits 12 and up)
   into one 32-bit number, so one register holds all three */
#define RECORD(node, parent, depth)  ((node) | ((parent) << 6) | ((depth) << 12))
#define NODE_OF(rec)                 ((rec) & 63u)
#define PARENT_OF(rec)               (((rec) >> 6) & 63u)
#define DEPTH_OF(rec)                ((rec) >> 12)

/* PAIR(parent of 2k, depth of 2k, parent of 2k+1, depth of 2k+1) sets parent_ and depth_
   for n, one of the two. odd_ is 0 (even n) or all ones (odd n), so a ^ (odd_ & (a ^ b))
   picks a or b without a branch. */
#define PAIR(p_even, d_even, p_odd, d_odd)                                         \
    { parent_ = (p_even) ^ (odd_ & ((p_even) ^ (p_odd)));                         \
      depth_  = (d_even) ^ (odd_ & ((d_even) ^ (d_odd))); }

/* rec = RECORD(n, P(n), D(n)) for n = 1..36, with no table in memory: tests on the bits
   of n lead to the PAIR holding n. N0 and N37 don't exist, so their halves repeat their
   partner's numbers; N8, the root, has parent 0. */
#define LOOKUP(n, rec)                                                              \
    do {                                                                            \
        uint32_t odd_ = 0u - ((n) & 1u);                    /* all ones if odd */   \
        uint32_t parent_, depth_;                                                   \
        if ((n) & 32u) {                                    /* N32 .. N36 */        \
            if ((n) & 4u)       PAIR( 1, 116,  1, 116)      /* N36 */               \
            else if ((n) & 2u)  PAIR(31,  63, 30,  81)      /* N34, N35 */          \
            else                PAIR(29,  38, 30,  67)      /* N32, N33 */          \
        } else if ((n) & 16u) {                             /* N16 .. N31 */        \
            if ((n) & 8u) {                                 /* N24 .. N31 */        \
                if ((n) & 4u) {                             /* N28 .. N31 */        \
                    if ((n) & 2u) PAIR(13,  62, 28,  58)    /* N30, N31 */          \
                    else          PAIR(32,  53, 27,  33)    /* N28, N29 */          \
                } else {                                    /* N24 .. N27 */        \
                    if ((n) & 2u) PAIR(29,  44, 20,  22)    /* N26, N27 */          \
                    else          PAIR(27,  27, 23,  56)    /* N24, N25 */          \
                }                                                                   \
            } else {                                        /* N16 .. N23 */        \
                if ((n) & 4u) {                             /* N20 .. N23 */        \
                    if ((n) & 2u) PAIR(25,  61, 26,  49)    /* N22, N23 */          \
                    else          PAIR( 8,  11, 20,  16)    /* N20, N21 */          \
                } else {                                    /* N16 .. N19 */        \
                    if ((n) & 2u) PAIR(19,  17, 11,  12)    /* N18, N19 */          \
                    else          PAIR(23,  56, 16,  61)    /* N16, N17 */          \
                }                                                                   \
            }                                                                       \
        } else {                                            /* N1 .. N15 */         \
            if ((n) & 8u) {                                 /* N8 .. N15 */         \
                if ((n) & 4u) {                             /* N12 .. N15 */        \
                    if ((n) & 2u) PAIR(15,  38,  7,  33)    /* N14, N15 */          \
                    else          PAIR( 9,  17, 14,  43)    /* N12, N13 */          \
                } else {                                    /* N8 .. N11 */         \
                    if ((n) & 2u) PAIR( 7,  27,  8,   5)    /* N10, N11 */          \
                    else          PAIR( 0,   0, 11,  12)    /* N8, N9 */            \
                }                                                                   \
            } else {                                        /* N1 .. N7 */          \
                if ((n) & 4u) {                             /* N4 .. N7 */          \
                    if ((n) & 2u) PAIR( 1,  31,  5,  22)    /* N6, N7 */            \
                    else          PAIR(14,  53,  8,  11)    /* N4, N5 */            \
                } else {                                    /* N1 .. N3 */          \
                    if ((n) & 2u) PAIR( 4,  58,  6,  36)    /* N2, N3 */            \
                    else          PAIR( 5,  16,  5,  16)    /* N1 */                \
                }                                                                   \
            }                                                                       \
        }                                                                           \
        (rec) = RECORD((n), parent_, depth_);                                       \
    } while (0)

/* A piece end not looked up yet. Its parent field is the node itself, so its first move
   "up" looks it up. Its depth, 0 - node (a cheap huge number), beats any real depth, so
   both ends make that move first. Its node field (62 or 63: no real node, and different
   for the two ends) stops the ends "meeting" too early. */
#define NOT_LOOKED_UP(node, tag)  (((0u - (node)) << 12) | ((node) << 6) | (tag))
#define IS_LOOKED_UP(rec)         (((rec) >> 19) == 0)    /* real depths are below 128 */

/* ends of the left-out lines, e = 0..3: N1 = 1, N4 = 1 + 3, N31 = 1 + 30, N35 = 1 + 3 + 30 + 1.
   A sum, not a chain of ?:, so the compiler can't turn it into a table. */
#define LINE_END(e)   (1u + (((e) & 1u) ? 3u : 0u) + (((e) & 2u) ? 30u : 0u) + ((e) == 3u ? 1u : 0u))

/* the other end of the same left-out line: 1 ^ 5 = 4, 4 ^ 5 = 1, 31 ^ 60 = 35, 35 ^ 60 = 31 */
#define OTHER_END(a)  ((a) < 30u ? (a) ^ 5u : (a) ^ 60u)

/* line part of route r's score */
#define LINE_PART(r)  ((r) <= 2u ? 84u : 158u)

#define SCORE_BASE  512u               /* keeps every score positive (see above) */
#define TWICE(x)    ((x) << 1)         /* x 2, without '*' */

/* path[] doubles as plan()'s scratch space (its bytes count anyway): path[0..8] hold the
   depths of the 9 meeting points (step 1), and these two slots the start and the goal. */
#define SLOT_START  9
#define SLOT_GOAL   12

/* Fills path[] with the shortest path from start to goal; returns its number of nodes */
static uint32_t plan(uint32_t start, uint32_t goal, uint8_t *path) {
    uint32_t piece, route, score, best_score, best_route;
    uint32_t u, v;          /* the ends of a piece, as nodes */
    uint32_t x, y;          /* the climbing ends, as records */
    uint32_t n, tmp;
    uint32_t front, back;   /* next start-side / goal-side slot (step 3) */
    uint32_t count;         /* path nodes written so far (step 3) */

    path[SLOT_START] = start;
    path[SLOT_GOAL]  = goal;

    /* Step 1: the 9 tree pieces of the 5 routes: piece 0 = start -> goal,
       1..4 = start -> LINE_END(piece - 1), 5..8 = LINE_END(piece - 5) -> goal.
       Climb each from both ends; keep the meeting point's depth in path[piece]. */
    for (piece = 0; piece <= 8; piece++) {
        u = (piece <= 4) ? path[SLOT_START] : LINE_END(piece - 5);
        v = (piece >= 1 && piece <= 4) ? LINE_END(piece - 1) : path[SLOT_GOAL];
        x = NOT_LOOKED_UP(u, 62);
        y = NOT_LOOKED_UP(v, 63);
        while (NODE_OF(x) != NODE_OF(y)) {
            if (DEPTH_OF(x) < DEPTH_OF(y)) {      /* keep the deeper end in x ... */
                tmp = x;
                x = y;
                y = tmp;
            }
            n = PARENT_OF(x);                     /* ... and move it up to its parent */
            LOOKUP(n, x);
        }
        path[piece] = DEPTH_OF(x);
    }

    /* Step 2: score the 5 routes, keep the best. Route r = 1..4 is piece r, the line
       LINE_END(r - 1) -> LINE_END((r - 1) ^ 1), then piece 5 + ((r - 1) ^ 1). */
    best_route = 0;
    best_score = SCORE_BASE - TWICE(path[0]);
    for (route = 1; route <= 4; route++) {
        score = SCORE_BASE + LINE_PART(route) - TWICE(path[route] + path[5 + ((route - 1) ^ 1)]);
        if (score < best_score) {         /* a tie keeps the lower route: the tree path wins ties */
            best_score = score;
            best_route = route;
        }
    }

    /* Step 3: write the best route into path[], piece by piece. Climbing gives the
       start-side nodes in path order but the goal-side ones in reverse, so start-side
       nodes go forwards from path[front] and goal-side nodes backwards from path[back]
       (top of the array); after the meeting point the goal side is moved down.
       A first piece's goal side starts at path[11], keeping the goal safe in path[12];
       the last piece starts at path[12], and its first goal-side node is the goal. */
    count = 0;
    u = path[SLOT_START];
    v = (best_route == 0) ? path[SLOT_GOAL] : LINE_END(best_route - 1);
    while (1) {
        front = count;
        back = (v == path[SLOT_GOAL]) ? 12 : 11;
        x = NOT_LOOKED_UP(u, 62);
        y = NOT_LOOKED_UP(v, 63);
        while (NODE_OF(x) != NODE_OF(y)) {
            if (DEPTH_OF(x) >= DEPTH_OF(y)) {         /* x is deeper: write it, move it up */
                if (IS_LOOKED_UP(x)) path[front++] = NODE_OF(x);
                n = PARENT_OF(x);
                LOOKUP(n, x);
            } else {                                  /* y is deeper: the same on the goal side */
                if (IS_LOOKED_UP(y)) path[back--] = NODE_OF(y);
                n = PARENT_OF(y);
                LOOKUP(n, y);
            }
        }
        path[front] = NODE_OF(x);                     /* the meeting point */
        while (path[front] != v)                      /* move the goal side down after it */
            path[++front] = path[++back];
        count = front + 1;

        if (v == path[SLOT_GOAL]) return count;       /* that was the last piece */
        u = OTHER_END(v);                             /* cross the left-out line */
        v = path[SLOT_GOAL];
    }
}

// ##############################################

// main function
int main(int argc, char const *argv[]) {

    #ifdef __linux__

        if (argc < 4) {
            _put_str("usage: ./Path_Planner_Dec <current_node> <next_node> <is_encrypted>\n");
            _put_str("       current_node     : where the bot is, e.g. 35 (the start box)\n");
            _put_str("       is_encrypted = 0 : next_node is a node number, e.g. 7\n");
            _put_str("       is_encrypted = 1 : next_node is the encrypted code, 16 hex digits\n");
            return 1;
        }
        uint8_t  CURRENT_NODE        = atoi(argv[1]);
        uint8_t  IS_ENCRYPTED        = atoi(argv[3]);
        uint8_t  NEXT_NODE           = 0;
        uint32_t ENCRYPTED_HI        = 0;
        uint32_t ENCRYPTED_LO        = 0;
        if (IS_ENCRYPTED) {
            if (!read_block(argv[2], &ENCRYPTED_HI, &ENCRYPTED_LO)) {
                _put_str("with is_encrypted = 1, next_node must be exactly 16 hex digits\n");
                return 1;
            }
        }
        else {
            NEXT_NODE = atoi(argv[2]);
        }
        uint8_t MESSAGE_0           = 0;
        uint8_t MESSAGE_1           = 0;
        uint8_t MESSAGE_2           = 0;
        uint8_t MESSAGE_3           = 0;
        uint8_t MESSAGE_4           = 0;
        uint8_t NODE_POINT          = 0;
        uint8_t CPU_DONE            = 0;

    #else
        // Address value of variables are updated for RISC-V Implementation
        // inputs: 0x02000000 .. 0x0200000F
        #define ENCRYPTED_HI        (* (volatile uint32_t * ) 0x02000000)
        #define ENCRYPTED_LO        (* (volatile uint32_t * ) 0x02000004)
        #define IS_ENCRYPTED        (* (volatile uint8_t  * ) 0x02000008)
        #define NEXT_NODE           (* (volatile uint8_t  * ) 0x0200000c)
        #define CURRENT_NODE        (* (volatile uint8_t  * ) 0x0200000d)
        // outputs: 0x02000010 .. 0x0200001F
        #define MESSAGE_0           (* (volatile uint8_t  * ) 0x02000010)
        #define MESSAGE_1           (* (volatile uint8_t  * ) 0x02000011)
        #define MESSAGE_2           (* (volatile uint8_t  * ) 0x02000012)
        #define MESSAGE_3           (* (volatile uint8_t  * ) 0x02000013)
        #define MESSAGE_4           (* (volatile uint8_t  * ) 0x02000014)
        #define NODE_POINT          (* (volatile uint8_t  * ) 0x02000018)
        #define CPU_DONE            (* (volatile uint8_t  * ) 0x0200001c)

    #endif

    // read once here: for the next run, the program may write IS_ENCRYPTED = 0
    uint8_t is_encrypted = IS_ENCRYPTED;

    // the message: bytes 1..5 of the decrypted block (0x00 = no character)
    uint8_t message[5] = { 0, 0, 0, 0, 0 };

    // array to store the planned path
    uint8_t path_planned[40];
    // index to keep track of the path_planned array
    uint8_t idx = 0;

    uint8_t start_point = CURRENT_NODE;   // where the bot is
    uint8_t end_point   = 0;              // where the bot goes

    // ############# Add your code here #############

    uint32_t d_hi = 0, d_lo = 0;       /* the decrypted block; stays 0 for a plain move */

    if (is_encrypted) {
        Block d = decrypt(ENCRYPTED_HI, ENCRYPTED_LO);
        d_hi = d.hi;                   /* block bytes 0..3: done flag, message[0..2]          */
        d_lo = d.lo;                   /* block bytes 4..7: message[3..4], next pick-up, drop */
        end_point = d_lo & 0xFF;       /* byte 7: the drop node */
    } else {
        end_point = NEXT_NODE;
    }

    /* CURRENT_NODE is read again: keeping start_point would tie up a register through decryption */
    (void) start_point;
    idx = plan(CURRENT_NODE, end_point, path_planned);

    if (is_encrypted) {
        message[0] = (d_hi >> 16) & 0xFF;          /* bytes 1..5: the message */
        message[1] = (d_hi >> 8) & 0xFF;
        message[2] = d_hi & 0xFF;
        message[3] = d_lo >> 24;
        message[4] = (d_lo >> 16) & 0xFF;
        if ((d_hi >> 24) == 0) {                   /* done flag (byte 0) is 0: the trip goes on */
            IS_ENCRYPTED = 0;                      /* next move: a plain one,     */
            CURRENT_NODE = d_lo & 0xFF;            /* from the drop node          */
            NEXT_NODE    = (d_lo >> 8) & 0xFF;     /* to byte 6, the next pick-up */
        }
    }

    // ##############################################

    // the message bytes are written into data memory (encrypted block only).
    if (is_encrypted) {
        MESSAGE_0 = message[0];
        MESSAGE_1 = message[1];
        MESSAGE_2 = message[2];
        MESSAGE_3 = message[3];
        MESSAGE_4 = message[4];
    }
    // the node values are written into data memory sequentially.
    for (int i = 0; i < idx; ++i) {
        NODE_POINT = path_planned[i];
    }
    // Path Planning Computation Done Flag
    CPU_DONE = 1;

    #ifdef __linux__    // for host pc: the output test.sh reads (see "Output (PC)" at the top)

        if (is_encrypted) {
            _put_str("Message : ");
            for (int i = 0; i < 5; ++i) {
                if (message[i]) _put_byte(message[i]);
            }
            _put_byte('\n');
        }
        for (int i = 0; i < idx; ++i) {
            _put_value(path_planned[i]);
        }
        if (is_encrypted) {
            if (IS_ENCRYPTED == 0) {            // the inputs written for the next run
                _put_str("Next current_node : ");
                _put_value(CURRENT_NODE);
                _put_str("Next next_node : ");
                _put_value(NEXT_NODE);
            }
            else {
                _put_str("Done\n");
            }
        }

    #endif

    return 0;
}