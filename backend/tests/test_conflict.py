"""
Tests for Phase 5 — Train Conflict Cost Engine.
"""

from datetime import date, datetime

from app.domain.conflict import (
    compute_single_train_conflict,
    compute_train_conflict_cost,
    _overlap_minutes,
)
from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import Train, TrainMovement


def _make_movement(
    train_id: str = "TR-12124",
    corridor_id: str = "COR-KYN-KSRA",
    entry_time: datetime = datetime(2026, 9, 8, 10, 0),
    exit_time: datetime = datetime(2026, 9, 8, 10, 30),
) -> TrainMovement:
    return TrainMovement(
        movement_id=f"MOV-{id(entry_time) % 99999:05d}",
        train_id=train_id,
        corridor_id=corridor_id,
        service_date=date(2026, 9, 8),
        entry_time=entry_time,
        exit_time=exit_time,
        direction=Direction.UP,
        source=SourceSystem.TIMETABLE,
    )


def _make_train_lookup() -> dict:
    """Build a train_id → Train lookup for priority resolution."""
    return {
        "TR-12124": Train(
            train_id="TR-12124", train_no="12124",
            train_name="Deccan Queen", train_type="Superfast",
            priority_class="HIGHEST", priority_weight=10.0,
        ),
        "TR-59001": Train(
            train_id="TR-59001", train_no="59001",
            train_name="Local Passenger", train_type="Passenger",
            priority_class="LOW", priority_weight=2.0,
        ),
    }


class TestOverlapMinutes:
    def test_full_overlap(self):
        result = _overlap_minutes(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 11, 0),
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 11, 0),
        )
        assert result == 60.0

    def test_partial_overlap(self):
        result = _overlap_minutes(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 11, 0),
            datetime(2026, 9, 8, 10, 30), datetime(2026, 9, 8, 11, 30),
        )
        assert result == 30.0

    def test_no_overlap(self):
        result = _overlap_minutes(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 11, 0),
            datetime(2026, 9, 8, 12, 0), datetime(2026, 9, 8, 13, 0),
        )
        assert result == 0.0


class TestSingleTrainConflict:
    def test_direct_overlap_with_lookup(self):
        movement = _make_movement(train_id="TR-12124")
        lookup = _make_train_lookup()
        cost, details = compute_single_train_conflict(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 10, 30),
            movement, train_lookup=lookup,
        )
        # 30 min overlap × 10.0 weight = 300 + proximity
        assert cost >= 300.0
        assert details["direct_overlap_minutes"] == 30.0
        assert details["priority_weight"] == 10.0

    def test_no_overlap_no_cost(self):
        movement = _make_movement()
        cost, details = compute_single_train_conflict(
            datetime(2026, 9, 8, 12, 0), datetime(2026, 9, 8, 13, 0),
            movement,
        )
        assert cost == 0.0

    def test_high_priority_more_expensive(self):
        lookup = _make_train_lookup()
        high = _make_movement(train_id="TR-12124")
        low = _make_movement(train_id="TR-59001")
        cost_high, _ = compute_single_train_conflict(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 10, 30), high, lookup
        )
        cost_low, _ = compute_single_train_conflict(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 10, 30), low, lookup
        )
        assert cost_high > cost_low

    def test_default_weight_without_lookup(self):
        movement = _make_movement()
        cost, details = compute_single_train_conflict(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 10, 30),
            movement,
        )
        assert details["priority_weight"] == 4.0  # Default MEDIUM


class TestComputeTrainConflictCost:
    def test_multiple_trains(self):
        movements = [
            _make_movement(entry_time=datetime(2026, 9, 8, 10, 0), exit_time=datetime(2026, 9, 8, 10, 30)),
            _make_movement(train_id="TR-59001", entry_time=datetime(2026, 9, 8, 10, 45), exit_time=datetime(2026, 9, 8, 11, 15)),
        ]
        cost, details = compute_train_conflict_cost(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 11, 30),
            "COR-KYN-KSRA", movements,
        )
        assert cost > 0
        assert len(details) == 2

    def test_different_corridor_no_cost(self):
        movements = [
            _make_movement(corridor_id="COR-OTHER"),
        ]
        cost, details = compute_train_conflict_cost(
            datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 11, 0),
            "COR-KYN-KSRA", movements,
        )
        assert cost == 0.0
        assert len(details) == 0
