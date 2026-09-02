"""
COA Train Traffic Data Loader for RailFlow.

Loads real Indian Railways train schedule datasets (e.g. data/raw/train_schedule_india.csv),
maps train routes to pilot corridors, computes entry/exit window intervals,
classifies train priorities, and returns standard canonical Train and TrainMovement schemas.
"""

from datetime import date, datetime, time, timedelta
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import Train, TrainMovement

logger = logging.getLogger(__name__)

# Default mapping of RailFlow pilot corridors to station code pairs in Indian Railways schedules
DEFAULT_CORRIDOR_STATIONS = {
    "COR-CSTM-TNA": ("CSMT", "TNA"),
    "COR-KYN-KSRA": ("KYN", "KSRA"),
    "COR-KYN-KJT": ("KYN", "KJT"),
    "COR-CSMT-KJT": ("CSMT", "KJT"),
    "COR-PNVL-ROHA": ("PNVL", "ROHA"),
    "COR-SWV-MAO": ("SWV", "MAO"),
    "COR-PUNE-MRJ": ("PUNE", "MRJ"),
    "COR-BRC-ADI": ("BRC", "ADI"),
    "COR-NDLS-AGC": ("NDLS", "AGC"),
    "COR-NDLS-CNB": ("NDLS", "CNB"),
    "COR-HWH-MGS": ("HWH", "MGS"),
    "COR-HWH-ALD": ("HWH", "ALD"),
    "COR-MAS-SBC": ("MAS", "SBC"),
    "COR-MAS-BZA": ("MAS", "BZA"),
    "COR-ADI-JP": ("ADI", "JP"),
    "COR-SWM-JP": ("SWM", "JP"),
}


def infer_train_priority(train_name: str) -> Tuple[str, str, float]:
    """
    Infer train type, priority class, and numeric disruption weight from train name.

    Returns:
        (train_type, priority_class, priority_weight)
    """
    name_upper = (train_name or "").upper()

    if "VANDE BHARAT" in name_upper or "RAJDHANI" in name_upper:
        return ("Vande Bharat/Rajdhani", "HIGHEST", 10.0)
    elif "SHATABDI" in name_upper or "TEJAS" in name_upper or "GATIMAAN" in name_upper:
        return ("Shatabdi/Tejas", "HIGHEST", 9.5)
    elif "DURONTO" in name_upper:
        return ("Duronto Express", "HIGH", 8.5)
    elif "SF" in name_upper or "SUPERFAST" in name_upper or "GARIB RATH" in name_upper:
        return ("Superfast Express", "HIGH", 8.0)
    elif "MAIL" in name_upper or "EXPRESS" in name_upper or "EXP" in name_upper:
        return ("Mail/Express", "HIGH", 7.0)
    elif "PASSENGER" in name_upper or "MEMU" in name_upper or "DEMU" in name_upper or "LOCAL" in name_upper:
        return ("Passenger/Local", "MEDIUM", 5.0)
    else:
        return ("Mail/Express", "HIGH", 6.5)


def parse_time_str(val: Union[str, float, None]) -> Optional[time]:
    """Parse HH:MM:SS or HH:MM string into datetime.time."""
    if not val or pd.isna(val):
        return None
    val_str = str(val).strip()
    if val_str == "00:00:00" or val_str == "0":
        return time(0, 0, 0)
    try:
        parts = val_str.split(":")
        if len(parts) >= 2:
            h = int(parts[0]) % 24
            m = int(parts[1]) % 60
            s = int(parts[2]) % 60 if len(parts) > 2 else 0
            return time(h, m, s)
    except Exception:
        pass
    return None


class COALoader:
    """
    Ingests Indian Railways train schedule dataset for COA traffic.
    Allows easy dataset swapping and metadata tracking.
    """

    _cache_df: Optional[pd.DataFrame] = None
    _cache_meta: Optional[Dict] = None

    def __init__(
        self,
        dataset_path: Optional[Union[str, Path]] = None,
        corridor_map: Optional[Dict[str, Tuple[str, str]]] = None,
    ):
        if dataset_path is None:
            # Default to workspace data/raw/train_schedule_india.csv
            base_dir = Path(__file__).resolve().parents[3]
            dataset_path = base_dir / "data" / "raw" / "train_schedule_india.csv"

        self.dataset_path = Path(dataset_path)
        self.corridor_map = corridor_map or DEFAULT_CORRIDOR_STATIONS
        self._df: Optional[pd.DataFrame] = COALoader._cache_df
        self._metadata: Dict = COALoader._cache_meta or {}

    def is_available(self) -> bool:
        """Check if target dataset file exists and is non-empty."""
        return self.dataset_path.exists() and self.dataset_path.stat().st_size > 0

    def get_metadata(self) -> Dict:
        """Return dataset metadata summary."""
        if not self._metadata:
            self._metadata = {
                "dataset_path": str(self.dataset_path),
                "exists": self.is_available(),
                "total_rows": 0,
                "unique_trains": 0,
            }
        return self._metadata

    def load(self) -> bool:
        """Load raw CSV data into memory dataframe and filter target corridor stations."""
        if COALoader._cache_df is not None:
            self._df = COALoader._cache_df
            self._metadata = COALoader._cache_meta or {}
            return True

        if not self.is_available():
            logger.warning(f"COA dataset file not found: {self.dataset_path}")
            return False

        try:
            full_df = pd.read_csv(self.dataset_path, low_memory=False)
            # Standardize column names
            full_df.columns = [c.strip() for c in full_df.columns]

            # Build set of target stations from corridor_map
            target_stations = set()
            for s1, s2 in self.corridor_map.values():
                target_stations.add(s1)
                target_stations.add(s2)

            # Find trains that pass through any target station
            matching_trains = full_df[full_df["Station Code"].isin(target_stations)]["Train No"].unique()
            self._df = full_df[full_df["Train No"].isin(matching_trains)].copy()

            self._metadata = {
                "dataset_path": str(self.dataset_path),
                "exists": True,
                "total_rows": len(full_df),
                "filtered_corridor_rows": len(self._df),
                "unique_trains": self._df["Train No"].nunique() if "Train No" in self._df.columns else 0,
                "loaded_at": datetime.now().isoformat(),
            }
            COALoader._cache_df = self._df
            COALoader._cache_meta = self._metadata
            logger.info(f"Loaded COA dataset {self.dataset_path} with {len(self._df)} filtered corridor rows.")
            return True
        except Exception as e:
            logger.error(f"Failed to read COA dataset CSV: {e}")
            return False

    def generate_coa_trains_and_movements(
        self,
        base_date: date,
        days: int = 7,
    ) -> Tuple[List[Train], List[TrainMovement]]:
        """
        Parse dataset schedule records and construct Train and TrainMovement models
        across the pilot corridors for the given date range.
        """
        if self._df is None:
            success = self.load()
            if not success or self._df is None:
                return [], []

        df = self._df.copy()

        # Clean string columns
        df["Train No"] = df["Train No"].astype(str).str.strip()
        df["Station Code"] = df["Station Code"].astype(str).str.strip()
        df["Train Name"] = df["Train Name"].astype(str).str.strip()

        # Ensure SEQ is integer for ordering
        df["SEQ"] = pd.to_numeric(df["SEQ"], errors="coerce").fillna(0).astype(int)

        train_dict: Dict[str, Train] = {}
        movements: List[TrainMovement] = []
        movement_counter = 1

        # Group by Train No
        grouped = df.groupby("Train No")

        for train_no, group in grouped:
            group_sorted = group.sort_values("SEQ")
            stations = group_sorted["Station Code"].tolist()
            train_name = group_sorted["Train Name"].iloc[0] if not group_sorted.empty else f"Train {train_no}"

            # Create Train model once
            train_id = f"TR-{train_no}"
            if train_id not in train_dict:
                t_type, p_class, p_weight = infer_train_priority(train_name)
                train_dict[train_id] = Train(
                    train_id=train_id,
                    train_no=train_no,
                    train_name=train_name,
                    train_type=t_type,
                    priority_class=p_class,
                    priority_weight=p_weight,
                )

            # Check each corridor station pair
            for corridor_id, (s1, s2) in self.corridor_map.items():
                if s1 in stations and s2 in stations:
                    idx1 = stations.index(s1)
                    idx2 = stations.index(s2)

                    row1 = group_sorted.iloc[idx1]
                    row2 = group_sorted.iloc[idx2]

                    # Parse times
                    t1_dep = parse_time_str(row1.get("Departure Time")) or parse_time_str(row1.get("Arrival time")) or time(6, 0)
                    t2_arr = parse_time_str(row2.get("Arrival time")) or parse_time_str(row2.get("Departure Time")) or time(6, 30)

                    direction = Direction.UP if idx1 < idx2 else Direction.DOWN

                    # Calculate transit duration minutes
                    dt1 = datetime.combine(date.today(), t1_dep)
                    dt2 = datetime.combine(date.today(), t2_arr)
                    if dt2 <= dt1:
                        dt2 += timedelta(days=1)
                    duration_mins = int((dt2 - dt1).total_seconds() / 60)
                    if duration_mins <= 0 or duration_mins > 300:
                        duration_mins = 30  # Default reasonable transit time if schedule rollover is ambiguous

                    # Generate movement for each day in planning window
                    for day_offset in range(days):
                        service_d = base_date + timedelta(days=day_offset)

                        entry_dt = datetime.combine(service_d, t1_dep)
                        exit_dt = entry_dt + timedelta(minutes=duration_mins)

                        mov_id = f"MOV-COA-{movement_counter:06d}"
                        movement_counter += 1

                        mov = TrainMovement(
                            movement_id=mov_id,
                            train_id=train_id,
                            corridor_id=corridor_id,
                            service_date=service_d,
                            direction=direction,
                            entry_time=entry_dt,
                            exit_time=exit_dt,
                            source=SourceSystem.COA,
                        )
                        movements.append(mov)

        trains = list(train_dict.values())
        logger.info(f"COALoader generated {len(trains)} trains and {len(movements)} movements from COA CSV.")
        return trains, movements
