"""Station-to-station traffic impact assessment for the existing COA flow.

This remains decision support: COA timetable movements are simulated, never live
movement authority. The supplied OSM-derived Maharashtra graph is used only when
its station pair can be matched to the selected corridor.
"""
from __future__ import annotations

import csv
import heapq
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.api.data import ensure_coa_traffic_for_corridor, get_data_store
from app.db.database import SessionLocal
from app.db.models import CorridorModel
from app.domain.track_graph import build_corridor_topology
from app.schemas.train import TrainMovement


# The supplied OSM graph contains interchange links between railway lines. A
# shortest path across that graph is therefore not a valid corridor route.
# Keep the Western suburban corridor on its operating line and use the graph
# only for station coordinates and explicit block-pair evidence.
_CANONICAL_CORRIDOR_ROUTES: Dict[str, List[str]] = {
    "WR-CCG-BVI": [
        "Churchgate", "Marine Lines", "Charni Road", "Grant Road",
        "Mumbai Central", "Mahalaxmi", "Lower Parel", "Prabhadevi",
        "Dadar", "Bandra", "Khar Road", "Santa Cruz", "Vile Parle",
        "Andheri", "Jogeshwari", "Ram Mandir", "Goregaon", "Malad",
        "Kandivali", "Borivali",
    ],
}
_CANONICAL_STATION_ALIASES = {
    "Jogeshwari": "Jogeshwari (Harbour Line)",
    "Dadar": "DR",
}


def _station_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(jn|junction|station|road)\b", "", (value or "").lower()))


def _openrailwaymap_url(nodes: Dict[str, Dict[str, str]], source: str, target: str) -> Optional[str]:
    """Return an OpenRailwayMap reference URL centred on a matched segment."""
    try:
        source_lat, source_lon = float(nodes[source]["latitude"]), float(nodes[source]["longitude"])
        target_lat, target_lon = float(nodes[target]["latitude"]), float(nodes[target]["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    return ("https://www.openrailwaymap.org/?style=standard"
            f"&lat={(source_lat + target_lat) / 2:.6f}"
            f"&lon={(source_lon + target_lon) / 2:.6f}&zoom=12")


@lru_cache(maxsize=1)
def _maharashtra_network() -> Dict[str, Any]:
    root = Path(__file__).resolve().parents[3]
    folder = root / "Maharashtra_railway network GPT" / "Maharashtra_railway network GPT"
    graphml_file = folder / "railway_graph_railflow_corridor_repaired.graphml"
    nodes_file, edges_file = folder / "railway_nodes.csv", folder / "railway_edges.csv"
    nodes: Dict[str, Dict[str, str]] = {}
    by_name: Dict[str, List[str]] = {}
    edges: List[Dict[str, str]] = []
    source_label = ""
    if graphml_file.exists():
        # Prefer the repaired GraphML: it preserves OSM IDs, station metadata
        # and the repaired physical topology used by RailFlow.
        namespace = {"g": "http://graphml.graphdrawing.org/xmlns"}
        try:
            document = ET.parse(graphml_file).getroot()
            keys = {item.attrib["id"]: item.attrib.get("attr.name", item.attrib["id"])
                    for item in document.findall("g:key", namespace)}
            graph = document.find("g:graph", namespace)
            if graph is not None:
                for item in graph.findall("g:node", namespace):
                    values = {keys.get(data.attrib["key"], data.attrib["key"]): data.text or ""
                              for data in item.findall("g:data", namespace)}
                    station_id = item.attrib.get("id", "")
                    if station_id:
                        nodes[station_id] = {
                            "station_id": station_id,
                            "station_name": values.get("station_name", ""),
                            "station_code": values.get("station_code", ""),
                            "latitude": values.get("latitude", ""),
                            "longitude": values.get("longitude", ""),
                            "osm_id": values.get("osm_id", ""),
                        }
                for item in graph.findall("g:edge", namespace):
                    values = {keys.get(data.attrib["key"], data.attrib["key"]): data.text or ""
                              for data in item.findall("g:data", namespace)}
                    source, target = item.attrib.get("source", ""), item.attrib.get("target", "")
                    if source in nodes and target in nodes and source != target:
                        edges.append({"source_station_id": source, "target_station_id": target,
                                      "distance_km": values.get("distance_km") or values.get("corridor_length_km", ""),
                                      "number_of_tracks": values.get("number_of_tracks", ""),
                                      "edge_id": item.attrib.get("id", ""),
                                      "topology_basis": values.get("topology_basis", "")})
                source_label = "Repaired RailFlow GraphML (OSM-derived topology)"
        except (ET.ParseError, OSError):
            # Retain the supplied CSV as an explicit fallback if GraphML cannot
            # be read; never synthesize a replacement physical topology.
            nodes, edges = {}, []
    if not nodes and nodes_file.exists() and edges_file.exists():
        with nodes_file.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                station_id = row.get("station_id", "")
                if station_id:
                    nodes[station_id] = row
        with edges_file.open(encoding="utf-8-sig", newline="") as handle:
            edges = list(csv.DictReader(handle))
        source_label = "Supplied Maharashtra OSM-derived station/edge CSV fallback"
    for station_id, row in nodes.items():
        for name in (row.get("station_name", ""), row.get("station_code", "")):
            if key := _station_key(name):
                by_name.setdefault(key, []).append(station_id)
    adjacency: Dict[str, List[Tuple[str, float, int]]] = {}
    valid_edges: List[Dict[str, str]] = []
    for row in edges:
        source, target = row.get("source_station_id", ""), row.get("target_station_id", "")
        if source not in nodes or target not in nodes or source == target:
            continue
        try: distance = float(row.get("distance_km") or 0)
        except ValueError: distance = 0.0
        valid_edges.append(row)
        index = len(valid_edges) - 1
        adjacency.setdefault(source, []).append((target, max(distance, .1), index))
        adjacency.setdefault(target, []).append((source, max(distance, .1), index))
    return {"available": bool(nodes and valid_edges), "by_name": by_name, "nodes": nodes,
            "edges": valid_edges, "adjacency": adjacency, "source_label": source_label}


def _network_context(from_name: str, to_name: str, corridor_id: Optional[str] = None) -> Dict[str, Any]:
    """Evidence-backed physical segment and bypass candidate from supplied OSM data."""
    data = _maharashtra_network()
    source_ids, target_ids = data["by_name"].get(_station_key(from_name), []), data["by_name"].get(_station_key(to_name), [])
    if not data["available"] or not source_ids or not target_ids:
        return {"network_matched": False, "source": "corridor CSV + COA"}
    # The OSM extraction can retain a raw station node alongside the canonical
    # STN_* node. Prefer the pair that has an explicit railway edge; otherwise
    # the first name match may look isolated and hide a valid diversion.
    source, target = source_ids[0], target_ids[0]
    for candidate_source in source_ids:
        for candidate_target in target_ids:
            if any({edge.get("source_station_id"), edge.get("target_station_id")} == {candidate_source, candidate_target} for edge in data["edges"]):
                source, target = candidate_source, candidate_target
                break
        else:
            continue
        break
    direct = {i for i, edge in enumerate(data["edges"]) if {edge.get("source_station_id"), edge.get("target_station_id")} == {source, target}}
    direct_edge = data["edges"][next(iter(direct))] if direct else None
    def find_path(excluded: set[int]) -> Optional[List[str]]:
        queue: List[Tuple[float, str, List[str]]] = [(0.0, source, [source])]
        seen = {source: 0.0}
        while queue:
            cost, current, path = heapq.heappop(queue)
            if current == target: return path
            for neighbour, distance, index in data["adjacency"].get(current, []):
                if index in excluded or neighbour in path: continue
                next_cost = cost + distance
                if next_cost < seen.get(neighbour, float("inf")):
                    seen[neighbour] = next_cost
                    heapq.heappush(queue, (next_cost, neighbour, path + [neighbour]))
        return None
    normal_path, bypass = find_path(set()), find_path(direct)
    names = [data["nodes"].get(node, {}).get("station_name") or node for node in (bypass or [])]
    def serialize_nodes(path: List[str]) -> List[Dict[str, Any]]:
        return [{"station_id": node, "station_name": data["nodes"][node].get("station_name") or node,
                    "station_code": data["nodes"][node].get("station_code") or None,
                    "latitude": float(data["nodes"][node].get("latitude") or 0),
                    "longitude": float(data["nodes"][node].get("longitude") or 0)} for node in path]
    canonical_names = _CANONICAL_CORRIDOR_ROUTES.get(corridor_id or "")
    canonical_ids: List[str] = []
    if canonical_names:
        for station_name in canonical_names:
            alias = _CANONICAL_STATION_ALIASES.get(station_name)
            candidates = data["by_name"].get(_station_key(alias or station_name), [])
            if station_name == "Dadar":
                candidates = [node_id for node_id in candidates if data["nodes"].get(node_id, {}).get("station_code") == "DR"]
            if candidates:
                canonical_ids.append(candidates[0])
        if len(canonical_ids) != len(canonical_names):
            canonical_ids = []

    route_nodes = serialize_nodes(canonical_ids or normal_path or [])
    if canonical_ids:
        for node, station_name in zip(route_nodes, canonical_names or []):
            node["station_name"] = station_name
    bypass_nodes = serialize_nodes(bypass or [])
    return {"network_matched": True, "source": data["source_label"],
            "segment": {"from_station_id": source, "to_station_id": target,
                        "distance_km": float((direct_edge or {}).get("distance_km") or 0),
                        "osm_track_count": (direct_edge or {}).get("number_of_tracks") or None},
            "openrailwaymap_url": _openrailwaymap_url(data["nodes"], source, target),
            # A route is a bypass only when the blocked station pair is itself an
            # explicit physical edge. Otherwise the path may simply describe the
            # normal intermediate-station route and must not be promoted.
            "bypass_station_names": names, "bypass_nodes": bypass_nodes, "has_physical_bypass": bool(direct and bypass and len(bypass) > 2),
            "route_station_names": [node["station_name"] for node in route_nodes], "route_nodes": route_nodes}


def _has_conflict(start: datetime, end: datetime, assigned: List[Tuple[datetime, datetime]]) -> bool:
    clearance = timedelta(minutes=5)
    return any(max(start, other_start-clearance) < min(end, other_end+clearance) for other_start, other_end in assigned)


def get_corridor_track_distribution(corridor_id: str, target_date: Optional[date] = None,
    block_start: Optional[datetime] = None, block_end: Optional[datetime] = None,
    blocked_track: str = "UP", simulated_delays: Optional[Dict[str, int]] = None,
    block_from_station: Optional[str] = None, block_to_station: Optional[str] = None) -> Dict[str, Any]:
    """Extend the current COA/track-graph flow with constrained route decisions."""
    db = SessionLocal()
    try: corridor = db.query(CorridorModel).filter_by(corridor_id=corridor_id).first()
    finally: db.close()
    from_name = (corridor.from_name if corridor else None) or "Origin Station"
    to_name = (corridor.to_name if corridor else None) or "Destination Station"
    n_tracks = int((corridor.number_of_tracks if corridor else None) or 1)
    length_km = float((corridor.length_km if corridor else None) or 30.0)
    graph = build_corridor_topology(corridor_id, from_name, to_name, n_tracks, length_km)
    network = _network_context(from_name, to_name, corridor_id)
    block_from = block_from_station or from_name
    block_to = block_to_station or to_name
    block_network = _network_context(block_from, block_to)
    network["selected_block"] = {"from_station": block_from, "to_station": block_to,
                                 "network_matched": block_network.get("network_matched", False),
                                 "has_physical_bypass": block_network.get("has_physical_bypass", False),
                                 "bypass_station_names": block_network.get("bypass_station_names", []),
                                 "bypass_nodes": block_network.get("bypass_nodes", [])}
    target_date = target_date or date(2026, 9, 8)
    day_start = datetime.combine(target_date, datetime.min.time())
    block_start, block_end = block_start or day_start + timedelta(hours=1), block_end or day_start + timedelta(hours=4, minutes=30)
    if block_end <= block_start: block_end += timedelta(days=1)
    if n_tracks >= 2:
        blocked_edge_id = "UP_MID_BLOCK" if blocked_track.upper() == "UP" else "DN_MID"; graph.set_block(blocked_edge_id, True)
    else:
        blocked_edge_id = "SINGLE_MAIN_UP"; graph.set_block("SINGLE_MAIN_UP", True); graph.set_block("SINGLE_MAIN_DN", True)
    ensure_coa_traffic_for_corridor(corridor_id)
    data_store = get_data_store()
    train_lookup = {train.train_id: train for train in data_store.get("trains", []) if hasattr(train, "train_id")}
    movements: List[TrainMovement] = [m for m in data_store.get("movements", []) if m.corridor_id == corridor_id and (m.service_date == target_date or m.entry_time.date() == target_date)]
    movements.sort(key=lambda movement: movement.entry_time)
    simulated_delays, alternate_intervals, assignments, recommendations = simulated_delays or {}, [], [], []
    for movement in movements:
        injected = int(simulated_delays.get(movement.train_id, simulated_delays.get(str(getattr(movement, "train_no", "")), 0)))
        entry, exit_time = movement.entry_time + timedelta(minutes=injected), movement.exit_time + timedelta(minutes=injected)
        overlaps = max(entry, block_start) < min(exit_time, block_end)
        is_up, affected = movement.direction == "UP", False
        affected = is_up and blocked_track.upper() == "UP" or not is_up and blocked_track.upper() == "DOWN"
        scheduled = "UP Line" if is_up and n_tracks >= 2 else "DOWN Line" if n_tracks >= 2 else "Single Main Line"
        normal_path = ["UP_ENTRY", "UP_MID_BLOCK", "UP_EXIT"] if is_up and n_tracks >= 2 else ["DN_ENTRY", "DN_MID", "DN_EXIT"] if n_tracks >= 2 else ["SINGLE_MAIN_UP" if is_up else "SINGLE_MAIN_DN"]
        reasons: List[str] = []; rejected: List[str] = []
        if not overlaps or (n_tracks >= 2 and not affected):
            action, actual, delay, path, location, status = "NORMAL", scheduled, float(injected), normal_path, "Scheduled station-to-station section", "No overlap with the blocked track section."
        elif n_tracks >= 2 and not _has_conflict(entry, exit_time, alternate_intervals):
            alternate_intervals.append((entry, exit_time)); action, actual, delay = "DIVERTED_TSLW", ("DOWN Line (TSLW)" if is_up else "UP Line (TSLW)"), round(injected + 7.5, 1)
            path = ["UP_ENTRY", "CROSSOVER_X1", "DN_MID_REV", "CROSSOVER_X2", "UP_EXIT"] if is_up else ["DN_ENTRY", "CROSSOVER_X2", "UP_MID_BLOCK", "CROSSOVER_X1", "DN_EXIT"]
            location, status = "Existing crossover topology; route setting required", "Candidate TSLW diversion; controller must verify route setting and opposing traffic."
            reasons = ["Blocked running line avoided", "Adjacent track has a free simulated capacity interval", "Existing track graph has crossover connectivity", "Turnout restriction included (+7.5 min)"]
        elif block_network.get("has_physical_bypass") and not _has_conflict(entry, exit_time, alternate_intervals):
            alternate_intervals.append((entry, exit_time)); action, actual, delay, path = "DIVERTED_NETWORK", "OSM-network bypass (simulation)", round(injected + 12.0, 1), []
            location, status = " → ".join(block_network["bypass_station_names"]), "Network diversion is a simulation candidate; route, signalling and capacity require human validation."
            reasons = ["Blocked station pair avoided", "Connected bypass found in supplied OSM-derived network", "No simulated capacity conflict on the candidate path"]
        else:
            action, actual, delay = "HOLD_FOR_BLOCK", "Hold / regulate before blocked section", round(injected + max(0.0, (block_end-entry).total_seconds()/60), 1)
            path, location = (["LOOP_STA_A" if is_up else "LOOP_STA_B"] if n_tracks == 1 else []), f"{from_name if is_up else to_name} approach / available loop"
            status = "No safe diversion is proposed; regulate until block release or reschedule."
            if n_tracks == 1:
                rejected += ["No safe alternate route: the affected station-to-station section is single-track.", "Station loop is a holding location, not a bypass around the possession."]
            else: rejected.append("Adjacent-track TSLW rejected: simulated route capacity/conflict clearance is unavailable.")
            if not block_network.get("has_physical_bypass"): rejected.append("No connected physical bypass was found for this station pair in the supplied network.")
            reasons = ["Maintain the possession safety boundary", f"Next release time: {block_end.strftime('%H:%M')}", "Recommend hold, queue or reschedule for controller approval"]
        train_meta = train_lookup.get(movement.train_id)
        assignment = {"train_id": movement.train_id, "train_number": str(getattr(train_meta, "train_no", getattr(movement, "train_no", movement.train_id))), "train_name": getattr(train_meta, "train_name", f"Train {movement.train_id}"), "direction": movement.direction, "priority_class": getattr(train_meta, "priority_class", "MEDIUM"), "scheduled_entry": movement.entry_time.strftime("%H:%M"), "scheduled_exit": movement.exit_time.strftime("%H:%M"), "scheduled_track": scheduled, "actual_track": actual, "action": action, "delay_minutes": delay, "simulated_delay": injected, "location": location, "status_description": status, "path_edges": path, "overlaps_block": overlaps, "decision_reasons": reasons, "rejected_alternatives": rejected}
        assignments.append(assignment)
        if action != "NORMAL": recommendations.append({"train_number": assignment["train_number"], "action": action, "recommended": action in {"DIVERTED_TSLW", "DIVERTED_NETWORK"}, "expected_delay_minutes": delay, "reasons": reasons, "rejected_alternatives": rejected, "fallback": "HOLD / QUEUE / RESCHEDULE until block release" if action == "HOLD_FOR_BLOCK" else "HOLD if controller cannot authorise diversion"})
    diverted, held = sum(a["action"] in {"DIVERTED_TSLW", "DIVERTED_NETWORK"} for a in assignments), sum(a["action"] == "HOLD_FOR_BLOCK" for a in assignments)
    total_delay = sum(a["delay_minutes"] for a in assignments)
    return {"corridor_id": corridor_id, "corridor_name": f"{from_name} – {to_name}", "from_station": from_name, "to_station": to_name, "number_of_tracks": n_tracks, "is_single_track": n_tracks == 1, "length_km": length_km, "planning_date": target_date.isoformat(), "data_mode": "SIMULATION — timetable-derived movement; not live train telemetry", "network_context": network, "active_block": {"start_time": block_start.strftime("%H:%M"), "end_time": block_end.strftime("%H:%M"), "duration_minutes": int((block_end-block_start).total_seconds()/60), "blocked_track": blocked_track, "blocked_edge_id": blocked_edge_id, "from_station": block_from, "to_station": block_to}, "topology": graph.to_dict(), "train_assignments": assignments, "recommendations": recommendations, "metrics": {"total_trains": len(assignments), "diverted_tslw_count": diverted, "regulated_loop_count": held, "held_count": held, "avg_delay_minutes": round(total_delay/max(1,len(assignments)),1), "throughput_efficiency_pct": round(100*(len(assignments)-held)/max(1,len(assignments)),1)}}
