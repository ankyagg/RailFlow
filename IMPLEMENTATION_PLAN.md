# Implementation Plan

## Phase 0 — Repository setup

Create backend, frontend, DB, docs, data and tests. Docker Compose should start the local stack.

Definition of done:
- backend `/health` works;
- frontend loads;
- database migration works;
- one-command local startup works.

## Phase 1 — Data contracts

Implement typed models for:
- Asset
- MaintenanceTask
- Train
- TrainMovement
- GoodsForecast
- BlockRequest
- CandidateWindow
- Crew
- Equipment
- PlannedBlock
- PlanningRun
- PlanningEvent

Add fixtures and validation tests.

## Phase 2 — Seed data

Build deterministic generators in this order:
1. corridors
2. assets
3. train movements
4. TMS tasks
5. SMMS tasks
6. TDMS tasks
7. crews/equipment
8. goods forecast
9. BDMS requests

Generate a validation report.

## Phase 3 — Priority engine

Implement safety criticality, asset criticality, urgency, failure-risk placeholder, operational impact and weighted final score.

Test boundary cases and score explanations.

## Phase 4 — Availability engine

Implement:
- train interval construction;
- goods forecast intervals;
- protected blocks;
- interval merge;
- free-window subtraction;
- minimum-duration filtering.

## Phase 5 — Train conflict cost

Implement configurable priority classes, overlap detection and weighted operational cost.

Controlled test: a high-priority service conflict must be more expensive than an otherwise equivalent low-priority conflict.

## Phase 6 — Compatibility/resources

Implement:
- block type;
- isolation;
- task compatibility;
- crew skill/availability;
- equipment availability;
- dependencies.

## Phase 7 — CP-SAT

Start small:
- one corridor;
- multiple tasks;
- several candidate windows;
- duration + priority + train cost.

Then incrementally add:
- multi-department batching;
- crew;
- equipment;
- isolation;
- deadlines;
- dependencies;
- existing/locked blocks;
- schedule-stability penalty.

Always run post-solve validation.

## Phase 8 — Baseline comparison

Implement a documented independent/decentralized baseline for evaluation only. Use the same tasks and operational data. Compare it with the optimized planner on identical inputs.

## Phase 9 — Weekly planner

Build Gantt/timeline, filters, block details, conflicts, explanations and approval actions.

## Phase 10 — Monthly planner

Build workload distribution, backlog trend, critical/overdue list and unresolved exceptions.

## Phase 11 — Audit and explainability

Persist plan versions, objective/configuration, source IDs, explanations, human actions and re-plan history.

## Phase 12 — Dynamic replanning

Implement event ingestion, affected-plan detection, locked commitment handling, re-solve and plan diff.

Demo events:
- new critical defect;
- major train delay;
- crew unavailable;
- block cancelled.

## Phase 13 — What-if

Run simulation against a copy of the state. Do not mutate the approved plan until the user explicitly commits.

## Phase 14 — Optional AI

Only after MVP:
- XGBoost/Random Forest failure risk;
- weather feasibility;
- natural-language planner assistant.

## First vertical slice

Before building the whole product, get this complete flow working:

```text
5 Engineering tasks
+ 5 S&T tasks
+ 5 TD tasks
+ train movements
+ goods forecast
+ crews
+ equipment
      ↓
priority
      ↓
candidate windows
      ↓
compatibility/resources
      ↓
CP-SAT
      ↓
valid coordinated plan
      ↓
JSON/API output
```

## Definition of done for the core engine

- all hard constraints are explicitly represented;
- solver output passes post-solve validation;
- no invalid block is returned as valid;
- each scheduled task maps to an actual block;
- each block has explainability facts;
- plan is versioned;
- re-planning can produce a diff;
- baseline and optimized KPIs can be compared.

## Team split

### Data/domain
Schemas, source research, synthetic generation, validation and railway-domain rules.

### Optimization
Priority, window generation, compatibility, resources, CP-SAT and post-solve validation.

### Backend
Database, FastAPI, services, events, audit and metrics.

### Frontend
Dashboard, Gantt, monthly view, approvals, what-if and explanation panels.

### QA/domain validation
Scenarios, edge cases, KPI validation, terminology and demo rehearsal.
