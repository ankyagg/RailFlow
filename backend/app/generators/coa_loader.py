"""
COA Train Traffic Data Loader for RailFlow.

Priority order:
  1. RailRadar API  — live real timetable via GET /v1/trains/between/{from}/{to}
  2. Primary local CSV — data/raw/timetable_patterns_combined.csv
  3. Legacy CSV fallback — data/raw/train_schedule_india.csv (station-level snapshot)
  4. Synthetic      — generated in timetable_generator.py

The RailRadar path fetches every real train running between each pilot corridor's
endpoint station pair and builds accurate TrainMovement records covering the full
24-hour occupancy pattern across the 7-day planning horizon.
"""

import logging
import os
import csv
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import Train, TrainMovement

logger = logging.getLogger(__name__)

# ── Pilot corridor → RailRadar station code pairs ─────────────────────────
# Using the station codes confirmed working with the API (tested above)
CORRIDOR_STATIONS: Dict[str, Tuple[str, str]] = {
    # WR Suburban — Mumbai Western Railway
    "WR-BDTS-BVI":  ("BDTS", "BVI"),
    "WR-BVI-DDR":   ("BVI",  "DDR"),
    "WR-BCT-MEL":   ("BCT",  "MEL"),
    "WR-BVI-VR":    ("BVI",  "VR"),
    "WR-BVI-PLG":   ("BVI",  "PLG"),
    "WR-BCT-BVI":   ("BCT",  "BVI"),
    "WR-BSR-PNVL":  ("BSR",  "PNVL"),
    # CR Suburban / Main
    "CR-PNVL-ROHA": ("PNVL", "ROHA"),
    "CR-PNVL-RN":   ("PNVL", "RN"),
    "CR-BIRD-BSR":  ("BIRD", "BSR"),
    "CR-TNA-VSH":   ("TNA", "VSH"),
    # Konkan Railway
    "KR-KUDL-SWV":  ("KUDL", "SWV"),
    "KR-KKW-RN":    ("KKW",  "RN"),
    "KR-CHI-ROHA":  ("CHI",  "ROHA"),
    "KR-CHI-PNVL":  ("CHI",  "PNVL"),
    "KR-KKW-KUDL":  ("KKW",  "KUDL"),
    # CR Pune–Miraj region
    "CR-KRD-STR":   ("KRD",  "STR"),
    "CR-MRJ-SLI":   ("MRJ",  "SLI"),
    "CR-KOP-MRJ":   ("KOP",  "MRJ"),
    "CR-KRD-SLI":   ("KRD",  "SLI"),
}


def _parse_hhmm(s: str) -> Optional[time]:
    """Parse 'HH:MM' or 'HH:MM:SS' from RailRadar into datetime.time."""
    if not s:
        return None
    try:
        parts = s.strip().split(":")
        h = int(parts[0]) % 24
        m = int(parts[1]) % 60
        return time(h, m)
    except Exception:
        return None


def _duration_minutes(dep_str: str, arr_str: str, dep_day: int, arr_day: int) -> int:
    """Compute transit duration in minutes accounting for day-offset rollovers."""
    dep = _parse_hhmm(dep_str)
    arr = _parse_hhmm(arr_str)
    if not dep or not arr:
        return 30  # safe default
    base = date(2000, 1, 1)
    dt_dep = datetime.combine(base + timedelta(days=dep_day - 1), dep)
    dt_arr = datetime.combine(base + timedelta(days=arr_day - 1), arr)
    mins = int((dt_arr - dt_dep).total_seconds() / 60)
    # Guard against nonsensical values (schedule data quirks)
    if mins <= 0:
        mins += 1440  # add one day
    return max(10, min(mins, 480))


# ── Railway Network Station Lines for Segment Resolution ───────────────────
_WR_LINE = [
    "CCG", "MEL", "CYR", "GTR", "BCT", "MX", "PL", "PBHV", "DDR", "MRU",
    "MM", "BA", "BDTS", "KHAR", "STC", "VLP", "ADH", "JOS", "RMAR", "GMN",
    "MDD", "KILE", "BVI", "DIC", "MIRA", "BYR", "NIG", "NG", "BSR", "NSP",
    "VR", "VTN", "SAH", "KLV", "PLG", "UOI", "BOR", "VGN", "DRD"
]
_CR_MAIN = [
    "CSMT", "CSTM", "MSD", "SNRD", "BY", "CHG", "CRD", "PR", "DR", "MTN",
    "SIN", "CLA", "VVH", "GC", "VK", "KJMG", "BND", "NHU", "MLND", "TNA",
    "KLVA", "MBQ", "DIVA", "KOPR", "DI", "THK", "KYN"
]
_CR_KSRA = ["KYN", "SHAD", "ABH", "TLA", "KDV", "VAS", "ASO", "ATG", "THS", "KE", "OMB", "KSRA", "IGP"]
_CR_KJT = ["KYN", "VLDI", "ULNR", "AMBR", "BUD", "VGI", "SHLU", "NRL", "BVS", "KJT"]
_CR_ROHA = ["PNVL", "SMNE", "RSYI", "APTA", "JITE", "HMRR", "PEN", "KASU", "NGTN", "NIDI", "ROHA"]
_CR_TRANS_HARBOUR = [
    "TNA", "DIGH", "AIRL", "RABE", "GNSL", "KPHN", "TUH", "SNPD", "VSH"
]
_KR_LINE = [
    "ROHA", "KOL", "INP", "MNI", "GNO", "VEER", "SAPE", "KFD", "VINH", "DWV",
    "KLMG", "KHED", "ANO", "CHI", "KMAH", "SVX", "AVRD", "SGR", "UKC", "BLSA",
    "RN", "NIV", "ADVI", "VID", "RAJP", "VBW", "NAN", "KKW", "SNDD", "KUDL",
    "ZARP", "SWV", "MADR", "PERN", "THVM", "KRMI", "MAO"
]
_CR_PUNE_MRJ = [
    "PUNE", "SSV", "HDP", "MJAC", "FSG", "SSPD", "ALN", "SHIV", "JJR", "WLH",
    "NIRA", "LNN", "JSV", "MSR", "SLP", "WTR", "PLV", "KRG", "STR", "RMP",
    "TAZ", "MNGD", "KRD", "SIW", "SNE", "BVQ", "TKR", "KOV", "ANQ", "BVNR",
    "TAV", "MDVR", "SLI", "VRB", "MRJ"
]
_ALL_NETWORK_LINES = [_WR_LINE, _CR_MAIN, _CR_KSRA, _CR_KJT, _CR_ROHA, _CR_TRANS_HARBOUR, _KR_LINE, _CR_PUNE_MRJ]
_STATION_ALIASES = {"MMCT": "BCT", "CSTM": "CSMT", "BDTS": "BA", "MMCT": "BCT", "MXN": "MX", "BHYD": "HY"}

_patterns_cache: Optional[Dict[str, List[dict]]] = None


class COALoader:
    """
    Loads real Indian Railways COA train traffic data.

    Tries RailRadar API first, then uses the primary local timetable-pattern
    dataset. The station-level CSV is retained only as a legacy fallback.
    """

    _cache_df = None       # CSV dataframe cache
    _cache_meta = None

    def __init__(
        self,
        dataset_path: Optional[Union[str, Path]] = None,
        corridor_map: Optional[Dict[str, Tuple[str, str]]] = None,
    ):
        if dataset_path is None:
            base_dir = Path(__file__).resolve().parents[3]
            dataset_path = base_dir / "data" / "raw" / "train_schedule_india.csv"
        self.dataset_path = Path(dataset_path)
        self.patterns_path = self.dataset_path.parent / "timetable_patterns_combined.csv"
        self.corridor_map = corridor_map or CORRIDOR_STATIONS

    def is_available(self) -> bool:
        return True  # Always "available" — will try API then CSV

    def get_metadata(self) -> Dict:
        return {
            "primary_local_dataset_path": str(self.patterns_path),
            "primary_local_dataset_exists": self.patterns_path.exists(),
            "dataset_path": str(self.dataset_path),
            "csv_exists": self.dataset_path.exists(),
            "exists": self.patterns_path.exists(),  # backwards-compatible alias
            "timetable_patterns_path": str(self.patterns_path),
            "timetable_patterns_exists": self.patterns_path.exists(),
            "railradar_configured": bool(os.environ.get("RAILRADAR_API_KEY")),
        }

    # ── RailRadar path ─────────────────────────────────────────────────────

    def _load_via_railradar(
        self, base_date: date, days: int
    ) -> Tuple[List[Train], List[TrainMovement]]:
        """
        For each pilot corridor, call GET /v1/trains/between/{from}/{to},
        then GET /v1/trains/{number} to get per-stop departure times.
        Builds realistic TrainMovement records from the actual schedule.
        """
        from app.integrations.railradar_client import (
            get_trains_between,
            get_train_schedule,
            infer_priority_from_railradar,
            RailRadarUnavailable,
        )

        train_dict: Dict[str, Train] = {}
        movements: List[TrainMovement] = []
        mov_counter = 1

        for corridor_id, (from_code, to_code) in self.corridor_map.items():
            try:
                between = get_trains_between(from_code, to_code)
            except RailRadarUnavailable as e:
                logger.warning(f"RailRadar unavailable for {corridor_id}: {e}")
                continue

            for entry in between:
                t_info  = entry.get("train", {})
                t_no    = str(t_info.get("number", "")).strip()
                t_name  = t_info.get("name", f"Train {t_no}")
                t_type  = t_info.get("type", "")
                run_str = t_info.get("runDays", "mon tue wed thu fri sat sun")
                run_days = set(run_str.lower().split()) if isinstance(run_str, str) else set()

                from_info = entry.get("from", {})
                to_info   = entry.get("to", {})

                dep_str  = from_info.get("departure", "")
                dep_day  = from_info.get("day", 1)
                arr_str  = to_info.get("arrival", "")
                arr_day  = to_info.get("day", 1)
                from_seq = from_info.get("sequence", 1)
                to_seq   = to_info.get("sequence", 2)

                if not dep_str:
                    continue

                train_id = f"TR-{t_no}"
                if train_id not in train_dict:
                    t_label, p_class, p_weight = infer_priority_from_railradar(t_type, t_name)
                    train_dict[train_id] = Train(
                        train_id=train_id,
                        train_no=t_no,
                        train_name=t_name,
                        train_type=t_label,
                        priority_class=p_class,
                        priority_weight=p_weight,
                    )

                direction = Direction.UP if from_seq < to_seq else Direction.DOWN
                dur_mins  = _duration_minutes(dep_str, arr_str, dep_day, arr_day)
                dep_time  = _parse_hhmm(dep_str) or time(6, 0)

                DAY_MAP = {"mon": 0, "tue": 1, "wed": 2, "thu": 3,
                           "fri": 4, "sat": 5, "sun": 6}

                for day_offset in range(days):
                    service_d = base_date + timedelta(days=day_offset)
                    weekday_name = service_d.strftime("%a").lower()

                    # Respect run days
                    if run_days and weekday_name not in run_days:
                        continue

                    entry_dt = datetime.combine(service_d, dep_time)
                    exit_dt  = entry_dt + timedelta(minutes=dur_mins)

                    movements.append(TrainMovement(
                        movement_id=f"MOV-RR-{mov_counter:06d}",
                        train_id=train_id,
                        corridor_id=corridor_id,
                        service_date=service_d,
                        direction=direction,
                        entry_time=entry_dt,
                        exit_time=exit_dt,
                        source=SourceSystem.COA,
                    ))
                    mov_counter += 1

        trains = list(train_dict.values())
        logger.info(
            f"RailRadar COA loader: {len(trains)} unique trains, "
            f"{len(movements)} movements across {len(self.corridor_map)} corridors"
        )
        return trains, movements

    # ── Corridor timetable-pattern CSV path ────────────────────────────────

    @staticmethod
    def _runs_on_service_date(days_of_week: str, service_date: date) -> bool:
        """Interpret Indian Railways-style weekday digits (1=Mon … 7=Sun)."""
        configured_days = {int(digit) for digit in (days_of_week or "") if digit in "1234567"}
        return not configured_days or (service_date.weekday() + 1) in configured_days

    def _get_patterns_by_corridor(self) -> Dict[str, List[dict]]:
        """Load and index timetable_patterns_combined.csv by corridor_id (cached in memory)."""
        global _patterns_cache
        if _patterns_cache is not None:
            return _patterns_cache

        if not self.patterns_path.exists():
            _patterns_cache = {}
            return _patterns_cache

        from collections import defaultdict
        by_cid = defaultdict(list)
        try:
            with self.patterns_path.open(newline="", encoding="utf-8") as handle:
                reader = csv.reader(handle)
                header = next(reader, None)
                if header:
                    col_map = {name.strip(): idx for idx, name in enumerate(header)}
                    c_idx = col_map.get("corridor_id", 3)
                    t_no_idx = col_map.get("train_no", 0)
                    t_name_idx = col_map.get("train_name", 1)
                    t_type_idx = col_map.get("train_type", 2)
                    entry_idx = col_map.get("entry_time", 4)
                    exit_idx = col_map.get("exit_time", 5)
                    dir_idx = col_map.get("direction", 6)
                    days_idx = col_map.get("days_of_week", 7)

                    for row in reader:
                        if not row or len(row) <= c_idx:
                            continue
                        cid = row[c_idx].strip()
                        if cid:
                            by_cid[cid].append({
                                "train_no": row[t_no_idx],
                                "train_name": row[t_name_idx] if len(row) > t_name_idx else "",
                                "train_type": row[t_type_idx] if len(row) > t_type_idx else "",
                                "corridor_id": cid,
                                "entry_time": row[entry_idx] if len(row) > entry_idx else "",
                                "exit_time": row[exit_idx] if len(row) > exit_idx else "",
                                "direction": row[dir_idx] if len(row) > dir_idx else "",
                                "days_of_week": row[days_idx] if len(row) > days_idx else "1234567",
                            })
        except Exception as err:
            logger.error("Error reading timetable pattern CSV: %s", err)

        _patterns_cache = dict(by_cid)
        logger.info("Indexed %d pattern corridors from %s", len(_patterns_cache), self.patterns_path.name)
        return _patterns_cache

    def _resolve_pattern_corridors(self, target_corridor_id: str, available_cids: set[str]) -> set[str]:
        """Resolve all pattern corridor_ids in the CSV that belong to target_corridor_id."""
        matches: set[str] = set()
        if target_corridor_id in available_cids:
            matches.add(target_corridor_id)

        from_stn, to_stn = None, None
        if target_corridor_id in self.corridor_map:
            from_stn, to_stn = self.corridor_map[target_corridor_id]
        else:
            parts = target_corridor_id.split("-")
            if len(parts) >= 3:
                from_stn, to_stn = parts[1], parts[2]

        if not from_stn or not to_stn:
            return matches

        s1_al = _STATION_ALIASES.get(from_stn, from_stn)
        s2_al = _STATION_ALIASES.get(to_stn, to_stn)

        for prefix in ["WR", "CR", "KR", "COR", "SECR", "SCR", "SWR", "NR", "NWR"]:
            for sA, sB in [(from_stn, to_stn), (to_stn, from_stn), (s1_al, s2_al), (s2_al, s1_al)]:
                cand = f"{prefix}-{sA}-{sB}"
                if cand in available_cids:
                    matches.add(cand)

        for line in _ALL_NETWORK_LINES:
            if s1_al in line and s2_al in line:
                i1 = line.index(s1_al)
                i2 = line.index(s2_al)
                span_stns = set(line[min(i1, i2):max(i1, i2) + 1])
                if "BCT" in span_stns: span_stns.add("MMCT")
                if "CSMT" in span_stns: span_stns.add("CSTM")
                if "BA" in span_stns: span_stns.add("BDTS")

                for cid in available_cids:
                    p = cid.split("-")
                    if len(p) >= 3 and p[1] in span_stns and p[2] in span_stns:
                        matches.add(cid)
                break

        return matches

    def _load_via_timetable_patterns(
        self,
        base_date: date,
        days: int,
        corridor_ids: Optional[set[str]] = None,
    ) -> Tuple[List[Train], List[TrainMovement]]:
        """Load corridor occupancy from timetable_patterns_combined.csv.

        Resolves direct and multi-segment corridors, compiling clean,
        accurate movements for suburban local trains and express services.
        """
        if not self.patterns_path.exists():
            return [], []

        from collections import defaultdict
        from app.integrations.railradar_client import infer_priority_from_railradar

        patterns_by_cid = self._get_patterns_by_corridor()
        if not patterns_by_cid:
            return [], []

        available_cids = set(patterns_by_cid.keys())
        target_corridors = corridor_ids if corridor_ids is not None else set(self.corridor_map.keys())

        train_dict: Dict[str, Train] = {}
        movements: List[TrainMovement] = []
        mov_counter = 1

        for target_cid in target_corridors:
            matched_cids = self._resolve_pattern_corridors(target_cid, available_cids)
            if not matched_cids:
                continue

            # Group matching rows for this corridor by train_no
            train_rows: Dict[str, List[dict]] = defaultdict(list)
            for c in matched_cids:
                for row in patterns_by_cid[c]:
                    train_rows[row["train_no"]].append(row)

            for train_no, rows in train_rows.items():
                first_row = rows[0]
                train_name = (first_row.get("train_name") or f"Train {train_no}").strip()
                source_type = (first_row.get("train_type") or "").strip().upper()
                train_id = f"TR-PAT-{train_no}"

                if train_id not in train_dict:
                    if source_type == "LOCAL":
                        t_label, p_class, p_weight = "Suburban Local", "MEDIUM", 4.5
                    elif source_type == "PASSENGER":
                        t_label, p_class, p_weight = "Passenger", "MEDIUM", 4.0
                    elif source_type == "EXPRESS":
                        t_label, p_class, p_weight = "Express", "HIGH", 6.5
                    elif source_type == "SUPERFAST":
                        t_label, p_class, p_weight = "Superfast", "HIGH", 7.5
                    elif source_type == "MAIL":
                        t_label, p_class, p_weight = "Mail Express", "HIGH", 7.0
                    else:
                        t_label, p_class, p_weight = infer_priority_from_railradar(source_type, train_name)

                    train_dict[train_id] = Train(
                        train_id=train_id,
                        train_no=train_no,
                        train_name=train_name,
                        train_type=t_label,
                        priority_class=p_class,
                        priority_weight=p_weight,
                    )

                # Filter valid time rows
                valid_rows = [
                    r for r in rows
                    if _parse_hhmm(r.get("entry_time") or "") and _parse_hhmm(r.get("exit_time") or "")
                ]
                if not valid_rows:
                    continue

                # Chronological bounds for this train within this corridor
                entry_time = _parse_hhmm(valid_rows[0]["entry_time"])
                exit_time = _parse_hhmm(valid_rows[-1]["exit_time"])

                # Determine direction: map station A->B to UP / DOWN
                direction_str = (valid_rows[0].get("direction") or "").upper()
                if "->" in direction_str:
                    parts = direction_str.split("->")
                    from_s = _STATION_ALIASES.get(parts[0].strip(), parts[0].strip())
                    to_s = _STATION_ALIASES.get(parts[1].strip(), parts[1].strip())
                    is_down = False
                    for line in _ALL_NETWORK_LINES:
                        if from_s in line and to_s in line:
                            is_down = line.index(from_s) > line.index(to_s)
                            break
                    direction = Direction.DOWN if is_down else Direction.UP
                elif "UP" in direction_str:
                    direction = Direction.UP
                else:
                    direction = Direction.DOWN

                days_spec = valid_rows[0].get("days_of_week") or "1234567"

                for day_offset in range(days):
                    service_date = base_date + timedelta(days=day_offset)
                    if not self._runs_on_service_date(days_spec, service_date):
                        continue

                    entry_dt = datetime.combine(service_date, entry_time)
                    exit_dt = datetime.combine(service_date, exit_time)
                    if exit_dt <= entry_dt:
                        exit_dt += timedelta(days=1)

                    # Cap excessive duration (crossing midnight anomalies) to max 180 mins
                    dur_mins = int((exit_dt - entry_dt).total_seconds() / 60)
                    if dur_mins > 180:
                        exit_dt = entry_dt + timedelta(minutes=45)

                    movements.append(TrainMovement(
                        movement_id=f"MOV-PAT-{mov_counter:07d}",
                        train_id=train_id,
                        corridor_id=target_cid,
                        service_date=service_date,
                        direction=direction,
                        entry_time=entry_dt,
                        exit_time=exit_dt,
                        source=SourceSystem.COA,
                    ))
                    mov_counter += 1

        logger.info(
            "Timetable pattern COA loader: %d unique trains, %d movements across %d corridors",
            len(train_dict), len(movements), len(target_corridors)
        )
        return list(train_dict.values()), movements

    def load_timetable_patterns_for_corridor(
        self, corridor_id: str, base_date: date, days: int = 7
    ) -> Tuple[List[Train], List[TrainMovement]]:
        """Materialize COA traffic for one selected corridor from timetable_patterns_combined.csv."""
        return self._load_via_timetable_patterns(
            base_date=base_date,
            days=days,
            corridor_ids={corridor_id},
        )

    # ── CSV fallback path ──────────────────────────────────────────────────

    def _load_via_csv(
        self, base_date: date, days: int
    ) -> Tuple[List[Train], List[TrainMovement]]:
        """Original CSV-based loader — used when RailRadar is unavailable."""
        if not self.dataset_path.exists():
            return [], []

        try:
            import pandas as pd
        except ImportError:
            return [], []

        try:
            df = pd.read_csv(self.dataset_path, low_memory=False)
            df.columns = [c.strip() for c in df.columns]
        except Exception as e:
            logger.error(f"CSV load error: {e}")
            return [], []

        target_stations: set = set()
        for s1, s2 in self.corridor_map.values():
            target_stations.add(s1)
            target_stations.add(s2)

        matching = df[df["Station Code"].isin(target_stations)]["Train No"].unique()
        df_filtered = df[df["Train No"].isin(matching)].copy()

        from app.generators.coa_loader import _parse_hhmm  # self import ok
        from app.integrations.railradar_client import infer_priority_from_railradar

        train_dict: Dict[str, Train] = {}
        movements: List[TrainMovement] = []
        ctr = 1

        df_filtered["Train No"]  = df_filtered["Train No"].astype(str).str.strip()
        df_filtered["Station Code"] = df_filtered["Station Code"].astype(str).str.strip()
        df_filtered["SEQ"] = pd.to_numeric(df_filtered["SEQ"], errors="coerce").fillna(0).astype(int)

        for train_no, grp in df_filtered.groupby("Train No"):
            grp = grp.sort_values("SEQ")
            stations = grp["Station Code"].tolist()
            t_name = str(grp["Train Name"].iloc[0]) if len(grp) else f"Train {train_no}"

            train_id = f"TR-{train_no}"
            if train_id not in train_dict:
                t_label, p_class, p_weight = infer_priority_from_railradar("", t_name)
                train_dict[train_id] = Train(
                    train_id=train_id,
                    train_no=str(train_no),
                    train_name=t_name,
                    train_type=t_label,
                    priority_class=p_class,
                    priority_weight=p_weight,
                )

            for corridor_id, (s1, s2) in self.corridor_map.items():
                if s1 not in stations or s2 not in stations:
                    continue
                i1, i2 = stations.index(s1), stations.index(s2)
                row1 = grp.iloc[i1]
                row2 = grp.iloc[i2]
                dep_str = str(row1.get("Departure Time", "") or row1.get("Arrival time", ""))
                arr_str = str(row2.get("Arrival time", "")  or row2.get("Departure Time", ""))
                dep_t = _parse_hhmm(dep_str) or time(6, 0)
                dur   = _duration_minutes(dep_str, arr_str, 1, 1)
                direction = Direction.UP if i1 < i2 else Direction.DOWN

                for day_offset in range(days):
                    service_d = base_date + timedelta(days=day_offset)
                    entry_dt  = datetime.combine(service_d, dep_t)
                    exit_dt   = entry_dt + timedelta(minutes=dur)
                    movements.append(TrainMovement(
                        movement_id=f"MOV-CSV-{ctr:06d}",
                        train_id=train_id,
                        corridor_id=corridor_id,
                        service_date=service_d,
                        direction=direction,
                        entry_time=entry_dt,
                        exit_time=exit_dt,
                        source=SourceSystem.COA,
                    ))
                    ctr += 1

        return list(train_dict.values()), movements

    # ── Public entry point ─────────────────────────────────────────────────

    def generate_coa_trains_and_movements(
        self,
        base_date: date,
        days: int = 7,
    ) -> Tuple[List[Train], List[TrainMovement]]:
        """
        Load real train data. Tries RailRadar first, falls back to CSV.
        """
        # 1. Try RailRadar API
        from app.config import settings
        if settings.railradar_available:
            try:
                trains, movements = self._load_via_railradar(base_date, days)
                if trains and movements:
                    return trains, movements
                logger.warning("RailRadar returned empty data — falling back to local timetable patterns")
            except Exception as e:
                logger.warning(f"RailRadar loader failed: {e} — falling back to local timetable patterns")

        # 2. Local timetable patterns (primary dataset source)
        trains, movements = self._load_via_timetable_patterns(
            base_date, days, corridor_ids=set(self.corridor_map.keys())
        )
        if trains and movements:
            return trains, movements

        # 3. Legacy station-level CSV fallback
        trains, movements = self._load_via_csv(base_date, days)
        if trains:
            return trains, movements

        # 4. Caller will fall through to synthetic
        return [], []
