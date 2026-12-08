"""
choose_tree.py: which 2 lines to leave out of the Logic Quest arena, and which
node to hang the resulting tree from, for the zero-memory path planner.

The planner turns the arena into a tree by leaving out 2 lines. It then finds
a shortest path as the best of 5 routes:
    route 0:     start -> goal along the tree
    routes 1-4:  start -> one end of a left-out line (along the tree),
                 the line itself,
                 its other end -> goal (along the tree)
                 (2 left-out lines x 2 directions = 4 routes)

This script tries every way to leave out 2 lines and every possible root,
throws away the choices that don't work, and ranks the rest. The terminal
only gets a short summary; every detail goes into a report file.

Run with:  python3 choose_tree.py                 (report: choose_tree_report.txt)
     or:   python3 choose_tree.py my_report.txt   (report: my_report.txt)
Needs only Python 3, no extra packages.
"""

import heapq
import os
import sys
from itertools import combinations

# ----------------------------------------------------------------------------
# The arena (Figure 1 of the Task 3A page): every line as (node, node, weight)
# ----------------------------------------------------------------------------
LINES = [
    # straight lines
    (1, 5, 5), (2, 4, 5), (3, 6, 5), (7, 10, 5), (8, 11, 5), (9, 12, 5),
    (13, 14, 5), (14, 15, 5), (16, 17, 5), (18, 19, 5), (20, 21, 5),
    (22, 25, 5), (23, 26, 5), (24, 27, 5), (29, 32, 5), (28, 31, 5),
    (31, 34, 5), (30, 33, 5),
    # outer ring arcs
    (1, 4, 15), (1, 6, 15), (4, 14, 15), (28, 32, 15),
    # middle ring arcs
    (5, 7, 11), (5, 8, 11), (7, 15, 11), (8, 20, 11),
    (20, 27, 11), (27, 29, 11), (26, 29, 11),
    # inner ring arcs
    (9, 11, 7), (11, 19, 7), (16, 23, 7), (23, 25, 7),
    # outermost ring arcs
    (13, 30, 19), (30, 35, 19), (31, 35, 19),
    # the wavy line
    (1, 36, 100),
]
NODES = range(1, 37)

# The C code packs a node's depth into 7 bits of its record (bits 12..18),
# so no depth may be bigger than 127.
DEPTH_LIMIT = 127


# ----------------------------------------------------------------------------
# Graph helpers
# ----------------------------------------------------------------------------
def neighbours(lines):
    """For every node, the list of (neighbour, weight) it is joined to."""
    adj = {n: [] for n in NODES}
    for a, b, w in lines:
        adj[a].append((b, w))
        adj[b].append((a, w))
    return adj


def dijkstra(adj, start):
    """The true shortest distance from start to every node, and for every node
    the node before it on a shortest path (to rebuild the path itself)."""
    dist = {n: float("inf") for n in NODES}
    before = {start: None}
    dist[start] = 0
    queue = [(0, start)]
    while queue:
        d, u = heapq.heappop(queue)
        if d > dist[u]:
            continue                      # an old entry: u was reached faster since
        for v, w in adj[u]:
            if d + w < dist[v]:
                dist[v] = d + w
                before[v] = u
                heapq.heappush(queue, (d + w, v))
    return dist, before


def rebuild_path(before, start, goal):
    """The shortest path start -> goal, from Dijkstra's 'before' links."""
    path = [goal]
    while path[-1] != start:
        path.append(before[path[-1]])
    path.reverse()
    return path


def hang(tree_adj, root):
    """Hang the tree from root. For every node returns
         parent[n]: the next node on the way to the root (0 for the root)
         depth[n]:  its distance from the root along the tree
         steps[n]:  how many lines it is from the root
    or None if some node can't be reached (the lines don't connect everything)."""
    parent, depth, steps = {root: 0}, {root: 0}, {root: 0}
    todo = [root]
    while todo:
        u = todo.pop()
        for v, w in tree_adj[u]:
            if v not in parent:           # not visited yet: u is its parent
                parent[v] = u
                depth[v] = depth[u] + w
                steps[v] = steps[u] + 1
                todo.append(v)
    if len(parent) < len(NODES):
        return None
    return parent, depth, steps


def pieces(adj):
    """The connected pieces of a graph, as sorted lists of nodes, biggest first."""
    seen, result = set(), []
    for n in NODES:
        if n in seen:
            continue
        group, todo = [], [n]
        seen.add(n)
        while todo:
            u = todo.pop()
            group.append(u)
            for v, _ in adj[u]:
                if v not in seen:
                    seen.add(v)
                    todo.append(v)
        result.append(sorted(group))
    return sorted(result, key=len, reverse=True)


def tree_distance(parent, depth, u, v):
    """Length of the tree path between u and v. Climb from both ends, always
    moving the deeper one, until they meet (the same climb as in the C code)."""
    a, b = u, v
    while a != b:
        if depth[a] >= depth[b]:
            a = parent[a]
        else:
            b = parent[b]
    meet = a
    return depth[u] + depth[v] - 2 * depth[meet]


def check_five_routes(cut, tree_adj, true_dist):
    """Does the best of the 5 routes equal the true shortest distance for every
    start/goal pair? Returns the pairs where it doesn't, as
    (start, goal, best of the 5 routes, true shortest), and how many pairs need
    a left-out line at all (the tree path alone is too long for them)."""
    # Any root gives the same tree paths, so node 1 will do for this check.
    parent, depth, _ = hang(tree_adj, 1)
    # each left-out line, in both directions: these are routes 1..4
    crossings = [(a, b, w) for a, b, w in cut] + [(b, a, w) for a, b, w in cut]
    failures = []
    needs_a_line = 0
    for start in NODES:
        for goal in NODES:
            tree_route = tree_distance(parent, depth, start, goal)        # route 0
            best = tree_route
            for a, b, w in crossings:                                     # routes 1..4
                route = tree_distance(parent, depth, start, a) + w + tree_distance(parent, depth, b, goal)
                best = min(best, route)
            if best != true_dist[start][goal]:
                failures.append((start, goal, best, true_dist[start][goal]))
            if tree_route != true_dist[start][goal]:
                needs_a_line += 1
    return failures, needs_a_line


# ----------------------------------------------------------------------------
# Text helpers
# ----------------------------------------------------------------------------
def line_name(line):
    a, b, w = line
    return f"N{a}-N{b}"


def cut_name(cut):
    return f"{line_name(cut[0])} + {line_name(cut[1])}"


def nodes_text(nodes):
    return " ".join(f"N{n}" for n in nodes)


def lines_used(path, cut):
    """Which of the left-out lines a path drives along."""
    steps = {frozenset(pair) for pair in zip(path, path[1:])}
    return [line_name(l) for l in cut if frozenset((l[0], l[1])) in steps]


# ----------------------------------------------------------------------------
# The three steps
# ----------------------------------------------------------------------------
def main():
    report_file = sys.argv[1] if len(sys.argv) > 1 else "choose_tree_report.txt"
    out = []                              # the report, one line per entry
    write = out.append

    full = neighbours(LINES)
    dijkstra_runs = {s: dijkstra(full, s) for s in NODES}
    true_dist = {s: dijkstra_runs[s][0] for s in NODES}

    # ------------------------------------------------------------------------
    # Step 1: every way to leave out 2 lines that still leaves a tree.
    # 36 nodes need exactly 35 lines to be a tree, and the arena has 37, so
    # exactly 2 go. If the 35 lines that are left still reach all 36 nodes,
    # they can't contain a loop (36 nodes + 35 lines + connected = tree).
    # ------------------------------------------------------------------------
    all_pairs = list(combinations(LINES, 2))
    trees, not_trees = [], []
    for cut in all_pairs:
        kept = [line for line in LINES if line not in cut]
        tree_adj = neighbours(kept)
        if hang(tree_adj, 1) is not None:
            trees.append((cut, tree_adj))
        else:
            cut_off = pieces(tree_adj)[1:]            # every piece except the biggest
            not_trees.append((cut, cut_off))

    # ------------------------------------------------------------------------
    # Step 2: keep the trees for which the 5 routes always find a shortest path.
    # ------------------------------------------------------------------------
    working, failing = [], []
    for cut, tree_adj in trees:
        failures, needs_a_line = check_five_routes(cut, tree_adj, true_dist)
        if failures:
            failing.append((cut, failures))
        else:
            working.append((cut, tree_adj, needs_a_line))

    # ------------------------------------------------------------------------
    # Step 3: for each working cut, try every root. A root is allowed if every
    # depth fits in 7 bits. Among the allowed roots, take the one whose farthest
    # node is the fewest lines away (fewest climbing steps), then the smallest
    # deepest node. Then rank the cuts.
    # ------------------------------------------------------------------------
    root_tables = []                      # (cut, needs_a_line, rows, best) per working cut
    for cut, tree_adj, needs_a_line in working:
        rows = []
        for root in NODES:
            parent, depth, steps = hang(tree_adj, root)
            deepest_node = max(NODES, key=lambda n: depth[n])
            rows.append((root, max(steps.values()), depth[deepest_node], deepest_node,
                         depth[deepest_node] <= DEPTH_LIMIT))
        allowed = [(s, d, r) for r, s, d, _, ok in rows if ok]
        best = min(allowed) if allowed else None            # (steps, deepest, root)
        root_tables.append((cut, needs_a_line, rows, best))

    fits = [(best[0], best[1], needs, cut, best[2]) for cut, needs, rows, best in root_tables if best]
    fits.sort(key=lambda r: (r[0], r[1], r[2]))
    too_deep = [(cut, rows) for cut, needs, rows, best in root_tables if not best]
    winner_steps, winner_deepest, winner_needs, winner_cut, winner_root = fits[0]

    # ------------------------------------------------------------------------
    # The report
    # ------------------------------------------------------------------------
    rule = "=" * 78
    write("CHOOSING THE TREE FOR THE ZERO-MEMORY PLANNER  (written by choose_tree.py)")
    write(rule)
    write("SUMMARY")
    write(f"  {len(all_pairs):4d} ways to pick 2 of the {len(LINES)} lines")
    write(f"  {len(trees):4d} of them leave a tree                                    (step 1)")
    write(f"  {len(working):4d} of those let the 5 routes find every shortest path         (step 2)")
    write(f"  {len(fits):4d} of those have a root that keeps every depth <= {DEPTH_LIMIT}         (step 3)")
    write(f"  Winner: leave out {line_name(winner_cut[0])} and {line_name(winner_cut[1])}, "
          f"hang the tree from N{winner_root}.")
    write("")

    write(rule)
    write("STEP 1: WHICH PAIRS OF LINES LEAVE A TREE")
    write("  Rule: the 35 lines that are left must still reach all 36 nodes.")
    write("")
    write(f"  {len(trees)} pairs leave a tree:")
    for cut, _ in trees:
        write(f"    {cut_name(cut)}")
    write("")
    write(f"  {len(not_trees)} pairs don't. The nodes each one cuts off from the rest:")
    for cut, cut_off in not_trees:
        write(f"    {cut_name(cut):<20s} cuts off " + ",  ".join(nodes_text(p) for p in cut_off))
    write("")

    write(rule)
    write("STEP 2: WHICH TREES LET THE 5 ROUTES FIND EVERY SHORTEST PATH")
    write("  Rule: for each of the 1,296 start/goal pairs, the best of the 5 routes must")
    write("  be exactly as long as the true shortest path (from Dijkstra).")
    write("")
    write(f"  {len(working)} trees pass. For each, how many pairs need a left-out line at all")
    write("  (for the other pairs the tree path alone is already shortest):")
    for cut, _, needs_a_line in working:
        write(f"    {cut_name(cut):<20s} {needs_a_line:4d} pairs need a left-out line")
    write("")
    total_failing_pairs = sum(len(f) for _, f in failing)
    write(f"  {len(failing)} trees fail, on {total_failing_pairs} start/goal pairs in all. Every failing pair is")
    write("  listed with the true shortest path: it always crosses both left-out lines,")
    write("  which none of the 5 routes can do.")
    for cut, failures in failing:
        write("")
        write(f"  Leave out {line_name(cut[0])} and {line_name(cut[1])}: {len(failures)} pairs fail")
        for start, goal, best, shortest in failures:
            path = rebuild_path(dijkstra_runs[start][1], start, goal)
            used = lines_used(path, cut)
            write(f"    N{start:<2d} -> N{goal:<2d}  best of the 5 routes {best:3d}, shortest {shortest:3d}:  "
                  f"{nodes_text(path)}   (uses {' and '.join(used)})")
    write("")

    write(rule)
    write("STEP 3: CHOOSING THE ROOT, AND RANKING THE 24")
    write(f"  Rule: every depth must be <= {DEPTH_LIMIT} (the C code's 7-bit depth field).")
    write("  Among the roots that pass, take the one whose farthest node is the fewest")
    write("  lines away (fewest climbing steps), then the one with the smallest deepest")
    write("  node.")
    write("")
    write("  Every root for each of the passing cuts:")
    for cut, needs_a_line, rows, best in root_tables:
        write("")
        write(f"  Leave out {line_name(cut[0])} and {line_name(cut[1])}")
        write("    root   steps to farthest node   deepest   deepest node   fits 127?")
        for root, most_steps, deepest, deepest_node, ok in rows:
            write(f"    N{root:<5d}{most_steps:12d}            {deepest:6d}       N{deepest_node:<12d}{'yes' if ok else 'no'}")
        if best:
            write(f"    best root: N{best[2]} (farthest node {best[0]} lines away, deepest {best[1]})")
        else:
            lowest = min(rows, key=lambda r: r[2])
            write(f"    no root fits: the smallest possible deepest node is {lowest[2]} "
                  f"(with root N{lowest[0]}), above {DEPTH_LIMIT}")
    write("")
    write(f"  {len(too_deep)} cuts fail the {DEPTH_LIMIT} limit with every root:")
    for cut, rows in too_deep:
        lowest = min(rows, key=lambda r: r[2])
        write(f"    {cut_name(cut):<20s} smallest deepest node {lowest[2]} (root N{lowest[0]}, node N{lowest[3]})")
    write("")
    write("  Ranking of the cuts that fit: fewest steps to the farthest node, then")
    write("  smallest deepest node, then fewest pairs needing a left-out line.")
    write("    rank  leave out            root   steps   deepest   pairs needing a left-out line")
    for rank, (most_steps, deepest, needs_a_line, cut, root) in enumerate(fits, 1):
        write(f"    {rank:4d}  {cut_name(cut):<20s} N{root:<5d}{most_steps:6d}{deepest:10d}{needs_a_line:14d}")
    write("")

    write(rule)
    write(f"THE WINNING TREE: leave out {line_name(winner_cut[0])} and {line_name(winner_cut[1])}, "
          f"hang it from N{winner_root}")
    write("  These are the parents and depths in the C code's node table and LOOKUP.")
    write("    node   parent   depth   steps from the root")
    winner_adj = neighbours([line for line in LINES if line not in winner_cut])
    parent, depth, steps = hang(winner_adj, winner_root)
    for n in NODES:
        par = f"N{parent[n]}" if parent[n] else "-"
        write(f"    N{n:<5d} {par:<8s}{depth[n]:5d}{steps[n]:8d}")

    with open(report_file, "w") as f:
        f.write("\n".join(out) + "\n")

    # ------------------------------------------------------------------------
    # The short summary for the terminal
    # ------------------------------------------------------------------------
    print(f"Step 1: {len(trees)} of the {len(all_pairs)} ways to pick 2 lines leave a tree")
    print(f"Step 2: {len(working)} of those {len(trees)} let the 5 routes find every shortest path "
          f"({len(failing)} fail, on {total_failing_pairs} pairs)")
    print(f"Step 3: {len(fits)} of those {len(working)} have a root that keeps every depth <= {DEPTH_LIMIT} "
          f"({len(too_deep)} don't)")
    print(f"Winner: leave out {line_name(winner_cut[0])} and {line_name(winner_cut[1])}, "
          f"hang the tree from N{winner_root}")
    print(f"Full report: {os.path.abspath(report_file)} ({len(out)} lines)")


if __name__ == "__main__":
    main()