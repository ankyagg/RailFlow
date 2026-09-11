# Track Distribution & Divergence — Technical Specification

**Module:** Track Topology Graph & Dynamic Traffic Divergence Engine  
**Project:** RailFlow — AI-Powered Automatic Block Planning (SIH 2026 PS 26027)  
**Scope:** COA Traffic View — Physical Track Execution Layer  
**Date:** September 2026  

---

## 1. Purpose

This module implements a **physical execution and visualization layer** that translates the block planning schedule into ground-level railway operating actions. It answers the question:

> "Given that maintenance has taken possession of Track Section X between Station A and Station B during window [T₁, T₂], how do all trains move through — and specifically, which are diverted via crossovers, which wait in loop lines, and which are protected by premium train rules?"

The engine is **read-only and decision-support only**. It never modifies the CP-SAT or RL schedule.

---

## 2. Indian Railways Operating Rules Applied

### 2.1 Temporary Single Line Working (TSLW) — G&SR Section 15.08

When one track of a double/multi-track section is taken under a maintenance possession block, the remaining single line is shared bidirectionally under TSLW:

1. The station master at both ends issues a **TSLW authority**.
2. A **Facing Crossover** (Switch X-1) at the start of the possession is traversed to transfer the train to the unblocked adjacent track.
3. The train runs bidirectionally on the open track (restricted to 75 km/h unless the track supports higher authorised speeds).
4. A **Trailing Crossover** (Switch X-2) at the end of the possession returns the train to its own track.

**Speed restriction:** 30 km/h through any 1-in-12 turnout blade.  
**Delay model:** +7.5 minutes per TSLW traversal (accounts for signal checks, token exchange, and turnout speed restriction).

### 2.2 Station Loop Line Stabling — Single-Track Crossing

On single-track corridors, trains running in opposite directions cannot occupy the same section simultaneously. When a maintenance block occupies the single main line:

- **UP trains** approaching from Station A are held in Station A's Loop Line 1.
- **DOWN trains** approaching from Station B are held in Station B's Loop Line 1.
- Waiting time = MAX(10 min, block_end − train_entry_time).

**Clear Standing Room (CSR):** Standard IR station loop line: **686 metres** (per IR P.Way standards).  
**Speed into loop:** ≤15 km/h (yard speed limit).

### 2.3 Rule BR-02 — Premium Train Protection

Priority classes `HIGH` and `HIGHEST` (Rajdhani, Shatabdi, Duronto, Vande Bharat, Mail Express) receive protected passage:

- On single-track: maintenance block is cleared or postponed around the premium train's path. The train runs through without hold.
- On double-track: train is never diverted; block timing adjusts.
- In the engine: `action = RULE_BR02_PROTECTED`, `delay_minutes = 0`.

---

## 3. Mathematical Model — Graph Topology

### 3.1 Node Types

| Node Type        | Description                                                      |
|------------------|------------------------------------------------------------------|
| `STATION`        | Station entry/exit point. Represents a train's origin or destination in this corridor segment. |
| `SWITCH`         | Facing or trailing crossover turnout (1-in-12). Speed-restricted to 30 km/h. |
| `LOOP_ENTRY`     | Entry to a station loop line (686m CSR, 15 km/h max speed). |
| `BLOCK_BOUNDARY` | Zone currently under maintenance possession — signals block state. |

### 3.2 Edge Types

| Edge Type            | Track Name             | Speed (km/h) | Notes                          |
|----------------------|------------------------|--------------|--------------------------------|
| `RUNNING_MAIN`       | UP/DOWN Main Line      | 75–110       | Standard directional running   |
| `CROSSOVER_TURNOUT`  | Crossover Switch X-1/2 | 30           | 1-in-12 turnout, 0.3 km length |
| `STATION_LOOP`       | Loop Line 1 (686m)     | 15           | Bidirectional, standard CSR    |

### 3.3 Path Cost Function

For Dijkstra pathfinding:

```
cost(edge) = (edge.length_km / effective_speed_kmh) × 60   [minutes]
```

Where:
- `effective_speed_kmh = turnout_speed_kmh` for `CROSSOVER_TURNOUT` edges (always 30).
- `effective_speed_kmh = max_speed_kmh` for all other edge types.
- Blocked edges (`is_blocked = True`) are removed from the traversal graph.

### 3.4 TSLW Diversion Path (Double-Track)

For an UP train when `UP_MID_BLOCK` is blocked:

```
STA_A_UP → [UP_ENTRY] → SW_X1_UP → [CROSSOVER_X1, 0.3km @ 30km/h] → SW_X1_DN
→ [DN_MID_REV, bidirectional at 75km/h] → SW_X2_DN
→ [CROSSOVER_X2, 0.3km @ 30km/h] → SW_X2_UP → [UP_EXIT] → STA_B_UP
```

Total crossover traversal time: 2 × (0.3 / 30 × 60) = **1.2 min** minimum.  
Modelled practical delay (including signal checks & speed build-up): **+7.5 min**.

### 3.5 Loop Stabling Hold Time (Single-Track)

```
wait_minutes = MAX(10.0, (block_end − train_adj_entry_time).total_seconds() / 60)
total_delay  = simulated_delay_minutes + wait_minutes
```

---

## 4. Dynamic Crossover vs Loop Stabling Algorithm

```
For each train movement m in corridor on target_date:
    adj_entry = m.entry_time + simulated_delay
    adj_exit  = m.exit_time  + simulated_delay
    overlaps  = (adj_entry < block_end) AND (adj_exit > block_start)

    If n_tracks >= 2:  # Double-track TSLW
        If overlaps AND train is on blocked track:
            action = DIVERTED_TSLW
            path   = [UP_ENTRY, CROSSOVER_X1, DN_MID_REV, CROSSOVER_X2, UP_EXIT]
            delay  = +7.5 min (crossover) + simulated_delay
        Else:
            action = NORMAL
            path   = standard UP/DOWN main path

    Else:  # Single-track Loop Stabling
        If overlaps:
            If priority IN {HIGH, HIGHEST}:
                action = RULE_BR02_PROTECTED
                delay  = simulated_delay only
            Else:
                action = REGULATED_IN_LOOP
                loop   = StationA_Loop if UP, StationB_Loop if DOWN
                delay  = wait_minutes + simulated_delay
        Else:
            action = NORMAL
```

---

## 5. Real-World Examples

### 5.1 Double-Track: WR-BDTS-BVI (Bandra Terminus – Borivali, 30 km)

- **Tracks:** 2 (UP + DOWN)
- **Block:** UP Line, 01:00–04:30, for rail renewal between Dadar and Andheri
- **Result:** 
  - All UP-direction trains between 01:00–04:30 receive `DIVERTED_TSLW` — crossover at Dadar facing switch, run on DOWN line, crossover at Andheri trailing switch.
  - DOWN trains run normally on clear DOWN line.
  - Rajdhani/Shatabdi if scheduled in this window: `RULE_BR02_PROTECTED`.

### 5.2 Single-Track: CR-MRJ-STR (Miraj – Satara, ~70 km)

- **Tracks:** 1 (Single Main Line)
- **Block:** Both directions, 02:00–05:00, for bridge maintenance
- **Result:**
  - UP goods trains: `REGULATED_IN_LOOP` at Miraj station loop — hold for up to 180 min.
  - DOWN goods trains: `REGULATED_IN_LOOP` at Satara station loop.
  - Kolhapur Mail (HIGH priority): `RULE_BR02_PROTECTED` — block window adjusted.

### 5.3 Single-Track: KR-ROHA-MNI (Roha – Mangaon, Konkan Railway, ~55 km)

- **Tracks:** 1 (Konkan Railway single-track with advanced token-less block working)
- **Block:** 00:30–03:30 for OHE insulator replacement
- **Result:**
  - Goods trains held at Roha Loop or Mangaon Loop depending on direction.
  - Tejas Express scheduled at 01:15: `RULE_BR02_PROTECTED`.

---

## 6. API Integration Guide

### 6.1 Endpoints

#### `GET /api/traffic/corridors/{corridor_id}/track-distribution`

Returns the full Track Topology Graph and dynamic train assignments for the corridor.

**Query Parameters:**

| Parameter      | Type   | Default      | Description                     |
|----------------|--------|--------------|---------------------------------|
| `target_date`  | date   | `2026-09-08` | Service date                    |
| `blocked_track`| string | `UP`         | Which track is blocked (UP/DOWN/SINGLE) |
| `block_start`  | string | `01:00`      | Possession start (HH:MM)       |
| `block_end`    | string | `04:30`      | Possession end (HH:MM)         |

**Response shape:**
```json
{
  "corridor_id": "WR-BDTS-BVI",
  "corridor_name": "Bandra Terminus – Borivali",
  "number_of_tracks": 2,
  "is_single_track": false,
  "active_block": {
    "start_time": "01:00",
    "end_time": "04:30",
    "duration_minutes": 210,
    "blocked_track": "UP",
    "blocked_edge_id": "UP_MID_BLOCK"
  },
  "topology": {
    "nodes": [ { "node_id": "STA_A_UP", "label": "Bandra (UP)", ... } ],
    "edges": [ { "edge_id": "UP_ENTRY", "track_type": "RUNNING_MAIN", ... } ]
  },
  "train_assignments": [
    {
      "train_number": "12952",
      "train_name": "Mumbai Rajdhani",
      "action": "RULE_BR02_PROTECTED",
      "delay_minutes": 0,
      "path_edges": ["UP_ENTRY", "UP_MID_BLOCK", "UP_EXIT"]
    }
  ],
  "metrics": {
    "total_trains": 24,
    "diverted_tslw_count": 8,
    "regulated_loop_count": 0,
    "avg_delay_minutes": 2.5,
    "throughput_efficiency_pct": 94
  }
}
```

#### `POST /api/traffic/simulate-delay`

Injects simulated delays and returns a re-evaluated track distribution.

**Request body:**
```json
{
  "corridor_id": "WR-BDTS-BVI",
  "target_date": "2026-09-08",
  "blocked_track": "UP",
  "block_start_time": "01:00",
  "block_end_time": "04:30",
  "simulated_delays": {
    "12952": 45,
    "11013": 30
  }
}
```

### 6.2 Frontend Integration

In `CandidateWindowsView.tsx`, select the 3rd mode toggle:

```
[60 FPS Swimlanes]  [Traffic Density Wave]  [⚡ Dynamic Track & Loop Flow]
```

When `⚡ Dynamic Track & Loop Flow` is active:
- `DynamicTrackDistributionView` is mounted with the currently selected `corridorId` and `selectedDate`.
- The SVG canvas auto-renders based on `number_of_tracks` from the API.
- The Delay Simulation Widget allows operators to inject delays and watch the SVG paths update in real-time.

---

## 7. File Reference

| File | Purpose |
|------|---------|
| [`backend/app/domain/track_graph.py`](../backend/app/domain/track_graph.py) | Graph domain model: nodes, edges, pathfinding |
| [`backend/app/services/track_divergence.py`](../backend/app/services/track_divergence.py) | Dynamic routing service for any corridor |
| [`backend/app/api/track_distribution.py`](../backend/app/api/track_distribution.py) | FastAPI endpoints |
| [`backend/tests/test_track_graph.py`](../backend/tests/test_track_graph.py) | Unit tests |
| [`frontend/src/components/DynamicTrackDistributionView.tsx`](../frontend/src/components/DynamicTrackDistributionView.tsx) | SVG visualizer + delay simulation UI |
| [`frontend/src/components/CandidateWindowsView.tsx`](../frontend/src/components/CandidateWindowsView.tsx) | Host view with 3-mode toggle |
| [`frontend/src/api/client.ts`](../frontend/src/api/client.ts) | API helpers `getCorridorTrackDistribution`, `simulateTrainDelay` |

---

## 8. Non-Negotiables (from AGENTS.md)

- ✅ RL model (`RailFlowSchedulingEnv`, `MaskablePPO`, `rl_scheduler.py`, `RLDashboard.tsx`) is **completely untouched**.
- ✅ All safety/operational constraints (Rule BR-02, TSLW G&SR 15.08, CSR 686m) are **hardcoded and never relaxed automatically**.
- ✅ Synthetic data is labelled and deterministic.
- ✅ Source IDs (`corridor_id`, `train_id`, `edge_id`) are preserved in all responses.
- ✅ Human approval is still required for actual block execution — this module is **decision-support only**.
