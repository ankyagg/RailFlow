"""
Corridor Availability Engine — computes candidate maintenance possession windows.

Transforms train movement schedules, goods train forecast slots, and protected
blocks into candidate windows for maintenance.

Algorithm:
1. Natural Free Timetable Gaps: Inverts train occupancy intervals against the 24h day.
2. Operational Block Windows: Optionally injects standard Indian Railways possession slots
   (Night Traffic Shadow 01:00–04:30, Midday Shadow 11:30–14:30, Early Morning Window)
   with attached conflict costs.
"""

from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from app.schemas.block import CandidateWindow
from app.schemas.enums import CandidateStatus
from app.schemas.train import GoodsForecast, TrainMovement

# Standard Indian Railways Operational Maintenance Possession Templates
STANDARD_POSSESSION_SLOTS = [
    # (start_hour, start_min, duration_minutes, label)
    (1, 0, 210, "Night Shadow Block 01:00–04:30"),
    (0, 30, 180, "Night Corridor Window 00:30–03:30"),
    (4, 30, 180, "Early Morning Window 04:30–07:30"),
    (11, 30, 180, "Midday Suburban Block 11:30–14:30"),
    (14, 0, 150, "Afternoon Slack Window 14:00–16:30"),
    (23, 0, 180, "Late Night Shadow 23:00–02:00"),
]


def _merge_intervals(intervals: List[Tuple[datetime, datetime]]) -> List[Tuple[datetime, datetime]]:
    """Merges overlapping or contiguous datetime intervals."""
    if not intervals:
        return []

    sorted_intervals = sorted(intervals, key=lambda x: x[0])
    merged: List[Tuple[datetime, datetime]] = [sorted_intervals[0]]

    for current in sorted_intervals[1:]:
        prev_start, prev_end = merged[-1]
        cur_start, cur_end = current

        if cur_start <= prev_end:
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
    include_operational_shadows: bool = False,
) -> List[CandidateWindow]:
    """
    Computes all feasible candidate maintenance windows for a corridor on a given date.
    """
    day_start = datetime.combine(target_date, datetime.min.time())
    day_end = day_start + timedelta(days=1)
    date_str = target_date.strftime("%Y%m%d")

    candidate_windows: List[CandidateWindow] = []
    seen_windows: set = set()
    win_counter = 1

    # 1. Natural Free Timetable Gaps
    occupied_intervals: List[Tuple[datetime, datetime]] = []

    buf = timedelta(minutes=safety_buffer_minutes)
    for m in train_movements:
        if m.corridor_id != corridor_id:
            continue
        if m.service_date and abs((m.service_date - target_date).days) > 1:
            continue
        t_start = m.entry_time - buf
        t_end = m.exit_time + buf
        if t_start < day_end and t_end > day_start:
            start = max(day_start, t_start)
            end = min(day_end, t_end)
            if start < end:
                occupied_intervals.append((start, end))

    if goods_forecasts:
        for g in goods_forecasts:
            if g.corridor_id != corridor_id:
                continue
            if g.service_date == target_date or (g.window_start < day_end and g.window_end > day_start):
                start = max(day_start, g.window_start)
                end = min(day_end, g.window_end)
                if start < end:
                    occupied_intervals.append((start, end))

    if protected_intervals:
        for p_start, p_end in protected_intervals:
            start = max(day_start, p_start)
            end = min(day_end, p_end)
            if start < end:
                occupied_intervals.append((start, end))

    # Protect Suburban Morning (07:00–11:00) and Evening (17:00–21:00) Peak Rush Hours
    if corridor_id.startswith("WR-") or corridor_id.startswith("CR-"):
        for start_h, start_m, end_h, end_m, _label in [
            (7, 0, 11, 0, "Morning Suburban Peak 07:00–11:00"),
            (17, 0, 21, 0, "Evening Suburban Peak 17:00–21:00"),
        ]:
            p_start = day_start.replace(hour=start_h, minute=start_m)
            p_end = day_start.replace(hour=end_h, minute=end_m)
            occupied_intervals.append((p_start, p_end))

    merged_occupied = _merge_intervals(occupied_intervals)
    current_cursor = day_start

    for occ_start, occ_end in merged_occupied:
        if occ_start > current_cursor:
            dur = int((occ_start - current_cursor).total_seconds() / 60)
            if dur >= min_duration_minutes:
                w_key = (current_cursor, occ_start)
                if w_key not in seen_windows:
                    seen_windows.add(w_key)
                    w_id = f"WIN-{corridor_id[-4:] if len(corridor_id) >= 4 else corridor_id}-{date_str}-{win_counter:02d}"
                    candidate_windows.append(
                        CandidateWindow(
                            window_id=w_id,
                            corridor_id=corridor_id,
                            date=target_date,
                            start_time=current_cursor,
                            end_time=occ_start,
                            duration_minutes=dur,
                            train_conflict_cost=0.0,
                            goods_conflict_cost=0.0,
                            existing_block_conflict=False,
                            candidate_status=CandidateStatus.VALID,
                        )
                    )
                    win_counter += 1
        current_cursor = max(current_cursor, occ_end)

    if current_cursor < day_end:
        dur = int((day_end - current_cursor).total_seconds() / 60)
        if dur >= min_duration_minutes:
            w_key = (current_cursor, day_end)
            if w_key not in seen_windows:
                seen_windows.add(w_key)
                w_id = f"WIN-{corridor_id[-4:] if len(corridor_id) >= 4 else corridor_id}-{date_str}-{win_counter:02d}"
                candidate_windows.append(
                    CandidateWindow(
                        window_id=w_id,
                        corridor_id=corridor_id,
                        date=target_date,
                        start_time=current_cursor,
                        end_time=day_end,
                        duration_minutes=dur,
                        train_conflict_cost=0.0,
                        goods_conflict_cost=0.0,
                        existing_block_conflict=False,
                        candidate_status=CandidateStatus.VALID,
                    )
                )
                win_counter += 1

    # 2. Operational Maintenance Possession Slots (if enabled and train movements exist)
    if include_operational_shadows and train_movements:
        for start_h, start_m, dur_mins, label in STANDARD_POSSESSION_SLOTS:
            w_start = day_start.replace(hour=start_h, minute=start_m)
            w_end = w_start + timedelta(minutes=dur_mins)

            if dur_mins < min_duration_minutes:
                continue

            w_key = (w_start, w_end)
            if w_key not in seen_windows:
                seen_windows.add(w_key)
                w_id = f"WIN-{corridor_id[-4:] if len(corridor_id) >= 4 else corridor_id}-{date_str}-S{win_counter:02d}"

                goods_cost = 0.0
                if goods_forecasts:
                    corridor_goods = [
                        g for g in goods_forecasts
                        if g.corridor_id == corridor_id and (g.service_date == target_date or g.window_start.date() == target_date)
                    ]
                    for g in corridor_goods:
                        if max(w_start, g.window_start) < min(w_end, g.window_end):
                            goods_cost += g.expected_goods_trains * 15.0

                candidate_windows.append(
                    CandidateWindow(
                        window_id=w_id,
                        corridor_id=corridor_id,
                        date=target_date,
                        start_time=w_start,
                        end_time=w_end,
                        duration_minutes=dur_mins,
                        train_conflict_cost=0.0,
                        goods_conflict_cost=round(goods_cost, 2),
                        existing_block_conflict=False,
                        candidate_status=CandidateStatus.VALID,
                    )
                )
                win_counter += 1

    candidate_windows.sort(key=lambda w: w.start_time)
    return candidate_windows
