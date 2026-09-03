# Product Requirements Document — AI-Powered Automatic Block Planning

## 1. Product objective

Build a decision-support and optimization platform that coordinates fixed-infrastructure maintenance requirements across Engineering, S&T and Traction Distribution and places those tasks into suitable maintenance blocks while minimizing disruption to train operations and maximizing asset availability.

The product must answer:
1. What maintenance needs attention?
2. How urgent/critical is it?
3. When is the corridor operationally available?
4. What tasks can safely share a block?
5. What resources and isolation are required?
6. Which feasible schedule is best?
7. What changes when conditions change?

## 2. Users

- Section/Operations Controller
- Engineering/P.Way planner
- S&T planner
- Traction Distribution planner
- Division/planning manager
- System administrator

## 3. Functional requirements

### FR-01 Data integration
Support adapters or seeded data for TMS, SMMS, TDMS, COA/timetable, goods forecast and BDMS.

### FR-02 Canonical normalization
Normalize source records into shared entities: assets, maintenance tasks, train movements, candidate windows, resources, requests, blocks, plans and events.

### FR-03 Validation
Validate IDs, dates, durations, references and status; quarantine invalid records; preserve source IDs.

### FR-04 Maintenance priority
Compute configurable 0–100 score using safety criticality, asset criticality, urgency/overdue, failure risk (when available) and operational impact.

Initial scoring proposal:

```text
priority =
    0.30 * safety_criticality
  + 0.25 * asset_criticality
  + 0.20 * urgency
  + 0.15 * failure_risk
  + 0.10 * operational_impact
```

Weights must be configurable and are prototype assumptions, not railway policy.

### FR-05 Corridor availability
Generate candidate windows from timetable occupancy, goods forecast occupancy and protected existing blocks.

### FR-06 Train priority/conflict cost
Support configurable train priority classes and disruption weights. High-priority services should generally incur higher operational cost, not become an unconditional ban. Safety-critical maintenance is escalated rather than automatically suppressed.

### FR-07 Compatibility
Model:
- track occupation
- signal disconnection
- power isolation
- block type
- setup time
- clearance time
- task dependencies
- task-to-task compatibility

### FR-08 Resources
Model crew type/count/skills/availability and equipment type/availability/compatibility.

### FR-09 CP-SAT optimization
Use Google OR-Tools CP-SAT as the core scheduling engine. Build the railway-specific model ourselves: variables, candidate generation, constraints, objective, validation and explanation.

### FR-10 Multi-department batching
Where compatibility allows, combine Engineering/S&T/TD tasks into one shared block.

### FR-11 Weekly plan
Generate exact date, corridor, start/end, tasks, departments, resources, status, conflicts and explanation.

### FR-12 Monthly plan
Distribute workload across the month, track backlog, highlight critical/overdue work and feed execution planning.

### FR-13 Human approval
Authorized users can approve, modify or reject. Every action is logged.

### FR-14 Dynamic re-planning
Re-optimize after:
- new critical defect
- significant train delay/cancellation
- block cancellation
- resource unavailability
- goods forecast change
- emergency task
- configured external-condition change

Approved/locked blocks remain protected unless explicitly released.

### FR-15 What-if simulation
Allow hypothetical changes without changing the approved plan; show alternative schedules and KPI impact.

### FR-16 Explainability
For every scheduled/deferred item, show priority factors, selected window, operational conflicts, batching, resources, constraints and deferral reasons.

### FR-17 KPI reporting
At minimum:
- block count
- block utilization
- critical-task completion
- maintenance lateness
- train disruption cost
- asset downtime
- batching rate
- resource utilization
- plan churn
- unscheduled exceptions

## 4. Business rules

### BR-01 Safety first
Safety-critical work must be surfaced and escalated when ordinary scheduling cannot accommodate it. Operational trade-offs go to authorized humans.

### BR-02 Train priority
Higher-priority trains carry higher disruption penalties. Priority classes remain configurable.

### BR-03 Batching
Same corridor is not enough; compatibility and isolation must permit batching.

### BR-04 Duration
Required block = setup + work + isolation/transition + clearance as applicable.

### BR-05 Resource exclusivity
A crew/equipment unit cannot overlap itself unless capacity is explicitly modeled.

### BR-06 Locked plans
Approved/locked blocks are protected during normal re-planning.

### BR-07 No silent omission
Unscheduled work must be marked deferred/escalated with a reason.

## 5. User stories

- As a planner, I want one prioritized view of maintenance work across departments.
- As a controller, I want candidate windows based on train occupancy and goods forecast.
- As a planner, I want compatible work batched into shared blocks.
- As a controller, I want high-impact train conflicts visible.
- As a planner, I want crew/equipment constraints considered.
- As a controller, I want to approve/modify/reject recommendations.
- As a planner, I want re-planning when conditions change.
- As a manager, I want before/after KPIs.

## 6. Non-functional requirements

- Performance: bounded planning instance must return within configured solver time limits; target interactive behavior for the demo.
- Safety: hard safety/operational constraints cannot be automatically relaxed.
- Reliability: invalid data cannot silently become valid.
- Auditability: persist plan versions, solver/config versions and human actions.
- Traceability: source IDs must remain linked to recommendations.
- Security: role-based permissions.
- Reproducibility: deterministic seed data and recorded configuration.
- Observability: optimization runs, status, objective, runtime and exceptions are logged.

## 7. Acceptance scenarios

### Normal optimization
Generate a feasible plan with no hard constraint violations.

### Multi-department batching
Compatible Engineering + S&T or Engineering + TD tasks on one corridor become a shared block when beneficial.

### High-priority train conflict
Two feasible windows exist; the optimizer prefers the lower operational-cost option.

### Resource conflict
One shared crew/equipment unit exists; overlapping assignments are prevented.

### No feasible window
Task is escalated/deferred with reason; no invalid block is emitted.

### Re-planning
New critical task or major train delay triggers a changed recommendation while locked commitments are protected.

### What-if
Hypothetical changes do not mutate the approved plan.

## 8. Future scope

- failure-risk ML
- weather-aware feasibility
- learning from planner overrides/execution outcomes
- live enterprise connectors
- streaming/event architecture
- hierarchical division/zonal optimization
- natural-language planner assistant
- advanced network/digital-twin visualization
