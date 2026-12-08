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

/* PRESENT-80 decryption. The 64-bit state is two words (s_hi = bits 63..32, s_lo = 31..0)
   and the 80-bit key register three, split like PRESENT_KEY_* (k_hi = 79..48,
   k_mid = 47..16, k_lo = 15..0), so round key Ki (bits 79..16) is (k_hi, k_mid).
   No arrays, no multiply, divide or remainder and no calls inside decrypt(): it all
   stays in registers, so decryption uses no working memory. */

/* the S-box (Table 8) and its inverse, packed: entry x is hex digit x, counted from the right */
#define SBOX_LO  0xDA09B65Cu     /* S[7] .. S[0]       */
#define SBOX_HI  0x21748FE3u     /* S[15] .. S[8]      */
#define INV_LO   0xD21C8FE5u     /* S^-1[7] .. S^-1[0]  */
#define INV_HI   0xA970364Bu     /* S^-1[15] .. S^-1[8] */

/* entry x (0..15) of 16 4-bit values packed into two words */
#define LOOKUP(lo, hi, x)  ((((x) < 8) ? ((lo) >> ((x) << 2)) : ((hi) >> (((x) - 8) << 2))) & 0xFu)

typedef struct { uint32_t hi, lo; } Block;      /* a 64-bit value as two words */

static Block decrypt(uint32_t c_hi, uint32_t c_lo) {
    uint32_t k_hi = PRESENT_KEY_HI, k_mid = PRESENT_KEY_MID, k_lo = PRESENT_KEY_LO;
    uint32_t s_hi, s_lo, i, t;

    /* 1. Run the key schedule forwards to K32 */
    for (i = 1; i <= 31; i++) {
        t     = (k_hi >> 19) | (k_lo << 13) | ((k_mid & 7u) << 29);   /* rotate left 61 = right 19 */
        k_lo  = (k_mid >> 3) & 0xFFFFu;
        k_mid = (k_mid >> 19) | (k_hi << 13);
        k_hi  = t;
        k_hi  = (k_hi & 0x0FFFFFFFu) | (LOOKUP(SBOX_LO, SBOX_HI, k_hi >> 28) << 28);  /* S-box on bits 79..76 */
        k_mid ^= i >> 1;                                              /* XOR bits 19..15 with i */
        k_lo  ^= (i & 1u) << 15;
    }

    /* 2. Undo the final XOR with K32 */
    s_hi = c_hi ^ k_hi;
    s_lo = c_lo ^ k_mid;

    /* 3. Undo rounds 31 down to 1, each round's three steps in reverse */
    for (i = 31; i >= 1; i--) {
        uint32_t o_hi = 0, o_lo = 0, b, sh;

        /* Inverse permutation: encryption moved bit b of nibble a to bit 16b + a, so 16-bit
           group b goes back to bit b of every nibble. The 3 mask lines spread 8 bits so
           that bit k lands on bit 4k. */
        for (b = 0; b < 4; b++) {
            uint32_t g = ((b < 2) ? s_lo : s_hi) >> ((b & 1u) << 4);  /* group b in bits 15..0 */
            uint32_t x = g & 0xFFu, y = (g >> 8) & 0xFFu;             /* for nibbles 0-7, 8-15 */
            x = (x | (x << 12)) & 0x000F000Fu;   y = (y | (y << 12)) & 0x000F000Fu;
            x = (x | (x << 6))  & 0x03030303u;   y = (y | (y << 6))  & 0x03030303u;
            x = (x | (x << 3))  & 0x11111111u;   y = (y | (y << 3))  & 0x11111111u;
            o_lo |= x << b;
            o_hi |= y << b;
        }

        /* Inverse S-box on all 16 nibbles */
        s_hi = 0;
        s_lo = 0;
        for (sh = 0; sh < 32; sh += 4) {
            uint32_t nl = (o_lo >> sh) & 0xFu, nh = (o_hi >> sh) & 0xFu;
            s_lo |= LOOKUP(INV_LO, INV_HI, nl) << sh;
            s_hi |= LOOKUP(INV_LO, INV_HI, nh) << sh;
        }

        /* Key register back one round: undo XOR, S-box, rotation (in that order) */
        k_mid ^= i >> 1;
        k_lo  ^= (i & 1u) << 15;
        k_hi   = (k_hi & 0x0FFFFFFFu) | (LOOKUP(INV_LO, INV_HI, k_hi >> 28) << 28);
        t      = (k_hi << 19) | (k_mid >> 13);                        /* rotate right 61 = left 19 */
        k_mid  = (k_mid << 19) | (k_lo << 3) | (k_hi >> 29);
        k_lo   = (k_hi >> 13) & 0xFFFFu;
        k_hi   = t;

        /* Undo the round key XOR: the register now holds Ki */
        s_hi ^= k_hi;
        s_lo ^= k_mid;
    }

    Block d;
    d.hi = s_hi;
    d.lo = s_lo;
    return d;
}

/* Path planning: Bellman-Ford from the goal, then a walk from the start. The arena is
   code (all_lines: one call per line), so it uses no data memory and can't become a
   hidden table. */

enum { RELAX, STEP };

typedef struct {
    uint8_t *dist;       /* distance to the goal for each node (working memory) */
    uint32_t mode;       /* RELAX during the passes, STEP during the walk       */
    uint32_t changed;    /* RELAX: set to 1 whenever a distance goes down       */
    uint32_t cur;        /* STEP: the node the walk is at                       */
    uint32_t next;       /* STEP: a neighbour one step closer to the goal       */
} State;

/* the work for ONE line a-b of weight w */
static void line(State *st, uint32_t a, uint32_t b, uint32_t w) {
    uint32_t da = st->dist[a];           /* 32-bit copies, so da + w can't wrap */
    uint32_t db = st->dist[b];
    if (st->mode == RELAX) {
        if (da + w < db) { st->dist[b] = da + w; st->changed = 1; }   /* b is closer through a */
        if (db + w < da) { st->dist[a] = db + w; st->changed = 1; }   /* a is closer through b */
    } else {
        if (a == st->cur && db + w == da) st->next = b;               /* b is one step closer  */
        if (b == st->cur && da + w == db) st->next = a;               /* a is one step closer  */
    }
}

/* THE ARENA (Figure 1): every line once, as node, node, weight */
static void all_lines(State *st) {
    /* wavy line, weight 100: 1 line */
    line(st,  1, 36, 100);
    /* outermost ring arcs, weight 19: 3 lines */
    line(st, 13, 30,  19);
    line(st, 30, 35,  19);
    line(st, 31, 35,  19);
    /* outer ring arcs, weight 15: 4 lines */
    line(st,  1,  4,  15);
    line(st,  1,  6,  15);
    line(st,  4, 14,  15);
    line(st, 28, 32,  15);
    /* middle ring arcs, weight 11: 7 lines */
    line(st,  5,  7,  11);
    line(st,  5,  8,  11);
    line(st,  7, 15,  11);
    line(st,  8, 20,  11);
    line(st, 20, 27,  11);
    line(st, 26, 29,  11);
    line(st, 27, 29,  11);
    /* inner ring arcs, weight 7: 4 lines */
    line(st,  9, 11,   7);
    line(st, 11, 19,   7);
    line(st, 16, 23,   7);
    line(st, 23, 25,   7);
    /* straight lines, weight 5: 18 lines */
    line(st,  1,  5,   5);
    line(st,  2,  4,   5);
    line(st,  3,  6,   5);
    line(st,  7, 10,   5);
    line(st,  8, 11,   5);
    line(st,  9, 12,   5);
    line(st, 13, 14,   5);
    line(st, 14, 15,   5);
    line(st, 16, 17,   5);
    line(st, 18, 19,   5);
    line(st, 20, 21,   5);
    line(st, 22, 25,   5);
    line(st, 23, 26,   5);
    line(st, 24, 27,   5);
    line(st, 28, 31,   5);
    line(st, 29, 32,   5);
    line(st, 30, 33,   5);
    line(st, 31, 34,   5);
}

/* Fills path[] from start to goal and returns the number of nodes */
static uint32_t plan(uint32_t start, uint32_t goal, uint8_t *path) {
    #ifdef __linux__
        uint8_t dist[37];                          /* PC: an ordinary array      */
    #else
        uint8_t *dist = (uint8_t *) 0x02000020;    /* CPU: 37 bytes of working memory */
    #endif

    State s;
    s.dist = dist;
    for (uint32_t n = 1; n <= 36; n++) s.dist[n] = 255;    /* 255 = not reached yet */
    s.dist[goal] = 0;

    uint32_t count = 0, u = start;
    path[count++] = u;
    s.mode = RELAX;
    while (1) {
        s.changed = 0;
        s.cur = u;
        s.next = 0;
        all_lines(&s);                     /* the ONLY call to all_lines (saves a stack frame) */
        if (s.mode == RELAX) {
            if (s.changed) continue;       /* a distance went down: do another pass */
            if (u == goal) break;          /* already at the goal: one-node path    */
            s.mode = STEP;                 /* passes finished: start the walk        */
            continue;
        }
        if (s.next == 0) break;            /* safety net: only a wrong arena gets here */
        u = s.next;
        path[count++] = u;
        if (u == goal) break;
    }
    return count;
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

    if (is_encrypted) {
        Block d = decrypt(ENCRYPTED_HI, ENCRYPTED_LO);
        message[0] = (d.hi >> 16) & 0xFF;          /* bytes 1..5: the message      */
        message[1] = (d.hi >> 8) & 0xFF;
        message[2] = d.hi & 0xFF;
        message[3] = d.lo >> 24;
        message[4] = (d.lo >> 16) & 0xFF;
        end_point  = d.lo & 0xFF;                  /* byte 7: the drop node        */
        if ((d.hi >> 24) == 0) {                   /* byte 0: done flag 0, so the trip goes on */
            IS_ENCRYPTED = 0;                      /* next move: a plain node number */
            CURRENT_NODE = end_point;              /* ...starting at the drop node   */
            NEXT_NODE    = (d.lo >> 8) & 0xFF;     /* ...to byte 6, the next pick-up */
        }
    } else {
        end_point = NEXT_NODE;
    }
    idx = plan(start_point, end_point, path_planned);   /* the only call to plan */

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