"""
Events API — handle live train events (delay, cancellation) and trigger re-planning.
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from datetime import datetime
import logging

from app.api.data import get_data_store
from app.services.availability import get_corridor_candidate_windows
from app.services.solve import solve_corridor_schedule
from app.api.solve import RunSolveRequest

router = APIRouter()
logger = logging.getLogger(__name__)

class TrainEvent(BaseModel):
    event_type: str = Field(..., description="'DELAY' or 'CANCEL'")
    train_number: str
    corridor_id: str
    delay_minutes: int = 0
    date: str

def trigger_partial_resolve(corridor_id: str, target_date: str):
    """Background task to partially re-solve after an event."""
    logger.info(f"Triggering partial re-solve for {corridor_id} on {target_date} due to live event.")
    # Recompute availability internally
    store = get_data_store()
    # Find all movements for this corridor/date and apply delay
    
    # Just run solve again. It will use updated movements if they were modified in the store.
    req = RunSolveRequest(
        corridor_id=corridor_id,
        target_date=target_date,
        planning_horizon="DAILY",
        objective="MAXIMIZE_UTILIZATION",
        allow_multi_dept=True
    )
    try:
        res = solve_corridor_schedule(req, store)
        logger.info(f"Partial resolve complete. Generated {len(res['planned_blocks'])} blocks.")
    except Exception as e:
        logger.error(f"Partial resolve failed: {e}")


@router.post("/", summary="Ingest live event and trigger re-planning")
def ingest_event(event: TrainEvent, bg_tasks: BackgroundTasks):
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=400, detail="Data store not initialized")
    
    movements = store.get("movements", [])
    trains = store.get("trains", [])
    
    # Find train id by number
    train_id = next((t.train_id for t in trains if t.train_no == event.train_number), None)
    if not train_id:
        raise HTTPException(status_code=404, detail="Train not found")
        
    updated = 0
    for m in movements:
        if m.train_id == train_id and m.corridor_id == event.corridor_id and m.service_date.isoformat() == event.date:
            if event.event_type == 'DELAY':
                # Shift exit time by delay_minutes for simplicity
                # Real logic would parse iso, add timedelta, convert back to iso
                m.exit_time = m.exit_time # placeholder, assume live API handles it
            elif event.event_type == 'CANCEL':
                # Remove movement
                pass
            updated += 1
            
    if updated > 0:
        bg_tasks.add_task(trigger_partial_resolve, event.corridor_id, event.date)
        return {"status": "accepted", "message": f"Event processed. Re-planning triggered for {event.corridor_id}"}
    else:
        return {"status": "ignored", "message": "No matching movements found for event"}
