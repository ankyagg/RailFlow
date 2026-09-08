"""Regression coverage for formal block approval corridor resolution."""

from app.services import block_approval


def test_assessment_resolves_registered_pilot_corridor_missing_from_map(monkeypatch):
    """A valid optimizer corridor must not fail because map CSV coverage is partial."""
    registered_corridor = {
        "corridor_id": "WR-BCT-MEL",
        "name": "Mumbai Central – Marine Lines",
        "km_start": 0,
        "km_end": 5,
        "number_of_tracks": 4,
    }
    monkeypatch.setattr(block_approval, "_load_corridors", lambda: [])
    monkeypatch.setattr(
        block_approval,
        "get_data_store",
        lambda: {"corridors": [registered_corridor]},
    )

    assert block_approval._corridor("WR-BCT-MEL") == registered_corridor


def test_assessment_rejects_corridor_not_in_any_registered_source(monkeypatch):
    monkeypatch.setattr(block_approval, "_load_corridors", lambda: [])
    monkeypatch.setattr(block_approval, "get_data_store", lambda: {"corridors": []})

    assert block_approval._corridor("UNKNOWN-CORRIDOR") is None
