// Canonical TypeScript interfaces matching backend Pydantic models

export type Department = 'ENGINEERING' | 'S_AND_T' | 'TRACTION';
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type TaskStatus = 'OPEN' | 'PLANNED' | 'APPROVED' | 'DEFERRED' | 'COMPLETED' | 'CANCELLED' | 'ESCALATED';
export type BlockType = 'TRACK' | 'SIGNAL' | 'OHE' | 'COMBINED';
export type PlannedBlockStatus = 'PROPOSED' | 'APPROVED' | 'ACTIVE' | 'COMPLETED' | 'CANCELLED';

export interface MaintenanceTask {
  task_id: string;
  source_system: string;
  source_record_id: string;
  department: Department;
  asset_id: string;
  corridor_id: string;
  defect_type: string;
  severity: Severity;
  safety_critical: boolean;
  detected_at: string;
  due_at: string | null;
  overdue_days: number;
  failure_risk: number | null;
  operational_impact: number;
  estimated_work_minutes: number;
  setup_minutes: number;
  clearance_minutes: number;
  required_block_type: BlockType;
  track_occupation_required: boolean;
  signal_disconnection_required: boolean;
  power_isolation_required: boolean;
  required_crew_type: string;
  required_crew_count: number;
  required_equipment_ids: string[];
  dependency_ids: string[];
  status: TaskStatus;
  priority_score: number | null;
  zone?: string;
  division?: string;
  section?: string;
  line?: string;
  km_chainage?: string;
  latitude?: number | null;
  longitude?: number | null;
  location_description?: string;
}

export interface PlannedBlock {
  block_id: string;
  plan_id: string;
  corridor_id: string;
  date: string;
  start_time: string;
  end_time: string;
  block_type: BlockType;
  task_ids: string[];
  department_set: string[];
  crew_ids: string[];
  equipment_ids: string[];
  isolation_requirements: string[];
  status: PlannedBlockStatus;
  objective_score: number;
  operational_cost: number;
  utilization: number;
  locked: boolean;
  explanation: {
    window_selected?: string;
    corridor?: string;
    date?: string;
    time_window?: string;
    tasks_batched?: number;
    departments?: string[];
    co_possession?: boolean;
    total_work_minutes?: number;
    window_duration_minutes?: number;
    utilization_pct?: number;
    train_conflict_cost?: number;
    affected_trains?: Array<{
      train_id: string;
      train_number: string;
      train_name: string;
      priority_class: string;
      direct_overlap_minutes: number;
      proximity_minutes: number;
      cost: number;
      tal_applicable: boolean;
      impact_type: 'REGULATED' | 'SHIFTED' | 'PROXIMITY';
    }>;
    goods_conflict_cost?: number;
    priority_scores?: Record<string, number>;
    selection_rationale?: string;
    [key: string]: any;
  };
}

export interface PlanningRun {
  run_id: string;
  plan_id: string;
  planning_horizon: string;
  data_version: string;
  started_at: string;
  completed_at: string | null;
  status: string;
  objective_value: number;
  tasks_considered: number;
  tasks_scheduled: number;
  tasks_deferred: number;
}

export interface SolverResponse {
  status: string;
  scheduler_type?: 'RL' | 'CPSAT' | 'CPSAT_FALLBACK' | string;
  objective_value: number;
  solve_time_seconds: number;
  planned_blocks: PlannedBlock[];
  tasks_scheduled: number;
  tasks_deferred: number;
  unscheduled_task_ids: string[];
  deferral_reasons?: Record<string, string>;
  validation_passed: boolean;
  validation_errors?: string[];
  planning_run?: PlanningRun;
  recovery_proposals?: RecoveryPlan[];
  explanation: {
    solver_status?: string;
    solve_time_seconds?: number;
    total_windows_evaluated?: number;
    feasible_pairs?: number;
    blocks_created?: number;
    multi_department_co_possessions?: number;
    co_possession_rate_pct?: number;
    corridors_covered?: number;
    departments_covered?: number;
    average_utilization_pct?: number;
    validation_passed?: boolean;
    message?: string;
    [key: string]: any;
  };
}

export interface ComparisonResponse {
  comparison: {
    summary: {
      headline: string;
      block_reduction_pct: number;
      train_disruption_reduction_pct: number;
      co_possession_ratio_pct: number;
      utilization_gain_pct: number;
    };
    cpsat: {
      total_blocks: number;
      tasks_scheduled: number;
      multi_department_blocks: number;
      co_possession_ratio_pct: number;
      total_train_conflict_cost: number;
      average_window_utilization_pct: number;
    };
    baseline: {
      total_blocks: number;
      tasks_scheduled: number;
      multi_department_blocks: number;
      co_possession_ratio_pct: number;
      total_train_conflict_cost: number;
      average_window_utilization_pct: number;
    };
  };
  cpsat_plan: SolverResponse;
  baseline_summary: {
    total_blocks: number;
    tasks_scheduled: number;
    total_possession_minutes: number;
    total_train_conflict_cost: number;
  };
}

export interface PriorityFactor {
  raw: number;
  weight: number;
  contribution: number;
}

export interface PriorityResult {
  priority_score: number;
  factors: {
    safety_criticality: PriorityFactor;
    asset_criticality: PriorityFactor;
    urgency: PriorityFactor;
    failure_risk: PriorityFactor;
    operational_impact: PriorityFactor;
  };
}

export interface DepartmentSummary {
  total: number;
  safety_critical: number;
  critical_overdue: number;
  by_severity: Record<Severity, number>;
}

export interface DataSummary {
  corridors: number;
  assets: number;
  tasks: number;
  crews: number;
  equipment: number;
  goods_forecasts: number;
}

export type UrgencyLevel = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

export interface CorridorSegment {
  corridor_id: string;
  from_code: string;
  from_name: string;
  to_code: string;
  to_name: string;
  zone: string;
  division: string;
  length_km: number | null;
  from_lat: number | null;
  from_lng: number | null;
  to_lat: number | null;
  to_lng: number | null;
  state: string;
  total_trains: number;
  number_of_tracks: number;
  is_bidirectional: boolean;
  task_count: number;
  critical_task_count: number;
  urgency_level: UrgencyLevel;
  /** Station sequence from the supplied Maharashtra physical-path dataset. */
  mapped_station_names?: string[];
}

export interface Station {
  code: string;
  name: string;
  lat: number;
  lng: number;
}

export interface MLEnrichResult {
  enriched_count: number;
  model_status: string;
  sample_predictions: Array<{
    task_id: string;
    failure_risk: number;
    confidence: 'HIGH' | 'MEDIUM' | 'LOW';
  }>;
}

export type RecoveryActionType =
  | 'SPLIT_MAINTENANCE'
  | 'NEXT_WINDOW'
  | 'CO_POSSESSION'
  | 'HOLD_AT_LOOP'
  | 'DELAY'
  | 'DIVERT'
  | 'CANCEL';

export type RecoveryActionStatus =
  | 'PROPOSED'
  | 'PENDING_COA_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'EXECUTED';

export interface TrafficRecoveryAction {
  proposal_id: string;
  action_type: RecoveryActionType;
  status: RecoveryActionStatus;
  task_ids: string[];
  corridor_id: string;
  train_ids?: string[];
  affected_train_details?: Array<{
    train_id: string;
    train_no?: string;
    train_name?: string;
    train_type?: string;
    priority_class?: string;
    service_date?: string;
    entry_time?: string;
    exit_time?: string;
    proposed_delay_minutes?: number;
  }>;
  split_phases?: Array<{
    phase_name: string;
    estimated_duration_minutes: number;
    required_crew_type?: string;
    required_crew_count: number;
    equipment_requirements: string[];
    isolation_requirements: string[];
    dependency_order: number;
    requires_engineering_validation: boolean;
  }>;
  split_provenance?: string;
  window_details?: {
    date?: string;
    start_time?: string;
    end_time?: string;
    duration_minutes?: number;
    conflict_cost?: number;
    affected_train_count?: number;
    is_admissible?: boolean;
  };
  proposed_delay_minutes?: number;
  impact_basis?: string;
  station_or_loop?: string;
  reason: string;
  safety_notes?: string;
  priority_score: number;
  requires_coa_approval: boolean;
  created_at?: string;
  decision?: any;
}

export interface SplitPhase {
  phase_name: string;
  estimated_duration_minutes: number;
  required_crew_type?: string;
  required_crew_count: number;
  equipment_requirements: string[];
  isolation_requirements: string[];
  dependency_order: number;
  requires_engineering_validation: boolean;
}

export interface SplitMaintenanceProposal {
  original_task_id: string;
  phases: SplitPhase[];
  provenance: string;
}

export interface RecoveryPlan {
  task_id: string;
  corridor_id: string;
  failure_reason: string;
  recommended_action?: TrafficRecoveryAction;
  alternatives: TrafficRecoveryAction[];
  next_windows: Array<{
    window_id: string;
    corridor_id: string;
    date: string;
    start_time: string;
    end_time: string;
    duration_minutes: number;
    conflict_cost: number;
    affected_train_count?: number;
    label?: string;
    [key: string]: any;
  }>;
  split_proposal?: SplitMaintenanceProposal;
  affected_trains: Array<{
    train_id?: string;
    [key: string]: any;
  }>;
  escalation_required: boolean;
  human_approval_required: boolean;
}

export interface RecoveryDecisionRequest {
  decision: 'APPROVED' | 'REJECTED' | 'RETURNED_FOR_REVIEW';
  inspector: string;
  reason: string;
}

