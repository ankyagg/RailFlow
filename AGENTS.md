# AI Automatic Block Planning — Agent Instructions

## Mission
Build the development prototype for **SIH 2026 Problem Statement 26027: AI-Powered Automatic Block Planning to Maximize Asset Availability for Train Operations on Indian Railways**.

This is a **decision-support and optimization layer**, not a replacement for TMS, SMMS, TDMS, COA or BDMS. The system must never autonomously authorize unsafe railway operations.

## Read First
Read, in order:
1. `docs/PROJECT_CONTEXT.md`
2. `docs/PRD.md`
3. `docs/ARCHITECTURE.md`
4. `docs/DATA_MODEL.md`
5. `docs/IMPLEMENTATION_PLAN.md`

## Core flow
`TMS + SMMS + TDMS + COA + BDMS + resources -> normalize -> prioritize -> generate candidate windows -> compatibility/resource checks -> CP-SAT -> weekly/monthly plan -> human approval -> events -> re-plan`

## Technology decisions
- Backend: Python + FastAPI
- DB: PostgreSQL
- Scheduling: Google OR-Tools CP-SAT
- Frontend: React + TypeScript + Tailwind
- Initial maintenance priority: transparent weighted scoring
- Optional later: ML failure-risk and LLM assistant

## Non-negotiables
- Do not use an LLM as the core scheduler.
- Do not silently invent or discard invalid data.
- Preserve source IDs and plan versions.
- Hard safety/operational constraints must never be relaxed automatically.
- Approved/locked blocks stay fixed during normal re-planning unless explicitly released.
- Every important scheduling decision must have structured explanation data.
- Synthetic data must be deterministic and labelled synthetic.

## Build order
1. schemas
2. data generation/validation
3. priority engine
4. availability engine
5. train-conflict cost
6. compatibility/resources
7. CP-SAT
8. baseline comparison
9. weekly/monthly UI
10. approval/audit
11. dynamic re-planning
12. KPI/explainability
13. stretch ML/LLM

When requirements are ambiguous, preserve this scope and record assumptions instead of silently changing architecture.
