# System Architecture

## 1. Architecture principle

Existing railway systems remain systems of record. The application is an intelligence/optimization layer.

## 2. High-level architecture

```text
 TMS        SMMS        TDMS        COA        BDMS
  |          |           |           |          |
  +----------+-----------+-----------+----------+
                         |
                Integration adapters
                         |
                Validation/normalization
                         |
                 Canonical data model
                         |
          +--------------+---------------+
          |              |               |
          v              v               v
    Priority Engine  Availability   Resource &
                     Engine         Compatibility
          |              |               |
          +--------------+---------------+
                         |
                  Candidate builder
                         |
                  CP-SAT Optimizer
                         |
                   Plan Service
                         |
        +----------------+----------------+
        |                |                |
        v                v                v
   Weekly/Monthly    Explainability    KPI/Audit
       Planner           /Exceptions      Dashboard
        |
        v
  Human approval
        |
   Locked/approved plan
        |
   Events / changes
        |
   Re-planning service
        |
   CP-SAT -> new plan + diff
```

## 3. Services

### Integration Service
Adapters:
- TMSAdapter
- SMMSAdapter
- TDMSAdapter
- COAAdapter
- BDMSAdapter

Responsibilities:
- ingestion
- mapping
- validation
- deduplication
- provenance

### Canonical Data Service
Stores and serves normalized tasks/assets/trains/resources/blocks/plans.

### Priority Service
Calculates weighted score and returns structured factor contributions.

### Availability Service
Builds occupied intervals, merges timetable + goods + protected blocks and produces candidate windows.

### Compatibility/Resource Service
Builds task compatibility and resource feasibility information.

### Optimization Service
Builds and solves CP-SAT model, validates solution and persists run metadata.

### Plan Service
Plan versioning, weekly/monthly outputs, approvals, locks and diffs.

### Replanning Service
Processes events, identifies affected areas, preserves commitments and re-solves.

### Audit/KPI Service
Stores audit trail and calculates baseline-vs-optimized metrics.

## 4. Recommended stack

| Layer | Technology |
|---|---|
| Backend | Python + FastAPI |
| Data | PostgreSQL |
| Optimization | Google OR-Tools CP-SAT |
| Models | Pydantic + SQLAlchemy (or equivalent) |
| Frontend | React + TypeScript + Tailwind |
| Timeline | Gantt/timeline component |
| Testing | pytest + frontend test framework |
| Deployment | Docker Compose |
| Optional realtime | WebSockets |
| Optional ML | scikit-learn/XGBoost |
| Optional LLM | API-based LLM for query/summary only |

## 5. Repository architecture

```text
railway-block-planner/
├── AGENTS.md
├── README.md
├── docker-compose.yml
├── docs/
│   ├── PROJECT_CONTEXT.md
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   └── IMPLEMENTATION_PLAN.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── domain/
│   │   ├── optimization/
│   │   ├── integrations/
│   │   ├── events/
│   │   ├── audit/
│   │   └── config/
│   └── tests/
├── frontend/
│   └── src/
│       ├── pages/
│       ├── components/
│       ├── features/
│       ├── api/
│       ├── types/
│       └── hooks/
├── data/
│   ├── raw/
│   ├── synthetic/
│   ├── processed/
│   └── metadata/
└── scripts/
```

## 6. Runtime flow

### Normal planning

```text
POST /planning-runs
 -> load versioned data
 -> normalize
 -> priority score
 -> occupancy/window generation
 -> compatibility/resources
 -> CP-SAT
 -> post-solve validation
 -> persist plan
 -> return schedule
```

### Re-planning

```text
POST /events
 -> classify event
 -> identify affected corridor/tasks/blocks
 -> preserve locked commitments
 -> regenerate candidate windows
 -> solve affected horizon
 -> produce plan diff
 -> human review
```

## 7. CP-SAT model architecture

Keep domain logic separate from API code.

```text
domain rules
   -> candidate generation
   -> model builder
   -> CP-SAT
   -> solution parser
   -> validation
   -> PlannedBlock
```

Suggested modules:

```text
optimization/
  candidate_builder.py
  variables.py
  hard_constraints.py
  objective.py
  compatibility.py
  resources.py
  model_builder.py
  solver.py
  solution_parser.py
  validation.py
```

## 8. Decision variables

For task `i` and candidate window `w`:

```text
x[i,w] ∈ {0,1}
```

Additional variables may model:
- task start/end
- block assignment
- crew assignment
- equipment assignment
- deferral

Use interval variables for time/resource scheduling where appropriate.

## 9. Hard constraints

At minimum:
1. assignment validity;
2. duration/setup/clearance fit;
3. candidate-window membership;
4. compatibility;
5. crew non-overlap;
6. equipment non-overlap/capacity;
7. isolation requirements;
8. dependencies;
9. locked-block protection;
10. configured safety/operational rules.

## 10. Objective

Conceptual objective:

```text
maximize
  priority-weighted maintenance completion
+ asset criticality benefit
+ batching benefit
+ block utilization benefit

minus
  train disruption cost
+ maintenance lateness
+ unnecessary blocks
+ resource inefficiency
+ schedule churn
```

Keep objective terms separate in code so they can be configured and explained.

## 11. Plan stability

Do not re-optimize the entire world on every event. Identify affected tasks/corridors, preserve locked commitments and add a stability penalty so the plan does not churn unnecessarily.

## 12. Failure handling

### Infeasible
Return an explicit infeasible result and exception reasons. Do not emit a fake plan.

### Solver timeout
Return the best feasible result available under the configured policy and record timeout/optimality information.

### Missing source data
Show the missing data and affected scope. Use fallback only when explicitly configured.

## 13. Scalability

Prototype at selected-division/pilot scope. Later use division-first optimization, rolling horizons and cross-division reconciliation. Do not make national-scale optimization a prerequisite for MVP.
