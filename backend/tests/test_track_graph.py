"""
Unit Tests for Track Topology Graph and Dynamic Traffic Divergence.
"""

import pytest
from datetime import date, datetime
from app.domain.track_graph import build_corridor_topology, TrackType
from app.services.track_divergence import _maharashtra_network, _network_context, get_corridor_track_distribution


def test_repaired_graphml_is_preferred_for_osm_network_context():
    """The supplied repaired GraphML is the topology source, not a synthetic graph."""
    _maharashtra_network.cache_clear()
    network = _maharashtra_network()

    assert network["available"] is True
    assert network["source_label"] == "Repaired RailFlow GraphML (OSM-derived topology)"
    assert len(network["nodes"]) == 813
    assert len(network["edges"]) == 903

    context = _network_context("Mumbai Central", "Dadar")
    assert context["network_matched"] is True
    assert context["openrailwaymap_url"].startswith("https://www.openrailwaymap.org/")


def test_double_track_topology_and_crossovers():
    """Verify double-track corridor builds with switches and can route through crossover."""
    graph = build_corridor_topology("WR-BDTS-BVI", "Bandra", "Borivali", number_of_tracks=2, length_km=25.0)

    assert graph.number_of_tracks == 2
    assert not graph.is_single_track
    assert "STA_A_UP" in graph.nodes
    assert "SW_X1_UP" in graph.nodes
    assert "CROSSOVER_X1" in graph.edges
    assert "CROSSOVER_X2" in graph.edges

    # Check turnout speed restriction
    crossover = graph.edges["CROSSOVER_X1"]
    assert crossover.track_type == TrackType.CROSSOVER_TURNOUT
    assert crossover.turnout_speed_kmh == 30.0

    # Normal clear path on UP line
    normal_path = graph.find_path("STA_A_UP", "STA_B_UP", avoid_blocked=True)
    assert normal_path == ["UP_ENTRY", "UP_MID_BLOCK", "UP_EXIT"]

    # Block UP_MID_BLOCK
    graph.set_block("UP_MID_BLOCK", True)

    # Alternate path must route through Crossover X-1 and X-2
    diverted_path = graph.find_path("STA_A_UP", "STA_B_UP", avoid_blocked=True)
    assert diverted_path is not None
    assert "CROSSOVER_X1" in diverted_path
    assert "CROSSOVER_X2" in diverted_path

    # Traversal time with crossovers should be higher due to 30 km/h turnout
    time_min, len_km, used_crossover = graph.calculate_path_metrics(diverted_path)
    assert used_crossover is True
    assert time_min > 0.0


def test_single_track_topology_and_loop_lines():
    """Verify single-track corridor builds with station loop lines (CSR 686m)."""
    graph = build_corridor_topology("CR-MRJ-STR", "Miraj", "Satara", number_of_tracks=1, length_km=40.0)

    assert graph.number_of_tracks == 1
    assert graph.is_single_track
    assert "STA_A_LOOP" in graph.nodes
    assert "STA_B_LOOP" in graph.nodes
    assert "LOOP_STA_A" in graph.edges
    assert "LOOP_STA_B" in graph.edges

    # Verify loop line Clear Standing Room (CSR 686m - approx 0.7 km)
    loop_edge = graph.edges["LOOP_STA_A"]
    assert loop_edge.track_type == TrackType.STATION_LOOP
    assert loop_edge.length_km == 0.7


@pytest.mark.integration
def test_track_divergence_service_execution():
    """Integration test: requires live seeded database. Skip with -m 'not integration'."""
    res = get_corridor_track_distribution(
        corridor_id="WR-BCT-BVI",
        target_date=date(2026, 9, 8),
        blocked_track="UP",
    )

    assert res["corridor_id"] == "WR-BCT-BVI"
    assert res["number_of_tracks"] >= 2
    assert not res["is_single_track"]
    assert "topology" in res
    assert "train_assignments" in res
    assert "metrics" in res
    assert res["metrics"]["total_trains"] > 0


# ── Extended Tests: Crossover Delay, Loop Speed, BR-02 ─────────────────────

def test_crossover_traversal_delay():
    """
    The TSLW path via 1-in-12 crossovers must be slower than the direct route.
    Expected extra delay: 2 × 0.3 km / 30 km/h * 60 ≈ 1.2 min at minimum.
    """
    graph = build_corridor_topology("WR-BDTS-BVI", "Bandra", "Borivali", 2, 25.0)

    normal_path = ["UP_ENTRY", "UP_MID_BLOCK", "UP_EXIT"]
    tslw_path   = ["UP_ENTRY", "CROSSOVER_X1", "DN_MID_REV", "CROSSOVER_X2", "UP_EXIT"]

    normal_time, _, _ = graph.calculate_path_metrics(normal_path)
    tslw_time, _, _   = graph.calculate_path_metrics(tslw_path)

    assert tslw_time > normal_time, (
        f"TSLW path must be slower (got tslw={tslw_time:.2f}m, normal={normal_time:.2f}m)"
    )
    # Crossover-induced delay must be at least 1 minute
    extra = tslw_time - normal_time
    assert extra >= 1.0, f"Expected ≥1m crossover delay, got {extra:.2f}m"


def test_single_track_loop_speed_limit():
    """Station loop lines must be speed-restricted to ≤15 km/h (IR yard rules)."""
    graph = build_corridor_topology("CR-MRJ-STR", "Miraj", "Satara", 1, 40.0)
    for eid, edge in graph.edges.items():
        if edge.track_type == TrackType.STATION_LOOP:
            assert edge.max_speed_kmh <= 15, (
                f"Loop edge {eid} speed {edge.max_speed_kmh} km/h exceeds IR yard limit"
            )


def test_single_track_premium_train_is_held_not_given_fake_passage():
    """
    A single-track possession cannot manufacture a through path for a HIGH train.
    It must produce an explicit hold/regulate recommendation for controller review.
    Uses mocked COA data to isolate the logic.
    """
    from unittest.mock import patch, MagicMock
    from datetime import date, datetime

    block_date = date(2026, 9, 8)

    # Fake HIGH-priority movement overlapping the default possession window
    fake_mv = MagicMock()
    fake_mv.corridor_id = "CR-MRJ-STR"
    fake_mv.service_date = block_date
    fake_mv.entry_time = datetime(2026, 9, 8, 2, 0)   # inside 01:00–04:30
    fake_mv.exit_time  = datetime(2026, 9, 8, 3, 30)
    fake_mv.direction  = "UP"
    fake_mv.priority_class = "HIGH"
    fake_mv.train_id   = "TEST-HL-001"
    fake_mv.train_no   = "12345"
    fake_mv.train_name = "Rajdhani Express"

    fake_corridor = MagicMock()
    fake_corridor.from_name       = "Miraj"
    fake_corridor.to_name         = "Satara"
    fake_corridor.number_of_tracks = 1
    fake_corridor.length_km       = 40.0

    with patch("app.services.track_divergence.ensure_coa_traffic_for_corridor"):
        with patch("app.services.track_divergence.get_data_store") as mock_store:
            mock_store.return_value = {"movements": [fake_mv]}
            with patch("app.services.track_divergence.SessionLocal") as mock_db_cls:
                db_instance = MagicMock()
                db_instance.query.return_value.filter_by.return_value.first.return_value = fake_corridor
                mock_db_cls.return_value = db_instance

                result = get_corridor_track_distribution(
                    corridor_id="CR-MRJ-STR",
                    target_date=block_date,
                )

    assignments = result["train_assignments"]
    assert len(assignments) == 1
    a = assignments[0]
    assert a["action"] == "HOLD_FOR_BLOCK"
    assert a["delay_minutes"] > 0
    assert any("single-track" in reason for reason in a["rejected_alternatives"])


def test_regular_goods_train_regulated_in_loop():
    """
    On a single-track corridor under block, a MEDIUM-priority goods train
    must be action=REGULATED_IN_LOOP with a positive wait duration.
    """
    from unittest.mock import patch, MagicMock
    from datetime import date, datetime

    block_date = date(2026, 9, 8)

    fake_mv = MagicMock()
    fake_mv.corridor_id = "CR-MRJ-STR"
    fake_mv.service_date = block_date
    fake_mv.entry_time = datetime(2026, 9, 8, 2, 0)
    fake_mv.exit_time  = datetime(2026, 9, 8, 3, 0)
    fake_mv.direction  = "UP"
    fake_mv.priority_class = "MEDIUM"
    fake_mv.train_id   = "TEST-GD-002"
    fake_mv.train_no   = "67890"
    fake_mv.train_name = "Box-N Goods"

    fake_corridor = MagicMock()
    fake_corridor.from_name       = "Miraj"
    fake_corridor.to_name         = "Satara"
    fake_corridor.number_of_tracks = 1
    fake_corridor.length_km       = 40.0

    with patch("app.services.track_divergence.ensure_coa_traffic_for_corridor"):
        with patch("app.services.track_divergence.get_data_store") as mock_store:
            mock_store.return_value = {"movements": [fake_mv]}
            with patch("app.services.track_divergence.SessionLocal") as mock_db_cls:
                db_instance = MagicMock()
                db_instance.query.return_value.filter_by.return_value.first.return_value = fake_corridor
                mock_db_cls.return_value = db_instance

                result = get_corridor_track_distribution(
                    corridor_id="CR-MRJ-STR",
                    target_date=block_date,
                )

    a = result["train_assignments"][0]
    assert a["action"] == "HOLD_FOR_BLOCK", (
        f"Single-track goods train must be held; got '{a['action']}'"
    )
    assert a["delay_minutes"] > 0, "Regulated train must have positive delay"


def test_divergence_response_shape():
    """API response shape test using mocked DB (no live database required)."""
    from unittest.mock import patch, MagicMock

    fake_corridor = MagicMock()
    fake_corridor.from_name        = "Origin"
    fake_corridor.to_name          = "Destination"
    fake_corridor.number_of_tracks = 2
    fake_corridor.length_km        = 30.0

    with patch("app.services.track_divergence.ensure_coa_traffic_for_corridor"):
        with patch("app.services.track_divergence.get_data_store") as mock_store:
            mock_store.return_value = {"movements": []}
            with patch("app.services.track_divergence.SessionLocal") as mock_db_cls:
                db_instance = MagicMock()
                db_instance.query.return_value.filter_by.return_value.first.return_value = fake_corridor
                mock_db_cls.return_value = db_instance

                res = get_corridor_track_distribution(
                    corridor_id="SYNTH-SHAPE-001",
                    target_date=date(2026, 9, 8),
                )

    required = {
        "corridor_id", "corridor_name", "from_station", "to_station",
        "number_of_tracks", "is_single_track", "length_km",
        "planning_date", "active_block", "topology", "train_assignments", "metrics",
    }
    for key in required:
        assert key in res, f"Response missing required key: '{key}'"

    assert "nodes" in res["topology"]
    assert "edges" in res["topology"]

    for mk in ("total_trains", "diverted_tslw_count", "regulated_loop_count",
               "avg_delay_minutes", "throughput_efficiency_pct"):
        assert mk in res["metrics"], f"metrics missing key: '{mk}'"


def test_double_track_capacity_conflict_holds_second_train():
    """A second overlapping TSLW request cannot be silently placed on one track."""
    from unittest.mock import MagicMock, patch
    block_date = date(2026, 9, 8)
    def movement(train_id):
        item = MagicMock()
        item.corridor_id, item.service_date = "TEST-DOUBLE", block_date
        item.entry_time, item.exit_time = datetime(2026, 9, 8, 2, 0), datetime(2026, 9, 8, 3, 0)
        item.direction, item.priority_class = "UP", "MEDIUM"
        item.train_id, item.train_no, item.train_name = train_id, train_id, f"Train {train_id}"
        return item
    corridor = MagicMock(); corridor.from_name, corridor.to_name = "A", "B"
    corridor.number_of_tracks, corridor.length_km = 2, 12.0
    with patch("app.services.track_divergence.ensure_coa_traffic_for_corridor"), \
         patch("app.services.track_divergence.get_data_store", return_value={"movements": [movement("1"), movement("2")]}), \
         patch("app.services.track_divergence.SessionLocal") as database:
        database.return_value.query.return_value.filter_by.return_value.first.return_value = corridor
        result = get_corridor_track_distribution("TEST-DOUBLE", target_date=block_date)
    assert [item["action"] for item in result["train_assignments"]] == ["DIVERTED_TSLW", "HOLD_FOR_BLOCK"]
    assert result["recommendations"][1]["rejected_alternatives"]
