# Project Context

## 1. Product identity

**Project:** AI-Powered Automatic Block Planning
**SIH 2026 Problem Statement:** 26027
**Domain:** Indian Railways fixed-infrastructure maintenance and train operations.

The problem asks for integration of maintenance/defect information across Engineering, Traction Distribution and S&T with corridor/block availability, timetable and goods-train forecast so that an optimized block plan can be generated for weekly and monthly horizons.

## 2. The problem in plain English

Three fixed-infrastructure functions generate maintenance demand:

### Engineering / P.Way
Physical railway infrastructure such as track-related assets and associated engineering/civil maintenance.

Mental model: **Can the train physically run safely over the infrastructure?**

Example prototype work:
- rail/track defects
- track geometry issues
- ballast/fastening work
- bridge/civil maintenance

### Signal & Telecommunication (S&T)
Signalling, interlocking and communications infrastructure.

Mental model: **Can train movement be safely controlled and communicated?**

Example prototype work:
- signal faults
- point-machine issues
- track-circuit/axle-counter issues
- interlocking work
- telecom/cable work

### Traction Distribution (TD)
Traction electrical infrastructure, especially OHE and associated traction-distribution equipment.

Mental model: **Is traction electrical infrastructure available and safe?**

Example prototype work:
- OHE/contact-wire defects
- isolator work
- feeder/power-equipment work
- traction inspection

## 3. External systems in our model

### TMS — Track Management System
Source of Engineering/track maintenance demand in the prototype.

Typical information:
- defect/maintenance task
- asset
- severity
- detected/due date
- overdue days
- duration
- safety criticality
- block requirement
- resource requirement

### SMMS — Signal Maintenance & Management System
Source of S&T maintenance demand.

Typical information:
- signalling asset
- defect
- severity
- safety criticality
- overdue status
- duration
- disconnection requirement

### TDMS — Traction Distribution Management System
Source of Traction/OHE maintenance demand.

Typical information:
- OHE/traction asset
- work/defect type
- severity
- duration
- power isolation requirement
- crew/equipment requirement

### COA — Control Office Application
Operational source used by the prototype for train timetable/occupancy and goods-train forecast inputs described in the PS.

COA data answers **when and where train movements occupy the corridor**, which is required to compute candidate maintenance windows.

### BDMS — Block & Disconnection Management System
Represents the block/disconnection request and management context.

Important: **TMS/SMMS/TDMS do not simply dump their data into BDMS.** Each remains a source of departmental maintenance information. The project planning layer reads across the relevant systems, coordinates the requests and recommends a plan. Human approval remains required.

## 4. What our system does

1. Integrates and normalizes maintenance demand.
2. Scores maintenance importance.
3. Converts train and forecast traffic into corridor occupancy/candidate windows.
4. Applies compatibility, isolation, crew, equipment and other constraints.
5. Runs CP-SAT to select the best feasible block schedule.
6. Provides weekly and monthly plans.
7. Supports human approval/modification/rejection.
8. Re-optimizes after relevant events.
9. Explains recommendations and reports KPIs.

## 5. What we are not building

- replacement TMS
- replacement SMMS
- replacement TDMS
- replacement COA
- replacement BDMS
- direct train control
- signal/electrical control
- autonomous safety authorization
- an LLM that decides the schedule

## 6. Product differentiation

The primary identity is:

> **Maintenance-aware, multi-department, train-conflict-aware block optimization with continuous re-planning.**

Weather/external risk may be a secondary feasibility input. It must not turn the product into a generic corridor-risk dashboard.

## 7. Critical product distinction

### Priority Engine
Answers: **How important is this task?**

Inputs include:
- safety criticality
- asset criticality
- urgency/overdue
- failure risk when available
- operational impact

### Optimization Engine
Answers: **When and how should it be scheduled?**

Inputs include:
- candidate windows
- train occupancy
- goods forecast
- train priority/cost
- duration
- isolation
- resources
- compatibility
- deadlines/dependencies
- existing commitments

## 8. Example

Same corridor:
- Engineering: critical track repair, 90 min
- S&T: critical signal work, 45 min
- TD: OHE inspection, 60 min + power isolation

COA provides candidate operating windows. The system evaluates task priority, train conflict cost, isolation, resources and compatibility. If compatible, it can recommend one shared possession instead of separate blocks.

Later, a major train delay moves into the chosen window. The event service identifies the affected block, preserves locked commitments, recomputes candidate windows, re-runs the optimizer and shows the new recommendation plus the reason for change.

## 9. Data philosophy

Use the best authoritative public railway/network/timetable data available for the public-data layer. Use deterministic synthetic data for unavailable operational data such as TMS/SMMS/TDMS, BDMS requests, crew/equipment and goods forecast. Clearly label synthetic data and retain provenance/source IDs.
