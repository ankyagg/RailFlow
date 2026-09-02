"""
Timetable and Train Movement Generator for RailFlow.

Generates realistic Indian Railways scheduled train services (Vande Bharat,
Rajdhani, Mail/Express, Passenger, and Suburban locals) and maps their
corridor entry/exit occupancy intervals.
"""

from datetime import date, datetime, timedelta
import random
from typing import List, Optional, Tuple

from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import Train, TrainMovement

# Master catalog of authentic Indian Railways train services
AUTHENTIC_TRAINS = [
    # Premium High Priority
    {
        "train_id": "TR-22222",
        "train_no": "22222",
        "train_name": "CSMT – NZM Rajdhani / Vande Bharat",
        "train_type": "Vande Bharat",
        "priority_class": "HIGHEST",
        "priority_weight": 10.0,
        "corridors": ["COR-KYN-KSRA", "COR-CSTM-TNA"],
        "base_slots": [(6, 15, 30), (18, 45, 30)],  # (hour, minute, transit_duration_min)
    },
    {
        "train_id": "TR-12951",
        "train_no": "12951",
        "train_name": "Mumbai – New Delhi Rajdhani Express",
        "train_type": "Rajdhani",
        "priority_class": "HIGHEST",
        "priority_weight": 10.0,
        "corridors": ["COR-BRC-ADI", "COR-NDLS-AGC"],
        "base_slots": [(7, 30, 45), (20, 15, 45)],
    },
    {
        "train_id": "TR-12009",
        "train_no": "12009",
        "train_name": "Mumbai – Ahmedabad Shatabdi Express",
        "train_type": "Shatabdi",
        "priority_class": "HIGHEST",
        "priority_weight": 9.5,
        "corridors": ["COR-BRC-ADI"],
        "base_slots": [(10, 0, 40), (16, 20, 40)],
    },
    {
        "train_id": "TR-12001",
        "train_no": "12001",
        "train_name": "Bhopal Shatabdi Express",
        "train_type": "Shatabdi",
        "priority_class": "HIGHEST",
        "priority_weight": 9.5,
        "corridors": ["COR-NDLS-AGC"],
        "base_slots": [(6, 0, 55), (21, 30, 55)],
    },
    # Mail & Express
    {
        "train_id": "TR-12137",
        "train_no": "12137",
        "train_name": "Punjab Mail",
        "train_type": "Mail/Express",
        "priority_class": "HIGH",
        "priority_weight": 7.0,
        "corridors": ["COR-KYN-KSRA", "COR-CSTM-TNA", "COR-NDLS-AGC"],
        "base_slots": [(19, 30, 40), (8, 15, 40)],
    },
    {
        "train_id": "TR-12859",
        "train_no": "12859",
        "train_name": "Gitanjali Express",
        "train_type": "Superfast Express",
        "priority_class": "HIGH",
        "priority_weight": 7.0,
        "corridors": ["COR-KYN-KSRA", "COR-CSTM-TNA"],
        "base_slots": [(6, 45, 35), (21, 10, 35)],
    },
    {
        "train_id": "TR-11057",
        "train_no": "11057",
        "train_name": "Amritsar Express",
        "train_type": "Express",
        "priority_class": "HIGH",
        "priority_weight": 6.5,
        "corridors": ["COR-KYN-KSRA", "COR-NDLS-AGC"],
        "base_slots": [(0, 30, 45), (14, 15, 45)],
    },
    {
        "train_id": "TR-12925",
        "train_no": "12925",
        "train_name": "Paschim Express",
        "train_type": "Superfast Express",
        "priority_class": "HIGH",
        "priority_weight": 7.0,
        "corridors": ["COR-BRC-ADI", "COR-NDLS-AGC"],
        "base_slots": [(11, 45, 50), (17, 10, 50)],
    },
    {
        "train_id": "TR-12123",
        "train_no": "12123",
        "train_name": "Deccan Queen Express",
        "train_type": "Superfast Express",
        "priority_class": "HIGH",
        "priority_weight": 7.5,
        "corridors": ["COR-KYN-KJT", "COR-CSTM-TNA"],
        "base_slots": [(17, 10, 35), (8, 0, 35)],
    },
    # Passenger / Suburban Local services
    {
        "train_id": "TR-SUB-KSRA",
        "train_no": "EMU-K91",
        "train_name": "Kasara Fast Local",
        "train_type": "Suburban Local",
        "priority_class": "MEDIUM",
        "priority_weight": 4.5,
        "corridors": ["COR-KYN-KSRA", "COR-CSTM-TNA"],
        "base_slots": [(7, 0, 35), (8, 30, 35), (16, 0, 35), (18, 0, 35)],
    },
    {
        "train_id": "TR-SUB-KJT",
        "train_no": "EMU-S21",
        "train_name": "Karjat Fast Local",
        "train_type": "Suburban Local",
        "priority_class": "MEDIUM",
        "priority_weight": 4.5,
        "corridors": ["COR-KYN-KJT", "COR-CSTM-TNA"],
        "base_slots": [(7, 45, 35), (9, 15, 35), (17, 30, 35), (19, 45, 35)],
    },
    {
        "train_id": "TR-MEMU-BRC",
        "train_no": "69165",
        "train_name": "Vadodara – Ahmedabad MEMU",
        "train_type": "Passenger/MEMU",
        "priority_class": "MEDIUM",
        "priority_weight": 3.5,
        "corridors": ["COR-BRC-ADI"],
        "base_slots": [(8, 15, 50), (13, 0, 50), (18, 30, 50)],
    },
]


def generate_timetable_and_movements(
    base_date: date = date(2026, 9, 8),
    days: int = 7,
    use_coa: bool = True,
    coa_csv_path: Optional[str] = None,
) -> Tuple[List[Train], List[TrainMovement]]:
    """
    Generate master Train catalog and date-specific TrainMovement records
    for the planning horizon across all pilot corridors.

    Tries loading real Indian Railways COA schedule data from CSV via COALoader first.
    Falls back to synthetic authentic timetable if CSV is unavailable or use_coa=False.
    """
    if use_coa:
        from app.generators.coa_loader import COALoader

        loader = COALoader(dataset_path=coa_csv_path)
        if loader.is_available():
            trains, movements = loader.generate_coa_trains_and_movements(base_date=base_date, days=days)
            if trains and movements:
                return trains, movements

    # Synthetic Fallback
    trains: List[Train] = []
    movements: List[TrainMovement] = []

    # Build Train models
    for t_spec in AUTHENTIC_TRAINS:
        trains.append(
            Train(
                train_id=t_spec["train_id"],
                train_no=t_spec["train_no"],
                train_name=t_spec["train_name"],
                train_type=t_spec["train_type"],
                priority_class=t_spec["priority_class"],
                priority_weight=t_spec["priority_weight"],
            )
        )

    mov_idx = 1
    # Generate movements for each day
    for day_offset in range(days):
        service_date = base_date + timedelta(days=day_offset)

        for t_spec in AUTHENTIC_TRAINS:
            train_id = t_spec["train_id"]
            corridors = t_spec["corridors"]
            slots = t_spec["base_slots"]

            for corridor_id in corridors:
                for s_idx, (hour, minute, duration_min) in enumerate(slots):
                    entry_dt = datetime.combine(
                        service_date,
                        datetime.min.time().replace(hour=hour, minute=minute),
                    )
                    exit_dt = entry_dt + timedelta(minutes=duration_min)
                    direction = Direction.UP if s_idx % 2 == 0 else Direction.DOWN

                    movements.append(
                        TrainMovement(
                            movement_id=f"MOV-{mov_idx:05d}",
                            train_id=train_id,
                            corridor_id=corridor_id,
                            service_date=service_date,
                            direction=direction,
                            entry_time=entry_dt,
                            exit_time=exit_dt,
                            source=SourceSystem.TIMETABLE,
                        )
                    )
                    mov_idx += 1

    return trains, movements

