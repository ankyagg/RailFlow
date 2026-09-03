# Data Model and Dataset Specification

## 1. Design goal

All relevant information must connect through stable IDs:

```text
Asset <-> MaintenanceTask <-> Corridor <-> TrainMovement
                       |
                   BlockRequest
                       |
                   PlannedBlock
                       |
                    Resource
```

## 2. Canonical identifiers

```text
asset_id: AST-000123
task_id: TMS-01042 / SMMS-04021 / TDMS-00201
corridor_id: COR-00017
train_id: TR-12951
movement_id: MOV-0001
block_id: BLK-00102
crew_id: CRW-004
equipment_id: EQ-008
plan_id: PLN-20260905-001
run_id: RUN-...
```

Always retain:
- `source_system`
- `source_record_id`

## 3. Asset

```yaml
asset_id: string
asset_type: string
department: ENGINEERING | S&T | TRACTION
corridor_id: string
location_description: string
latitude: float|null
longitude: float|null
criticality_score: 0..100
status: ACTIVE | OUT_OF_SERVICE | RETIRED
installation_date: date|null
```

## 4. MaintenanceTask

```yaml
task_id: string
source_system: TMS | SMMS | TDMS
source_record_id: string
department: ENGINEERING | S&T | TRACTION
asset_id: string
corridor_id: string
defect_type: string
severity: LOW | MEDIUM | HIGH | CRITICAL
safety_critical: boolean
detected_at: datetime
due_at: datetime|null
overdue_days: integer
failure_risk: 0..100|null
operational_impact: 0..100
estimated_work_minutes: integer
setup_minutes: integer
clearance_minutes: integer
required_block_type: TRACK | SIGNAL | OHE | COMBINED
track_occupation_required: boolean
signal_disconnection_required: boolean
power_isolation_required: boolean
required_crew_type: string
required_crew_count: integer
required_equipment_ids: [string]
dependency_ids: [string]
status: OPEN | PLANNED | APPROVED | DEFERRED | COMPLETED | CANCELLED | ESCALATED
```

## 5. Train

```yaml
train_id: string
train_no: string
train_name: string
train_type: string
priority_class: string
priority_weight: float
```

## 6. TrainMovement

```yaml
movement_id: string
train_id: string
corridor_id: string
service_date: date
direction: UP | DOWN | OTHER
entry_time: datetime
exit_time: datetime
source: COA | TIMETABLE | SYNTHETIC
```

## 7. GoodsForecast

```yaml
forecast_id: string
corridor_id: string
service_date: date
window_start: datetime
window_end: datetime
expected_goods_trains: integer
confidence: 0..1
commodity_class: string|null
source: COA | SYNTHETIC
```

## 8. BlockRequest

```yaml
request_id: string
task_ids: [string]
department: ENGINEERING | S&T | TRACTION
corridor_id: string
requested_date: date
requested_start: datetime
requested_end: datetime
block_type: string
isolation_type: string|null
priority: float
status: REQUESTED | PROPOSED | APPROVED | REJECTED | CANCELLED
source: BDMS | SYNTHETIC
```

## 9. CandidateWindow

```yaml
window_id: string
corridor_id: string
date: date
start_time: datetime
end_time: datetime
duration_minutes: integer
train_conflict_cost: float
goods_conflict_cost: float
existing_block_conflict: boolean
candidate_status: VALID | INVALID
```

## 10. Crew / availability

```yaml
crew_id: string
department: ENGINEERING | S&T | TRACTION
crew_type: string
skill_tags: [string]
crew_size: integer
home_location: string
```

```yaml
crew_id: string
available_from: datetime
available_to: datetime
status: AVAILABLE | UNAVAILABLE
```

## 11. Equipment / availability

```yaml
equipment_id: string
equipment_type: string
home_location: string
compatible_task_types: [string]
status: ACTIVE | MAINTENANCE | UNAVAILABLE
```

```yaml
equipment_id: string
available_from: datetime
available_to: datetime
status: AVAILABLE | UNAVAILABLE
```

## 12. PlannedBlock

```yaml
block_id: string
plan_id: string
corridor_id: string
date: date
start_time: datetime
end_time: datetime
block_type: string
task_ids: [string]
department_set: [string]
crew_ids: [string]
equipment_ids: [string]
isolation_requirements: [string]
status: PROPOSED | APPROVED | ACTIVE | COMPLETED | CANCELLED
objective_score: float
operational_cost: float
utilization: float
locked: boolean
explanation: object
```

## 13. PlanningRun

```yaml
run_id: string
plan_id: string
planning_horizon: WEEKLY | MONTHLY
data_version: string
configuration_version: string
solver_version: string
started_at: datetime
completed_at: datetime|null
status: RUNNING | FEASIBLE | OPTIMAL | INFEASIBLE | TIMEOUT | FAILED
objective_value: float|null
tasks_considered: integer
tasks_scheduled: integer
tasks_deferred: integer
```

## 14. PlanningEvent

```yaml
event_id: string
event_type: NEW_CRITICAL_TASK
            | TRAIN_DELAY_CHANGE
            | TRAIN_CANCELLED
            | BLOCK_CANCELLED
            | RESOURCE_UNAVAILABLE
            | FORECAST_CHANGE
            | EMERGENCY_BLOCK
            | EXTERNAL_CONDITION_CHANGE
timestamp: datetime
corridor_ids: [string]
task_ids: [string]
severity: string
payload: object
```

## 15. AuditLog

```yaml
audit_id: string
entity_type: string
entity_id: string
action: string
actor_id: string
timestamp: datetime
before_state: object|null
after_state: object|null
reason: string|null
```

## 16. Minimum demo data

Target initial connected dataset:
- 10–50 pilot corridors
- 50–150 maintenance tasks across all three departments
- enough train movements to create occupied/free windows
- goods forecast intervals
- 10+ crews
- 10+ equipment units
- overlapping departmental requests
- one batching case
- one infeasible case
- one re-planning case

## 17. Synthetic data rules

Synthetic data must:
- be deterministic;
- preserve referential integrity;
- use stable IDs;
- have documented generation rules;
- include edge cases;
- be clearly marked synthetic.

## 18. Quality rules

Check:
- duplicate IDs
- missing references
- negative durations
- end-before-start
- invalid corridors
- impossible dates
- invalid status transitions
- invalid resource overlaps when the source is supposed to be conflict-free
