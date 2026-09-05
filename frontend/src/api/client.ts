// API client for RailFlow backend (proxied via Vite → localhost:8000)

const BASE = '/api';

// ── Data generation ────────────────────────────────────────────────────────

export async function generateData() {
  const res = await fetch(`${BASE}/data/generate`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to generate data');
  return res.json();
}

export async function getDataStore() {
  const res = await fetch(`${BASE}/data/store`);
  return res.json();
}

// ── Maintenance tasks ──────────────────────────────────────────────────────

export async function getTasks(params?: {
  department?: string;
  severity?: string;
  safety_critical?: boolean;
  corridor_id?: string;
  scored?: boolean;
}) {
  const q = new URLSearchParams();
  if (params?.department)       q.set('department', params.department);
  if (params?.severity)         q.set('severity', params.severity);
  if (params?.safety_critical !== undefined) q.set('safety_critical', String(params.safety_critical));
  if (params?.corridor_id)      q.set('corridor_id', params.corridor_id);
  if (params?.scored)           q.set('scored', 'true');
  const res = await fetch(`${BASE}/tasks/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch tasks');
  return res.json();
}

export async function getTask(taskId: string) {
  const res = await fetch(`${BASE}/tasks/${taskId}`);
  if (!res.ok) throw new Error(`Failed to fetch task ${taskId}`);
  return res.json();
}

export async function getTaskSummary() {
  const res = await fetch(`${BASE}/tasks/summary/by-department`);
  if (!res.ok) throw new Error('Failed to fetch summary');
  return res.json();
}

export async function createTask(payload: {
  department: string;
  defect_type: string;
  corridor_id: string;
  asset_id?: string;
  severity?: string;
  safety_critical?: boolean;
  estimated_work_minutes?: number;
  operational_impact?: number;
  track_occupation_required?: boolean;
  signal_disconnection_required?: boolean;
  power_isolation_required?: boolean;
  required_crew_type?: string;
  required_crew_count?: number;
  zone?: string;
  division?: string;
  section?: string;
  line?: string;
  km_chainage?: string;
  latitude?: number | null;
  longitude?: number | null;
  location_description?: string;
}) {
  const res = await fetch(`${BASE}/tasks/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Failed to create task');
  return res.json();
}

// ── Candidate windows ──────────────────────────────────────────────────────

export async function getCandidateWindows(params: {
  corridor_id: string;
  target_date?: string;
  min_duration?: number;
}) {
  const q = new URLSearchParams();
  q.set('corridor_id', params.corridor_id);
  if (params.target_date) q.set('target_date', params.target_date);
  if (params.min_duration) q.set('min_duration', String(params.min_duration));
  const res = await fetch(`${BASE}/windows/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch candidate windows');
  return res.json();
}

// ── Recompute availability (force cache clear) ────────────────────────────

export async function recomputeAvailability(params: {
  corridor_id: string;
  target_date?: string;
  min_duration?: number;
}) {
  const q = new URLSearchParams();
  q.set('corridor_id', params.corridor_id);
  if (params.target_date) q.set('target_date', params.target_date);
  if (params.min_duration) q.set('min_duration', String(params.min_duration));
  const res = await fetch(`${BASE}/windows/recompute?${q}`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to recompute availability');
  return res.json();
}

// ── CP-SAT solver ──────────────────────────────────────────────────────────

export async function runSolver(params?: {
  planning_week_start?: string;
  max_time_seconds?: number;
}) {
  const q = new URLSearchParams();
  if (params?.planning_week_start) q.set('planning_week_start', params.planning_week_start);
  if (params?.max_time_seconds)    q.set('max_time_seconds', String(params.max_time_seconds));
  const res = await fetch(`${BASE}/solve/?${q}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Optimization run failed' }));
    throw new Error(err.detail || 'Optimization run failed');
  }
  return res.json();
}

export async function compareWithBaseline(params?: {
  planning_week_start?: string;
  max_time_seconds?: number;
}) {
  const q = new URLSearchParams();
  if (params?.planning_week_start) q.set('planning_week_start', params.planning_week_start);
  if (params?.max_time_seconds)    q.set('max_time_seconds', String(params.max_time_seconds));
  const res = await fetch(`${BASE}/solve/compare?${q}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Comparison run failed' }));
    throw new Error(err.detail || 'Comparison run failed');
  }
  return res.json();
}

// ── Trains (static movements) ──────────────────────────────────────────────

export async function getTrainMovements(params: {
  corridor_id?: string;
  service_date?: string;
}) {
  const q = new URLSearchParams();
  if (params.corridor_id)  q.set('corridor_id', params.corridor_id);
  if (params.service_date) q.set('service_date', params.service_date);
  const res = await fetch(`${BASE}/trains/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch train movements');
  return res.json();
}

// ── Trains (RailRadar live) ────────────────────────────────────────────────

export async function getTrainLiveStatus(trainNumber: string) {
  const res = await fetch(`${BASE}/trains/live/${trainNumber}`);
  if (!res.ok) throw new Error('Failed to fetch live status');
  return res.json();
}

export async function getTrainSchedule(trainNumber: string) {
  const res = await fetch(`${BASE}/trains/schedule/${trainNumber}`);
  if (!res.ok) throw new Error('Failed to fetch train schedule');
  return res.json();
}

export async function getTrainsBetween(fromCode: string, toCode: string) {
  const res = await fetch(`${BASE}/trains/between/${fromCode}/${toCode}`);
  if (!res.ok) throw new Error('Failed to fetch trains between stations');
  return res.json();
}

export async function getRailRadarStatus() {
  const res = await fetch(`${BASE}/trains/railradar/status`);
  if (!res.ok) throw new Error('Failed to fetch RailRadar status');
  return res.json();
}

// ── Corridors & geodata ────────────────────────────────────────────────────

export async function getCorridors() {
  const res = await fetch(`${BASE}/corridors/`);
  if (!res.ok) throw new Error('Failed to fetch corridors');
  return res.json();
}

export async function getCorridorsGeoJSON() {
  const res = await fetch(`${BASE}/corridors/geojson`);
  if (!res.ok) throw new Error('Failed to fetch corridors GeoJSON');
  return res.json();
}

export async function getCorridorStations() {
  const res = await fetch(`${BASE}/corridors/stations`);
  if (!res.ok) throw new Error('Failed to fetch stations');
  return res.json();
}

export async function getCorridorTrackGeoJSON(trainNumber: string) {
  const res = await fetch(`${BASE}/corridors/tracks/${trainNumber}`);
  if (!res.ok) throw new Error('Failed to fetch track GeoJSON');
  return res.json();
}

// ── ML failure risk ────────────────────────────────────────────────────────

export async function enrichFailureRisk() {
  const res = await fetch(`${BASE}/ml/enrich-all`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ force_retrain: false }),
  });
  if (!res.ok) throw new Error('Failed to enrich failure risk');
  return res.json();
}

// ── Formal block approval workflow ────────────────────────────────────────

export async function assessBlockApproval(payload: Record<string, unknown>) {
  const res = await fetch(`${BASE}/block-approvals/assess`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Impact assessment failed' }));
    throw new Error(error.detail || 'Impact assessment failed');
  }
  return res.json();
}

export async function downloadApprovalDocument(assessmentId: string, filename: string) {
  const res = await fetch(`${BASE}/block-approvals/${assessmentId}/document`, { method: 'POST' });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Document generation failed' }));
    throw new Error(error.detail || 'Document generation failed');
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a'); link.href = url; link.download = filename; link.click();
  URL.revokeObjectURL(url);
}

export async function recordApprovalDecision(assessmentId: string, payload: Record<string, string>) {
  const res = await fetch(`${BASE}/block-approvals/${assessmentId}/decision`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Could not store inspector decision');
  return res.json();
}
