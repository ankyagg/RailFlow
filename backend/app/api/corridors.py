"""
Corridors API — serves geodata for the Maharashtra corridor map.

The network endpoint uses the repaired GraphML topology for complete station
and edge coverage, enriched with live task counts from the in-memory store.
The corridor CSV remains the task and fallback source when GraphML is absent.
"""

import os
import csv
import xml.etree.ElementTree as ET
from fastapi import APIRouter, Depends
from pathlib import Path
from typing import List, Optional
from app.auth.jwt_handler import get_current_user, require_system

router = APIRouter()

# Path to the raw corridor CSV (relative to repo root)
_CSV_PATH = os.path.join(
    os.path.dirname(__file__),  # backend/app/api/
    "..", "..", "..",            # → repo root
    "data", "raw", "corridors_maharashtra_with_locals.csv",
)
_CSV_PATH = os.path.abspath(_CSV_PATH)
_GRAPHML_PATH = Path(__file__).resolve().parents[3] / "Maharashtra_railway network GPT" / "Maharashtra_railway network GPT" / "railway_graph_railflow_corridor_repaired.graphml"

_GRAPHML_NAMESPACE = {"g": "http://graphml.graphdrawing.org/xmlns"}

_corridor_cache: Optional[List[dict]] = None
_cache_mtime: float = 0.0


def _load_corridors(force_reload: bool = False) -> List[dict]:
    """Load and cache corridor geodata from CSV, automatically invalidating if CSV is updated on disk."""
    global _corridor_cache, _cache_mtime
    if not os.path.exists(_CSV_PATH):
        return []

    try:
        mtime = os.path.getmtime(_CSV_PATH)
    except Exception:
        mtime = 0.0

    if not force_reload and _corridor_cache is not None and mtime == _cache_mtime:
        return _corridor_cache

    # CSV has one row per (corridor_id × day_of_week) — deduplicate by corridor_id,
    # keeping the first encountered row's geometry/metadata.
    seen_ids: set = set()
    corridors = []
    with open(_CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = row.get("corridor_id", "").strip()
            if not cid or cid in seen_ids:
                continue
            try:
                corridors.append({
                    "corridor_id": cid,
                    "from_code": row["from_station_code"],
                    "from_name": row["from_station_name"],
                    "to_code": row["to_station_code"],
                    "to_name": row["to_station_name"],
                    "zone": row.get("zone_code", ""),
                    "division": row.get("division", ""),
                    "length_km": _safe_float(row.get("length_km")),
                    "from_lat": _safe_float(row.get("from_latitude")),
                    "from_lng": _safe_float(row.get("from_longitude")),
                    "to_lat": _safe_float(row.get("to_latitude")),
                    "to_lng": _safe_float(row.get("to_longitude")),
                    "state": row.get("state", "Maharashtra"),
                    "total_trains": _safe_int(row.get("total_train_count")),
                    "is_bidirectional": row.get("is_bidirectional", "TRUE").upper() == "TRUE",
                    "number_of_tracks": _safe_int(row.get("number_of_tracks", "1")) or 1,
                    "track_type": row.get("track_type", "").strip() or None,
                    "electrification": row.get("electrification", "").strip() or None,
                    "max_speed_kmph": _safe_int(row.get("max_speed_kmph", "")) or None,
                    "infrastructure_data_source": row.get("infrastructure_data_source", "").strip() or None,
                })
                seen_ids.add(cid)
            except Exception:
                continue

    _corridor_cache = corridors
    _cache_mtime = mtime
    return corridors


def _safe_float(v) -> Optional[float]:
    try:
        return float(v) if v and v.strip() else None
    except Exception:
        return None


def _safe_int(v) -> int:
    try:
        return int(float(v)) if v and v.strip() else 0
    except Exception:
        return 0


@router.post("/reload", dependencies=[Depends(require_system("coa"))], summary="Force-reload corridors from the updated CSV file")
def reload_corridors():
    """Force evicts the in-memory corridor cache and reloads from CSV."""
    corridors = _load_corridors(force_reload=True)
    return {
        "status": "reloaded",
        "count": len(corridors),
        "message": f"Successfully reloaded {len(corridors)} corridors from CSV",
    }


@router.get("/", dependencies=[Depends(get_current_user)], summary="List all Maharashtra corridor segments with geodata")
def list_corridors(state: str = "Maharashtra"):
    """
    Returns all corridor segments from corridors_maharashtra_with_locals.csv,
    enriched with live task counts from the in-memory data store.
    """
    from app.api.data import get_data_store

    corridors = _load_corridors()
    store = get_data_store()
    tasks = store.get("tasks", [])

    # Build per-corridor task counts
    task_counts: dict = {}
    critical_counts: dict = {}
    for task in tasks:
        cid = task.corridor_id
        task_counts[cid] = task_counts.get(cid, 0) + 1
        if task.severity.value in ("CRITICAL", "HIGH"):
            critical_counts[cid] = critical_counts.get(cid, 0) + 1

    enriched = []
    for c in corridors:
        cid = c["corridor_id"]
        total = task_counts.get(cid, 0)
        critical = critical_counts.get(cid, 0)

        # Urgency level for map colour coding
        if critical >= 2:
            urgency = "CRITICAL"
        elif critical == 1 or total >= 3:
            urgency = "HIGH"
        elif total >= 1:
            urgency = "MEDIUM"
        else:
            urgency = "LOW"

        enriched.append({
            **c,
            "task_count": total,
            "critical_task_count": critical,
            "urgency_level": urgency,
        })

    return {
        "count": len(enriched),
        "corridors": enriched,
    }


@router.get("/geojson", dependencies=[Depends(get_current_user)], summary="GeoJSON FeatureCollection of all corridor segments")
def corridors_geojson():
    """
    Returns a GeoJSON FeatureCollection suitable for Leaflet rendering.
    Each segment is a LineString from (from_lat, from_lng) to (to_lat, to_lng).
    """
    from app.api.data import get_data_store

    corridors = _load_corridors()
    store = get_data_store()
    tasks = store.get("tasks", [])

    task_counts: dict = {}
    critical_counts: dict = {}
    for task in tasks:
        cid = task.corridor_id
        task_counts[cid] = task_counts.get(cid, 0) + 1
        if task.severity.value in ("CRITICAL", "HIGH"):
            critical_counts[cid] = critical_counts.get(cid, 0) + 1

    features = []
    for c in corridors:
        if not all([c["from_lat"], c["from_lng"], c["to_lat"], c["to_lng"]]):
            continue
        cid = c["corridor_id"]
        critical = critical_counts.get(cid, 0)
        total = task_counts.get(cid, 0)
        urgency = "CRITICAL" if critical >= 2 else "HIGH" if (critical == 1 or total >= 3) else "MEDIUM" if total >= 1 else "LOW"

        features.append({
            "type": "Feature",
            "properties": {
                "corridor_id": cid,
                "from_name": c["from_name"],
                "to_name": c["to_name"],
                "from_code": c["from_code"],
                "to_code": c["to_code"],
                "length_km": c["length_km"],
                "total_trains": c["total_trains"],
                "number_of_tracks": c.get("number_of_tracks", 1),
                "task_count": total,
                "critical_task_count": critical,
                "urgency_level": urgency,
                "zone": c["zone"],
            },
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [c["from_lng"], c["from_lat"]],
                    [c["to_lng"], c["to_lat"]],
                ],
            },
        })

    return {
        "type": "FeatureCollection",
        "features": features,
    }


@router.get("/stations", dependencies=[Depends(get_current_user)], summary="Unique station list with coordinates")
def list_stations():
    """Returns all unique stations with lat/lng for marker rendering."""
    corridors = _load_corridors()
    seen = set()
    stations = []
    for c in corridors:
        for code, name, lat, lng in [
            (c["from_code"], c["from_name"], c["from_lat"], c["from_lng"]),
            (c["to_code"], c["to_name"], c["to_lat"], c["to_lng"]),
        ]:
            if code not in seen and lat and lng:
                seen.add(code)
                stations.append({
                    "code": code,
                    "name": name,
                    "lat": lat,
                    "lng": lng,
                })
    return {"count": len(stations), "stations": stations}


@router.get("/network", dependencies=[Depends(get_current_user)], summary="Station-node + corridor-edge graph for the interactive map")
def get_railway_network():
    """
    Returns the Maharashtra railway network as a node-edge graph.

    Nodes = unique stations (lat/lon, urgency, task counts).
    Edges = corridor segments connecting those stations.

    Response shape matches the Network type in MaharashtraNetworkMap.tsx:
      { available, source, node_count, edge_count,
        openrailwaymap_url, nodes: [...], edges: [...] }
    """
    from app.api.data import get_data_store

    corridors = _load_corridors()
    store = get_data_store()
    tasks = store.get("tasks", [])

    # Task counts per corridor
    task_counts: dict = {}
    critical_counts: dict = {}
    for task in tasks:
        cid = task.corridor_id
        task_counts[cid] = task_counts.get(cid, 0) + 1
        if task.severity.value in ("CRITICAL", "HIGH"):
            critical_counts[cid] = critical_counts.get(cid, 0) + 1

    def _urgency(total: int, crit: int) -> str:
        if crit >= 2:
            return "CRITICAL"
        if crit == 1 or total >= 3:
            return "HIGH"
        if total >= 1:
            return "MEDIUM"
        return "LOW"

    # Per-station task aggregation (sum across all corridor endpoints touching the station).
    station_tasks: dict = {}
    station_critical: dict = {}
    for c in corridors:
        cid = c["corridor_id"]
        t = task_counts.get(cid, 0)
        cr = critical_counts.get(cid, 0)
        for code in (c["from_code"], c["to_code"]):
            station_tasks[code] = station_tasks.get(code, 0) + t
            station_critical[code] = station_critical.get(code, 0) + cr

    nodes = []
    edges = []
    source = "corridors_maharashtra_with_locals.csv"
    if _GRAPHML_PATH.exists():
        try:
            document = ET.parse(_GRAPHML_PATH).getroot()
            keys = {
                item.attrib["id"]: item.attrib.get("attr.name", item.attrib["id"])
                for item in document.findall("g:key", _GRAPHML_NAMESPACE)
            }
            graph = document.find("g:graph", _GRAPHML_NAMESPACE)
            if graph is not None:
                graph_nodes = {}
                for item in graph.findall("g:node", _GRAPHML_NAMESPACE):
                    values = {
                        keys.get(data.attrib["key"], data.attrib["key"]): (data.text or "").strip()
                        for data in item.findall("g:data", _GRAPHML_NAMESPACE)
                    }
                    node_id = item.attrib.get("id", "")
                    try:
                        latitude = float(values.get("latitude", ""))
                        longitude = float(values.get("longitude", ""))
                    except ValueError:
                        continue
                    if not node_id:
                        continue
                    code = values.get("station_code", "") or node_id.removeprefix("STN_")
                    graph_nodes[node_id] = {
                        "id": node_id,
                        "code": code,
                        "name": values.get("station_name", "") or code,
                        "latitude": latitude,
                        "longitude": longitude,
                        "osm_id": values.get("osm_id") or None,
                        "task_count": station_tasks.get(code, 0),
                        "critical_task_count": station_critical.get(code, 0),
                    }

                for item in graph.findall("g:edge", _GRAPHML_NAMESPACE):
                    source_id = item.attrib.get("source", "")
                    target_id = item.attrib.get("target", "")
                    if source_id in graph_nodes and target_id in graph_nodes and source_id != target_id:
                        edges.append({
                            "id": item.attrib.get("id", f"{source_id}-{target_id}"),
                            "source": source_id,
                            "target": target_id,
                        })

                for node in graph_nodes.values():
                    node["urgency_level"] = _urgency(node["task_count"], node["critical_task_count"])
                    nodes.append(node)
                source = "railway_graph_railflow_corridor_repaired.graphml"
        except (ET.ParseError, OSError):
            nodes, edges = [], []

    # Keep the CSV endpoint graph as a graceful fallback if GraphML is unavailable.
    if not nodes:
        seen_codes: set = set()
        for c in corridors:
            for code, name, lat, lng in [
                (c["from_code"], c["from_name"], c["from_lat"], c["from_lng"]),
                (c["to_code"], c["to_name"], c["to_lat"], c["to_lng"]),
            ]:
                if code in seen_codes or not lat or not lng:
                    continue
                seen_codes.add(code)
                t = station_tasks.get(code, 0)
                cr = station_critical.get(code, 0)
                nodes.append({
                    "id": code,
                    "code": code,
                    "name": name,
                    "latitude": lat,
                    "longitude": lng,
                    "osm_id": None,
                    "task_count": t,
                    "critical_task_count": cr,
                    "urgency_level": _urgency(t, cr),
                })
        for c in corridors:
            if all([c["from_lat"], c["from_lng"], c["to_lat"], c["to_lng"]]):
                edges.append({"id": c["corridor_id"], "source": c["from_code"], "target": c["to_code"]})

    return {
        "available": True,
        "source": source,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "openrailwaymap_url": "https://www.openrailwaymap.org/?lat=19.4&lon=75.7&zoom=7",
        "nodes": nodes,
        "edges": edges,
    }


@router.get("/tracks/{train_number}", dependencies=[Depends(get_current_user)],
            summary="Real track GeoJSON for a train, clipped to Maharashtra bounds")
def get_corridor_track(train_number: str):
    """
    Fetches the real track geometry for a train from RailRadar and returns it
    as a GeoJSON Feature with coordinates clipped to Maharashtra + nearby bounds.
    Used by the frontend CorridorMap to draw actual rail lines.
    """
    from app.integrations.railradar_client import (
        get_train_route_geojson as _route,
        RailRadarUnavailable,
    )
    from app.config import settings

    if not settings.railradar_available:
        return {"error": "RailRadar not configured", "geojson": None}

    try:
        data = _route(train_number)
        geojson = data.get("geojson", {})
        coords = geojson.get("geometry", {}).get("coordinates", [])

        # Clip to a generous bounding box covering Maharashtra + adjacent states
        # lat: 15.5 – 22.5,  lng: 72.0 – 80.5
        clipped = [
            c for c in coords
            if isinstance(c, list) and len(c) >= 2
            and 72.0 <= float(c[0]) <= 80.5
            and 15.5 <= float(c[1]) <= 22.5
        ]

        return {
            "train_number": train_number,
            "total_coords": len(coords),
            "clipped_coords": len(clipped),
            "geojson": {
                "type": "Feature",
                "properties": {"train_number": train_number},
                "geometry": {
                    "type": "LineString",
                    "coordinates": clipped,
                },
            },
        }
    except RailRadarUnavailable as e:
        return {"error": str(e), "geojson": None}
