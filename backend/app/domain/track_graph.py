"""
Track Topology Graph — Directed Graph Model for Railway Track & Yard Networks.

Models stations, running tracks, crossover turnouts (switches), and station loop lines.
Supports dynamic rerouting under maintenance possessions:
- Double/Multi-track: Temporary Single Line Working (TSLW) via crossover turnouts.
- Single-track: Crossing station loop line stabling (Clear Standing Room: 686m).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class TrackType(str, Enum):
    RUNNING_MAIN = "RUNNING_MAIN"
    CROSSOVER_TURNOUT = "CROSSOVER_TURNOUT"
    STATION_LOOP = "STATION_LOOP"
    SIDING = "SIDING"


class TrackDirection(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    BIDIRECTIONAL = "BIDIRECTIONAL"


@dataclass
class TrackNode:
    node_id: str
    label: str
    node_type: str  # STATION, SWITCH, LOOP_ENTRY, BLOCK_BOUNDARY
    station_code: Optional[str] = None
    km_mark: float = 0.0
    x_rel: float = 0.0  # 0.0 to 1.0 for UI layout
    y_rel: float = 0.0  # relative vertical lane


@dataclass
class TrackEdge:
    edge_id: str
    from_node: str
    to_node: str
    track_type: TrackType
    direction: TrackDirection
    track_name: str
    length_km: float = 5.0
    max_speed_kmh: float = 100.0
    turnout_speed_kmh: float = 30.0  # standard IR 1-in-12 turnout limit
    is_blocked: bool = False
    capacity: int = 1
    current_occupants: List[str] = field(default_factory=list)

    @property
    def traversal_time_minutes(self) -> float:
        speed = self.turnout_speed_kmh if self.track_type == TrackType.CROSSOVER_TURNOUT else self.max_speed_kmh
        if speed <= 0:
            return 999.0
        return round((self.length_km / speed) * 60.0, 2)


class TrackTopologyGraph:
    """
    Directed Graph for a corridor section.
    Encapsulates stations, running tracks, crossovers, and loop sidings.
    """

    def __init__(self, corridor_id: str, name: str, number_of_tracks: int = 2):
        self.corridor_id = corridor_id
        self.name = name
        self.number_of_tracks = max(1, number_of_tracks)
        self.is_single_track = self.number_of_tracks == 1
        self.nodes: Dict[str, TrackNode] = {}
        self.edges: Dict[str, TrackEdge] = {}
        self.adjacency: Dict[str, List[str]] = {}

    def add_node(self, node: TrackNode):
        self.nodes[node.node_id] = node
        if node.node_id not in self.adjacency:
            self.adjacency[node.node_id] = []

    def add_edge(self, edge: TrackEdge):
        self.edges[edge.edge_id] = edge
        if edge.from_node not in self.adjacency:
            self.adjacency[edge.from_node] = []
        self.adjacency[edge.from_node].append(edge.edge_id)

    def set_block(self, edge_id: str, blocked: bool = True):
        """Marks a track segment as under active maintenance possession."""
        if edge_id in self.edges:
            self.edges[edge_id].is_blocked = blocked

    def find_path(self, start_node: str, end_node: str, avoid_blocked: bool = True) -> Optional[List[str]]:
        """
        BFS/Dijkstra shortest path between two nodes.
        Returns list of edge_ids forming the optimal route.
        """
        import heapq

        queue: List[Tuple[float, str, List[str]]] = [(0.0, start_node, [])]
        visited: Dict[str, float] = {start_node: 0.0}

        while queue:
            cost, current, path = heapq.heappop(queue)
            if current == end_node:
                return path

            for edge_id in self.adjacency.get(current, []):
                edge = self.edges[edge_id]
                if avoid_blocked and edge.is_blocked:
                    continue

                new_cost = cost + edge.traversal_time_minutes
                neighbor = edge.to_node

                if neighbor not in visited or new_cost < visited[neighbor]:
                    visited[neighbor] = new_cost
                    heapq.heappush(queue, (new_cost, neighbor, path + [edge_id]))

        return None

    def calculate_path_metrics(self, edge_ids: List[str]) -> Tuple[float, float, bool]:
        """
        Returns (total_time_minutes, total_length_km, used_crossover).
        """
        total_time = 0.0
        total_length = 0.0
        used_crossover = False

        for eid in edge_ids:
            if eid in self.edges:
                e = self.edges[eid]
                total_time += e.traversal_time_minutes
                total_length += e.length_km
                if e.track_type == TrackType.CROSSOVER_TURNOUT:
                    used_crossover = True

        return round(total_time, 2), round(total_length, 2), used_crossover

    def to_dict(self) -> dict:
        """Serializes the graph topology for frontend rendering."""
        return {
            "corridor_id": self.corridor_id,
            "name": self.name,
            "number_of_tracks": self.number_of_tracks,
            "is_single_track": self.is_single_track,
            "nodes": [
                {
                    "node_id": n.node_id,
                    "label": n.label,
                    "node_type": n.node_type,
                    "station_code": n.station_code,
                    "km_mark": n.km_mark,
                    "x_rel": n.x_rel,
                    "y_rel": n.y_rel,
                }
                for n in self.nodes.values()
            ],
            "edges": [
                {
                    "edge_id": e.edge_id,
                    "from_node": e.from_node,
                    "to_node": e.to_node,
                    "track_type": e.track_type.value,
                    "direction": e.direction.value,
                    "track_name": e.track_name,
                    "length_km": e.length_km,
                    "max_speed_kmh": e.max_speed_kmh,
                    "turnout_speed_kmh": e.turnout_speed_kmh,
                    "is_blocked": e.is_blocked,
                    "traversal_time_minutes": e.traversal_time_minutes,
                }
                for e in self.edges.values()
            ],
        }


def build_corridor_topology(
    corridor_id: str,
    from_name: str,
    to_name: str,
    number_of_tracks: int = 2,
    length_km: float = 30.0,
) -> TrackTopologyGraph:
    """
    Constructs an Indian Railways standard track layout for any corridor:
    - If number_of_tracks >= 2: Double-track with Facing & Trailing crossovers.
    - If number_of_tracks == 1: Single-track with standard 686m Station Loop lines.
    """
    graph = TrackTopologyGraph(corridor_id, f"{from_name} – {to_name}", number_of_tracks)
    len_km = max(10.0, length_km or 30.0)

    if number_of_tracks >= 2:
        # ── Double / Multi-Track Layout with Crossover Switches ─────────────
        # Nodes
        graph.add_node(TrackNode("STA_A_UP", f"{from_name} (UP)", "STATION", from_name[:4], 0.0, 0.05, 0.25))
        graph.add_node(TrackNode("STA_A_DN", f"{from_name} (DOWN)", "STATION", from_name[:4], 0.0, 0.05, 0.75))

        graph.add_node(TrackNode("SW_X1_UP", "Facing Switch X-1 (UP)", "SWITCH", None, len_km * 0.2, 0.25, 0.25))
        graph.add_node(TrackNode("SW_X1_DN", "Facing Switch X-1 (DN)", "SWITCH", None, len_km * 0.2, 0.25, 0.75))

        graph.add_node(TrackNode("BLK_ZONE_UP", "Block Zone (UP Line)", "BLOCK_BOUNDARY", None, len_km * 0.5, 0.50, 0.25))
        graph.add_node(TrackNode("BLK_ZONE_DN", "Running Zone (DOWN Line)", "BLOCK_BOUNDARY", None, len_km * 0.5, 0.50, 0.75))

        graph.add_node(TrackNode("SW_X2_UP", "Trailing Switch X-2 (UP)", "SWITCH", None, len_km * 0.8, 0.75, 0.25))
        graph.add_node(TrackNode("SW_X2_DN", "Trailing Switch X-2 (DN)", "SWITCH", None, len_km * 0.8, 0.75, 0.75))

        graph.add_node(TrackNode("STA_B_UP", f"{to_name} (UP)", "STATION", to_name[:4], len_km, 0.95, 0.25))
        graph.add_node(TrackNode("STA_B_DN", f"{to_name} (DOWN)", "STATION", to_name[:4], len_km, 0.95, 0.75))

        # Main Track Edges (UP)
        graph.add_edge(TrackEdge("UP_ENTRY", "STA_A_UP", "SW_X1_UP", TrackType.RUNNING_MAIN, TrackDirection.UP, "UP Main Line", len_km * 0.2, 100))
        graph.add_edge(TrackEdge("UP_MID_BLOCK", "SW_X1_UP", "SW_X2_UP", TrackType.RUNNING_MAIN, TrackDirection.UP, "UP Block Section", len_km * 0.6, 100))
        graph.add_edge(TrackEdge("UP_EXIT", "SW_X2_UP", "STA_B_UP", TrackType.RUNNING_MAIN, TrackDirection.UP, "UP Main Line", len_km * 0.2, 100))

        # Main Track Edges (DOWN)
        graph.add_edge(TrackEdge("DN_EXIT", "SW_X1_DN", "STA_A_DN", TrackType.RUNNING_MAIN, TrackDirection.DOWN, "DOWN Main Line", len_km * 0.2, 100))
        graph.add_edge(TrackEdge("DN_MID", "SW_X2_DN", "SW_X1_DN", TrackType.RUNNING_MAIN, TrackDirection.DOWN, "DOWN Main Section", len_km * 0.6, 100))
        graph.add_edge(TrackEdge("DN_ENTRY", "STA_B_DN", "SW_X2_DN", TrackType.RUNNING_MAIN, TrackDirection.DOWN, "DOWN Main Line", len_km * 0.2, 100))

        # TSLW Bi-directional support on DOWN line
        graph.add_edge(TrackEdge("DN_MID_REV", "SW_X1_DN", "SW_X2_DN", TrackType.RUNNING_MAIN, TrackDirection.BIDIRECTIONAL, "DOWN Line (TSLW Mode)", len_km * 0.6, 75))

        # Crossover Turnouts (1 in 12 Turnout Switches connecting UP and DOWN)
        graph.add_edge(TrackEdge("CROSSOVER_X1", "SW_X1_UP", "SW_X1_DN", TrackType.CROSSOVER_TURNOUT, TrackDirection.BIDIRECTIONAL, "Crossover Switch X-1", 0.3, 30, 30))
        graph.add_edge(TrackEdge("CROSSOVER_X2", "SW_X2_DN", "SW_X2_UP", TrackType.CROSSOVER_TURNOUT, TrackDirection.BIDIRECTIONAL, "Crossover Switch X-2", 0.3, 30, 30))

    else:
        # ── Single-Track Layout with Station Loop Lines (CSR 686m) ──────────
        # Nodes
        graph.add_node(TrackNode("STA_A_MAIN", f"{from_name} (Main)", "STATION", from_name[:4], 0.0, 0.08, 0.50))
        graph.add_node(TrackNode("STA_A_LOOP", f"{from_name} (Loop 1)", "LOOP_ENTRY", from_name[:4], 0.0, 0.15, 0.20))

        graph.add_node(TrackNode("BLK_ZONE_SINGLE", "Single Line Block Section", "BLOCK_BOUNDARY", None, len_km * 0.5, 0.50, 0.50))

        graph.add_node(TrackNode("STA_B_LOOP", f"{to_name} (Loop 1)", "LOOP_ENTRY", to_name[:4], len_km, 0.85, 0.20))
        graph.add_node(TrackNode("STA_B_MAIN", f"{to_name} (Main)", "STATION", to_name[:4], len_km, 0.92, 0.50))

        # Running Main Edges
        graph.add_edge(TrackEdge("SINGLE_MAIN_UP", "STA_A_MAIN", "STA_B_MAIN", TrackType.RUNNING_MAIN, TrackDirection.UP, "Single Main Line (UP)", len_km, 90))
        graph.add_edge(TrackEdge("SINGLE_MAIN_DN", "STA_B_MAIN", "STA_A_MAIN", TrackType.RUNNING_MAIN, TrackDirection.DOWN, "Single Main Line (DOWN)", len_km, 90))

        # Station Loop Lines (Standard IR 686m Clear Standing Room)
        graph.add_edge(TrackEdge("LOOP_STA_A", "STA_A_MAIN", "STA_A_LOOP", TrackType.STATION_LOOP, TrackDirection.BIDIRECTIONAL, f"{from_name} Loop Line 1 (686m)", 0.7, 15, 15))
        graph.add_edge(TrackEdge("LOOP_STA_A_EXIT", "STA_A_LOOP", "STA_A_MAIN", TrackType.STATION_LOOP, TrackDirection.BIDIRECTIONAL, f"{from_name} Loop Exit", 0.7, 15, 15))

        graph.add_edge(TrackEdge("LOOP_STA_B", "STA_B_MAIN", "STA_B_LOOP", TrackType.STATION_LOOP, TrackDirection.BIDIRECTIONAL, f"{to_name} Loop Line 1 (686m)", 0.7, 15, 15))
        graph.add_edge(TrackEdge("LOOP_STA_B_EXIT", "STA_B_LOOP", "STA_B_MAIN", TrackType.STATION_LOOP, TrackDirection.BIDIRECTIONAL, f"{to_name} Loop Exit", 0.7, 15, 15))

    return graph
