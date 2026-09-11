"""
Corridors API — serves geodata for the Maharashtra corridor map.

Reads from data/raw/corridors_maharashtra_with_locals.csv and returns
GeoJSON-compatible corridor segments with station lat/lon,
enriched with live task counts from the in-memory store.
"""

import os
import csv
import xml.etree.ElementTree as ET
from functools import lru_cache
from fastapi import APIRouter
from typing import List, Optional

router = APIRouter()

# Path to the raw corridor CSV (relative to repo root)
_CSV_PATH = os.path.join(
    os.path.dirname(__file__),  # backend/app/api/
    "..", "..", "..",            # → repo root
    "data", "raw", "corridors_maharashtra_with_locals.csv",
)
_CSV_PATH = os.path.abspath(_CSV_PATH)
_PHYSICAL_PATHS_CSV = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..",
    "Maharashtra_railway network GPT", "Maharashtra_railway network GPT",
    "railflow_corridors", "corridor_physical_paths.csv",
))
_GRAPHML_PATH = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..",
    "Maharashtra_railway network GPT", "Maharashtra_railway network GPT",
    "railway_graph_railflow_corridor_repaired.graphml",
))

_corridor_cache: Optional[List[dict]] = None
_cache_mtime: float = 0.0


@lru_cache(maxsize=1)
def _load_repaired_network() -> dict:
    """Load the supplied repaired OSM-derived GraphML without inventing topology."""
    if not os.path.exists(_GRAPHML_PATH):
        return {"available": False, "nodes": [], "edges": []}
    namespace = {"g": "http://graphml.graphdrawing.org/xmlns"}
    try:
        root = ET.parse(_GRAPHML_PATH).getroot()
    except (ET.ParseError, OSError):
        return {"available": False, "nodes": [], "edges": []}
    keys = {item.attrib["id"]: item.attrib.get("attr.name", item.attrib["id"])
            for item in root.findall("g:key", namespace)}
    graph = root.find("g:graph", namespace)
    if graph is None:
        return {"available": False, "nodes": [], "edges": []}
    nodes = []
    valid_ids = set()
    for item in graph.findall("g:node", namespace):
        values = {keys.get(data.attrib["key"], data.attrib["key"]): data.text or ""
                  for data in item.findall("g:data", namespace)}
        try:
            latitude, longitude = float(values["latitude"]), float(values["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        node_id = item.attrib.get("id", "")
        if not node_id:
            continue
        valid_ids.add(node_id)
        nodes.append({"id": node_id, "name": values.get("station_name") or node_id,
                      "code": values.get("station_code") or "", "latitude": latitude,
                      "longitude": longitude, "osm_id": values.get("osm_id") or None})
    edges = []
    for item in graph.findall("g:edge", namespace):
        source, target = item.attrib.get("source", ""), item.attrib.get("target", "")
        if source not in valid_ids or target not in valid_ids or source == target:
            continue
        values = {keys.get(data.attrib["key"], data.attrib["key"]): data.text or ""
                  for data in item.findall("g:data", namespace)}
        edges.append({"id": item.attrib.get("id", f"{source}:{target}"), "source": source,
                      "target": target, "corridor_id": values.get("corridor_id") or None,
                      "number_of_tracks": _safe_int(values.get("number_of_tracks")) or None})
    return {"available": bool(nodes and edges), "nodes": nodes, "edges": edges}


def _load_mapped_station_names() -> dict:
    """Expose supplied corridor-path station names for COA search, not new corridors."""
    if not os.path.exists(_PHYSICAL_PATHS_CSV):
        return {}
    result = {}
    with open(_PHYSICAL_PATHS_CSV, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            corridor_id = row.get("corridor_id", "").strip()
            names = [name.strip() for name in row.get("physical_path", "").split("->") if name.strip()]
            if corridor_id and names:
                result[corridor_id] = names
    return result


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


@router.post("/reload", summary="Force-reload corridors from the updated CSV file")
def reload_corridors():
    """Force evicts the in-memory corridor cache and reloads from CSV."""
    corridors = _load_corridors(force_reload=True)
    return {
        "status": "reloaded",
        "count": len(corridors),
        "message": f"Successfully reloaded {len(corridors)} corridors from CSV",
    }


@router.get("/", summary="List all Maharashtra corridor segments with geodata")
def list_corridors(state: str = "Maharashtra"):
    """
    Returns all corridor segments from corridors_maharashtra_with_locals.csv,
    enriched with live task counts from the in-memory data store.
    """
    from app.api.data import get_data_store
    from app.db.database import SessionLocal
    from app.db.models import CorridorModel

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

    mapped_station_names = _load_mapped_station_names()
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
            "mapped_station_names": mapped_station_names.get(cid, []),
            "task_count": total,
            "critical_task_count": critical,
            "urgency_level": urgency,
        })

    # The UI deliberately reads the canonical CSV catalogue, but expose the
    # persisted count as an integrity check so a stale seed is visible.
    database_count = None
    db = SessionLocal()
    try:
        database_count = db.query(CorridorModel).count()
    except Exception:
        database_count = None
    finally:
        db.close()
    return {
        "count": len(enriched),
        "database_count": database_count,
        "catalogue_source": "data/raw/corridors_maharashtra_with_locals.csv",
        "corridors": enriched,
    }


@router.get("/geojson", summary="GeoJSON FeatureCollection of all corridor segments")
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


@router.get("/network", summary="Repaired Maharashtra railway GraphML topology")
def railway_network():
    """Return the complete OSM-derived graph with live task urgency overlays."""
    from app.api.data import get_data_store

    network = _load_repaired_network()
    if not network["available"]:
        return {"available": False, "source": "Repaired GraphML unavailable", "nodes": [], "edges": []}

    tasks_by_corridor: dict = {}
    critical_by_corridor: dict = {}
    for task in get_data_store().get("tasks", []):
        corridor_id = task.corridor_id
        tasks_by_corridor[corridor_id] = tasks_by_corridor.get(corridor_id, 0) + 1
        if task.severity.value in ("CRITICAL", "HIGH"):
            critical_by_corridor[corridor_id] = critical_by_corridor.get(corridor_id, 0) + 1

    station_overlay: dict = {}
    for corridor in _load_corridors():
        count = tasks_by_corridor.get(corridor["corridor_id"], 0)
        critical = critical_by_corridor.get(corridor["corridor_id"], 0)
        for code in (corridor.get("from_code"), corridor.get("to_code")):
            if not code:
                continue
            current = station_overlay.setdefault(code.upper(), {"task_count": 0, "critical_task_count": 0})
            current["task_count"] += count
            current["critical_task_count"] += critical
    nodes = []
    for node in network["nodes"]:
        overlay = station_overlay.get(node["code"].upper(), {"task_count": 0, "critical_task_count": 0})
        urgency = "CRITICAL" if overlay["critical_task_count"] >= 2 else "HIGH" if overlay["critical_task_count"] else "MEDIUM" if overlay["task_count"] else "LOW"
        nodes.append({**node, **overlay, "urgency_level": urgency})
    return {"available": True, "source": "railway_graph_railflow_corridor_repaired.graphml",
            "node_count": len(nodes), "edge_count": len(network["edges"]),
            "openrailwaymap_url": "https://www.openrailwaymap.org/", "nodes": nodes, "edges": network["edges"]}


@router.get("/stations", summary="Unique station list with coordinates")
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


@router.get("/tracks/{train_number}",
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
