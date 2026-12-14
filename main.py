"""64-Maze Blitz solver.

Reads a batch of grid mazes and writes, for each maze, the minimum
number of 4-directional steps from S to E, or -1 if E is unreachable.

In grading the batch is the only file in /input and the answers go to
/output/<id>.out.  When /input is absent (the public sample check),
the batch is read from standard input and answers are printed.

Algorithm
---------
The main search is a bidirectional breadth-first search whose two
frontiers are Python integers used as bitsets over the whole grid.
The raw grid bytes already have stride C+1 (C cells plus the newline),
and that newline column doubles as a wall sentinel, so one BFS layer
is just four shifts of a frontier integer:

    raw = (f << 1) | (f >> 1) | (f << w) | (f >> w)

masked by the still-unvisited open cells.  The open-cell mask is
built in C speed by translating the grid bytes to ASCII '0'/'1' and
parsing them with int(..., 2); bit positions are the reversed raw
index, which preserves adjacency.

The two sides expand alternately.  A hit is when one side's raw
expansion touches the other side's current frontier; because every
layer is checked (once the layer count can possibly reach the
Manhattan lower bound), that first hit gives the exact distance.
An enclosed start or exit makes its frontier die within a few
layers, so unreachable mazes with a small pocket finish almost
immediately instead of exploring the large component.

Bitset layers cost in proportion to grid area, which is wasteful
for long thin corridors (serpentines, spirals, perfect mazes) where
the answer can be thousands of steps but the frontier is a handful
of cells.  If a maze is still unsolved after 64 layers and looks
like that -- tiny frontiers in a sparse grid, or a very large sparse
grid -- the search restarts as a bidirectional cell-by-cell BFS
over a flat padded state array, whose cost follows the number of
cells actually visited.
"""

import os
import sys

# '.' (46), 'S' (83) and 'E' (69) become '1' (49); everything else
# ('#' and the newline sentinel) becomes '0' (48).
_BITS = bytes(49 if i in (46, 83, 69) else 48 for i in range(256))

# For the cell search: '#' (35) and newline (10) become state 3
# (wall), every open cell becomes state 0 (unvisited).
_STATE = bytes(3 if i in (35, 10) else 0 for i in range(256))


def solve_cell(rows, cols, grid, w):
    """Bidirectional cell BFS; used for long-corridor mazes."""
    # State bytes: 3 = wall / newline / padding, 0 = open and
    # unvisited, 1 = reached from S, 2 = reached from E.  The
    # translation table is built once at import, not per maze.
    state = bytearray(b"\x03" * w + grid.translate(_STATE) + b"\x03" * w)
    start = grid.find(83) + w
    goal = grid.find(69) + w
    size = len(state)
    dist_a = [0] * size
    dist_b = [0] * size
    state[start] = 1
    state[goal] = 2
    front_a = [start]
    front_b = [goal]
    best = 1 << 30

    while front_a and front_b:
        if len(front_a) <= len(front_b):
            nxt = []
            append = nxt.append
            d = dist_a[front_a[0]] + 1
            for x in front_a:
                y = x - 1
                st = state[y]
                if st == 0:
                    state[y] = 1
                    dist_a[y] = d
                    append(y)
                elif st == 2 and d + dist_b[y] < best:
                    best = d + dist_b[y]
                y = x + 1
                st = state[y]
                if st == 0:
                    state[y] = 1
                    dist_a[y] = d
                    append(y)
                elif st == 2 and d + dist_b[y] < best:
                    best = d + dist_b[y]
                y = x - w
                st = state[y]
                if st == 0:
                    state[y] = 1
                    dist_a[y] = d
                    append(y)
                elif st == 2 and d + dist_b[y] < best:
                    best = d + dist_b[y]
                y = x + w
                st = state[y]
                if st == 0:
                    state[y] = 1
                    dist_a[y] = d
                    append(y)
                elif st == 2 and d + dist_b[y] < best:
                    best = d + dist_b[y]
            front_a = nxt
        else:
            nxt = []
            append = nxt.append
            d = dist_b[front_b[0]] + 1
            for x in front_b:
                y = x - 1
                st = state[y]
                if st == 0:
                    state[y] = 2
                    dist_b[y] = d
                    append(y)
                elif st == 1 and d + dist_a[y] < best:
                    best = d + dist_a[y]
                y = x + 1
                st = state[y]
                if st == 0:
                    state[y] = 2
                    dist_b[y] = d
                    append(y)
                elif st == 1 and d + dist_a[y] < best:
                    best = d + dist_a[y]
                y = x - w
                st = state[y]
                if st == 0:
                    state[y] = 2
                    dist_b[y] = d
                    append(y)
                elif st == 1 and d + dist_a[y] < best:
                    best = d + dist_a[y]
                y = x + w
                st = state[y]
                if st == 0:
                    state[y] = 2
                    dist_b[y] = d
                    append(y)
                elif st == 1 and d + dist_a[y] < best:
                    best = d + dist_a[y]
            front_b = nxt
        if (
            best < (1 << 30)
            and front_a
            and front_b
            and dist_a[front_a[0]] + dist_b[front_b[0]] + 1 >= best
        ):
            break
    return best if best < (1 << 30) else -1


def solve(rows, cols, grid):
    w = cols + 1
    mask = int(grid.translate(_BITS), 2)
    n = len(grid)
    si = grid.find(83)
    ei = grid.find(69)
    sr, sc = divmod(si, w)
    er, ec = divmod(ei, w)
    manhattan = abs(sr - er) + abs(sc - ec)
    front_a = 1 << (n - 1 - si)
    front_b = 1 << (n - 1 - ei)
    unvisited = mask ^ front_a ^ front_b
    # depth counts layers expanded from both sides together; the
    # sides alternate, so a hit at total depth d means the shortest
    # path is exactly d steps.  Hit checks are skipped while
    # depth < manhattan, where a hit is geometrically impossible.
    depth = 0
    while True:
        depth += 1
        raw = (front_a << 1) | (front_a >> 1) | (front_a << w) | (front_a >> w)
        if depth >= manhattan and raw & front_b:
            return depth
        front_a = raw & unvisited
        if not front_a:
            return -1
        unvisited ^= front_a

        depth += 1
        raw = (front_b << 1) | (front_b >> 1) | (front_b << w) | (front_b >> w)
        if depth >= manhattan and raw & front_a:
            return depth
        front_b = raw & unvisited
        if not front_b:
            return -1
        unvisited ^= front_b

        if depth == 64:
            area = rows * cols
            if area > 2500:
                density = mask.bit_count() / area
                tiny = front_a.bit_count() <= 4 and front_b.bit_count() <= 4
                if (tiny and density < 0.60) or (area > 9000 and density < 0.68):
                    return solve_cell(rows, cols, grid, w)


def main():
    out_path = None
    try:
        names = os.listdir("/input")
    except OSError:
        names = []
    if names:
        name = names[0]
        with open("/input/" + name, "rb") as fh:
            data = fh.read()
        stem = name.rsplit(".", 1)[0] if "." in name else name
        out_path = "/output/" + stem + ".out"
    else:
        data = sys.stdin.buffer.read()

    answers = []
    if data:
        nl = data.find(b"\n")
        total = int(data[:nl])
        pos = nl + 1
        for _ in range(total):
            nl = data.find(b"\n", pos)
            sp = data.find(b" ", pos, nl)
            rows = int(data[pos:sp])
            cols = int(data[sp + 1:nl])
            pos = nl + 1
            size = rows * (cols + 1)
            grid = data[pos:pos + size]
            pos += size
            answers.append(str(solve(rows, cols, grid)))

    text = "\n".join(answers)
    if text:
        text += "\n"
    if out_path is None:
        sys.stdout.write(text)
    else:
        try:
            with open(out_path, "w") as fh:
                fh.write(text)
        except OSError:
            os.makedirs("/output", exist_ok=True)
            with open(out_path, "w") as fh:
                fh.write(text)


if __name__ == "__main__":
    main()
