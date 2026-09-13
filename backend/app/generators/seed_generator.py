"""
Deterministic Synthetic Data Generator for RailFlow.

Generates realistic TMS (Engineering), SMMS (S&T), and TDMS (Traction)
maintenance tasks, assets, crews, equipment, and goods forecasts for
pilot corridors on Indian Railways.

All data is seeded deterministically so results are reproducible.
All records are clearly labelled as synthetic.
"""

import random
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from app.schemas.asset import Asset
from app.schemas.enums import (
    BlockType,
    Department,
    Severity,
    SourceSystem,
)
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask
from app.schemas.train import GoodsForecast

# ---------------------------------------------------------------------------
# Constants — Indian Railways domain-accurate defect types & equipment
# ---------------------------------------------------------------------------

PILOT_CORRIDORS = [
    # WR Suburban — Mumbai Western Railway (4-track: Up/Down Slow + Up/Down Fast)
    {"corridor_id": "WR-BDTS-BVI",  "name": "Mumbai Bandra – Borivali",        "km_start": 0, "km_end": 19,  "number_of_tracks": 4},
    {"corridor_id": "WR-BVI-DDR",   "name": "Borivali – Mumbai Dadar West",    "km_start": 0, "km_end": 13,  "number_of_tracks": 4},
    {"corridor_id": "WR-BCT-MEL",   "name": "Mumbai Central – Marine Lines",   "km_start": 0, "km_end": 5,   "number_of_tracks": 4},
    {"corridor_id": "WR-BVI-VR",    "name": "Borivali – Virar",                "km_start": 0, "km_end": 41,  "number_of_tracks": 4},
    {"corridor_id": "WR-BVI-PLG",   "name": "Borivali – Palghar",              "km_start": 0, "km_end": 77,  "number_of_tracks": 2},
    # CR Suburban — Mumbai Central Railway
    {"corridor_id": "CR-PNVL-ROHA", "name": "Panvel – Roha",                  "km_start": 0, "km_end": 78,  "number_of_tracks": 1},
    {"corridor_id": "CR-PNVL-RN",   "name": "Panvel – Ratnagiri",             "km_start": 0, "km_end": 288, "number_of_tracks": 1},
    {"corridor_id": "CR-BIRD-BSR",  "name": "Bhiwandi Road – Vasai Road",     "km_start": 0, "km_end": 28,  "number_of_tracks": 2},
    # Konkan Railway — entirely single-track throughout
    {"corridor_id": "KR-KUDL-SWV",  "name": "Kudal – Sawantwadi Road",        "km_start": 0, "km_end": 21,  "number_of_tracks": 1},
    {"corridor_id": "KR-KKW-RN",    "name": "Kankavali – Ratnagiri",          "km_start": 0, "km_end": 124, "number_of_tracks": 1},
    {"corridor_id": "KR-CHI-ROHA",  "name": "Chiplun – Roha",                 "km_start": 0, "km_end": 133, "number_of_tracks": 1},
    {"corridor_id": "KR-CHI-PNVL",  "name": "Chiplun – Panvel",               "km_start": 0, "km_end": 206, "number_of_tracks": 1},
    # CR Pune–Miraj
    {"corridor_id": "CR-KRD-STR",   "name": "Karad – Satara",                 "km_start": 0, "km_end": 59,  "number_of_tracks": 1},
    {"corridor_id": "CR-MRJ-SLI",   "name": "Miraj Jn – Sangli",              "km_start": 0, "km_end": 8,   "number_of_tracks": 2},
    {"corridor_id": "CR-KOP-MRJ",   "name": "Kolhapur – Miraj Jn",            "km_start": 0, "km_end": 48,  "number_of_tracks": 1},
    {"corridor_id": "CR-KRD-SLI",   "name": "Karad – Sangli",                 "km_start": 0, "km_end": 69,  "number_of_tracks": 1},
    # WR BSR-PNVL cross-zone
    {"corridor_id": "WR-BSR-PNVL",  "name": "Vasai Road – Panvel",            "km_start": 0, "km_end": 66,  "number_of_tracks": 2},
]


TMS_DEFECT_TYPES = [
    ("Rail Fracture", Severity.CRITICAL, True, 90, 120, "P.Way Gang", BlockType.TRACK),
    ("Track Geometry OMS Peak", Severity.HIGH, False, 70, 90, "P.Way Gang", BlockType.TRACK),
    ("Ballast Renewal", Severity.MEDIUM, False, 50, 180, "P.Way Gang", BlockType.TRACK),
    ("Switch/Crossing Renewal", Severity.HIGH, True, 80, 150, "P.Way Gang", BlockType.TRACK),
    ("Rail Grinding", Severity.LOW, False, 30, 240, "P.Way Gang", BlockType.TRACK),
    ("Weld Repair (AT/FB)", Severity.HIGH, True, 75, 60, "P.Way Gang", BlockType.TRACK),
    ("Bridge Inspection", Severity.MEDIUM, False, 40, 120, "Bridge Gang", BlockType.TRACK),
    ("Level Crossing Repair", Severity.MEDIUM, False, 55, 90, "P.Way Gang", BlockType.TRACK),
]

# TRC inspection runs — separate pool, special handling (corridor-wide, not point tasks)
TRC_DEFECT_TYPES = [
    ("Track Recording Car Run (Mandatory)", Severity.HIGH, False, 85, 0, "TRC Operator", BlockType.TRC),
    ("Track Recording Car Run (Overdue)", Severity.CRITICAL, True, 95, 0, "TRC Operator", BlockType.TRC),
    ("Ultrasonic Rail Testing Run", Severity.HIGH, True, 80, 0, "TRC Operator", BlockType.TRC),
]

SMMS_DEFECT_TYPES = [
    ("Point Machine Overhaul", Severity.HIGH, True, 85, 120, "S&T Technician", BlockType.SIGNAL),
    ("Axle Counter Reset/Repair", Severity.CRITICAL, True, 95, 60, "S&T Technician", BlockType.SIGNAL),
    ("Track Circuit Maintenance", Severity.MEDIUM, False, 50, 90, "S&T Technician", BlockType.SIGNAL),
    ("Signal Head Replacement", Severity.HIGH, True, 70, 45, "S&T Technician", BlockType.SIGNAL),
    ("Cable Jointing/Repair", Severity.LOW, False, 30, 120, "S&T Cable Gang", BlockType.SIGNAL),
    ("Interlocking Relay Testing", Severity.CRITICAL, True, 90, 180, "S&T Technician", BlockType.SIGNAL),
    ("LED Signal Conversion", Severity.LOW, False, 20, 60, "S&T Technician", BlockType.SIGNAL),
]

TDMS_DEFECT_TYPES = [
    ("OHE Annual Inspection", Severity.MEDIUM, False, 40, 180, "OHE Lineman", BlockType.OHE),
    ("Contact Wire Replacement", Severity.CRITICAL, True, 95, 240, "OHE Lineman", BlockType.OHE),
    ("Cantilever Adjustment", Severity.HIGH, False, 60, 90, "OHE Lineman", BlockType.OHE),
    ("Isolator Replacement", Severity.HIGH, True, 80, 60, "OHE Lineman", BlockType.OHE),
    ("Dropper Renewal", Severity.MEDIUM, False, 45, 120, "OHE Lineman", BlockType.OHE),
    ("Mast Foundation Repair", Severity.HIGH, False, 70, 150, "OHE Lineman", BlockType.OHE),
    ("Feeder Cable Inspection", Severity.LOW, False, 25, 90, "OHE Cable Gang", BlockType.OHE),
]

EQUIPMENT_TEMPLATES = [
    ("EQ-TMM", "Tamping Machine", "ENGINEERING", ["Track Geometry OMS Peak", "Ballast Renewal"]),
    ("EQ-RGM", "Rail Grinder", "ENGINEERING", ["Rail Grinding"]),
    ("EQ-BCM", "Ballast Cleaning Machine", "ENGINEERING", ["Ballast Renewal"]),
    ("EQ-TWG", "Tower Wagon", "TRACTION", ["OHE Annual Inspection", "Contact Wire Replacement",
                                             "Cantilever Adjustment", "Dropper Renewal"]),
    ("EQ-WRT", "Wiring Train", "TRACTION", ["Contact Wire Replacement"]),
    ("EQ-PTT", "Point Testing Trolley", "S_AND_T", ["Point Machine Overhaul"]),
]


class SeedGenerator:
    """Deterministic synthetic data generator for RailFlow pilot data."""

    def __init__(self, seed: int = 42, base_date: Optional[date] = None):
        self.rng = random.Random(seed)
        self.base_date = base_date or date(2026, 9, 8)  # Monday of planning week

    # ------------------------------------------------------------------
    # Assets
    # ------------------------------------------------------------------

    def generate_assets(self) -> List[Asset]:
        """Generate assets across all pilot corridors and departments."""
        assets: List[Asset] = []
        counter = 1
        for cor in PILOT_CORRIDORS:
            for dept, prefix, types in [
                (Department.ENGINEERING, "ENG", ["Rail Section", "Switch", "Bridge", "Level Crossing"]),
                (Department.S_AND_T, "SNT", ["Point Machine", "Axle Counter", "Track Circuit", "Signal Head"]),
                (Department.TRACTION, "TRD", ["OHE Mast", "Contact Wire Span", "Isolator", "Feeder"]),
            ]:
                for asset_type in types:
                    km = self.rng.randint(cor["km_start"], cor["km_end"])
                    assets.append(Asset(
                        asset_id=f"AST-{prefix}-{counter:04d}",
                        asset_type=asset_type,
                        department=dept,
                        corridor_id=cor["corridor_id"],
                        location_description=f"KM {km}/{self.rng.randint(0, 900):03d}, {cor['name']}",
                        criticality_score=self.rng.randint(20, 100),
                        status="ACTIVE",
                    ))
                    counter += 1
        return assets

    # ------------------------------------------------------------------
    # Maintenance Tasks
    # ------------------------------------------------------------------

    def _generate_dept_tasks(
        self,
        assets: List[Asset],
        department: Department,
        source_system: SourceSystem,
        defect_pool: list,
        count: int,
        id_prefix: str,
    ) -> List[MaintenanceTask]:
        dept_assets = [a for a in assets if a.department == department]
        tasks: List[MaintenanceTask] = []
        for i in range(1, count + 1):
            asset = self.rng.choice(dept_assets)
            defect_name, severity, safety, impact, duration, crew_type, block_type = self.rng.choice(defect_pool)
            detected_days_ago = self.rng.randint(0, 30)
            detected_at = datetime.combine(self.base_date - timedelta(days=detected_days_ago), datetime.min.time())
            due_delta = self.rng.randint(1, 14)
            due_at = datetime.combine(self.base_date + timedelta(days=due_delta), datetime.min.time())
            overdue = max(0, (self.base_date - (detected_at.date() + timedelta(days=due_delta))).days)

            cid_parts = asset.corridor_id.split("-")
            zone_code = cid_parts[0] if len(cid_parts) >= 3 else "CR"
            line_choice = self.rng.choice(["UP Line", "DOWN Line", "Single Line"])
            km_val = self.rng.randint(10, 250)
            tp_val = self.rng.randint(1, 24)
            km_chain = f"{km_val}/{tp_val}"
            div_choice = "Mumbai" if zone_code in ("CR", "WR") else "Karwar" if zone_code == "KR" else "Pune"
            loc_summary = f"{zone_code} / {div_choice} Div / {asset.corridor_id} / {line_choice} @ KM {km_chain}"

            tasks.append(MaintenanceTask(
                task_id=f"{id_prefix}-{i:05d}",
                source_system=source_system,
                source_record_id=f"{id_prefix}-RAW-{i:05d}",
                department=department,
                asset_id=asset.asset_id,
                corridor_id=asset.corridor_id,
                defect_type=defect_name,
                severity=severity,
                safety_critical=safety,
                detected_at=detected_at,
                due_at=due_at,
                overdue_days=overdue,
                failure_risk=None,  # Placeholder until ML Phase 14
                operational_impact=min(100, max(0, impact + self.rng.randint(-10, 10))),
                estimated_work_minutes=max(15, duration + self.rng.randint(-15, 30)),
                setup_minutes=self.rng.choice([10, 15, 20]),
                clearance_minutes=self.rng.choice([5, 10, 15]),
                required_block_type=block_type,
                track_occupation_required=True,
                signal_disconnection_required=(department == Department.S_AND_T),
                power_isolation_required=(department == Department.TRACTION),
                required_crew_type=crew_type,
                required_crew_count=self.rng.randint(2, 12),
                required_equipment_ids=[],
                dependency_ids=[],
                status="OPEN",
                zone=zone_code,
                division=div_choice,
                section=asset.corridor_id,
                line=line_choice,
                km_chainage=km_chain,
                location_description=loc_summary,
            ))
        return tasks

    def generate_tasks(self, assets: List[Asset]) -> List[MaintenanceTask]:
        """Generate 15-20 tasks per department (45-60 total) + TRC inspection runs."""
        tms  = self._generate_dept_tasks(assets, Department.ENGINEERING, SourceSystem.TMS, TMS_DEFECT_TYPES, 20, "TMS")
        smms = self._generate_dept_tasks(assets, Department.S_AND_T, SourceSystem.SMMS, SMMS_DEFECT_TYPES, 15, "SMMS")
        tdms = self._generate_dept_tasks(assets, Department.TRACTION, SourceSystem.TDMS, TDMS_DEFECT_TYPES, 15, "TDMS")
        trc  = self._generate_trc_tasks(assets)
        return tms + smms + tdms + trc

    def _generate_trc_tasks(self, assets: List[Asset]) -> List[MaintenanceTask]:
        """
        Generate TRC (Track Recording Car) inspection run tasks.
        These are corridor-wide runs — duration is derived from corridor length
        at TRC operating speed (~80 km/h) plus 30-min setup each end.
        CAG report found 30-100% shortfalls in TRC inspections — these are
        critical safety tasks that must be scheduled explicitly.
        """
        tasks: List[MaintenanceTask] = []
        # Generate 1 TRC run per 4 corridors (sample — real IR would schedule all)
        sample_corridors = self.rng.sample(PILOT_CORRIDORS, min(4, len(PILOT_CORRIDORS)))
        for idx, cor in enumerate(sample_corridors):
            defect_name, severity, safety, impact, _, crew_type, block_type = self.rng.choice(TRC_DEFECT_TYPES)
            # Corridor length in km → duration at 80 km/h + 30 min setup each end
            km_length   = cor.get("km_end", 100) - cor.get("km_start", 0)
            run_minutes = max(30, int((km_length / 80) * 60))   # transit time
            total_mins  = run_minutes + 60                       # +60 setup/clearance

            detected_days_ago = self.rng.randint(5, 45)          # TRC runs are often overdue
            detected_at = datetime.combine(
                self.base_date - timedelta(days=detected_days_ago),
                datetime.min.time(),
            )
            due_delta = self.rng.randint(1, 7)
            due_at    = datetime.combine(
                self.base_date + timedelta(days=due_delta),
                datetime.min.time(),
            )
            overdue = max(0, (self.base_date - (detected_at.date() + timedelta(days=due_delta))).days)

            # TRC tasks reference a TRD asset as proxy (no specific point asset)
            eng_assets = [a for a in assets if a.department == Department.ENGINEERING
                          and a.corridor_id == cor["corridor_id"]]
            asset = eng_assets[0] if eng_assets else assets[0]

            tasks.append(MaintenanceTask(
                task_id=f"TRC-{idx+1:05d}",
                source_system=SourceSystem.TMS,
                source_record_id=f"TRC-RAW-{idx+1:05d}",
                department=Department.ENGINEERING,
                asset_id=asset.asset_id,
                corridor_id=cor["corridor_id"],
                defect_type=defect_name,
                severity=severity,
                safety_critical=safety,
                detected_at=detected_at,
                due_at=due_at,
                overdue_days=overdue,
                failure_risk=None,
                operational_impact=min(100, max(0, impact + self.rng.randint(-5, 5))),
                estimated_work_minutes=total_mins,
                setup_minutes=30,
                clearance_minutes=30,
                required_block_type=block_type,
                track_occupation_required=True,       # TRC must run on live track — full possession
                signal_disconnection_required=False,
                power_isolation_required=False,
                required_crew_type=crew_type,
                required_crew_count=3,
                required_equipment_ids=[],
                dependency_ids=[],
                status="OPEN",
            ))
        return tasks

    # ------------------------------------------------------------------
    # Crews
    # ------------------------------------------------------------------

    def generate_crews(self) -> Tuple[List[Crew], List[CrewAvailability]]:
        crews: List[Crew] = []
        avail: List[CrewAvailability] = []
        templates = [
            (Department.ENGINEERING, "P.Way Gang", ["track_renewal", "welding", "tamping"], 12),
            (Department.ENGINEERING, "Bridge Gang", ["bridge_inspection", "masonry"], 8),
            (Department.S_AND_T, "S&T Technician", ["signalling", "interlocking", "relay_testing"], 6),
            (Department.S_AND_T, "S&T Cable Gang", ["cable_jointing", "cable_laying"], 8),
            (Department.TRACTION, "OHE Lineman", ["ohe_maintenance", "contact_wire", "isolator"], 8),
            (Department.TRACTION, "OHE Cable Gang", ["feeder_cable", "earthing"], 6),
        ]
        # Keep the original 18 IDs stable, then add a second shift/depot pool.
        # Stable source IDs are required for reproducible plans and upgrades.
        legacy_depots = ["Borivali Depot", "Panvel Depot", "Kudal Depot"]
        expansion_depots = ["Miraj Depot", "Karad Depot"]
        night_shift_depots = ["Borivali Night Shift", "Panvel Night Shift"]
        idx = 1
        for depot_pool, is_night_shift in (
            (legacy_depots, False),
            (expansion_depots, False),
            (night_shift_depots, True),
        ):
            for dept, crew_type, skills, size in templates:
                for depot in depot_pool:
                    crew_id = f"CRW-{idx:03d}"
                    crews.append(Crew(
                        crew_id=crew_id,
                        department=dept,
                        crew_type=crew_type,
                        skill_tags=skills,
                        crew_size=size,
                        home_location=depot,
                    ))
                    # Day crews work 06:00–18:00. Dedicated night crews cover
                    # the traffic-light 18:00–06:00 possession windows.
                    # Keep resource availability ahead of both weekly and
                    # monthly planning runs; timetable data can still remain
                    # limited to its authoritative horizon.
                    day_offsets = range(-1, 31) if is_night_shift else range(30)
                    for day_offset in day_offsets:
                        d = self.base_date + timedelta(days=day_offset)
                        available_from = datetime.combine(
                            d,
                            datetime.min.time().replace(hour=18 if is_night_shift else 6),
                        )
                        available_to = datetime.combine(
                            d + timedelta(days=1) if is_night_shift else d,
                            datetime.min.time().replace(hour=6 if is_night_shift else 18),
                        )
                        avail.append(CrewAvailability(
                            crew_id=crew_id,
                            available_from=available_from,
                            available_to=available_to,
                            status="AVAILABLE",
                        ))
                    idx += 1

        # Capacity expansion for the deterministic demonstration dataset.
        # These are explicitly synthetic relief crews; they ensure high-demand
        # tasks (up to 12 people) can be evaluated by the solver without
        # relaxing resource constraints.  The original CRW-001..042 IDs remain
        # unchanged so existing plans and source references stay reproducible.
        relief_templates = [
            (Department.S_AND_T, "S&T Technician", ["signalling", "interlocking", "relay_testing"], 14),
            (Department.TRACTION, "OHE Lineman", ["ohe_maintenance", "contact_wire", "isolator"], 14),
            (Department.ENGINEERING, "TRC Operator", ["track_recording", "ultrasonic_testing"], 6),
        ]
        for depot_pool, is_night_shift in (
            (legacy_depots, False),
            (expansion_depots, False),
            (night_shift_depots, True),
        ):
            for dept, crew_type, skills, size in relief_templates:
                for depot in depot_pool:
                    crew_id = f"CRW-{idx:03d}"
                    crews.append(Crew(
                        crew_id=crew_id,
                        department=dept,
                        crew_type=crew_type,
                        skill_tags=skills,
                        crew_size=size,
                        home_location=depot,
                    ))
                    day_offsets = range(-1, 31) if is_night_shift else range(30)
                    for day_offset in day_offsets:
                        d = self.base_date + timedelta(days=day_offset)
                        avail.append(CrewAvailability(
                            crew_id=crew_id,
                            available_from=datetime.combine(d, datetime.min.time().replace(hour=18 if is_night_shift else 6)),
                            available_to=datetime.combine(
                                d + timedelta(days=1) if is_night_shift else d,
                                datetime.min.time().replace(hour=6 if is_night_shift else 18),
                            ),
                            status="AVAILABLE",
                        ))
                    idx += 1
        return crews, avail

    # ------------------------------------------------------------------
    # Equipment
    # ------------------------------------------------------------------

    def generate_equipment(self) -> Tuple[List[Equipment], List[EquipmentAvailability]]:
        equip: List[Equipment] = []
        avail: List[EquipmentAvailability] = []
        idx = 1
        depots = ["Borivali Depot", "Panvel Depot", "Miraj Depot"]
        for prefix, eq_type, dept_str, compat in EQUIPMENT_TEMPLATES:
            for depot in depots[:2]:
                eq_id = f"{prefix}-{idx:03d}"
                equip.append(Equipment(
                    equipment_id=eq_id,
                    equipment_type=eq_type,
                    home_location=depot,
                    compatible_task_types=compat,
                    status="ACTIVE",
                ))
                for day_offset in range(7):
                    d = self.base_date + timedelta(days=day_offset)
                    avail.append(EquipmentAvailability(
                        equipment_id=eq_id,
                        available_from=datetime.combine(d, datetime.min.time().replace(hour=0)),
                        available_to=datetime.combine(d, datetime.min.time().replace(hour=23, minute=59)),
                        status="AVAILABLE",
                    ))
                idx += 1
        return equip, avail

    # ------------------------------------------------------------------
    # Goods Forecast
    # ------------------------------------------------------------------

    def generate_goods_forecasts(self) -> List[GoodsForecast]:
        forecasts: List[GoodsForecast] = []
        idx = 1
        for cor in PILOT_CORRIDORS:
            for day_offset in range(7):
                d = self.base_date + timedelta(days=day_offset)
                # 2-3 goods windows per corridor per day
                for slot_start_hour in [1, 14, 20]:
                    duration_hours = self.rng.choice([2, 3])
                    end_hour = min(23, slot_start_hour + duration_hours)
                    forecasts.append(GoodsForecast(
                        forecast_id=f"GF-{idx:05d}",
                        corridor_id=cor["corridor_id"],
                        service_date=d,
                        window_start=datetime.combine(d, datetime.min.time().replace(hour=slot_start_hour)),
                        window_end=datetime.combine(d, datetime.min.time().replace(
                            hour=end_hour
                        )),
                        expected_goods_trains=self.rng.randint(1, 6),
                        confidence=round(self.rng.uniform(0.6, 0.95), 2),
                        commodity_class=self.rng.choice(["Coal", "Foodgrain", "Container", "POL", "Cement"]),
                        source=SourceSystem.SYNTHETIC,
                    ))
                    idx += 1
        return forecasts

    # ------------------------------------------------------------------
    # Generate All
    # ------------------------------------------------------------------

    def generate_all(self) -> dict:
        """Generate the complete pilot dataset and return as a dict of lists."""
        assets = self.generate_assets()
        tasks = self.generate_tasks(assets)
        crews, crew_avail = self.generate_crews()
        equipment, equip_avail = self.generate_equipment()
        goods = self.generate_goods_forecasts()

        # Specific synthetic critical block request: Mumbai Central – Marine Lines (Daytime)
        bct_mel_asset = Asset(
            asset_id="AST-ENG-BCT-MEL-001",
            asset_type="Rail Section",
            department=Department.ENGINEERING,
            corridor_id="WR-BCT-MEL",
            location_description="KM 3/400, Mumbai Central – Marine Lines (Down Slow Line)",
            criticality_score=98,
            status="ACTIVE",
        )
        assets.append(bct_mel_asset)

        crit_task = MaintenanceTask(
            task_id="TMS-CRIT-BCT-MEL-001",
            source_system=SourceSystem.TMS,
            source_record_id="TMS-CRIT-RAW-9999",
            department=Department.ENGINEERING,
            asset_id=bct_mel_asset.asset_id,
            corridor_id="WR-BCT-MEL",
            defect_type="Emergency Rail Fracture & Track Renewal",
            severity=Severity.CRITICAL,
            safety_critical=True,
            detected_at=datetime.combine(self.base_date - timedelta(days=2), datetime.min.time()),
            due_at=datetime.combine(self.base_date + timedelta(days=1), datetime.min.time()),
            overdue_days=3,
            failure_risk=96,
            operational_impact=95,
            estimated_work_minutes=120,
            setup_minutes=15,
            clearance_minutes=15,
            required_block_type=BlockType.TRACK,
            track_occupation_required=True,
            signal_disconnection_required=False,
            power_isolation_required=False,
            required_crew_type="P.Way Gang",
            required_crew_count=10,
            required_equipment_ids=[],
            dependency_ids=[],
            status="OPEN",
            zone="WR",
            division="Mumbai",
            section="WR-BCT-MEL",
            line="Down Slow Line",
            km_chainage="3/400",
            location_description="WR / Mumbai Div / WR-BCT-MEL / Down Slow Line @ KM 3/400 (Mumbai Central – Marine Lines)",
        )
        tasks.insert(0, crit_task)

        return {
            "corridors": PILOT_CORRIDORS,
            "assets": assets,
            "tasks": tasks,
            "crews": crews,
            "crew_availability": crew_avail,
            "equipment": equipment,
            "equipment_availability": equip_avail,
            "goods_forecasts": goods,
        }
