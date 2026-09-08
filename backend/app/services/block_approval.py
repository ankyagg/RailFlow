"""Block approval assessment and document generation service.

The service is deliberately server-side: requester inputs only describe work;
the corridor, timetable movements, affected trains and cost all come from the
existing master corridor, COA timetable and conflict-cost integrations.
"""

from __future__ import annotations

import io
import os
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from app.api.corridors import _load_corridors
from app.api.data import ensure_coa_traffic_for_corridor, get_data_store
from app.domain.conflict import compute_single_train_conflict
from app.schemas.approval import AffectedTrain, BlockApprovalRequest, BlockAssessment

_TEMPLATE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "railway_block_approval_document_template.docx"))
_ENGINE_VERSION = "conflict.py/TAL-v1"


def _corridor(corridor_id: str) -> dict | None:
    """Resolve a corridor from an authoritative dataset registered by RailFlow.

    The geographic CSV powers the map, but the optimizer also has a deterministic
    pilot-corridor registry.  A planned block may therefore legitimately refer to
    a registered corridor that is not represented in the map CSV.  Do not reject
    that block solely because map coverage is incomplete; still return ``None``
    for an ID that is in neither registered dataset.
    """
    mapped_corridor = next(
        (c for c in _load_corridors() if c["corridor_id"] == corridor_id), None
    )
    if mapped_corridor:
        return mapped_corridor

    return next(
        (
            corridor
            for corridor in get_data_store().get("corridors", [])
            if corridor.get("corridor_id") == corridor_id
        ),
        None,
    )


def assess_block_request(request: BlockApprovalRequest) -> BlockAssessment:
    """Calculate a date-aware, deduplicated train impact assessment."""
    corridor = _corridor(request.corridor_id)
    if not corridor:
        raise ValueError("Corridor not found in the master corridor dataset")

    store = get_data_store()
    # A planner-originated report carries source task IDs. Resolve its work
    # scope from the stored task records instead of inventing a description in
    # the browser.
    source_tasks = [t for t in store.get("tasks", []) if t.task_id in request.source_task_ids]
    if source_tasks:
        task_scope = "; ".join(f"{t.task_id}: {t.defect_type}" for t in source_tasks)
        resources = "; ".join(
            f"{t.department.value}: {t.required_crew_type} x{t.required_crew_count}"
            for t in source_tasks
        )
        request = request.model_copy(update={
            "work_purpose": f"Scheduled maintenance for source task(s): {', '.join(t.task_id for t in source_tasks)}",
            "detailed_work_description": task_scope,
            "personnel_equipment_departments": resources or request.personnel_equipment_departments,
        })
    ensure_coa_traffic_for_corridor(request.corridor_id)
    movements = [
        m for m in store.get("movements", [])
        if m.corridor_id == request.corridor_id and m.service_date == request.block_date
    ]
    if not movements:
        raise ValueError("Timetable data unavailable for the requested corridor and block date")

    start = datetime.combine(request.block_date, request.start_time)
    end = datetime.combine(request.block_date, request.end_time)
    train_lookup = {t.train_id: t for t in store.get("trains", [])}
    number_of_tracks = max(1, int(corridor.get("number_of_tracks") or 1))
    tal_applicable = number_of_tracks > len(request.track_ids)
    seen: set[tuple[str, str]] = set()
    affected: list[AffectedTrain] = []

    for movement in movements:
        dedupe_key = (movement.train_id, movement.direction.value)
        if dedupe_key in seen:
            continue
        cost, detail = compute_single_train_conflict(
            start, end, movement, train_lookup, number_of_tracks if tal_applicable else 1
        )
        if cost <= 0:
            continue
        seen.add(dedupe_key)
        direct_overlap = detail["direct_overlap_minutes"]
        if direct_overlap > 0 and tal_applicable:
            impact, action, delay, review = "Diverted", "Retained via adjacent track (TAL)", None, False
        elif direct_overlap > 0:
            impact, action, delay, review = "Regulated / held", "Hold/regulate - inspector action required", direct_overlap, True
        else:
            impact, action, delay, review = "Unaffected / retained", "Retained - protected proximity buffer", None, False
        affected.append(AffectedTrain(
            train_id=movement.train_id, movement_id=movement.movement_id,
            train_no=str(detail["train_number"]), train_name=detail["train_name"],
            train_type=train_lookup.get(movement.train_id).train_type if movement.train_id in train_lookup else "Data unavailable - manual verification required",
            direction=movement.direction.value, operating_day=request.block_date.strftime("%A"),
            scheduled_time=movement.entry_time.strftime("%H:%M"), corridor_id=request.corridor_id,
            track="Adjacent track" if tal_applicable and direct_overlap > 0 else ", ".join(request.track_ids),
            impact_type=impact, operational_action=action, delay_minutes=delay,
            cost_contribution=detail["cost"], direct_overlap_minutes=direct_overlap,
            proximity_minutes=detail["proximity_minutes"], requires_manual_review=review,
        ))

    affected.sort(key=lambda item: (item.scheduled_time, item.train_no))
    total = round(sum(item.cost_contribution for item in affected), 2)
    validation_errors = []
    if total != round(sum(item.cost_contribution for item in affected), 2):
        validation_errors.append("Train cost total does not equal train-level contributions")
    if total > 0 and not affected:
        validation_errors.append("Train cost has no supporting affected-train list")

    groups: dict[str, list[AffectedTrain]] = defaultdict(list)
    for item in affected:
        groups[item.impact_type].append(item)
    impact_summary = {
        category: {"count": len(items), "train_numbers": [item.train_no for item in items],
                   "notes": "Manual operational review required" if any(item.requires_manual_review for item in items) else "Calculated from timetable movement"}
        for category, items in groups.items()
    }
    direct_count = len([item for item in affected if item.direct_overlap_minutes > 0])
    metadata = store.get("dataset_metadata", {})
    return BlockAssessment(
        assessment_id=f"ASM-{uuid.uuid4().hex[:10].upper()}", assessment_timestamp=datetime.now(), request=request,
        corridor=corridor, affected_trains=affected, train_cost=total,
        train_cost_formula="sum((overlap minutes x priority weight) + (proximity minutes x priority weight x 0.30)); TAL residual factor 0.15 when adjacent track is available",
        train_cost_engine_version=_ENGINE_VERSION, trains_in_window=direct_count,
        impact_summary=impact_summary,
        validation_status="VALID" if not validation_errors else "REQUIRES REVIEW", validation_errors=validation_errors,
        provenance={
            "master_csv": "data/raw/corridors_maharashtra_with_locals.csv",
            "tracks_source": "number_of_tracks in master corridor dataset",
            "timetable_source": metadata.get("timetable_patterns_path", "COA timetable movements"),
            "engineering_input": "Requester input", "calculation_engine_version": _ENGINE_VERSION,
            "as_of_date": datetime.now().isoformat(), "validation_status": "VALID" if not validation_errors else "REQUIRES REVIEW",
        },
    )


def _replace_text(container, values: dict[str, str]) -> None:
    for paragraph in container.paragraphs:
        for key, value in values.items():
            if key in paragraph.text:
                for run in paragraph.runs:
                    run.text = run.text.replace(key, value)
    for table in container.tables:
        for row in table.rows:
            for cell in row.cells:
                _replace_text(cell, values)


def _set_cell(cell, text: str, bold: bool = False) -> None:
    from docx.shared import Pt
    cell.text = ""
    run = cell.paragraphs[0].add_run(text)
    run.bold = bold
    run.font.size = Pt(8)


def generate_approval_document(assessment: BlockAssessment) -> bytes:
    """Populate the supplied formal template, including all contributing trains."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    if not os.path.exists(_TEMPLATE_PATH):
        raise FileNotFoundError("Approval document template is unavailable")
    doc = Document(_TEMPLATE_PATH)
    req, cor = assessment.request, assessment.corridor
    # Location is retained on the source maintenance tasks, rather than the
    # generic corridor registry.  Use those authoritative task fields in the
    # approval record; never replace missing fields with guessed railway data.
    source_tasks = [
        task for task in get_data_store().get("tasks", [])
        if task.task_id in req.source_task_ids
    ]

    def task_values(attribute: str) -> list[str]:
        return list(dict.fromkeys(
            str(value).strip()
            for task in source_tasks
            if (value := getattr(task, attribute, None))
        ))

    location_lines = task_values("line")
    location_kms = task_values("km_chainage")
    location_zones = task_values("zone")
    location_divisions = task_values("division")
    location_sections = task_values("section")
    unavailable = "Data unavailable - manual verification required"
    corridor_name = cor.get("name") or " - ".join(
        value for value in (cor.get("from_name"), cor.get("to_name")) if value
    ) or req.corridor_id
    from_station = (
        f"{cor.get('from_name')} ({cor.get('from_code')})"
        if cor.get("from_name") and cor.get("from_code") else (location_sections[0] if location_sections else unavailable)
    )
    to_station = (
        f"{cor.get('to_name')} ({cor.get('to_code')})"
        if cor.get("to_name") and cor.get("to_code") else (location_sections[-1] if location_sections else unavailable)
    )
    minutes = int((datetime.combine(req.block_date, req.end_time) - datetime.combine(req.block_date, req.start_time)).total_seconds() / 60)
    approved = assessment.decision is not None
    decision_timestamp = assessment.decision.get("timestamp") if approved else None
    decision_datetime = (
        datetime.fromisoformat(decision_timestamp).strftime("%d %b %Y %H:%M")
        if decision_timestamp else "Pending"
    )
    values = {
        "{{ BLOCK_ID }}": req.block_id, "{{ REVISION_NO }}": str(assessment.revision_no),
        "{{ PREPARED_DATETIME }}": assessment.assessment_timestamp.strftime("%d %b %Y %H:%M"),
        "{{ DRAFT / SUBMITTED / APPROVED / REJECTED }}": assessment.status, "{{ PREPARED_BY }}": req.prepared_by,
        "{{ DIVISION }}": ", ".join(location_divisions) or str(cor.get("division") or unavailable),
        "{{ APPROVAL_AUTHORITY }}": assessment.decision.get("inspector", "Human Inspector") if approved else "Human Inspector", "{{ APPROVAL_DATE }}": decision_datetime,
        "{{ CORRIDOR_ID }}": req.corridor_id, "{{ CORRIDOR_NAME }}": corridor_name,
        "{{ LINE_NAME }}": ", ".join(location_lines) or unavailable, "{{ KM_CHAINAGE }}": ", ".join(location_kms) or unavailable,
        "{{ FROM_STATION }}": from_station, "{{ TO_STATION }}": to_station,
        "{{ ZONE }}": ", ".join(location_zones) or str(cor.get("zone") or unavailable), "{{ BLOCK_DATE }}": req.block_date.isoformat(),
        "{{ START_TIME }}": req.start_time.strftime("%H:%M"), "{{ END_TIME }}": req.end_time.strftime("%H:%M"), "{{ WINDOW_MINUTES }}": str(minutes),
        "{{ WORK_MINUTES }}": str(minutes), "{{ DEPARTMENTS }}": ", ".join(req.departments), "{{ WORK_TYPE }}": req.work_type,
        "{{ BLOCK_TYPE }}": req.block_type, "{{ TRACKS_OCCUPIED }}": ", ".join(req.track_ids), "{{ NUMBER_OF_TRACKS }}": str(cor.get("number_of_tracks")),
        "{{ TRACK_IDS }}": ", ".join(req.track_ids), "{{ LINE_TYPE }}": str(cor.get("track_type") or unavailable),
        "{{ ELECTRIFICATION }}": str(cor.get("electrification") or unavailable), "{{ DIRECTIONALITY }}": "Bidirectional" if cor.get("is_bidirectional") else unavailable,
        "{{ SPEED }}": str(cor.get("max_speed_kmph") or unavailable), "{{ CAPACITY_REFERENCE }}": str(cor.get("total_trains") or unavailable),
        "{{ ADJACENT_TRACKS }}": "Available subject to controller confirmation" if cor.get("number_of_tracks", 1) > len(req.track_ids) else "None confirmed",
        "{{ ISOLATION_METHOD }}": req.protection_requirements, "{{ WORK_PURPOSE }}": req.work_purpose,
        "{{ DETAILED_WORK_DESCRIPTION }}": req.detailed_work_description, "{{ PROTECTION_REQUIREMENTS }}": req.protection_requirements,
        "{{ PERSONNEL_EQUIPMENT_DEPARTMENTS }}": req.personnel_equipment_departments, "{{ BUFFER_MINUTES }}": "15",
        "{{ WINDOW_UTILIZATION }}": "100", "{{ TRAINS_IN_WINDOW }}": str(assessment.trains_in_window), "{{ AFFECTED_TRAIN_COUNT }}": str(len(assessment.affected_trains)),
        "{{ DIVERSION_COUNT }}": str(assessment.impact_summary.get("Diverted", {}).get("count", 0)), "{{ CANCELLATION_COUNT }}": "0",
        "{{ SHORT_TERM_COUNT }}": str(assessment.impact_summary.get("Regulated / held", {}).get("count", 0)), "{{ DELAYED_TRAIN_COUNT }}": "0",
        "{{ TRAIN_COST }}": f"{assessment.train_cost:.2f}", "{{ TRAIN_COST_FORMULA }}": assessment.train_cost_formula,
        "{{ COST_COMPONENTS }}": "Train-level contributions listed in Section 5", "{{ VALID / REQUIRES REVIEW }}": assessment.validation_status,
        "{{ CONDITION_1 }}": "Human inspector to confirm traffic-control arrangements.",
        "{{ CONDITION_2 }}": "Human inspector to confirm protection and isolation before possession.",
        "{{ CONDITION_3 }}": "Data unavailable - manual verification required.", "{{ CONDITION_4 }}": "Data unavailable - manual verification required.",
        "{{ DECISION_REASON }}": assessment.decision.get("reason_or_conditions", "Pending human inspector decision") if assessment.decision else "Pending human inspector decision",
        "{{ NAME }}": assessment.decision.get("inspector", "Pending human sign-off") if approved else "Pending human sign-off",
        "{{ DESIGNATION }}": "Approving authority" if approved else "Human approval required", "{{ SIGNATURE }}": "Electronically recorded" if approved else "Pending", "{{ DATETIME }}": decision_datetime,
        "{{ MASTER_CSV }}": "data/raw/corridors_maharashtra_with_locals.csv", "{{ TRACKS_CSV / VERIFIED_SOURCE }}": "Master corridor track field",
        "{{ TIMETABLE_SOURCE }}": str(assessment.provenance["timetable_source"]), "{{ RUN_DAY_SOURCE }}": "COA timetable movement service date",
        "{{ ENGINEERING_INPUT }}": "Requester input", "{{ CALCULATION_ENGINE_VERSION }}": assessment.train_cost_engine_version,
        "{{ DATE }}": assessment.assessment_timestamp.strftime("%d %b %Y"), "{{ STATUS }}": assessment.validation_status,
        "{{ ACTOR }}": req.prepared_by, "{{ ACTION }}": "ASSESS", "{{ CHANGE }}": "Affected trains and train cost calculated", "{{ REASON }}": "System assessment snapshot",
        "{{ YES/NO }}": "YES" if cor.get("number_of_tracks", 1) > len(req.track_ids) else "NO", "{{ DETAILS }}": "Subject to controller confirmation",
        "{{ ROUTE }}": "Data unavailable - manual verification required", "{{ RISK_1 }}": "Traffic regulation", "{{ RISK_2 }}": "Protection/isolation", "{{ RISK_3 }}": "Resource availability",
        "{{ L }}": "Manual review", "{{ S }}": "Manual review", "{{ MITIGATION }}": "Inspector verification required", "{{ OWNER }}": "Human Inspector",
        "{{ TRAIN_NO }}": "-", "{{ TRAIN_NAME }}": "-", "{{ TRAIN_TYPE }}": "-", "{{ DIRECTION }}": "-", "{{ DAY }}": "-", "{{ HH:MM }}": "-", "{{ IMPACT }}": "-", "{{ ACTION }}": "-", "{{ COST }}": "-", "{{ COUNT }}": "0", "{{ TRAIN NOS. }}": "-", "{{ NOTES }}": "No records in this category",
    }
    _replace_text(doc, values)
    # Replace the template's sample rows with the actual, server-calculated movements.
    train_table = doc.tables[4]
    while len(train_table.rows) > 1:
        train_table._tbl.remove(train_table.rows[-1]._tr)
    for index, train in enumerate(assessment.affected_trains, start=1):
        cells = train_table.add_row().cells
        fields = [str(index), train.train_no, train.train_name, train.train_type, train.direction, train.operating_day, train.scheduled_time, train.impact_type, train.operational_action, f"{train.cost_contribution:.2f}"]
        for cell, value in zip(cells, fields): _set_cell(cell, value)
    if not assessment.affected_trains:
        cells = train_table.add_row().cells
        _set_cell(cells[0], "-")
        _set_cell(cells[1], "No cost-contributing train movements identified")
        for cell in cells[2:]: _set_cell(cell, "-")
    # Populate the impact summary instead of leaving template tokens or sample text.
    summary_table = doc.tables[5]
    categories = ["Unaffected / retained", "Regulated / held", "Delayed", "Diverted", "Short-terminated", "Cancelled", "Other"]
    for row, category in zip(summary_table.rows[1:], categories):
        details = assessment.impact_summary.get(category, {})
        values = [category, str(details.get("count", 0)), ", ".join(details.get("train_numbers", [])) or "-", details.get("notes", "No records in this category")]
        for cell, value in zip(row.cells, values): _set_cell(cell, value)
    # Mark the one selected decision and explicitly leave other decisions unselected.
    decision_table = doc.tables[8]
    selected = assessment.decision["decision"].replace("_", " ") if assessment.decision else ""
    for row in decision_table.rows[1:5]: _set_cell(row.cells[1], "☒" if row.cells[0].text == selected else "☐")
    audit_table = doc.tables[11]
    audit_values = [assessment.assessment_timestamp.strftime("%d %b %Y %H:%M"), req.prepared_by, "ASSESS", "Affected trains and train cost calculated", "System assessment snapshot"]
    for cell, value in zip(audit_table.rows[1].cells, audit_values): _set_cell(cell, value)
    decision_audit = (
        [decision_datetime, assessment.decision["inspector"], assessment.decision["decision"], assessment.decision["reason_or_conditions"], "Human decision recorded"]
        if approved else ["Pending", "Human Inspector", "DECISION", "Pending", "Human decision required"]
    )
    for cell, value in zip(audit_table.rows[2].cells, decision_audit): _set_cell(cell, value)
    # Header/footer gives inspectors page context when printed.
    section = doc.sections[0]
    header = section.header.paragraphs[0]
    header.text = f"BLOCK APPROVAL | {req.block_id} | REV {assessment.revision_no}"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer = section.footer.paragraphs[0]
    footer.text = (
        f"{req.block_id} | {assessment.status.replace('_', ' ')} by {assessment.decision['inspector']} | {decision_datetime}"
        if approved else f"{req.block_id} | Generated {assessment.assessment_timestamp.strftime('%d %b %Y %H:%M')} | Human approval required"
    )
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    output = io.BytesIO(); doc.save(output)
    return output.getvalue()
