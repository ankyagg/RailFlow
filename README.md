# AI Automatic Block Planning — Development Documentation

This folder is the handoff package for the AI coding/development agent.

## Start here

Read:
1. `AGENTS.md`
2. `docs/PROJECT_CONTEXT.md`
3. `docs/PRD.md`
4. `docs/ARCHITECTURE.md`
5. `docs/DATA_MODEL.md`
6. `docs/IMPLEMENTATION_PLAN.md`

## Product in one sentence

> Integrate maintenance demand from Engineering, S&T and Traction with train/corridor availability and resource constraints, then use CP-SAT to generate, explain and continuously re-optimize coordinated railway maintenance block plans.

## Important terminology

- TMS = Track Management System
- SMMS = Signal Maintenance & Management System
- TDMS = Traction Distribution Management System
- COA = Control Office Application
- BDMS = Block & Disconnection Management System
- OHE = Overhead Equipment
- CP-SAT = Constraint Programming solver in OR-Tools

## Development posture

Build the data contract and optimizer before spending time on UI polish or stretch AI features.
