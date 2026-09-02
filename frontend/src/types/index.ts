// Canonical TypeScript interfaces matching backend Pydantic models

export type Department = 'ENGINEERING' | 'S_AND_T' | 'TRACTION';
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type TaskStatus = 'OPEN' | 'PLANNED' | 'APPROVED' | 'DEFERRED' | 'COMPLETED' | 'CANCELLED' | 'ESCALATED';
export type BlockType = 'TRACK' | 'SIGNAL' | 'OHE' | 'COMBINED';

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
