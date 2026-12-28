"""Offline network topology and shortest-path routing analysis (Python 3.10+)."""
from __future__ import annotations
import argparse
import heapq
import json
import math
import unittest
import sys
from pathlib import Path

DEMO = {"nodes": ["A", "B", "C", "D", "E"],
        "links": [["A", "B", 2], ["A", "C", 5], ["B", "C", 1],
                  ["B", "D", 6], ["C", "D", 2], ["D", "E", 1], ["C", "E", 7]]}


def graph_from(data):
    """Build an undirected weighted topology; reject ambiguous duplicate links."""
    nodes = data["nodes"]
    if not nodes or any(not isinstance(n, str) or not n for n in nodes):
        raise ValueError("nodes must be nonempty strings")
    if len(set(nodes)) != len(nodes):
        raise ValueError("duplicate node")
    graph = {n: {} for n in nodes}
    for link in data["links"]:
        if len(link) != 3:
            raise ValueError("link format: [source, destination, positive cost]")
        a, b, cost = link
        if a not in graph or b not in graph or a == b:
            raise ValueError("unknown endpoint or self-loop")
        if (not isinstance(cost, (int, float)) or isinstance(cost, bool)
                or not math.isfinite(cost) or cost <= 0):
            raise ValueError("link costs must be positive finite numbers")
        if b in graph[a]:
            raise ValueError("duplicate link")
        graph[a][b] = graph[b][a] = cost
    return graph


def shortest_paths(graph, source):
    """Dijkstra with lexicographic path tie-breaking and a min heap."""
    if source not in graph:
        raise ValueError(f"unknown source: {source}")
    best = {source: (0, (source,))}
    queue = [(0, (source,), source)]
    while queue:
        distance, path, node = heapq.heappop(queue)
        if best[node] != (distance, path):
            continue
        for neighbor, cost in graph[node].items():
            candidate = distance + cost, path + (neighbor,)
            if neighbor not in best or candidate < best[neighbor]:
                best[neighbor] = candidate
                heapq.heappush(queue, (*candidate, neighbor))
    return {n: {"cost": best[n][0], "path": list(best[n][1]),
                "next_hop": best[n][1][1] if n != source else None}
            if n in best else {"cost": None, "path": [], "next_hop": None}
            for n in sorted(graph)}


def distance_vector(graph):
    """Synchronous distance-vector convergence using previous-round estimates.

    This is an offline idealized model, without message loss or timers.
    """
    nodes = sorted(graph)
    distances = {a: {b: 0 if a == b else math.inf for b in nodes} for a in nodes}
    for a in nodes:
        distances[a].update(graph[a])
    rounds = 0
    while True:
        updated = {}
        for a in nodes:
            updated[a] = {}
            for b in nodes:
                updated[a][b] = min(
                    distances[a][b],
                    min((cost + distances[n][b] for n, cost in graph[a].items()),
                        default=math.inf))
        if updated == distances:
            break
        distances = updated
        rounds += 1
        if rounds >= len(nodes):
            raise RuntimeError("unexpected convergence failure")
    return {"rounds": rounds, "costs": {
        a: {b: None if math.isinf(d) else d for b, d in row.items()}
        for a, row in distances.items()}}


def fail_link(graph, a, b):
    if a not in graph or b not in graph[a]:
        raise ValueError(f"unknown link {a}-{b}")
    changed = {n: dict(edges) for n, edges in graph.items()}
    del changed[a][b]
    del changed[b][a]
    return changed


def failure_report(graph, a, b):
    changed = fail_link(graph, a, b)
    affected = []
    for source in sorted(graph):
        before, after = shortest_paths(graph, source), shortest_paths(changed, source)
        for dest in sorted(graph):
            if before[dest]["path"] != after[dest]["path"]:
                affected.append({"source": source, "destination": dest,
                                 "before": before[dest], "after": after[dest]})
    return {"failed_link": [a, b], "affected_ordered_routes": len(affected),
            "routes": affected}


class Tests(unittest.TestCase):
    def setUp(self):
        self.graph = graph_from(DEMO)

    def test_shortest_route(self):
        r = shortest_paths(self.graph, "A")["E"]
        self.assertEqual(r, {"cost": 6, "path": ["A", "B", "C", "D", "E"],
                             "next_hop": "B"})

    def test_cross_validation(self):
        dv = distance_vector(self.graph)["costs"]
        for source in self.graph:
            self.assertEqual(dv[source], {n: r["cost"] for n, r
                                          in shortest_paths(self.graph, source).items()})

    def test_disconnected(self):
        g = graph_from({"nodes": ["a", "b"], "links": []})
        self.assertIsNone(shortest_paths(g, "a")["b"]["cost"])
        self.assertIsNone(distance_vector(g)["costs"]["a"]["b"])

    def test_failure(self):
        g = fail_link(self.graph, "B", "C")
        self.assertEqual(shortest_paths(g, "A")["E"]["cost"], 8)
        self.assertIn("C", self.graph["B"])

    def test_tie(self):
        g = graph_from({"nodes": ["a", "b", "c", "d"],
                        "links": [["a", "c", 1], ["a", "b", 1],
                                  ["c", "d", 1], ["b", "d", 1]]})
        self.assertEqual(shortest_paths(g, "a")["d"]["path"], ["a", "b", "d"])

    def test_invalid(self):
        for links in ([["A", "B", 0]], [["A", "Z", 1]],
                      [["A", "B", 1], ["B", "A", 2]]):
            with self.assertRaises(ValueError):
                graph_from({"nodes": ["A", "B"], "links": links})

    def test_failure_disconnects(self):
        g = graph_from({"nodes": ["a", "b"], "links": [["a", "b", 1]]})
        r = failure_report(g, "a", "b")
        self.assertEqual(r["affected_ordered_routes"], 2)
        self.assertTrue(all(x["after"]["cost"] is None for x in r["routes"]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--topology", type=Path, help="JSON topology; demo if omitted")
    p.add_argument("--source", help="source node; first node by default")
    p.add_argument("--fail", nargs=2, metavar=("A", "B"), help="simulate link removal")
    p.add_argument("--output", type=Path, help="write JSON report")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        data = json.loads(args.topology.read_text(encoding="utf-8")) if args.topology else DEMO
        g = graph_from(data)
        source = args.source or next(iter(g))
        report = {"source": source, "routes": shortest_paths(g, source),
                  "distance_vector": distance_vector(g)}
        if args.fail:
            report["failure"] = failure_report(g, *args.fail)
        output = json.dumps(report, indent=2, allow_nan=False)
        if args.output:
            args.output.write_text(output + "\n", encoding="utf-8")
        else:
            print(output)
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
