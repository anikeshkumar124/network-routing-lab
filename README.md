# Network Routing Lab

An offline simulator that compares link-state shortest-path routing with idealized distance-vector convergence and analyzes network link failures.

## Capabilities

- Dijkstra shortest paths, costs, and next hops for an arbitrary undirected topology.
- Deterministic tie-breaking for equal-cost routes.
- Synchronous distance-vector calculation with a convergence-round count.
- Link-failure impact reports across all ordered source/destination pairs, including disconnected routes.
- JSON input and output, input validation, and seven unit tests.

## Run

Python 3.10+; no dependencies.

```sh
python routing.py --self-test
python routing.py --source A
python routing.py --source A --fail B C --output report.json
```

Create a custom `topology.json` file:

```json
{
  "nodes": ["A", "B", "C", "D"],
  "links": [["A", "B", 2], ["A", "C", 5], ["B", "C", 1], ["C", "D", 2]]
}
```

```sh
python routing.py --topology topology.json --source A --fail B C
```

## Architecture

Topology validation → weighted adjacency map → Dijkstra and distance-vector engines → route table and failure analysis → JSON report.

Dijkstra uses a priority queue. Distance-vector iterations exchange previous-round cost estimates; direct links are known initially. The test suite cross-checks converged costs against Dijkstra. Costs are positive finite numbers; unreachable destinations use JSON null and an empty path.

## Limitations

This is a teaching simulator, not an implementation of OSPF, BGP or RIP. It models static, symmetric link costs and analyzes failures by recomputing routes from scratch; it does not model real packet forwarding, routing protocol timers or count-to-infinity. It does not interact with live networks. AI-assisted implementation; validate results before research use.
