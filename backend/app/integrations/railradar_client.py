"""
RailRadar API Client for RailFlow.

HTTP client for api.railradar.in/v1 with:
- In-process TTL cache (timetable data cached 24h, live status 2min)
- Automatic retry with exponential back-off
- Graceful fallback — raises RailRadarUnavailable when the API
  is unreachable so callers can fall back to CSV data
- Free-plan rate limit awareness (1,000 req/month → ~33/day)
  — cache hits never consume quota

Endpoints used:
  GET /v1/trains/{number}            → full schedule + route stops
  GET /v1/trains/{number}/live       → real-time delay & position
  GET /v1/trains/{number}/route      → GeoJSON LineString track geometry
  GET /v1/trains/between/{from}/{to} → all trains between two stations
"""

import logging
import time
import urllib.error
import urllib.request
import json
from datetime import datetime, timedelta
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings

logger = logging.getLogger(__name__)

# ── Cache configuration ────────────────────────────────────────────────────
SCHEDULE_TTL_SECONDS = 86_400      # 24 h — timetables rarely change
LIVE_TTL_SECONDS     = 120         # 2 min — live delay status
BETWEEN_TTL_SECONDS  = 86_400      # 24 h — train list per corridor pair

# ── Retry configuration ────────────────────────────────────────────────────
MAX_RETRIES   = 3
BACKOFF_BASE  = 1.5                # seconds


class RailRadarUnavailable(Exception):
    """Raised when the RailRadar API cannot be reached or returns an error."""


class _Cache:
    """Simple thread-safe TTL cache backed by a plain dict."""

    def __init__(self):
        self._store: Dict[str, Tuple[Any, float]] = {}
        self._lock = Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.time() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl: int) -> None:
        with self._lock:
            self._store[key] = (value, time.time() + ttl)

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def size(self) -> int:
        with self._lock:
            return len(self._store)


_cache = _Cache()


# ── Core HTTP helper ───────────────────────────────────────────────────────

def _get(path: str, timeout: int = 15) -> Dict:
    """
    Make an authenticated GET request to the RailRadar API.
    Returns the parsed JSON body.
    Raises RailRadarUnavailable on network error or non-200 response.
    """
    if not settings.railradar_available:
        raise RailRadarUnavailable("RAILRADAR_API_KEY not configured")

    url = f"{settings.RAILRADAR_BASE_URL}{path}"
    headers = settings.railradar_headers
    headers["Accept"] = "application/json"

    last_error: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8")
                data = json.loads(body)
                if not data.get("success", False):
                    raise RailRadarUnavailable(
                        f"RailRadar API returned success=false for {path}: {data}"
                    )
                return data.get("data", {})
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code in (400, 404):
                raise RailRadarUnavailable(f"RailRadar {e.code} for {path}: {e.reason}")
            if e.code == 429:
                # Rate limited — back off longer
                time.sleep(BACKOFF_BASE * (2 ** attempt) * 3)
                continue
            time.sleep(BACKOFF_BASE * (2 ** attempt))
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            last_error = e
            time.sleep(BACKOFF_BASE * (2 ** attempt))

    raise RailRadarUnavailable(
        f"RailRadar request failed after {MAX_RETRIES} attempts for {path}: {last_error}"
    )


# ── Public API methods ─────────────────────────────────────────────────────

def get_train_schedule(train_number: str) -> Dict:
    """
    Full schedule for a train: name, type, run days, all stops with times.
    Cached 24 h.
    """
    key = f"schedule:{train_number}"
    cached = _cache.get(key)
    if cached is not None:
        return cached

    data = _get(f"/trains/{train_number}")
    _cache.set(key, data, SCHEDULE_TTL_SECONDS)
    return data


def get_trains_between(from_code: str, to_code: str) -> List[Dict]:
    """
    All trains running between two station codes.
    Returns list of train summary dicts.
    Cached 24 h.
    """
    key = f"between:{from_code}:{to_code}"
    cached = _cache.get(key)
    if cached is not None:
        return cached

    data = _get(f"/trains/between/{from_code}/{to_code}")
    trains = data.get("trains", [])
    _cache.set(key, trains, BETWEEN_TTL_SECONDS)
    logger.info(f"RailRadar: {len(trains)} trains between {from_code} and {to_code}")
    return trains


def get_live_status(train_number: str) -> Dict:
    """
    Real-time running status: current position, delay in minutes,
    current station, diversion alerts.
    Cached 2 min.
    """
    key = f"live:{train_number}"
    cached = _cache.get(key)
    if cached is not None:
        return cached

    data = _get(f"/trains/{train_number}/live", timeout=10)
    _cache.set(key, data, LIVE_TTL_SECONDS)
    return data


def get_train_route_geojson(train_number: str) -> Dict:
    """
    GeoJSON LineString of the full train route along actual tracks.
    Cached 24 h.
    """
    key = f"route:{train_number}"
    cached = _cache.get(key)
    if cached is not None:
        return cached

    data = _get(f"/trains/{train_number}/route", timeout=20)
    _cache.set(key, data, SCHEDULE_TTL_SECONDS)
    return data


# ── Priority weight mapping ────────────────────────────────────────────────

def infer_priority_from_railradar(train_type: str, train_name: str) -> Tuple[str, str, float]:
    """
    Map RailRadar train type strings to RailFlow priority class and weight.

    Returns (train_type_label, priority_class, priority_weight)
    """
    t_upper = (train_type or "").upper()
    n_upper = (train_name or "").upper()

    # Use RailRadar's own category field when present
    if "VANDE BHARAT" in n_upper or "VNDM" in t_upper or "VNDB" in t_upper or "VNDS" in t_upper:
        return ("Vande Bharat", "HIGHEST", 10.0)
    if "RAJDHANI" in n_upper or "RAJ" in t_upper:
        return ("Rajdhani Express", "HIGHEST", 10.0)
    if "SHATABDI" in n_upper or "SHTB" in t_upper:
        return ("Shatabdi Express", "HIGHEST", 9.5)
    if "GATIMAAN" in n_upper:
        return ("Gatimaan Express", "HIGHEST", 9.5)
    if "TEJAS" in n_upper:
        return ("Tejas Express", "HIGHEST", 9.0)
    if "HUMSAFAR" in n_upper:
        return ("Humsafar Express", "HIGH", 8.5)
    if "DURONTO" in n_upper or "DRNT" in t_upper:
        return ("Duronto Express", "HIGH", 8.5)
    if "GARIB RATH" in n_upper or "GBR" in t_upper:
        return ("Garib Rath Express", "HIGH", 8.0)
    if "SUPERFAST" in t_upper or "SUF" in t_upper:
        return ("Superfast Express", "HIGH", 7.5)
    if "MAIL" in n_upper or "MAIL" in t_upper:
        return ("Mail Express", "HIGH", 7.0)
    if "EXPRESS" in n_upper or "MEX" in t_upper:
        return ("Mail/Express", "HIGH", 6.5)
    if "SUBURBAN" in t_upper or "SUB" in t_upper or "LOCAL" in n_upper or "EMU" in t_upper:
        return ("Suburban/Local", "MEDIUM", 5.0)
    if "MEMU" in t_upper or "DEMU" in t_upper:
        return ("MEMU/DEMU", "MEDIUM", 4.5)
    if "PASSENGER" in t_upper or "PAS" in t_upper:
        return ("Passenger", "MEDIUM", 3.5)

    return ("Mail/Express", "HIGH", 6.5)


def cache_stats() -> Dict:
    """Return diagnostic info about the cache."""
    return {
        "cached_entries": _cache.size(),
        "schedule_ttl_hours": SCHEDULE_TTL_SECONDS // 3600,
        "live_ttl_minutes": LIVE_TTL_SECONDS // 60,
    }
