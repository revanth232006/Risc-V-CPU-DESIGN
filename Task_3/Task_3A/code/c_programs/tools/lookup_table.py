"""
make_lookup.py: build the lookup table used in Path_Planner_Dec.c, the parent
and depth of every node in the tree the planner uses.

How the numbers are found: leave the lines in LEFT_OUT out of the arena, and
hang what's left from ROOT. Starting at ROOT, walk outwards along the lines.
Each node is reached from exactly one neighbour: that neighbour is its parent,
and its depth is the parent's depth plus the weight of the line between them.

Run with:  python3 make_lookup.py      (writes lookup_table.txt)
"""

# ----------------------------------------------------------------------------
# Settings: change these to build the table for a different tree
# ----------------------------------------------------------------------------
LEFT_OUT = [(1, 4, 15), (31, 35, 19)]     # the 2 lines left out of the tree
ROOT = 8                                  # the node the tree hangs from

# ----------------------------------------------------------------------------
# The arena (Figure 1 of the Task 3A page): every line as (node, node, weight)
# ----------------------------------------------------------------------------
LINES = [
    (1, 5, 5), (2, 4, 5), (3, 6, 5), (7, 10, 5), (8, 11, 5), (9, 12, 5),
    (13, 14, 5), (14, 15, 5), (16, 17, 5), (18, 19, 5), (20, 21, 5),
    (22, 25, 5), (23, 26, 5), (24, 27, 5), (29, 32, 5), (28, 31, 5),
    (31, 34, 5), (30, 33, 5),
    (1, 4, 15), (1, 6, 15), (4, 14, 15), (28, 32, 15),
    (5, 7, 11), (5, 8, 11), (7, 15, 11), (8, 20, 11),
    (20, 27, 11), (27, 29, 11), (26, 29, 11),
    (9, 11, 7), (11, 19, 7), (16, 23, 7), (23, 25, 7),
    (13, 30, 19), (30, 35, 19), (31, 35, 19),
    (1, 36, 100),
]
NODES = range(1, 37)


def hang_tree():
    """Leave out the LEFT_OUT lines and hang the rest from ROOT. Returns
    parent[n] (0 for the root) and depth[n] (distance from the root)."""
    neighbours = {n: [] for n in NODES}
    for a, b, w in LINES:
        if (a, b, w) not in LEFT_OUT:
            neighbours[a].append((b, w))
            neighbours[b].append((a, w))
    parent, depth = {ROOT: 0}, {ROOT: 0}
    todo = [ROOT]
    while todo:
        u = todo.pop()
        for v, w in neighbours[u]:
            if v not in parent:           # first time we reach v: u is its parent
                parent[v] = u
                depth[v] = depth[u] + w
                todo.append(v)
    assert len(parent) == 36, "the lines that are left don't reach every node"
    return parent, depth


def main():
    parent, depth = hang_tree()
    left_out = " and ".join(f"N{a}-N{b}" for a, b, w in LEFT_OUT)
    out = [f"Lookup table: leave out {left_out}, hang the tree from N{ROOT}", ""]

    # one row per node
    out.append("node  parent  depth")
    for n in NODES:
        par = f"N{parent[n]}" if parent[n] else "-"
        out.append(f"N{n:<5d}{par:<8s}{depth[n]:5d}")

    # the same numbers in pairs, the way the PAIR(...) lines in the C code hold them
    out.append("")
    out.append("The same numbers in pairs (nodes 2k and 2k+1), as the PAIR lines hold them.")
    out.append("There is no N0 or N37: those slots repeat their partner's numbers.")
    out.append(f"N{ROOT} is the root, so its parent is 0.")
    out.append("")
    out.append("pair   even node  parent  depth    odd node   parent  depth")
    for k in range(19):
        even, odd = 2 * k, 2 * k + 1
        e = even if even >= 1 else odd    # N0 -> use N1's numbers
        o = odd if odd <= 36 else even    # N37 -> use N36's numbers
        even_name = f"N{even}" if even >= 1 else "(no N0)"
        odd_name = f"N{odd}" if odd <= 36 else "(no N37)"
        out.append(f"{k:4d}   {even_name:<10s}{parent[e]:5d}{depth[e]:7d}    "
                   f"{odd_name:<10s}{parent[o]:5d}{depth[o]:7d}")

    with open("lookup_table.txt", "w") as f:
        f.write("\n".join(out) + "\n")
    print("Wrote lookup_table.txt (36 nodes, 19 pairs)")


if __name__ == "__main__":
    main()