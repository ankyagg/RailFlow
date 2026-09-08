# RailFlow — End-to-End System Flow

## 1. Normal planning flow

```text
TMS / SMMS / TDMS                 COA / timetable / goods forecast
       |                                      |
       +---------------+----------------------+
                       |
             Validate and normalize
                       |
                       v
      Canonical assets, tasks, trains, resources,
        forecasts, source IDs, and provenance
                       |
        +--------------+---------------+
        |                              |
        v                              v
 Priority engine                 Availability engine
 safety, urgency,                train/goods occupancy
 asset criticality,              -> candidate windows
 failure risk, impact                    |
        |                              |
        +--------------+---------------+
                       |
                       v
      Compatibility and resource feasibility
  block type, isolation, dependencies, crew, equipment
                       |
                       v
                CP-SAT optimizer
                       |
                       v
   Proposed weekly/monthly blocks + explanations
                       |
                       v
       Authorized human review and approval
                       |
                       v
       Approved block is locked and audited
```

## 2. Data ingestion and normalization flow

```text
Source record
     |
     v
Validate required IDs, dates, duration, references, status and ranges
     |
     +-- invalid --> quarantine/report to source owner (target behaviour)
     |
     v
Map into canonical entity
     |
     +-- TMS  --> Engineering maintenance task
     +-- SMMS --> S&T maintenance task
     +-- TDMS --> Traction maintenance task
     +-- COA  --> train movement / corridor occupancy
     +-- BDMS --> block request / approved commitment
     |
     v
Persist source_system + source_record_id + canonical ID + provenance
```

In the current prototype, most departmental, resource, and goods data is deterministic synthetic data. Timetable patterns are loaded from local CSV data, with an optional RailRadar integration path when configured.

## 3. Priority flow

```text
Maintenance task + linked asset + optional ML failure risk
                         |
                         v
          Explainable weighted score (0 to 100)
                         |
                         v
        Score and factor breakdown shown to planner
                         |
                         v
         Priority reward used by CP-SAT objective
```

Inputs:

- Safety criticality and severity.
- Asset criticality.
- Urgency and overdue duration.
- ML/rule-based failure-risk estimate when available.
- Operational impact.

## 4. Availability and conflict flow

```text
Train movements + goods forecasts + protected blocks
                         |
                         v
          Merge occupied intervals by corridor/date
                         |
                         v
         Subtract from the operating-day timeline
                         |
                         v
        Filter free intervals by minimum duration
                         |
                         v
      Candidate windows with train/goods conflict cost
```

For each candidate window, RailFlow calculates affected train movements, direct overlap/proximity cost, priority-weighted disruption, and whether the window is operationally admissible.

## 5. Optimization flow

```text
For each task and feasible candidate window:

assign[task, window] = 1  -> schedule task there
assign[task, window] = 0  -> do not schedule task there
```

The optimizer then applies:

```text
Hard constraints
  - task assigned at most once
  - work + setup + clearance fits window
  - compatible block type and isolation
  - dependency order
  - crew capacity
  - equipment exclusivity
  - corridor track limits
  - locked approved commitments

Objective
  + priority and safety-critical work completion
  + overdue-work clearance
  + compatible multi-department batching
  - passenger train disruption
  - goods conflict cost
  - unused possession time
```

After solving, post-solve validation checks that the returned blocks do not violate the represented hard constraints. Tasks with no feasible assignment are returned as deferred with a reason; they are never silently dropped.

## 6. Co-possession flow

```text
Engineering task      S&T task       Traction task
       |                 |                 |
       +-------- same feasible time/corridor --------+
                         |
             compatibility / isolation check
                         |
          +--------------+--------------+
          |                             |
       compatible                    incompatible
          |                             |
          v                             v
  shared COMBINED block          separate blocks or
  lower possession count         defer/escalate task
  higher utilization
```

## 7. Human approval flow

```text
Proposed CP-SAT block
        |
        v
Controller/authorized reviewer sees:
  - source tasks and departments
  - selected time and corridor
  - resources and isolation requirements
  - train impact and conflict cost
  - utilization and selection rationale
        |
        +-- approve --> status APPROVED + locked + tasks PLANNED + audit log
        |
        +-- reject  --> status REJECTED + tasks return OPEN + audit log
        |
        +-- release --> explicit admin unlock before re-planning
```

The formal approval document is generated server-side from stored block, task, corridor, and timetable data; it is not based on unverified browser calculations.

## 8. Re-planning flow — target behaviour

```text
New critical defect / major delay / cancellation /
resource outage / block cancellation / forecast change
                         |
                         v
              Identify affected tasks/corridors
                         |
                         v
        Preserve approved and locked commitments
                         |
                         v
       Rebuild availability for affected scope only
                         |
                         v
          Re-run CP-SAT for affected horizon
                         |
                         v
      Persist new plan version and calculate plan diff
                         |
                         v
    Show human reviewer what changed and why changed
```

## 9. Current re-planning status

The repository has an event endpoint and background partial-solve trigger. It is not complete yet: delay/cancellation updates are placeholders, the result is logged rather than persisted as a new plan version, and a user-facing plan diff is not yet implemented. These are priority completion items before operational use.

## 10. Safety rule

```text
No valid feasible block
        |
        v
Return DEFERRED or ESCALATED with structured reason
        |
        v
Human operational authority decides next action
```

RailFlow must never create a fake feasible plan, silently relax a hard safety constraint, or autonomously authorize work on the railway.

