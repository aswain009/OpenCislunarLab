# Astrodynamics functions
from __future__ import annotations
from typing import Dict, Tuple, List
import networkx as nx
from sim.core.astrodynamics_orbit import hohmann_delta_v, earth_moon_transfer_delta_v

def route_delta_v(routes: List[Dict[str, float]], origin: str, destination: str) -> float:
    g = nx.DiGraph()
    for r in routes:
        g.add_edge(r["from"], r["to"], weight=r["delta_v_m_s"])
    try:
        path = nx.shortest_path(g, origin, destination, weight="weight")
    except nx.NetworkXNoPath:
        raise ValueError(f"No route from {origin} to {destination}")
    total = 0.0
    for u, v in zip(path[:-1], path[1:]):
        total += g[u][v]["weight"]
    return total

# Optionally use poliastro for orbital delta-v if route specifies 'orbit' type

def route_delta_v_physics(routes: List[Dict], origin: str, destination: str) -> float:
    """
    Computes delta-v using poliastro for orbital transfers if route type is 'orbit',
    otherwise falls back to networkx graph sum.
    """
    g = nx.DiGraph()
    for r in routes:
        g.add_edge(r["from"], r["to"], weight=r["delta_v_m_s"])
    try:
        path = nx.shortest_path(g, origin, destination, weight="weight")
    except nx.NetworkXNoPath:
        raise ValueError(f"No route from {origin} to {destination}")
    total = 0.0
    for u, v in zip(path[:-1], path[1:]):
        edge = next((r for r in routes if r["from"] == u and r["to"] == v), None)
        if edge and edge.get("type") == "orbit":
            # Use poliastro for orbital transfer
            r1 = edge.get("r1_km")
            r2 = edge.get("r2_km")
            if r1 and r2:
                total += hohmann_delta_v(r1, r2)
            else:
                total += g[u][v]["weight"]
        elif edge and edge.get("type") == "earth_moon":
            total += earth_moon_transfer_delta_v()
        else:
            total += g[u][v]["weight"]
    return total
