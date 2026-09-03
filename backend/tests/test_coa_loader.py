"""
Unit tests for COA train schedule dataset loader and movement generator.
"""

from datetime import date
from pathlib import Path
import pytest

from app.generators.coa_loader import COALoader, infer_train_priority
from app.generators.timetable_generator import generate_timetable_and_movements
from app.schemas.enums import SourceSystem


def test_infer_train_priority():
    t_type, p_class, weight = infer_train_priority("12951 MUMBAI RAJDHANI")
    assert p_class == "HIGHEST"
    assert weight == 10.0

    t_type, p_class, weight = infer_train_priority("22222 VANDE BHARAT EXP")
    assert p_class == "HIGHEST"
    assert weight == 10.0

    t_type, p_class, weight = infer_train_priority("12009 SHATABDI EXP")
    assert p_class == "HIGHEST"
    assert weight == 9.5

    t_type, p_class, weight = infer_train_priority("12137 PUNJAB MAIL")
    assert p_class == "HIGH"
    assert weight == 7.0

    t_type, p_class, weight = infer_train_priority("69165 MEMU PASSENGER")
    assert p_class == "MEDIUM"
    assert weight == 5.0


def test_coa_loader_available():
    loader = COALoader()
    assert loader.is_available() is True
    meta = loader.get_metadata()
    assert meta["exists"] is True


def test_coa_loader_generation():
    loader = COALoader()
    base_d = date(2026, 9, 8)
    trains, movements = loader.generate_coa_trains_and_movements(base_date=base_d, days=7)

    assert len(trains) > 0
    assert len(movements) > 0

    # Verify source system is COA
    sample_mov = movements[0]
    assert sample_mov.source == SourceSystem.COA
    assert sample_mov.corridor_id in [
        "COR-CSTM-TNA",
        "COR-KYN-KSRA",
        "COR-KYN-KJT",
        "COR-BRC-ADI",
        "COR-NDLS-AGC",
    ]


def test_timetable_generator_with_coa():
    base_d = date(2026, 9, 8)
    trains, movements = generate_timetable_and_movements(base_date=base_d, days=7, use_coa=True)

    assert len(trains) > 0
    assert len(movements) > 0
    # COA traffic movements should be present
    sources = {m.source for m in movements}
    assert SourceSystem.COA in sources
