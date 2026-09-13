"""Live COA train events: apply the operational update and produce a protected re-plan."""

from datetime import date, datetime, timedelta, timezone
from enum import Enum
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.api.data import get_data_store
from app.api.solve import _get_locked_blocks
from app.auth.jwt_handler import get_current_user, require_system
from app.auth.models import User, UserRole
from app.db.database import SessionLocal
from app.db.models import TrainMovementModel
from app.db.sync import save_audit_log_to_db, save_planned_block_to_db
from app.domain.solver import prepare_solver_input, solve_weekly_plan

router = APIRouter(dependencies=[Depends(require_system("coa"))])
logger = logging.getLogger(__name__)


class TrainEventType(str, Enum):
    DELAY = "DELAY"
    CANCEL = "CANCEL"


class TrainEvent(BaseModel):
    event_type: TrainEventType
    train_number: str = Field(..., min_length=1)
    corridor_id: str = Field(..., min_length=1)
    delay_minutes: int = Field(0, ge=0, le=24 * 60)
    date: date

    @model_validator(mode="after")
    def validate_delay(self):
        if self.event_type == TrainEventType.DELAY and self.delay_minutes <= 0:
            raise ValueError("DELAY events require delay_minutes greater than zero")
        if self.event_type == TrainEventType.CANCEL and self.delay_minutes:
            raise ValueError("CANCEL events must not include delay_minutes")
        return self


def _plan_diff(previous_blocks: list[dict], new_blocks: list[dict]) -> dict:
    """Summarise task-level scheduling changes without mutating locked blocks."""
    previous_by_task = {
        task_id: block
        for block in previous_blocks
        if not block.get("locked") and block.get("status") == "PROPOSED"
        for task_id in block.get("task_ids", [])
    }
    new_by_task = {
        task_id: block
        for block in new_blocks
        for task_id in block.get("task_ids", [])
    }
    added = sorted(set(new_by_task) - set(previous_by_task))
    removed = sorted(set(previous_by_task) - set(new_by_task))
    moved = sorted(
        task_id for task_id in set(previous_by_task) & set(new_by_task)
        if (
            previous_by_task[task_id].get("corridor_id"),
            previous_by_task[task_id].get("start_time"),
            previous_by_task[task_id].get("end_time"),
        ) != (
            new_by_task[task_id].get("corridor_id"),
            new_by_task[task_id].get("start_time"),
            new_by_task[task_id].get("end_time"),
        )
    )
    return {"added_task_ids": added, "moved_task_ids": moved, "removed_task_ids": removed}


@router.post("/", summary="Apply a COA delay/cancellation and return a protected re-plan")
def ingest_event(
    event: TrainEvent,
    scheduler: str = "cpsat",
    current_user: User = Depends(get_current_user),
):
    """
    Apply a real movement update, persist it, then re-run CP-SAT or RL for the week.
    Approved/locked blocks are provided to the solver as immutable commitments.
    """
    if current_user.role not in (UserRole.ADMIN, UserRole.COA_TRAFFIC):
        raise HTTPException(status_code=403, detail="Only COA_TRAFFIC or ADMIN can ingest operational events.")

    store = get_data_store()
    train = next((t for t in store.get("trains", []) if t.train_no == event.train_number), None)
    if not train:
        raise HTTPException(status_code=404, detail="Train not found")

    matching = [
        (index, movement) for index, movement in enumerate(store.get("movements", []))
        if movement.train_id == train.train_id
        and movement.corridor_id == event.corridor_id
        and movement.service_date == event.date
    ]
    if not matching:
        raise HTTPException(status_code=404, detail="No matching train movement found for this date and corridor")

    before = [movement.model_dump(mode="json") for _, movement in matching]
    db = SessionLocal()
    try:
        if event.event_type == TrainEventType.DELAY:
            for index, movement in matching:
                updated = movement.model_copy(update={
                    "entry_time": movement.entry_time + timedelta(minutes=event.delay_minutes),
                    "exit_time": movement.exit_time + timedelta(minutes=event.delay_minutes),
                })
                store["movements"][index] = updated
                record = db.query(TrainMovementModel).filter_by(movement_id=movement.movement_id).first()
                if record:
                    record.entry_time = updated.entry_time
                    record.exit_time = updated.exit_time
        else:
            ids = {movement.movement_id for _, movement in matching}
            store["movements"] = [m for m in store["movements"] if m.movement_id not in ids]
            db.query(TrainMovementModel).filter(TrainMovementModel.movement_id.in_(ids)).delete(
                synchronize_session=False
            )
        db.commit()

        # Re-plan with protected locked blocks
        locked_blocks = _get_locked_blocks(store)
        prior_blocks = list(store.get("planned_blocks", {}).values())
        solver_input = prepare_solver_input(
            store,
            event.date,
            locked_blocks=locked_blocks,
            planning_days=7,
        )

        if scheduler.lower() == "rl":
            from app.ml.rl_scheduler import rl_schedule
            result = rl_schedule(solver_input)
            if not result.validation_passed or not result.planned_blocks:
                logger.info("[Events] RL re-plan fell back to CP-SAT.")
                result = solve_weekly_plan(solver_input, max_time_seconds=10)
        else:
            result = solve_weekly_plan(solver_input, max_time_seconds=10)

        if result.status not in ("OPTIMAL", "FEASIBLE"):
            raise HTTPException(status_code=409, detail={
                "message": "Event was applied but a feasible re-plan was not produced.",
                "solver_status": result.status,
                "deferral_reasons": result.deferral_reasons,
            })

        new_blocks = [block.model_dump(mode="json") for block in result.planned_blocks]
        registry = store.setdefault("planned_blocks", {})
        for block in new_blocks:
            registry[block["block_id"]] = block
            save_planned_block_to_db(db, block)

        event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
        after = [
            movement.model_dump(mode="json")
            for movement in store["movements"]
            if movement.movement_id in {item.movement_id for _, item in matching}
        ]
        audit = {
            "audit_id": f"AUD-{uuid.uuid4().hex[:12].upper()}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "entity_type": "TrainMovement",
            "entity_id": event_id,
            "action": event.event_type.value,
            "actor": current_user.username,
            "reason": f"COA {event.event_type.value.lower()} for train {event.train_number}",
            "before": before,
            "after": after,
        }
        save_audit_log_to_db(db, audit)
        store.setdefault("planning_events", []).append({"event_id": event_id, **event.model_dump(mode="json")})
    finally:
        db.close()

    return {
        "status": "replanned",
        "event_id": event_id,
        "event_type": event.event_type.value,
        "affected_movement_ids": [movement.movement_id for _, movement in matching],
        "locked_blocks_preserved": [block.block_id for block in locked_blocks],
        "plan": result.to_dict(),
        "plan_diff": _plan_diff(prior_blocks, new_blocks),
    }
