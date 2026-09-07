# RailFlow — Project Overview Document
### SIH 2026 | Problem Statement 26027 | AI-Powered Automatic Block Planning

---

## Table of Contents
1. [What is RailFlow?](#1-what-is-railflow)
2. [Tech Stack](#2-tech-stack)
3. [Project Structure](#3-project-structure)
4. [What Each File Does](#4-what-each-file-does)
5. [Data — Static vs Dynamic](#5-data--static-vs-dynamic)
6. [AI/ML Implementation Status](#6-aiml-implementation-status)
7. [API Endpoints](#7-api-endpoints)
8. [Frontend Pages & Components](#8-frontend-pages--components)
9. [Data Models / Schemas](#9-data-models--schemas)
10. [What Works vs What is Pending](#10-what-works-vs-what-is-pending)
11. [Pending Implementations & Features to Add](#11-pending-implementations--features-to-add)

---

## 1. What is RailFlow?

RailFlow is an **AI-powered Automatic Block Planning system** for Indian Railways. It is a **decision-support and optimization layer** — it does not replace TMS, SMMS, TDMS, COA, or BDMS; it integrates with them.

### The Problem It Solves
Railway maintenance for fixed infrastructure — tracks, signals, and overhead electrical equipment — is planned **independently by three departments**:

| Department | Source System | What They Maintain |
|---|---|---|
| Engineering (P.Way) | TMS (Track Management System) | Rail, Ballast, Switches, Bridges |
| Signal & Telecom | SMMS (Signalling Maintenance & Management System) | Point Machines, Axle Counters, Track Circuits |
| Traction Distribution | TDMS (Traction Distribution Management System) | OHE Masts, Contact Wire, Isolators |

Each department independently requests **maintenance blocks** (possessions) through the BDMS system. The block planning is:
- **Decentralised** — no cross-department coordination
- **Manual** — driven by individual officers
- **Inefficient** — multiple departments take separate blocks on the same corridor when they could share one, wasting track time
- **Suboptimal** — critical/overdue tasks may get deferred while less important ones get blocks

RailFlow fixes this by:
1. **Integrating** maintenance demands from all three systems + train timetable from COA
2. **Scoring & prioritising** tasks using a transparent weighted engine
3. **Optimising** block schedules using Google OR-Tools CP-SAT constraint programming
4. **Maximising co-possession** — batching multi-department work into a single block
5. **Minimising train disruption** — only scheduling in genuinely safe windows

---

## 2. Tech Stack

### Backend
| Component | Technology | Version | Notes |
|---|---|---|---|
| Web Framework | **FastAPI** | 0.115.0 | Async Python REST API |
| ASGI Server | **Uvicorn** | 0.30.0 | Production-grade server |
| Data Validation | **Pydantic v2** | 2.9.0 | Schema + serialization |
| Core Optimizer | **Google OR-Tools CP-SAT** | 9.10.4067 | The "AI brain" — constraint programming |
| Data Processing | **Pandas + NumPy** | 2.2.2 / 1.26.4 | CSV loading, data wrangling |
| ORM | **SQLAlchemy** | 2.0.31 | Declared in requirements but **not yet wired up** |
| Database Driver | **psycopg2-binary** | 2.9.9 | Declared but **PostgreSQL not connected** |
| Auth | **python-jose + passlib** | 3.3.0 / 1.7.4 | JWT HS256 + SHA-256 password hash |
| Testing | **pytest + httpx** | 8.3.2 / 0.27.0 | Full test suite |
| Language | **Python 3.x** | — | — |

> **Current state of database**: All data is stored in a Python dictionary (`_data_store`) in memory. It resets on every server restart and on every `POST /api/data/generate` call. PostgreSQL is in requirements but not connected.

### Frontend
| Component | Technology | Notes |
|---|---|---|
| UI Framework | **React 19** | Functional components + hooks |
| Language | **TypeScript 6** | Full type safety |
| Build Tool | **Vite 8** | Dev server + proxy to backend |
| Styling | **Tailwind CSS v4** | Dark theme, custom glass-panel classes |
| Icons | **lucide-react 1.39** | Consistent icon system |
| Utilities | **clsx, tailwind-merge** | Class name management |
| State | **useState + useContext** | No Redux/Zustand |
| HTTP | **Native fetch** | No Axios; all calls in `api/client.ts` |
| Routing | **None** | Single-page tab-based SPA |
| Linter | **oxlint** | Fast Rust-based linter |

> The frontend talks to the backend through Vite's dev proxy: all `/api/*` calls are proxied to `http://localhost:8000`.

---

## 3. Project Structure

```
RailFlow/
├── backend/
│   ├── app/
│   │   ├── main.py              ← FastAPI app entry point
│   │   ├── api/                 ← HTTP route handlers
│   │   │   ├── router.py        ← Central router (mounts all sub-routers)
│   │   │   ├── data.py          ← /data/* — data generation + in-memory store
│   │   │   ├── tasks.py         ← /tasks/* — maintenance task CRUD
│   │   │   ├── trains.py        ← /trains/* — train movements & catalog
│   │   │   ├── windows.py       ← /windows/* — candidate possession windows
│   │   │   └── solve.py         ← /solve/* — CP-SAT optimizer triggers
│   │   ├── auth/                ← Authentication & RBAC
│   │   │   ├── models.py        ← User roles, demo users, RBAC maps
│   │   │   ├── jwt_handler.py   ← JWT create/decode, get_current_user dep
│   │   │   └── router.py        ← /auth/* — login, me, roles endpoints
│   │   ├── domain/              ← Core business logic (no HTTP here)
│   │   │   ├── priority.py      ← Weighted task scoring engine (0-100)
│   │   │   ├── availability.py  ← Candidate window computation
│   │   │   ├── conflict.py      ← Train disruption cost + admissibility
│   │   │   ├── compatibility.py ← Resource/isolation feasibility checks
│   │   │   ├── baseline.py      ← Greedy FCFS baseline for comparison
│   │   │   └── solver.py        ← CP-SAT model, constraints, objective
│   │   ├── generators/          ← Synthetic data creation
│   │   │   ├── seed_generator.py       ← Main synthetic data factory
│   │   │   ├── timetable_generator.py  ← Train catalog + movements
│   │   │   └── coa_loader.py           ← Real CSV data loader
│   │   └── schemas/             ← Pydantic data models
│   │       ├── enums.py         ← All shared enumerations
│   │       ├── asset.py         ← Railway infrastructure asset
│   │       ├── task.py          ← Maintenance task + defect
│   │       ├── train.py         ← Train, TrainMovement, GoodsForecast
│   │       ├── block.py         ← BlockRequest, CandidateWindow, PlannedBlock
│   │       ├── resource.py      ← Crew, Equipment + availability
│   │       └── planning.py      ← PlanningRun, PlanningEvent, AuditLog
│   ├── tests/                   ← pytest test suite (10 files)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── main.tsx             ← React entry point (wraps App in AuthProvider)
│   │   ├── App.tsx              ← Main shell, tabs, dashboard
│   │   ├── App.css              ← Custom CSS (glass-panel, animations)
│   │   ├── api/
│   │   │   └── client.ts        ← All fetch() calls to backend
│   │   ├── types/
│   │   │   └── index.ts         ← TypeScript interfaces (mirrors Pydantic schemas)
│   │   ├── contexts/
│   │   │   └── AuthContext.tsx  ← JWT auth context, localStorage persistence
│   │   └── components/
│   │       ├── LoginPage.tsx           ← Auth page (quick roles + manual form)
│   │       ├── TaskTable.tsx           ← TMS/SMMS/TDMS task list + priority panel
│   │       ├── CandidateWindowsView.tsx ← COA traffic Gantt timeline
│   │       ├── PlannerView.tsx         ← CP-SAT optimizer results + comparison
│   │       └── CreateTaskModal.tsx     ← Field defect registration form
│   ├── index.html
│   └── package.json
├── data/
│   ├── raw/
│   │   ├── timetable_patterns_combined.csv ← Primary local COA timetable data
│   │   ├── train_schedule_india.csv    ← Legacy station-level fallback data
│   │   ├── corridors_maharashtra.csv   ← Maharashtra corridor data
│   │   └── timetable_patterns.csv      ← Timetable patterns
│   └── synthetic/
├── ARCHITECTURE.md
├── DATA_MODEL.md
├── AGENTS.md
└── PROJECT_OVERVIEW.md (this file)
```

---

## 4. What Each File Does

### Backend — Entry & API Layer

**`backend/app/main.py`**
FastAPI app factory. Configures CORS (allows `localhost:5173` and `localhost:3000`), registers `/health` endpoint, and mounts all API routes under `/api` prefix.

**`backend/app/api/router.py`**
Central router. Wires sub-routers: auth → `/api/auth`, data → `/api/data`, tasks → `/api/tasks`, trains → `/api/trains`, windows → `/api/windows`, solve → `/api/solve`.

**`backend/app/api/data.py`**
The data hub. `POST /data/generate` runs `SeedGenerator` + `TimetableGenerator` + `COALoader`, populates the global `_data_store` dict, returns full dataset summary. `GET /data/store` returns what's currently loaded. Exports `get_data_store()` which all other modules call — auto-generates if empty.

**`backend/app/api/tasks.py`**
Task CRUD. List tasks (with filtering by department, severity, safety_critical, corridor), single task with priority breakdown, department summary, and `POST /tasks/` for field defect submission.

**`backend/app/api/trains.py`**
Train movements list (filterable by corridor + date, enriched with train metadata) and master train catalog.

**`backend/app/api/windows.py`**
Calls `compute_candidate_windows()` from the domain layer and returns computed possession windows for a given corridor + date.

**`backend/app/api/solve.py`**
Exposes the optimizer. `POST /solve/` runs the full CP-SAT pipeline. `POST /solve/compare` runs both CP-SAT and the greedy baseline then returns KPI comparison. `GET /solve/status` confirms OR-Tools is available.

### Backend — Auth

**`backend/app/auth/models.py`**
Defines `UserRole` enum (ENGINEERING, S_AND_T, TRACTION, COA_TRAFFIC, ADMIN), maps each role to the tabs they can see (`ROLE_SYSTEM_MAP`), defines `User`/`DemoUser` Pydantic models, stores 5 in-memory demo users with SHA-256 hashed passwords.

**`backend/app/auth/jwt_handler.py`**
Creates HS256 JWTs (8-hour expiry). `get_current_user()` FastAPI dependency that decodes Bearer tokens.

**`backend/app/auth/router.py`**
`POST /auth/login` — validates credentials → returns token + user. `GET /auth/me` — requires token. `GET /auth/roles` — returns role list for quick-login UI (no auth).

### Backend — Domain (The Intelligence Layer)

**`backend/app/domain/priority.py`** — Priority Scoring Engine
Computes a **0–100 priority score** for each task using five weighted factors:
- Safety Criticality (30%) — severity + safety_critical flag
- Asset Criticality (25%) — criticality_score of the associated asset
- Urgency (20%) — overdue_days
- Failure Risk (15%) — currently a placeholder (always defaults to 40)
- Operational Impact (10%) — estimated disruption

Returns factor-level breakdowns for operator transparency.

**`backend/app/domain/availability.py`** — Corridor Availability Engine
The core function `compute_candidate_windows()` works by:
1. Collecting all train movements + goods forecasts for a corridor+date
2. Adding safety buffers (10 min) around each movement
3. Merging overlapping intervals
4. **Inverting** the merged intervals against the 24h day → free gaps
5. Filtering to minimum duration (30 min by default)
6. Optionally injecting standard IR possession templates (Night Shadow 01:00–04:30, Midday Block 11:30–14:30, etc.)

**`backend/app/domain/conflict.py`** — Train Disruption Cost Engine
Quantifies how disruptive a candidate window would be. Computes:
- `cost = overlap_minutes × train.priority_weight + proximity_penalty` per regulated train
- **Admissibility policy**: rejects windows that would overlap Rajdhani/Vande Bharat-class trains (priority_weight ≥ 10.0) or regulate more than 6 trains total. Rejected windows are marked `CandidateStatus.INVALID` before reaching the solver.

**`backend/app/domain/compatibility.py`** — Resource Compatibility Checks
Pure functions checking: block type matrix compatibility, isolation incompatibility (power isolation and signal disconnection cannot coexist), crew type/size/availability matching, equipment availability, dependency ordering, duration fit.

**`backend/app/domain/baseline.py`** — Greedy Baseline Scheduler
Simulates the **current manual process**: each department requests its own block independently (FCFS on first-fit window), zero co-possession. Used as the benchmark. `compare_plans()` computes the KPI improvement delta (block reduction %, disruption cost reduction %, co-possession rate gain, utilization gain).

**`backend/app/domain/solver.py`** — CP-SAT Optimizer (The Core AI)
Full Google OR-Tools CP-SAT constraint programming model. See Section 6 for details.

### Backend — Generators

**`backend/app/generators/seed_generator.py`**
`SeedGenerator(seed=42)` — fully deterministic synthetic data factory. Generates:
- 16 pilot corridors (Mumbai suburban, Maharashtra main lines, and national corridors)
- 192 assets (4 per dept × 3 depts × 16 corridors)
- ~50 maintenance tasks (TMS + SMMS + TDMS)
- 18 crews (6 types × 3 depots)
- 12 equipment units
- 336 goods forecasts (3 windows/day × 7 days × 16 corridors)

**`backend/app/generators/timetable_generator.py`**
Tries `COALoader` first, falls back to synthetic. Synthetic catalog has 13 authentic IR trains (Vande Bharat, Rajdhani, Shatabdi, Punjab Mail, Deccan Queen, Kasara Local, etc.) with real train numbers and priority weights. Generates `TrainMovement` records for each corridor + day.

**`backend/app/generators/coa_loader.py`**
Loads `data/raw/timetable_patterns_combined.csv` as the primary local COA timetable source. It resolves the requested corridor, derives train occupancy intervals, and expands them across the planning horizon. `data/raw/train_schedule_india.csv` is used only as a legacy station-level fallback.

### Frontend

**`frontend/src/App.tsx`**
Main shell. Manages tab state, live IST clock, data loading lifecycle. Filters visible tabs based on `user.allowed_systems` (RBAC). Inline dashboard tab with 4 KPI cards + 3 department cards + corridor strip.

**`frontend/src/contexts/AuthContext.tsx`**
JWT auth context. `login()` calls `/api/auth/login`, stores token + user in `localStorage`. `logout()` clears both. Gates the entire app.

**`frontend/src/api/client.ts`**
All `fetch()` calls. Functions for every API endpoint: `generateData`, `getTaskSummary`, `getTasks`, `getTask`, `createTask`, `getCandidateWindows`, `runSolver`, `compareWithBaseline`, `getTrainMovements`.

**`frontend/src/components/LoginPage.tsx`**
Two modes: Quick Role Login (5 role cards, one-click fills credentials) and Manual Login form. Live IST clock in header.

**`frontend/src/components/TaskTable.tsx`**
Reused for TMS / SMMS / TDMS tabs. Filterable/sortable task list. Row click → right-side detail panel showing priority score breakdown with factor progress bars, possession constraints, isolation requirements. "Report Defect" → `CreateTaskModal`. "Simulate Block Candidate Placement" → currently an `alert()` placeholder.

**`frontend/src/components/CandidateWindowsView.tsx`**
COA Traffic tab. 4-swimlane Gantt timeline showing:
1. Candidate possession windows (emerald green)
2. UP direction trains (purple, premium in rose)
3. DOWN direction trains (indigo, premium in rose)
4. Freight forecast occupancy (amber)
Also a heatmap toggle view. KPI cards. Full window table with conflict costs.

**`frontend/src/components/PlannerView.tsx`**
CP-SAT planner. Auto-runs on mount. Three sub-views:
1. **Weekly Possessions Matrix** — block cards grouped by date with utilization bars, "Explain Block" modal
2. **Baseline Benchmark Comparison** — KPI improvement metrics
3. **Deferred Backlog** — unscheduled tasks with mathematical deferral reasons

**`frontend/src/components/CreateTaskModal.tsx`**
Field defect registration form. Department toggle, preset defect chips, corridor selector, severity picker, safety criticality toggle, duration/crew inputs, isolation checkboxes.

---

## 5. Data — Static vs Dynamic

### Hardcoded / Static
| What | Where | Value |
|---|---|---|
| Demo users (5) | `auth/models.py` | Fixed usernames/passwords/roles |
| JWT secret key | `auth/jwt_handler.py` | Hardcoded string (needs env var in production) |
| Pilot corridors (16) | `seed_generator.py` | Fixed list incl. Maharashtra, UP, Bengal, TN corridors |
| Synthetic train catalog (13 trains) | `timetable_generator.py` | Vande Bharat, Rajdhani, Deccan Queen, etc. |
| Standard possession templates (6) | `availability.py` | Night Shadow 01:00–04:30, Midday 11:30–14:30, etc. |
| Priority weights | `priority.py` | 30/25/20/15/10 distribution |
| Solver hyperparameters | `solver.py` | BATCHING_BONUS=500, SAFETY_CRITICAL_BONUS=200, etc. |
| Admissibility policy constants | `conflict.py` | Max regulated trains=6, premium threshold weight=10.0 |
| Planning week start | `solver.py` | Defaults to `date(2026, 9, 8)` |
| Dashboard corridor strip | `App.tsx` | 5 hardcoded corridor names |
| "478 KM" KPI label | `App.tsx` | Hardcoded string |
| "38% of total backlog" label | `App.tsx` | Hardcoded string |

### Dynamic / Computed at Runtime
| What | How it's generated | Source |
|---|---|---|
| Maintenance tasks | `SeedGenerator` (deterministic) or `POST /tasks/` | Synthetic |
| Train movements | `COALoader` from real CSV, or synthetic fallback | Real CSV is present |
| Candidate windows | Computed live by inverting train movement intervals | Algorithm |
| Train conflict costs | Computed per-solver-run from actual movements + priority weights | Algorithm |
| CP-SAT solution (planned blocks) | Solved fresh on each `POST /solve/` | OR-Tools |
| Priority scores | Computed on-demand, attached to task objects | Algorithm |
| Baseline comparison KPIs | Computed from greedy + CP-SAT results | Algorithm |

### Real Data Available
The file `data/raw/timetable_patterns_combined.csv` is the primary local timetable source. `COALoader` uses it to derive corridor-level train occupancies for candidate-window calculations. `data/raw/train_schedule_india.csv` remains available only as a legacy fallback. This means **real IR train timings are being used** to compute candidate windows — not purely synthetic.

---

## 6. AI/ML Implementation Status

### ✅ Fully Implemented — CP-SAT Constraint Programming Optimizer

This is the core AI engine. Located in `backend/app/domain/solver.py`.

**Mathematical Formulation:**

```
Decision Variables:
  assign[task_i, window_j] ∈ {0, 1}      ← 1 if task i is scheduled in window j
  window_used[j] ∈ {0, 1}               ← 1 if any task is in window j
  dept_used[dept, j] ∈ {0, 1}           ← 1 if department has work in window j
  is_multi_dept[j] ∈ {0, 1}            ← 1 if ≥ 2 departments share window j

Objective (Maximise):
  Σ (priority_score × 10 × assign[t,w])         ← Schedule high-priority tasks first
  + Σ (500 × is_multi_dept[w])                   ← Reward co-possession batching
  + Σ (overdue_days × 15 × assign[t,w])          ← Clear overdue backlog
  + Σ (200 × assign[t,w]) for safety_critical    ← Prioritise safety tasks
  − Σ (train_conflict_cost × 0.1 × window_used) ← Minimise train disruption
  − Σ (goods_conflict_cost × 0.05 × window_used)← Minimise freight delays
  − Σ (idle_minutes × 2.0 × window_used)        ← Penalise wasted track time

Hard Constraints:
  1. Task Uniqueness          — each task scheduled at most once
  2. Window Duration Capacity — cumulative work + setup + clearance ≤ window duration
  3. Isolation Incompatibility— power isolation + signal disconnection cannot coexist
  4. Dependency Precedence    — prerequisite must finish before dependent task starts
  5. Equipment Exclusivity    — heavy machinery (tamping machine, tower wagon) cannot
                                serve two overlapping tasks
  6. Corridor Track Exclusivity— only one possession active on a corridor at any time
  7. Crew Capacity            — concurrent crew demand cannot exceed available headcount
  
Post-solve:
  - Mathematical validation of all hard constraints before returning result
  - Structured deferral reasons for every unscheduled task
  - Per-block explainability dictionary for operator review
```

**Pipeline:**
```
POST /solve/
  → get_data_store()
  → score_all_tasks()        [priority.py]
  → compute_candidate_windows() × (corridors × 7 days)  [availability.py]
  → summarize_window_regulation() per window            [conflict.py]
  → mark INVALID windows                                [conflict.py]
  → build CP-SAT model                                  [solver.py]
  → solver.solve(max_time=N seconds)
  → extract PlannedBlock objects
  → validate_solution()
  → return JSON response
```

### ✅ Fully Implemented — Priority Scoring Engine (`priority.py`)
Transparent 5-factor weighted scoring. Returns factor-level contribution breakdowns. Used both in the solver objective and in the UI priority detail panel.

### ✅ Fully Implemented — Greedy Baseline (`baseline.py`)
Simulates today's manual/decentralized process. FCFS per department, no co-possession. Used for benchmarking.

### ✅ Fully Implemented — Availability Engine (`availability.py`)
Interval inversion algorithm. Full production-quality implementation.

### ✅ Fully Implemented — Conflict Cost Engine (`conflict.py`)
Train disruption cost with admissibility policy. Rejects windows that endanger premium services.

### ✅ Fully Implemented — Compatibility Engine (`compatibility.py`)
Six types of feasibility checks as pure functions.

### ❌ Not Yet Implemented — ML Failure Risk Prediction (Phase 14)
The `failure_risk` field in `MaintenanceTask` is always `None` in all generated data. The comment in `seed_generator.py` explicitly says `# Placeholder until ML Phase 14`. The priority engine falls back to a default value of 40 when `failure_risk` is null.

**What needs to be built:**
- Feature engineering (asset age, defect history, environment, previous failures)
- Training pipeline (scikit-learn or XGBoost classifier/regressor)
- Model serialization and loading
- Inference endpoint: `POST /api/ml/predict-failure-risk`
- Auto-updating `failure_risk` on task creation
- Dataset for training from `data/raw/` CSVs

---

## 7. API Endpoints

### Authentication
| Method | Path | Auth Required | Description |
|---|---|---|---|
| `POST` | `/api/auth/login` | No | Returns JWT token + user profile |
| `GET` | `/api/auth/me` | Bearer token | Returns current user profile |
| `GET` | `/api/auth/roles` | No | Lists all demo roles for quick-login UI |

### Data
| Method | Path | Description |
|---|---|---|
| `POST` | `/api/data/generate` | Generates synthetic dataset, stores in memory |
| `GET` | `/api/data/store` | Returns summary of loaded in-memory data |

### Maintenance Tasks
| Method | Path | Query Params | Description |
|---|---|---|---|
| `GET` | `/api/tasks/` | `department`, `severity`, `safety_critical`, `corridor_id`, `scored` | List tasks with filters |
| `GET` | `/api/tasks/{task_id}` | — | Single task + priority breakdown |
| `GET` | `/api/tasks/summary/by-department` | — | Counts by dept × severity |
| `POST` | `/api/tasks/` | Body: CreateTaskRequest | Submit new field defect |

### Trains
| Method | Path | Query Params | Description |
|---|---|---|---|
| `GET` | `/api/trains/` | `corridor_id`, `service_date` | Train movements (enriched) |
| `GET` | `/api/trains/catalog` | — | Master train service catalog |

### Candidate Windows
| Method | Path | Query Params | Description |
|---|---|---|---|
| `GET` | `/api/windows/` | `corridor_id` (required), `target_date`, `min_duration` | Computed possession windows |

### Solver
| Method | Path | Query Params | Description |
|---|---|---|---|
| `POST` | `/api/solve/` | `planning_week_start`, `max_time_seconds` | Run CP-SAT optimizer |
| `POST` | `/api/solve/compare` | `planning_week_start`, `max_time_seconds` | CP-SAT vs baseline comparison |
| `GET` | `/api/solve/status` | — | Check OR-Tools availability |

### System
| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Service liveness check |

---

## 8. Frontend Pages & Components

### Login Page (`LoginPage.tsx`)
- Quick Role Login: 5 clickable role cards (Engineering Officer, Signal Inspector, OHE Engineer, COA Controller, DRM Admin), each auto-fills demo credentials and logs in
- Manual Login form with username/password
- Live IST clock

### Dashboard Tab (inline in `App.tsx`)
- 4 KPI cards: Total tasks, Critical defects, Safety-critical, Monitored corridors
- 3 department cards (TMS/SMMS/TDMS) with severity breakdown bars
- 5-corridor pilot network strip
- Data loaded from `GET /tasks/summary/by-department`

### TMS / SMMS / TDMS Tabs (`TaskTable.tsx`)
- Filterable task table (search text, severity dropdown, safety-critical toggle)
- Priority score badge, severity colour coding, overdue day indicators
- Row click → right-side detail panel:
  - Priority score breakdown with per-factor progress bars
  - Possession constraints (track/signal/power isolation flags)
  - Task metadata (work duration, crew requirements)
- "Report Defect" → opens CreateTaskModal
- "Simulate Block Candidate Placement" → alert() placeholder (not yet wired)

### COA Traffic Tab (`CandidateWindowsView.tsx`)
- Corridor selector, date picker, minimum duration slider
- 4 KPI cards (windows available, total free hours, longest possession, train count)
- 4-swimlane Gantt Timeline:
  - Lane 1: Candidate possession windows (emerald, clickable)
  - Lane 2: UP trains (purple, premium trains in rose)
  - Lane 3: DOWN trains (indigo, premium trains in rose)
  - Lane 4: Freight forecast (amber)
- Heatmap toggle view
- Full table of windows with conflict costs, rejection reasons

### CP-SAT Block Optimizer Tab (`PlannerView.tsx`)
- Auto-runs solver on mount
- Controls: corridor filter dropdown, time limit selector (10/15/30s)
- "Re-Optimize Horizon" and "Baseline Benchmark" buttons
- 5 KPI tiles: Blocks Created, Co-Possession Rate %, Avg Window Utilization %, Tasks Scheduled / Total, Solve Time
- 3 sub-views (tab switcher):
  1. **Weekly Possessions Matrix**: Block cards grouped by date. Each card shows block ID, corridor, block type badge (TRACK/SIGNAL/OHE/COMBINED), time window, department tags, task IDs, utilization progress bar, "Explain Block" button
  2. **Baseline Benchmark Comparison**: KPI improvement table (block count reduction, co-possession improvement, utilization gain, disruption cost reduction), appears after clicking "Baseline Benchmark"
  3. **Deferred Backlog**: All unscheduled tasks with mathematical deferral reason (e.g. "Task duration exceeds all available slots on corridor")
- "Explain Block" → modal with optimizer rationale, window stats, co-possession flag, per-task priority scores

### Create Task Modal (`CreateTaskModal.tsx`)
- Department toggle (auto-sets isolation checkboxes)
- Preset defect quick-pick chips per department (e.g. "Rail Fracture", "Point Machine Overhaul", "Contact Wire Replacement")
- Free-text custom defect option
- Corridor dropdown
- Severity selector (CRITICAL/HIGH/MEDIUM/LOW with colour coding)
- Safety criticality toggle
- Duration (minutes) + crew count inputs
- Isolation checkboxes: Track Occupation, Signal Disconnection, 25kV Power Isolation
- Submits to `POST /api/tasks/`, refreshes task table on success

---

## 9. Data Models / Schemas

### Core Enumerations (`enums.py`)
- `Department`: ENGINEERING | S_AND_T | TRACTION
- `Severity`: LOW | MEDIUM | HIGH | CRITICAL
- `SourceSystem`: TMS | SMMS | TDMS | COA | BDMS | SYNTHETIC | TIMETABLE
- `BlockType`: TRACK | SIGNAL | OHE | COMBINED
- `PlannedBlockStatus`: PROPOSED | APPROVED | ACTIVE | COMPLETED | CANCELLED
- `CandidateStatus`: VALID | INVALID
- `PlanningHorizon`: WEEKLY | MONTHLY

### Key Schemas

| Schema | Key Fields | Purpose |
|---|---|---|
| `Asset` | asset_id, department, corridor_id, criticality_score (0–100) | Fixed infrastructure being maintained |
| `MaintenanceTask` | task_id, source_system, severity, safety_critical, overdue_days, failure_risk (null), estimated/setup/clearance_minutes, block/isolation requirements, crew/equipment requirements, dependency_ids, priority_score | Core planning unit — one defect = one task |
| `Train` | train_id, train_no, train_name, priority_class, priority_weight (0–10) | Master train service definition |
| `TrainMovement` | movement_id, train_id, corridor_id, service_date, direction, entry_time, exit_time | A train passing through a corridor on a specific date |
| `GoodsForecast` | forecast_id, corridor_id, window_start/end, expected_goods_trains, confidence | Predicted freight occupancy |
| `CandidateWindow` | window_id, corridor_id, date, start/end_time, duration_minutes, train_conflict_cost, goods_conflict_cost, candidate_status, rejection_reason, trains_regulated | A free slot available for maintenance |
| `PlannedBlock` | block_id, plan_id, corridor_id, date, start/end_time, block_type, task_ids, department_set, isolation_requirements, status, utilization, locked, explanation | The optimizer's output — one possession block |
| `Crew` + `CrewAvailability` | crew_id, department, crew_type, skill_tags, crew_size, home_location + availability windows | Maintenance gang and their schedule |
| `Equipment` + `EquipmentAvailability` | equipment_id, equipment_type, compatible_task_types + availability windows | Specialist machinery (tamping machine, tower wagon, etc.) |
| `PlanningRun` | run_id, plan_id, horizon, status, objective_value, tasks_considered/scheduled/deferred | Metadata about an optimization run |
| `PlanningEvent` | event_id, event_type, corridor_ids, task_ids, payload | Trigger for re-planning (new critical task, train delay, etc.) |
| `AuditLog` | entity_type, entity_id, action, actor_id, before/after_state | Human action trail |

---

## 10. What Works vs What is Pending

### ✅ Fully Working

| Feature | Where |
|---|---|
| JWT auth + RBAC tab gating | `auth/`, `AuthContext.tsx` |
| In-memory synthetic data generation | `seed_generator.py`, `data.py` |
| Real IR timetable loading from CSV | `coa_loader.py` |
| Priority scoring engine with factor breakdowns | `priority.py` |
| Corridor availability + candidate window computation | `availability.py` |
| Train conflict cost + admissibility policy | `conflict.py` |
| Full CP-SAT optimizer (7 hard constraints + multi-term objective) | `solver.py` |
| Post-solve mathematical validation | `solver.py` |
| Greedy baseline comparison with KPI diff | `baseline.py` |
| All 16 API endpoints | `api/` |
| Dashboard with department KPI cards | `App.tsx` |
| TMS/SMMS/TDMS task tables with priority detail panel | `TaskTable.tsx` |
| COA Gantt timeline with 4 swimlanes | `CandidateWindowsView.tsx` |
| CP-SAT planner with schedule/comparison/deferred views | `PlannerView.tsx` |
| Field defect registration via CreateTaskModal | `CreateTaskModal.tsx` |
| "Explain Block" operator explainability modal | `PlannerView.tsx` |
| Test suite (10 files) | `tests/` |

### ⚠️ Partially Working / Stub

| Feature | Issue |
|---|---|
| Database persistence | PostgreSQL in requirements but not connected; all data is in-memory, resets on restart |
| `failure_risk` ML field | Always `null`; priority engine uses hardcoded default 40 |
| "Simulate Block Candidate Placement" button | Calls `alert()` — not wired to any API |
| Auth token on API calls | Token stored in localStorage but not sent as Bearer header on task/solve calls |
| Bearer auth on backend task endpoints | Endpoints don't use `Depends(get_current_user)` — accept anonymous requests |

### ❌ Not Yet Implemented

| Feature | Notes |
|---|---|
| **ML failure risk prediction** | Core ML model (scikit-learn/XGBoost). `failure_risk` is always null. |
| **Plan approval / locking workflow** | Schema supports it, solver honours locked blocks, but no API or UI to approve/lock a block |
| **Audit logging** | `AuditLog` schema exists, no write/read endpoints |
| **Monthly planning horizon** | `PlanningHorizon.MONTHLY` enum exists, solver only does 7-day |
| **Re-planning service** | `PlanningEvent` schema exists, no event processing or selective re-solve |
| **WebSockets / realtime updates** | Not started |
| **BDMS integration adapter** | Referenced in architecture, no code |
| **PostgreSQL persistence** | SQLAlchemy declared but not wired |
| **Crew assignment in output** | Solver enforces crew capacity but `PlannedBlock.crew_ids` is always `[]` |
| **docker-compose.yml** | In architecture docs, not in workspace |
| **Map/geospatial visualisation** | No corridor map, no station maps, no real geography |
| **Monthly schedule view** | Only weekly (7-day) view in PlannerView |

---

## 11. Pending Implementations & Features to Add

### Priority 1 — ML Model (Core Requirement)
**Failure Risk Prediction Model**
- Use the data in `data/raw/` CSVs to engineer features
- Features: asset age, severity history, days since last maintenance, department, asset type, corridor traffic density
- Target: `failure_risk` (0–100)
- Algorithm: XGBoost or Random Forest (fast, interpretable, no GPU needed)
- Endpoint: `POST /api/ml/predict-failure-risk` + auto-populate on task creation
- This directly improves priority scoring accuracy (currently 15% of the score is always a default)

**Task Urgency / Deferral Risk Prediction**
- Predict which deferred tasks will escalate to CRITICAL within N days
- Use overdue_days, severity trajectory, asset criticality as features
- Output: risk score + "escalation likelihood" flag on each deferred task

### Priority 2 — Plan Approval & Audit Workflow
- `POST /api/blocks/{block_id}/approve` — locks a block
- `POST /api/blocks/{block_id}/reject` — cancels with reason
- `GET /api/audit/` — audit log list
- UI: "Approve" / "Reject" buttons on block cards in PlannerView
- Status badge updates (PROPOSED → APPROVED → ACTIVE)

### Priority 3 — Database Persistence (PostgreSQL)
- Wire up SQLAlchemy to a local PostgreSQL instance
- Create ORM models for Task, Asset, PlannedBlock, PlanningRun
- Replace `_data_store` dict with proper DB session
- Key benefit: data survives server restarts, multiple users see the same data

### Priority 4 — Map & Geospatial Visualisation
- Interactive map of Maharashtra corridors (Leaflet.js or react-simple-maps)
- Stations plotted on actual geographic coordinates
- Color-coded corridor segments by maintenance urgency or block status
- Popup on station/segment: show tasks, recent blocks, defect count
- This is the biggest visual impact for the demo

### Priority 5 — Monthly Planning Horizon
- Extend solver to accept `planning_days=30`
- Rolling window view in PlannerView (month calendar grid)
- Monthly block distribution chart

### Priority 6 — Re-planning Service
- `POST /api/events/` — accepts a `PlanningEvent` (new critical task, train cancelled, etc.)
- Identifies affected corridor + affected tasks
- Preserves approved/locked blocks
- Triggers partial re-solve for the affected horizon

### Priority 7 — Realtime UI Enhancements
- WebSocket connection for live plan updates
- Live train position simulation on the Gantt
- Live defect feed ticker in the header

### Priority 8 — UI/Visual Improvements (See separate section)
- Maharashtra corridor map (top priority for demo impact)
- Better Gantt with drag-to-reschedule
- Block timeline animation
- Network heatmap (defect density per corridor)

---

*Document generated: September 2026*
*Project: SIH 2026 | Problem Statement 26027*
*Team: RailFlow*
