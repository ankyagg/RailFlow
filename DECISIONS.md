# RailFlow — Architecture and Product Decisions

## Purpose

This document records the decisions behind RailFlow, the AI-Powered Automatic Block Planning prototype for SIH 2026 Problem Statement 26027. It is intended to keep the team aligned as the prototype evolves into a more reliable pilot system.

## Product boundary

**Decision:** RailFlow is a decision-support and optimization layer. It does not replace TMS, SMMS, TDMS, COA or BDMS, and it never autonomously authorizes a railway possession, signal disconnection, power isolation, or train movement.

**Reason:** Existing railway systems remain systems of record and human operational authority is mandatory for safety-critical decisions.

## Core scheduling approach

**Decision:** Use Google OR-Tools CP-SAT as the core scheduling engine.

**Reason:** The problem is a constrained optimization problem: tasks must fit operational windows while satisfying time, resource, isolation, compatibility, dependency, and locked-block constraints. CP-SAT makes these constraints explicit, testable, and explainable.

**Non-decision:** An LLM must not be the scheduler. An LLM may later help users query, summarize, or explain a plan, but must not create safety-critical schedules.

## Planning objective

**Decision:** Optimize for maintenance completion and asset availability while penalizing operational disruption.

The current objective rewards:

- High-priority and overdue maintenance completion.
- Safety-critical work.
- Compatible multi-department co-possession.

It penalizes:

- Passenger-train disruption cost.
- Goods-forecast conflict cost.
- Unnecessary idle possession time.

**Reason:** A good plan is not simply the plan with the most tasks. It must reduce maintenance backlog without causing avoidable train disruption.

## Priority scoring

**Decision:** Use a transparent weighted score from 0 to 100 before optimization.

```text
priority =
    0.30 × safety criticality
  + 0.25 × asset criticality
  + 0.20 × urgency / overdue state
  + 0.15 × failure risk
  + 0.10 × operational impact
```

**Reason:** Planners need to understand why a task is important. The weights are prototype assumptions and must be configurable; they are not railway policy.

## ML usage

**Decision:** Use XGBoost only to estimate failure risk, a supporting input to priority.

**Reason:** Historical asset condition, traffic loading, inspection recency, defect history, and maintenance history can help identify assets needing earlier attention. The predicted risk never bypasses constraints or human approval.

**Current limitation:** The ML model is prototype-grade and requires validation against genuine labelled railway outcomes, held-out evaluation, drift monitoring, and governance before operational reliance.

## Candidate maintenance windows

**Decision:** Generate candidate windows by subtracting occupied train intervals and goods-forecast intervals from a corridor's operating day.

**Reason:** Maintenance can only be proposed in operationally feasible periods. A candidate window is not an approved block; it is an input to optimization and human review.

## Train impact treatment

**Decision:** Model train impact as a configurable cost, with higher-priority trains carrying higher disruption weight.

**Reason:** High-priority trains should not automatically make all maintenance impossible. However, unacceptable conflicts are rejected by an admissibility policy, and unresolved safety/operational trade-offs are escalated to humans.

## Multi-department co-possession

**Decision:** Batch Engineering, S&T, and Traction work only when compatibility permits it.

**Reason:** Sharing a block can reduce downtime and number of possessions, but sharing a corridor alone is not sufficient. Block type, isolation, work duration, resource availability, task dependencies, and safety rules must also be compatible.

## Hard constraints

**Decision:** Hard safety and operational constraints must never be relaxed automatically.

At minimum the planner enforces task uniqueness, window capacity, isolation incompatibility, dependency ordering, crew capacity, equipment exclusivity, track availability, and post-solve validation.

**Reason:** If a task cannot be scheduled safely, RailFlow must return an explicit deferred or escalated result rather than inventing a plan.

## Human approval and locks

**Decision:** A proposed block becomes operationally committed only after an authorized human approves it. Approved blocks are locked and must remain fixed until explicitly released.

**Reason:** The system recommends; authorized railway personnel decide and record the decision. Approval, rejection, lock/unlock activity, and reasons are audit events.

## Time horizons

**Decision:** Support weekly and monthly planning.

**Reason:** Weekly plans support immediate operational coordination; monthly plans support backlog management, recurring inspections, and workload balancing.

## Data strategy

**Decision:** Retain stable IDs, source-system IDs, and provenance for every normalized record.

**Reason:** Recommendations must be traceable back to the originating TMS, SMMS, TDMS, COA, BDMS, or approved synthetic source.

**Prototype data rule:** Operational data that is unavailable is generated deterministically and labelled synthetic. Synthetic data must not be presented as live railway data.

## Technology choices

| Area | Decision |
|---|---|
| Backend | Python + FastAPI |
| Validation/API models | Pydantic |
| Optimization | Google OR-Tools CP-SAT |
| Database | PostgreSQL for deployment; SQLite/WAL fallback for local development |
| Persistence | SQLAlchemy |
| Frontend | React + TypeScript + Tailwind CSS |
| ML | XGBoost + scikit-learn, supporting only |
| Testing | pytest |
| Deployment foundation | Docker Compose |

## Current implementation decisions requiring completion

The following are not accepted as production-ready yet:

1. Pass persisted approved/locked blocks into every normal solve and re-plan run.
2. Complete delay/cancellation event mutation, persistence, plan-version creation, and plan-diff display.
3. Persist planning-run metadata, configuration versions, and ML enrichment consistently.
4. Replace demo authentication and credentials with production identity, secure password hashing, secrets management, and complete endpoint-level RBAC.
5. Implement live adapters, validation/quarantine, idempotent ingestion, and source snapshots for railway systems of record.
6. Scale with PostgreSQL-first storage, partitioned traffic/event data, queues, rolling horizons, and division-level reconciliation.

