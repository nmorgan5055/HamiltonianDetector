"""Tests for the Hamiltonian cycle solver.  Run with:  python -m unittest"""

from __future__ import annotations

import itertools
import random
import unittest

from hamiltonian import find_hamiltonian_cycle


def brute_force(n, edges) -> bool:
    """Reference answer by trying every permutation (small n only)."""
    if n < 2:
        return False
    arcs = {}
    for i, (u, v, directed) in enumerate(edges):
        if u == v:
            continue
        arcs.setdefault((u, v), set()).add(i)
        if not directed:
            arcs.setdefault((v, u), set()).add(i)
    if n == 2:
        return any(a != b for a in arcs.get((0, 1), ()) for b in arcs.get((1, 0), ()))
    for perm in itertools.permutations(range(1, n)):
        order = (0, *perm)
        if all((order[i], order[(i + 1) % n]) in arcs for i in range(n)):
            return True
    return False


def assert_valid_cycle(tc: unittest.TestCase, n, edges, result) -> None:
    tc.assertTrue(result.found)
    tc.assertEqual(sorted(result.cycle), list(range(n)))
    tc.assertEqual(len(result.edges), n)
    tc.assertEqual(len(set(result.edges)), n, "an edge was used twice")
    for i, e in enumerate(result.edges):
        a, b = result.cycle[i], result.cycle[(i + 1) % n]
        u, v, directed = edges[e]
        ok = (u, v) == (a, b) or (not directed and (v, u) == (a, b))
        tc.assertTrue(ok, f"edge {e}={edges[e]} cannot take {a}->{b}")


def undirected(pairs):
    return [(u, v, False) for u, v in pairs]


def directed(pairs):
    return [(u, v, True) for u, v in pairs]


class KnownGraphs(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertFalse(find_hamiltonian_cycle(0, []).found)
        self.assertFalse(find_hamiltonian_cycle(1, []).found)

    def test_triangle(self):
        edges = undirected([(0, 1), (1, 2), (2, 0)])
        assert_valid_cycle(self, 3, edges, find_hamiltonian_cycle(3, edges))

    def test_path_has_no_cycle(self):
        r = find_hamiltonian_cycle(3, undirected([(0, 1), (1, 2)]))
        self.assertFalse(r.found)
        self.assertEqual(r.culprit, 0)  # leaf node

    def test_isolated_node(self):
        r = find_hamiltonian_cycle(4, undirected([(0, 1), (1, 2), (2, 0)]))
        self.assertFalse(r.found)
        self.assertEqual(r.culprit, 3)

    def test_two_nodes_single_undirected_edge(self):
        self.assertFalse(find_hamiltonian_cycle(2, undirected([(0, 1)])).found)

    def test_two_nodes_two_directed_edges(self):
        edges = directed([(0, 1), (1, 0)])
        assert_valid_cycle(self, 2, edges, find_hamiltonian_cycle(2, edges))

    def test_two_nodes_mixed(self):
        edges = [(0, 1, False), (1, 0, True)]
        assert_valid_cycle(self, 2, edges, find_hamiltonian_cycle(2, edges))

    def test_directed_cycle_wrong_way(self):
        # 0->1->2->0 exists, but one arc is reversed: 0->1, 1->2, 0->2
        r = find_hamiltonian_cycle(3, directed([(0, 1), (1, 2), (0, 2)]))
        self.assertFalse(r.found)

    def test_disconnected(self):
        edges = undirected([(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)])
        r = find_hamiltonian_cycle(6, edges)
        self.assertFalse(r.found)
        self.assertIn("strongly connected", r.reason)

    def test_petersen_graph_has_none(self):
        outer = [(i, (i + 1) % 5) for i in range(5)]
        spokes = [(i, i + 5) for i in range(5)]
        inner = [(5 + i, 5 + (i + 2) % 5) for i in range(5)]
        r = find_hamiltonian_cycle(10, undirected(outer + spokes + inner))
        self.assertFalse(r.found)
        self.assertFalse(r.gave_up)

    def test_dodecahedron_has_one(self):
        # Hamilton's original "Icosian game" graph (20 vertices, 3-regular).
        pairs = [
            (0, 1), (1, 2), (2, 3), (3, 4), (4, 0),
            (0, 5), (1, 6), (2, 7), (3, 8), (4, 9),
            (5, 10), (10, 6), (6, 11), (11, 7), (7, 12),
            (12, 8), (8, 13), (13, 9), (9, 14), (14, 5),
            (10, 15), (11, 16), (12, 17), (13, 18), (14, 19),
            (15, 16), (16, 17), (17, 18), (18, 19), (19, 15),
        ]
        edges = undirected(pairs)
        assert_valid_cycle(self, 20, edges, find_hamiltonian_cycle(20, edges))

    def test_self_loops_ignored(self):
        edges = undirected([(0, 0), (0, 1), (1, 2), (2, 0)])
        assert_valid_cycle(self, 3, edges, find_hamiltonian_cycle(3, edges))

    def test_large_cycle(self):
        n = 40
        edges = undirected([(i, (i + 1) % n) for i in range(n)])
        assert_valid_cycle(self, n, edges, find_hamiltonian_cycle(n, edges))

    def test_unbalanced_bipartite(self):
        pairs = [(a, 9 + b) for a in range(9) for b in range(10)]
        r = find_hamiltonian_cycle(19, undirected(pairs))
        self.assertFalse(r.found)
        self.assertIn("bipartite", r.reason)

    def test_balanced_bipartite(self):
        pairs = [(a, 6 + b) for a in range(6) for b in range(6)]
        edges = undirected(pairs)
        assert_valid_cycle(self, 12, edges, find_hamiltonian_cycle(12, edges))

    def test_gives_up_on_budget(self):
        # The Petersen graph has no Ham. cycle but passes every cheap check,
        # so the search has to do real work for it.
        outer = [(i, (i + 1) % 5) for i in range(5)]
        spokes = [(i, i + 5) for i in range(5)]
        inner = [(5 + i, 5 + (i + 2) % 5) for i in range(5)]
        r = find_hamiltonian_cycle(10, undirected(outer + spokes + inner),
                                   max_states=5)
        self.assertFalse(r.found)
        self.assertTrue(r.gave_up)

    def test_bad_endpoint(self):
        with self.assertRaises(ValueError):
            find_hamiltonian_cycle(2, [(0, 5, False)])


class RandomAgainstBruteForce(unittest.TestCase):
    def test_random_graphs(self):
        rng = random.Random(1234)
        for _ in range(600):
            n = rng.randint(2, 7)
            m = rng.randint(0, n * (n - 1))
            edges = [
                (rng.randrange(n), rng.randrange(n), rng.random() < 0.5)
                for _ in range(m)
            ]
            result = find_hamiltonian_cycle(n, edges)
            expected = brute_force(n, edges)
            with self.subTest(n=n, edges=edges):
                self.assertEqual(result.found, expected)
                if expected:
                    assert_valid_cycle(self, n, edges, result)


if __name__ == "__main__":
    unittest.main()
