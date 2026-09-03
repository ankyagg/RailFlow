"""
Timetable and Train Movement Generator for RailFlow.

Priority order for data sourcing:
  1. RailRadar API  (live, real IR timetable)   ← primary source
  2. CSV snapshot   (data/raw/train_schedule_india.csv)
  3. Synthetic      (hard-coded authentic IR train catalog)

The synthetic fallback is kept intentionally so the system always
produces a valid dataset regardless of API or file availability.
"""

from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from app.schemas.enums import Direction, SourceSystem
from app.schemas.train import Train, TrainMovement


# ── Synthetic authentic IR train catalog (fallback only) ──────────────────
# Used ONLY when both RailRadar and CSV are unavailable.
_SYNTHETIC_TRAINS = [
    # Premium – HIGHEST priority
    dict(id="TR-22222",  no="22222",  name="CSMT–NZM Vande Bharat Express",
         type="Vande Bharat",      pc="HIGHEST", pw=10.0,
         corridors=["COR-KYN-KSRA","COR-CSTM-TNA"],
         slots=[(6,15,30),(18,45,30)]),
    dict(id="TR-12951",  no="12951",  name="Mumbai–New Delhi Rajdhani Express",
         type="Rajdhani Express",  pc="HIGHEST", pw=10.0,
         corridors=["COR-BRC-ADI","COR-NDLS-AGC"],
         slots=[(7,30,45),(20,15,45)]),
    dict(id="TR-12009",  no="12009",  name="Mumbai–Ahmedabad Shatabdi Express",
         type="Shatabdi Express",  pc="HIGHEST", pw=9.5,
         corridors=["COR-BRC-ADI"],
         slots=[(10,0,40),(16,20,40)]),
    dict(id="TR-12001",  no="12001",  name="Bhopal Shatabdi Express",
         type="Shatabdi Express",  pc="HIGHEST", pw=9.5,
         corridors=["COR-NDLS-AGC"],
         slots=[(6,0,55),(21,30,55)]),
    dict(id="TR-12071",  no="12071",  name="CSMT–Hingoli Shatabdi Express",
         type="Shatabdi Express",  pc="HIGHEST", pw=9.5,
         corridors=["COR-KYN-KSRA"],
         slots=[(13,10,67)]),
    # High – Mail/Express
    dict(id="TR-12137",  no="12137",  name="Punjab Mail",
         type="Mail Express",      pc="HIGH",    pw=7.0,
         corridors=["COR-KYN-KSRA","COR-CSTM-TNA","COR-NDLS-AGC"],
         slots=[(19,30,40),(8,15,40)]),
    dict(id="TR-12859",  no="12859",  name="Gitanjali Express",
         type="Superfast Express", pc="HIGH",    pw=7.5,
         corridors=["COR-KYN-KSRA","COR-CSTM-TNA"],
         slots=[(6,45,35),(21,10,35)]),
    dict(id="TR-11057",  no="11057",  name="Amritsar Express",
         type="Mail Express",      pc="HIGH",    pw=6.5,
         corridors=["COR-KYN-KSRA","COR-NDLS-AGC"],
         slots=[(0,30,53),(14,15,53)]),
    dict(id="TR-12925",  no="12925",  name="Paschim Express",
         type="Superfast Express", pc="HIGH",    pw=7.0,
         corridors=["COR-BRC-ADI","COR-NDLS-AGC"],
         slots=[(11,45,50),(17,10,50)]),
    dict(id="TR-12123",  no="12123",  name="Deccan Queen Express",
         type="Superfast Express", pc="HIGH",    pw=7.5,
         corridors=["COR-KYN-KJT","COR-CSTM-TNA"],
         slots=[(17,10,35),(8,0,35)]),
    dict(id="TR-17617",  no="17617",  name="Tapovan Express",
         type="Mail Express",      pc="HIGH",    pw=6.5,
         corridors=["COR-KYN-KSRA"],
         slots=[(6,27,59)]),
    # Medium – Suburban / Passenger
    dict(id="TR-SUB-K91", no="EMU-K91", name="Kasara Fast Local",
         type="Suburban Local",   pc="MEDIUM",  pw=4.5,
         corridors=["COR-KYN-KSRA","COR-CSTM-TNA"],
         slots=[(7,0,35),(8,30,35),(10,43,74),(16,0,35),(18,0,35)]),
    dict(id="TR-SUB-S21", no="EMU-S21", name="Karjat Fast Local",
         type="Suburban Local",   pc="MEDIUM",  pw=4.5,
         corridors=["COR-KYN-KJT","COR-CSTM-TNA"],
         slots=[(7,45,35),(9,15,35),(14,47,72),(17,30,35),(19,45,35)]),
    dict(id="TR-MEMU-BRC", no="69165",  name="Vadodara–Ahmedabad MEMU",
         type="MEMU/DEMU",        pc="MEDIUM",  pw=3.5,
         corridors=["COR-BRC-ADI"],
         slots=[(8,15,50),(13,0,50),(18,30,50)]),
    dict(id="TR-SUB-ROH", no="EMU-R01", name="Panvel–Roha Local",
         type="Suburban Local",   pc="MEDIUM",  pw=4.0,
         corridors=["COR-PNVL-ROHA"],
         slots=[(6,20,78),(9,0,78),(14,30,78),(18,15,78)]),
    dict(id="TR-EXP-HWH", no="12322",   name="Howrah Mail",
         type="Superfast Express", pc="HIGH",   pw=7.5,
         corridors=["COR-HWH-MGS"],
         slots=[(23,15,62)]),
    dict(id="TR-EXP-MAS", no="12163",   name="Chennai–Bengaluru Express",
         type="Superfast Express", pc="HIGH",   pw=7.0,
         corridors=["COR-MAS-SBC"],
         slots=[(6,0,370),(20,30,370)]),
]


def generate_timetable_and_movements(
    base_date: date = date(2026, 9, 8),
    days: int = 7,
    use_coa: bool = True,
    coa_csv_path: Optional[str] = None,
) -> Tuple[List[Train], List[TrainMovement]]:
    """
    Generate master Train catalog and date-specific TrainMovement records.

    Tries (in order):
      1. RailRadar API via COALoader  → real live timetable
      2. CSV snapshot via COALoader   → static real data
      3. Synthetic catalog            → always works, no external dep
    """
    if use_coa:
        from app.generators.coa_loader import COALoader
        loader = COALoader(dataset_path=coa_csv_path)
        trains, movements = loader.generate_coa_trains_and_movements(
            base_date=base_date, days=days
        )
        if trains and movements:
            return trains, movements

    # ── Synthetic fallback ─────────────────────────────────────────────────
    trains: List[Train] = []
    movements: List[TrainMovement] = []

    for spec in _SYNTHETIC_TRAINS:
        trains.append(Train(
            train_id=spec["id"],
            train_no=spec["no"],
            train_name=spec["name"],
            train_type=spec["type"],
            priority_class=spec["pc"],
            priority_weight=spec["pw"],
        ))

    mov_idx = 1
    for day_offset in range(days):
        service_date = base_date + timedelta(days=day_offset)
        for spec in _SYNTHETIC_TRAINS:
            for corridor_id in spec["corridors"]:
                for s_idx, (hour, minute, dur_min) in enumerate(spec["slots"]):
                    entry_dt = datetime.combine(
                        service_date,
                        datetime.min.time().replace(hour=hour, minute=minute),
                    )
                    exit_dt  = entry_dt + timedelta(minutes=dur_min)
                    direction = Direction.UP if s_idx % 2 == 0 else Direction.DOWN
                    movements.append(TrainMovement(
                        movement_id=f"MOV-SYN-{mov_idx:05d}",
                        train_id=spec["id"],
                        corridor_id=corridor_id,
                        service_date=service_date,
                        direction=direction,
                        entry_time=entry_dt,
                        exit_time=exit_dt,
                        source=SourceSystem.TIMETABLE,
                    ))
                    mov_idx += 1

    return trains, movements
