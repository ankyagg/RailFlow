"""
Unit tests for Priority Engine (Phase 3).
"""

import unittest
from datetime import datetime

from app.domain.priority import compute_priority, score_all_tasks
from app.schemas.asset import Asset
from app.schemas.enums import BlockType, Department, Severity, SourceSystem, TaskStatus
from app.schemas.task import MaintenanceTask


class TestPriorityEngine(unittest.TestCase):

    def test_compute_priority_basic(self):
        task = MaintenanceTask(
            task_id="TSK-01",
            source_system=SourceSystem.TMS,
            source_record_id="TMS-REC-01",
            department=Department.ENGINEERING,
            corridor_id="COR-KYN-KSRA",
            asset_id="AST-01",
            defect_type="Rail Inspection",
            severity=Severity.HIGH,
            safety_critical=True,
            detected_at=datetime(2026, 9, 1, 8, 0),
            overdue_days=5,
            operational_impact=80,
            estimated_work_minutes=120,
            required_block_type=BlockType.TRACK,
            required_crew_type="P.Way Gang",
        )
        asset = Asset(
            asset_id="AST-01",
            asset_type="TRACK",
            department=Department.ENGINEERING,
            corridor_id="COR-KYN-KSRA",
            location_description="KM 100/100",
            criticality_score=90,
        )

        result = compute_priority(task, asset)
        self.assertIn("priority_score", result)
        self.assertTrue(0 <= result["priority_score"] <= 100)
        # Safety score for HIGH (75) + safety_critical (+25) = 100
        self.assertEqual(result["factors"]["safety_criticality"]["raw"], 100)
        self.assertEqual(result["factors"]["asset_criticality"]["raw"], 90)

    def test_score_all_tasks_sorting(self):
        t1 = MaintenanceTask(
            task_id="TSK-LOW",
            source_system=SourceSystem.TMS,
            source_record_id="TMS-REC-LOW",
            department=Department.ENGINEERING,
            corridor_id="COR-KYN-KSRA",
            asset_id="AST-01",
            defect_type="Painting",
            severity=Severity.LOW,
            safety_critical=False,
            detected_at=datetime(2026, 9, 1, 8, 0),
            overdue_days=0,
            operational_impact=10,
            estimated_work_minutes=60,
            required_block_type=BlockType.TRACK,
            required_crew_type="P.Way Gang",
        )
        t2 = MaintenanceTask(
            task_id="TSK-CRIT",
            source_system=SourceSystem.TMS,
            source_record_id="TMS-REC-CRIT",
            department=Department.ENGINEERING,
            corridor_id="COR-KYN-KSRA",
            asset_id="AST-01",
            defect_type="Rail Fracture Repair",
            severity=Severity.CRITICAL,
            safety_critical=True,
            detected_at=datetime(2026, 9, 1, 8, 0),
            overdue_days=14,
            operational_impact=100,
            estimated_work_minutes=180,
            required_block_type=BlockType.TRACK,
            required_crew_type="P.Way Gang",
        )

        scored = score_all_tasks([t1, t2])
        self.assertEqual(scored[0].task_id, "TSK-CRIT")
        self.assertEqual(scored[1].task_id, "TSK-LOW")
        self.assertGreater(scored[0].priority_score, scored[1].priority_score)


if __name__ == "__main__":
    unittest.main()
