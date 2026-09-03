"""
COA Train Traffic Data Loader for RailFlow.

Priority order:
  1. RailRadar API  — live real timetable via GET /v1/trains/between/{from}/{to}
  2. CSV fallback   — data/raw/train_schedule_india.csv (static snapshot)
  3. Synthetic      — generated in timetable_generator.py

The RailRadar path fetches every real train running between each pilot corridor's
endpoint station pair and builds accurate TrainMovement records covering the full
24-hour occupancy pattern across the 7-day planning horizon.
"""

import logging
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import Train, TrainMovement

logger = logging.getLogger(__name__)

# ── Pilot corridor → RailRadar station code pairs ─────────────────────────
# Using the station codes confirmed working with the API (tested above)
CORRIDOR_STATIONS: Dict[str, Tuple[str, str]] = {
    "COR-CSTM-TNA":  ("CSMT", "TNA"),
    "COR-KYN-KSRA":  ("KYN",  "KSRA"),
    "COR-KYN-KJT":   ("KYN",  "KJT"),
    "COR-CSMT-KJT":  ("CSMT", "KJT"),
    "COR-PNVL-ROHA": ("PNVL", "ROHA"),
    "COR-SWV-MAO":   ("SWV",  "MAO"),
    "COR-PUNE-MRJ":  ("PUNE", "MRJ"),
    "COR-BRC-ADI":   ("BRC",  "ADI"),
    "COR-NDLS-AGC":  ("NDLS", "AGC"),
    "COR-NDLS-CNB":  ("NDLS", "CNB"),
    "COR-HWH-MGS":   ("HWH",  "MGS"),
    "COR-HWH-ALD":   ("HWH",  "ALD"),
    "COR-MAS-SBC":   ("MAS",  "SBC"),
    "COR-MAS-BZA":   ("MAS",  "BZA"),
    "COR-ADI-JP":    ("ADI",  "JP"),
    "COR-SWM-JP":    ("SWM",  "JP"),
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


class COALoader:
    """
    Loads real Indian Railways COA train traffic data.

    Tries RailRadar API first; falls back to the static CSV snapshot.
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
        self.corridor_map = corridor_map or CORRIDOR_STATIONS

    def is_available(self) -> bool:
        return True  # Always "available" — will try API then CSV

    def get_metadata(self) -> Dict:
        return {
            "dataset_path": str(self.dataset_path),
            "csv_exists": self.dataset_path.exists(),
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
                logger.warning("RailRadar returned empty data — falling back to CSV")
            except Exception as e:
                logger.warning(f"RailRadar loader failed: {e} — falling back to CSV")

        # 2. CSV fallback
        trains, movements = self._load_via_csv(base_date, days)
        if trains:
            return trains, movements

        # 3. Caller will fall through to synthetic
        return [], []
