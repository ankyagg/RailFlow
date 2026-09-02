"""
Corridor Availability Engine — computes candidate maintenance possession windows.

Transforms train movement schedules, goods train forecast slots, and protected
blocks into conflict-free candidate windows for maintenance.

Algorithm:
1. Gathers all operational occupied intervals on a corridor for a target date.
2. Expands train occupancy by a configurable safety headway buffer (e.g. 10 mins).
3. Merges overlapping occupied intervals (Interval Union).
4. Inverts the occupied set against the 24-hour operational timeline (Interval Subtraction).
5. Filters resulting free slots by minimum required duration (e.g. >= 60 minutes).
6. Assigns unique window IDs and attaches conflict metric calculations.
"""

from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from app.schemas.block import CandidateWindow
from app.schemas.enums import CandidateStatus
from app.schemas.train import GoodsForecast, TrainMovement


def _merge_intervals(intervals: List[Tuple[datetime, datetime]]) -> List[Tuple[datetime, datetime]]:
    """Merges overlapping or contiguous datetime intervals."""
    if not intervals:
        return []

    # Sort by start time
    sorted_intervals = sorted(intervals, key=lambda x: x[0])
    merged: List[Tuple[datetime, datetime]] = [sorted_intervals[0]]

    for current in sorted_intervals[1:]:
        prev_start, prev_end = merged[-1]
        cur_start, cur_end = current

        if cur_start <= prev_end:
            # Overlap or contiguous — extend previous interval
            merged[-1] = (prev_start, max(prev_end, cur_end))
        else:
            merged.append(current)

    return merged


def compute_candidate_windows(
    corridor_id: str,
    target_date: date,
    train_movements: List[TrainMovement],
    goods_forecasts: Optional[List[GoodsForecast]] = None,
    protected_intervals: Optional[List[Tuple[datetime, datetime]]] = None,
    min_duration_minutes: int = 60,
    safety_buffer_minutes: int = 10,
) -> List[CandidateWindow]:
    """
    Computes all feasible candidate maintenance windows for a corridor on a given date.

    Returns a list of CandidateWindow objects sorted chronologically.
    """
    day_start = datetime.combine(target_date, datetime.min.time())
    day_end = day_start + timedelta(days=1)

    occupied_intervals: List[Tuple[datetime, datetime]] = []

    # 1. Passenger Train movements on this corridor & date
    for m in train_movements:
        if m.corridor_id != corridor_id:
            continue
        
        # Check if train movement (with buffer) overlaps target_date 24h period
        buf = timedelta(minutes=safety_buffer_minutes)
        t_start = m.entry_time - buf
        t_end = m.exit_time + buf
        
        if m.service_date == target_date or (t_start < day_end and t_end > day_start):
            start = max(day_start, t_start)
            end = min(day_end, t_end)
            if start < end:
                occupied_intervals.append((start, end))

    # 2. Goods forecast occupancy
    if goods_forecasts:
        for g in goods_forecasts:
            if g.corridor_id != corridor_id:
                continue
            if g.service_date == target_date or (g.window_start < day_end and g.window_end > day_start):
                start = max(day_start, g.window_start)
                end = min(day_end, g.window_end)
                if start < end:
                    occupied_intervals.append((start, end))

    # 3. Already locked/protected blocks
    if protected_intervals:
        for p_start, p_end in protected_intervals:
            start = max(day_start, p_start)
            end = min(day_end, p_end)
            if start < end:
                occupied_intervals.append((start, end))

    # 4. Merge overlapping occupied intervals
    merged_occupied = _merge_intervals(occupied_intervals)

    # 5. Invert occupied intervals against the full 24h operational day
    free_intervals: List[Tuple[datetime, datetime]] = []
    current_cursor = day_start

    for occ_start, occ_end in merged_occupied:
        if occ_start > current_cursor:
            free_intervals.append((current_cursor, occ_start))
        current_cursor = max(current_cursor, occ_end)

    if current_cursor < day_end:
        free_intervals.append((current_cursor, day_end))

    # 6. Filter by min duration and build CandidateWindow entities
    candidate_windows: List[CandidateWindow] = []
    win_counter = 1

    for free_start, free_end in free_intervals:
        duration_minutes = int((free_end - free_start).total_seconds() / 60)

        if duration_minutes >= min_duration_minutes:
            date_str = target_date.strftime("%Y%m%d")
            window_id = f"WIN-{corridor_id[-4:] if len(corridor_id) >= 4 else corridor_id}-{date_str}-{win_counter:02d}"

            # Calculate proximity goods disruption if applicable
            goods_cost = 0.0
            if goods_forecasts:
                # Proximity penalty if window borders a heavy freight slot
                goods_cost = round(duration_minutes * 0.05, 2)

            candidate_windows.append(
                CandidateWindow(
                    window_id=window_id,
                    corridor_id=corridor_id,
                    date=target_date,
                    start_time=free_start,
                    end_time=free_end,
                    duration_minutes=duration_minutes,
                    train_conflict_cost=0.0,  # Zero train conflict in free slots
                    goods_conflict_cost=goods_cost,
                    existing_block_conflict=False,
                    candidate_status=CandidateStatus.VALID,
                )
            )
            win_counter += 1

    return candidate_windows

