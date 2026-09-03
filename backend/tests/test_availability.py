"""
Unit tests for Corridor Availability Engine (Phase 4).
"""

import unittest
from datetime import date, datetime, timedelta

from app.domain.availability import _merge_intervals, compute_candidate_windows
from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import TrainMovement, GoodsForecast


class TestAvailabilityEngine(unittest.TestCase):

    def test_merge_intervals_overlapping(self):
        base = datetime(2026, 9, 8, 10, 0)
        intervals = [
            (base, base + timedelta(minutes=30)),
            (base + timedelta(minutes=15), base + timedelta(minutes=45)),
        ]
        merged = _merge_intervals(intervals)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0], (base, base + timedelta(minutes=45)))

    def test_merge_intervals_contiguous(self):
        base = datetime(2026, 9, 8, 10, 0)
        intervals = [
            (base, base + timedelta(minutes=30)),
            (base + timedelta(minutes=30), base + timedelta(minutes=60)),
        ]
        merged = _merge_intervals(intervals)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0], (base, base + timedelta(minutes=60)))

    def test_merge_intervals_disjoint(self):
        base = datetime(2026, 9, 8, 10, 0)
        intervals = [
            (base, base + timedelta(minutes=30)),
            (base + timedelta(minutes=60), base + timedelta(minutes=90)),
        ]
        merged = _merge_intervals(intervals)
        self.assertEqual(len(merged), 2)

    def test_compute_candidate_windows_empty(self):
        target_date = date(2026, 9, 8)
        windows = compute_candidate_windows(
            corridor_id="COR-KYN-KSRA",
            target_date=target_date,
            train_movements=[],
            min_duration_minutes=60,
        )
        self.assertEqual(len(windows), 1)
        w = windows[0]
        self.assertEqual(w.duration_minutes, 1440)
        self.assertEqual(w.start_time, datetime(2026, 9, 8, 0, 0))
        self.assertEqual(w.end_time, datetime(2026, 9, 9, 0, 0))

    def test_compute_candidate_windows_single_train(self):
        target_date = date(2026, 9, 8)
        # Train from 10:00 to 12:00
        movement = TrainMovement(
            movement_id="MOV-001",
            train_id="TR-12137",
            corridor_id="COR-KYN-KSRA",
            service_date=target_date,
            direction=Direction.DOWN,
            entry_time=datetime(2026, 9, 8, 10, 0),
            exit_time=datetime(2026, 9, 8, 12, 0),
            source=SourceSystem.COA,
        )

        windows = compute_candidate_windows(
            corridor_id="COR-KYN-KSRA",
            target_date=target_date,
            train_movements=[movement],
            safety_buffer_minutes=10,
            min_duration_minutes=60,
        )

        # Occupied interval with 10 min safety buffer: 09:50 to 12:10
        # Free window 1: 00:00 to 09:50 (590 mins)
        # Free window 2: 12:10 to 24:00 (710 mins)
        self.assertEqual(len(windows), 2)
        self.assertEqual(windows[0].duration_minutes, 590)
        self.assertEqual(windows[0].start_time, datetime(2026, 9, 8, 0, 0))
        self.assertEqual(windows[0].end_time, datetime(2026, 9, 8, 9, 50))

        self.assertEqual(windows[1].duration_minutes, 710)
        self.assertEqual(windows[1].start_time, datetime(2026, 9, 8, 12, 10))
        self.assertEqual(windows[1].end_time, datetime(2026, 9, 9, 0, 0))

    def test_compute_candidate_windows_with_goods_and_protected(self):
        target_date = date(2026, 9, 8)
        goods = [
            GoodsForecast(
                forecast_id="GF-01",
                corridor_id="COR-KYN-KSRA",
                service_date=target_date,
                window_start=datetime(2026, 9, 8, 14, 0),
                window_end=datetime(2026, 9, 8, 16, 0),
                expected_goods_trains=2,
                confidence=0.9,
                source=SourceSystem.SYNTHETIC,
            )
        ]
        protected = [(datetime(2026, 9, 8, 20, 0), datetime(2026, 9, 8, 22, 0))]

        windows = compute_candidate_windows(
            corridor_id="COR-KYN-KSRA",
            target_date=target_date,
            train_movements=[],
            goods_forecasts=goods,
            protected_intervals=protected,
            min_duration_minutes=60,
        )

        # 24h day minus [14:00, 16:00] and [20:00, 22:00]
        # Free windows:
        # 00:00 - 14:00 (840 min)
        # 16:00 - 20:00 (240 min)
        # 22:00 - 24:00 (120 min)
        self.assertEqual(len(windows), 3)
        self.assertEqual(windows[0].duration_minutes, 840)
        self.assertEqual(windows[1].duration_minutes, 240)
        self.assertEqual(windows[2].duration_minutes, 120)

    def test_compute_candidate_windows_min_duration(self):
        target_date = date(2026, 9, 8)
        # Train 1: 00:00 to 11:30
        # Train 2: 12:00 to 24:00
        # Gap between 11:30 and 12:00 is 30 mins.
        m1 = TrainMovement(
            movement_id="M1",
            train_id="T1",
            corridor_id="COR-KYN-KSRA",
            service_date=target_date,
            direction=Direction.UP,
            entry_time=datetime(2026, 9, 8, 0, 0),
            exit_time=datetime(2026, 9, 8, 11, 30),
            source=SourceSystem.COA,
        )
        m2 = TrainMovement(
            movement_id="M2",
            train_id="T2",
            corridor_id="COR-KYN-KSRA",
            service_date=target_date,
            direction=Direction.DOWN,
            entry_time=datetime(2026, 9, 8, 12, 0),
            exit_time=datetime(2026, 9, 9, 0, 0),
            source=SourceSystem.COA,
        )

        # Require 60 mins -> gap of 30 min is rejected
        windows_60 = compute_candidate_windows(
            corridor_id="COR-KYN-KSRA",
            target_date=target_date,
            train_movements=[m1, m2],
            safety_buffer_minutes=0,
            min_duration_minutes=60,
        )
        self.assertEqual(len(windows_60), 0)

        # Require 30 mins -> gap of 30 min is accepted
        windows_30 = compute_candidate_windows(
            corridor_id="COR-KYN-KSRA",
            target_date=target_date,
            train_movements=[m1, m2],
            safety_buffer_minutes=0,
            min_duration_minutes=30,
        )
        self.assertEqual(len(windows_30), 1)
        self.assertEqual(windows_30[0].duration_minutes, 30)


if __name__ == "__main__":
    unittest.main()
