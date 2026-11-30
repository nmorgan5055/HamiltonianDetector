"""
Hamiltonian cycle search.

Pure Python, no Qt dependency, so it can be unit-tested and reused.

The graph is given as a vertex count plus a list of edges ``(u, v, directed)``.
Undirected edges may be traversed either way, directed edges only ``u -> v``,
so graphs that mix both kinds are handled naturally.

The search is an exact depth-first search from a fixed start vertex with

* bitmask adjacency,
* memoisation of dead ``(current vertex, visited set)`` states (this makes the
  worst case the Held–Karp bound ``O(2^n * n^2)`` instead of ``O(n!)``),
* a feasibility check after every step: each unvisited vertex must still have
  a way in and a way out,
* Warnsdorff ordering (try the most constrained successor first).

Cheap necessary conditions (in/out degree, distinct neighbours, strong
connectivity) are tested first, so most "no" answers come with a reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

#: Default cap on the number of search states expanded before giving up.
DEFAULT_MAX_STATES = 1_000_000


@dataclass
class HamiltonianResult:
    """Outcome of :func:`find_hamiltonian_cycle`."""

    found: bool
    #: Vertex indices in visiting order, starting at vertex 0 (start is not
    #: repeated at the end).  Empty when no cycle was found.
    cycle: list[int] = field(default_factory=list)
    #: ``edges[i]`` is the index of the input edge used to go from
    #: ``cycle[i]`` to ``cycle[(i + 1) % len(cycle)]``.
    edges: list[int] = field(default_factory=list)
    #: Human-readable explanation when ``found`` is False.  May reference
    #: vertices as ``{v}`` placeholders; see :attr:`culprit`.
    reason: str = ""
    #: Vertex the reason refers to, if any.
    culprit: int | None = None
    #: True when the search hit ``max_states`` before reaching an answer.
    gave_up: bool = False


def find_hamiltonian_cycle(
    n: int,
    edges: Sequence[tuple[int, int, bool]],
    max_states: int = DEFAULT_MAX_STATES,
) -> HamiltonianResult:
    """
    Search for a Hamiltonian cycle.

    :param n: number of vertices, labelled ``0 .. n-1``.
    :param edges: ``(u, v, directed)`` triples.  Self-loops are ignored
        (they can never be part of a Hamiltonian cycle on 2+ vertices).
    :param max_states: abort after expanding this many search states and
        return a result with ``gave_up=True``.
    """
    if n < 2:
        return HamiltonianResult(
            False, reason="A Hamiltonian cycle needs at least 2 nodes."
        )

    # arc[(a, b)] -> list of edge indices that allow travelling a -> b
    arcs: dict[tuple[int, int], list[int]] = {}
    for i, (u, v, directed) in enumerate(edges):
        if not (0 <= u < n and 0 <= v < n):
            raise ValueError(f"edge {i} has an endpoint outside 0..{n - 1}")
        if u == v:
            continue
        arcs.setdefault((u, v), []).append(i)
        if not directed:
            arcs.setdefault((v, u), []).append(i)

    succ = [0] * n
    pred = [0] * n
    for a, b in arcs:
        succ[a] |= 1 << b
        pred[b] |= 1 << a

    # ── Necessary conditions ────────────────────────────────────────────
    for v in range(n):
        if not succ[v] and not pred[v]:
            return HamiltonianResult(
                False, reason="{v} has no edges.", culprit=v
            )
        if not succ[v]:
            return HamiltonianResult(
                False, reason="{v} has no outgoing edge.", culprit=v
            )
        if not pred[v]:
            return HamiltonianResult(
                False, reason="{v} has no incoming edge.", culprit=v
            )
        if n >= 3 and (succ[v] | pred[v]).bit_count() < 2:
            return HamiltonianResult(
                False,
                reason="{v} is connected to only one other node.",
                culprit=v,
            )

    full = (1 << n) - 1
    if _reach(0, succ) != full or _reach(0, pred) != full:
        return HamiltonianResult(
            False,
            reason="Not every node can reach every other node "
                   "(the graph is not strongly connected).",
        )

    # Every cycle alternates between the two sides of a bipartite graph, so
    # a Hamiltonian cycle needs both sides to be the same size.
    sides = _bipartition(n, [succ[v] | pred[v] for v in range(n)])
    if sides is not None and sides[0].bit_count() != sides[1].bit_count():
        a, b = sorted((sides[0].bit_count(), sides[1].bit_count()))
        return HamiltonianResult(
            False,
            reason=f"The graph is bipartite with unequal sides ({a} vs {b} "
                   "nodes); any cycle must alternate sides.",
        )

    # ── n == 2: needs two *distinct* edges, 0 -> 1 and 1 -> 0 ───────────
    if n == 2:
        for e1 in arcs.get((0, 1), []):
            for e2 in arcs.get((1, 0), []):
                if e1 != e2:
                    return HamiltonianResult(True, [0, 1], [e1, e2])
        return HamiltonianResult(
            False,
            reason="With 2 nodes, a cycle needs two separate edges "
                   "(one each way); a single undirected edge can't be "
                   "used twice.",
        )

    # ── Exact search ────────────────────────────────────────────────────
    path = _search(n, succ, pred, max_states)
    if path is None:
        return HamiltonianResult(
            False,
            reason="Searched every possibility: this graph has no "
                   "Hamiltonian cycle.",
        )
    if path is _GAVE_UP:
        return HamiltonianResult(
            False,
            reason=f"Gave up after {max_states:,} search states; the graph "
                   "is too large to settle quickly.",
            gave_up=True,
        )

    used = [arcs[(path[i], path[(i + 1) % n])][0] for i in range(n)]
    return HamiltonianResult(True, path, used)


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

_GAVE_UP: list[int] = []  # sentinel (identity-compared)


def _reach(start: int, adj: list[int]) -> int:
    """Bitmask of vertices reachable from *start* following *adj*."""
    seen = 1 << start
    frontier = seen
    while frontier:
        nxt = 0
        f = frontier
        while f:
            low = f & -f
            nxt |= adj[low.bit_length() - 1]
            f ^= low
        frontier = nxt & ~seen
        seen |= frontier
    return seen


def _bipartition(n: int, nbrs: list[int]) -> tuple[int, int] | None:
    """
    2-colour a connected graph given as neighbour bitmasks.  Return the two
    colour classes as bitmasks, or None if the graph is not bipartite.
    """
    colour = [-1] * n
    colour[0] = 0
    stack = [0]
    while stack:
        v = stack.pop()
        for w in _bits(nbrs[v]):
            if colour[w] == -1:
                colour[w] = 1 - colour[v]
                stack.append(w)
            elif colour[w] == colour[v]:
                return None
    side0 = sum(1 << v for v in range(n) if colour[v] == 0)
    return side0, ((1 << n) - 1) & ~side0


def _bits(mask: int):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def _search(n: int, succ: list[int], pred: list[int], max_states: int):
    """
    Return a Hamiltonian cycle as a vertex list starting at 0, ``None`` if
    none exists, or the ``_GAVE_UP`` sentinel if the state budget ran out.
    """
    full = (1 << n) - 1
    start = 0
    start_bit = 1
    # Dead states, encoded as (visited << shift) | vertex.
    shift = n.bit_length()
    dead: set[int] = set()
    path = [start]
    expanded = 0

    def feasible(v: int, visited: int) -> bool:
        """Every unvisited vertex must still have a way in and a way out."""
        unvisited = full & ~visited
        can_enter_from = unvisited | (1 << v)
        can_exit_to = unvisited | start_bit
        for w in _bits(unvisited):
            if not (pred[w] & can_enter_from) or not (succ[w] & can_exit_to):
                return False
        return True

    def dfs(v: int, visited: int):
        nonlocal expanded
        if visited == full:
            return path[:] if succ[v] & start_bit else None

        key = (visited << shift) | v
        if key in dead:
            return None
        expanded += 1
        if expanded > max_states:
            return _GAVE_UP

        unvisited = full & ~visited
        candidates = list(_bits(succ[v] & unvisited))
        # Warnsdorff: fewest onward options first.
        candidates.sort(key=lambda w: (succ[w] & unvisited).bit_count())

        for w in candidates:
            nv = visited | (1 << w)
            if not feasible(w, nv):
                continue
            path.append(w)
            res = dfs(w, nv)
            if res is not None:
                return res
            path.pop()

        dead.add(key)
        return None

    return dfs(start, start_bit)
