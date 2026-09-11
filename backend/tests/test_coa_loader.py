"""
Unit tests for COA train schedule dataset loader and movement generator.
"""

from datetime import date
from pathlib import Path
import pytest

from app.generators.coa_loader import COALoader
from app.integrations.railradar_client import infer_priority_from_railradar
from app.generators.timetable_generator import generate_timetable_and_movements
from app.schemas.enums import SourceSystem


def test_infer_train_priority():
    t_type, p_class, weight = infer_priority_from_railradar("", "12951 MUMBAI RAJDHANI")
    assert p_class == "HIGHEST"
    assert weight == 10.0

    t_type, p_class, weight = infer_priority_from_railradar("", "22222 VANDE BHARAT EXP")
    assert p_class == "HIGHEST"
    assert weight == 10.0

    t_type, p_class, weight = infer_priority_from_railradar("", "12009 SHATABDI EXP")
    assert p_class == "HIGHEST"
    assert weight == 9.5

    t_type, p_class, weight = infer_priority_from_railradar("", "12137 PUNJAB MAIL")
    assert p_class == "HIGH"
    assert weight == 7.0

    t_type, p_class, weight = infer_priority_from_railradar("MEMU", "69165 MEMU PASSENGER")
    assert p_class == "MEDIUM"
    assert weight == 5.0


def test_coa_loader_available():
    loader = COALoader()
    assert loader.is_available() is True
    meta = loader.get_metadata()
    assert meta["exists"] is True
    assert meta["timetable_patterns_exists"] is True


def test_coa_loader_generation():
    loader = COALoader()
    base_d = date(2026, 9, 8)
    trains, movements = loader.load_timetable_patterns_for_corridor(
        corridor_id="KR-KUDL-SWV", base_date=base_d, days=7
    )

    assert len(trains) > 0
    assert len(movements) > 0

    # Verify source system is COA
    sample_mov = movements[0]
    assert sample_mov.source == SourceSystem.COA
    assert sample_mov.corridor_id == "KR-KUDL-SWV"
    assert sample_mov.movement_id.startswith("MOV-PAT-")


def test_thane_vashi_corridor_has_coa_traffic():
    loader = COALoader()
    base_d = date(2026, 9, 8)
    trains, movements = loader.load_timetable_patterns_for_corridor(
        corridor_id="CR-TNA-VSH", base_date=base_d, days=7
    )

    assert len(trains) > 0
    assert len(movements) > 0
    assert any(m.corridor_id == "CR-TNA-VSH" for m in movements)


def test_timetable_generator_with_coa():
    base_d = date(2026, 9, 8)
    trains, movements = generate_timetable_and_movements(base_date=base_d, days=7, use_coa=True)

    assert len(trains) > 0
    assert len(movements) > 0
    # COA traffic movements should be present
    sources = {m.source for m in movements}
    assert SourceSystem.COA in sources
