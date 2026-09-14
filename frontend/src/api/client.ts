// API client for RailFlow backend. Vite proxies the relative URL in dev;
// VITE_API_URL can point directly to the backend for standalone builds.
const configuredApiUrl = import.meta.env.VITE_API_URL?.replace(/\/$/, '');
const apiOrigin = configuredApiUrl ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000');
export const BASE = `${apiOrigin}/api`;

// ── Authenticated fetch wrapper ────────────────────────────────────────────
// The token only lives in this page's JavaScript memory. A full page reload
// clears it, ensuring every new visit starts at the login screen.
let sessionToken: string | null = null;

export function setAuthToken(token: string | null) {
  sessionToken = token;
}

export async function createUser(payload: {
  username: string;
  password: string;
  role: string;
  display_name: string;
  designation?: string;
}) {
  const res = await authFetch(`${BASE}/auth/users`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Could not create user.' }));
    throw new Error(error.detail || 'Could not create user.');
  }
  return res.json();
}

function authFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> ?? {}),
  };
  if (sessionToken) headers['Authorization'] = `Bearer ${sessionToken}`;
  if (init.body && !(init.headers as Record<string, string>)?.['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  return fetch(input, { ...init, headers });
}

// ── Data generation ────────────────────────────────────────────────────────

export async function generateData() {
  const res = await authFetch(`${BASE}/data/generate`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to generate data');
  return res.json();
}

export async function getDataStore() {
  const res = await authFetch(`${BASE}/data/store`);
  return res.json();
}

export async function getRailwayNetwork() {
  const res = await authFetch(`${BASE}/corridors/network`);
  if (!res.ok) throw new Error('Failed to fetch railway network topology');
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
  const res = await authFetch(`${BASE}/tasks/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch tasks');
  return res.json();
}

export async function getTask(taskId: string) {
  const res = await authFetch(`${BASE}/tasks/${taskId}`);
  if (!res.ok) throw new Error(`Failed to fetch task ${taskId}`);
  return res.json();
}

export async function getTaskSummary() {
  const res = await authFetch(`${BASE}/tasks/summary/by-department`);
  if (!res.ok) throw new Error('Failed to fetch summary');
  return res.json();
}

export async function createTask(payload: {
  // Core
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
  // Location
  zone?: string;
  division?: string;
  section?: string;
  line?: string;
  km_chainage?: string;
  latitude?: number | null;
  longitude?: number | null;
  location_description?: string;
  // Station pair
  from_station?: string;
  to_station?: string;
  // Requested block window
  requested_date?: string;
  block_start_time?: string;
  block_end_time?: string;
  // Risk assessment
  risk_likelihood?: string;
  risk_severity_level?: string;
  risk_mitigation?: string;
  risk_owner?: string;
  // Alternative arrangements
  alternative_arrangements?: string;
}) {
  const res = await authFetch(`${BASE}/tasks/`, {
    method: 'POST',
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
  const res = await authFetch(`${BASE}/windows/?${q}`);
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
  const res = await authFetch(`${BASE}/windows/recompute?${q}`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to recompute availability');
  return res.json();
}

// ── CP-SAT solver ──────────────────────────────────────────────────────────

export async function runSolver(params?: {
  planning_week_start?: string;
  max_time_seconds?: number;
  planning_days?: number;
  trigger?: string;
}) {
  const q = new URLSearchParams();
  if (params?.planning_week_start) q.set('planning_week_start', params.planning_week_start);
  if (params?.max_time_seconds)    q.set('max_time_seconds', String(params.max_time_seconds));
  if (params?.planning_days)       q.set('planning_days', String(params.planning_days));
  if (params?.trigger)             q.set('trigger', params.trigger);
  const res = await authFetch(`${BASE}/solve/?${q}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Optimization run failed' }));
    throw new Error(err.detail || 'Optimization run failed');
  }
  return res.json();
}

export async function getLatestPlan() {
  const res = await authFetch(`${BASE}/solve/latest`);
  if (!res.ok) return null;   // 404 = no plan yet, not an error
  return res.json();
}

export async function getPlanningHistory(limit = 20) {
  const res = await authFetch(`${BASE}/solve/history?limit=${limit}`);
  if (!res.ok) throw new Error('Failed to fetch planning history');
  return res.json();
}

export async function compareWithBaseline(params?: {
  planning_week_start?: string;
  max_time_seconds?: number;
}) {
  const q = new URLSearchParams();
  if (params?.planning_week_start) q.set('planning_week_start', params.planning_week_start);
  if (params?.max_time_seconds)    q.set('max_time_seconds', String(params.max_time_seconds));
  const res = await authFetch(`${BASE}/solve/compare?${q}`, { method: 'POST' });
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
  const res = await authFetch(`${BASE}/trains/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch train movements');
  return res.json();
}

// ── Trains (RailRadar live) ────────────────────────────────────────────────

export async function getTrainLiveStatus(trainNumber: string) {
  const res = await authFetch(`${BASE}/trains/live/${trainNumber}`);
  if (!res.ok) throw new Error('Failed to fetch live status');
  return res.json();
}

export async function getTrainSchedule(trainNumber: string) {
  const res = await authFetch(`${BASE}/trains/schedule/${trainNumber}`);
  if (!res.ok) throw new Error('Failed to fetch train schedule');
  return res.json();
}

export async function getTrainsBetween(fromCode: string, toCode: string) {
  const res = await authFetch(`${BASE}/trains/between/${fromCode}/${toCode}`);
  if (!res.ok) throw new Error('Failed to fetch trains between stations');
  return res.json();
}

export async function getRailRadarStatus() {
  const res = await authFetch(`${BASE}/trains/railradar/status`);
  if (!res.ok) throw new Error('Failed to fetch RailRadar status');
  return res.json();
}

export async function getLiveDelays() {
  const res = await authFetch(`${BASE}/trains/live/delays`);
  if (!res.ok) throw new Error('Failed to fetch delays');
  return res.json();
}

// ── Corridors & geodata ────────────────────────────────────────────────────

export interface CorridorMeta {
  corridor_id: string;
  from_name: string;
  to_name: string;
  from_code: string;
  to_code: string;
  zone: string;
  division: string;
  number_of_tracks: number;
  length_km: number | null;
  is_bidirectional: boolean;
  total_trains: number;
}

export async function getCorridors(): Promise<{ count: number; database_count?: number | null; catalogue_source?: string; corridors: CorridorMeta[] }> {
  const res = await authFetch(`${BASE}/corridors/`);
  if (!res.ok) throw new Error('Failed to fetch corridors');
  return res.json();
}

export async function getCorridorsGeoJSON() {
  const res = await authFetch(`${BASE}/corridors/geojson`);
  if (!res.ok) throw new Error('Failed to fetch corridors GeoJSON');
  return res.json();
}

export async function getCorridorStations() {
  const res = await authFetch(`${BASE}/corridors/stations`);
  if (!res.ok) throw new Error('Failed to fetch stations');
  return res.json();
}

export async function getCorridorTrackGeoJSON(trainNumber: string) {
  const res = await authFetch(`${BASE}/corridors/tracks/${trainNumber}`);
  if (!res.ok) throw new Error('Failed to fetch track GeoJSON');
  return res.json();
}

// ── ML failure risk ────────────────────────────────────────────────────────

// ── Planned blocks registry (approve / reject / lock) ─────────────────────

export async function listPlannedBlocks(params?: {
  status?: string;
  corridor_id?: string;
  locked?: boolean;
}) {
  const q = new URLSearchParams();
  if (params?.status)      q.set('status', params.status);
  if (params?.corridor_id) q.set('corridor_id', params.corridor_id);
  if (params?.locked !== undefined) q.set('locked', String(params.locked));
  const res = await authFetch(`${BASE}/blocks/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch planned blocks');
  return res.json();
}

export async function approveBlock(blockId: string, inspector: string, conditions?: string) {
  const res = await authFetch(`${BASE}/blocks/${blockId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ inspector, conditions: conditions || '' }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Approval failed' }));
    throw new Error(err.detail || 'Approval failed');
  }
  return res.json();
}

export async function rejectBlock(blockId: string, inspector: string, reason: string) {
  const res = await authFetch(`${BASE}/blocks/${blockId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ inspector, reason }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Rejection failed' }));
    throw new Error(err.detail || 'Rejection failed');
  }
  return res.json();
}

// ── Audit trail ────────────────────────────────────────────────────────────

export async function getAuditLogs(params?: {
  action?: string;
  actor?: string;
  limit?: number;
}) {
  const q = new URLSearchParams();
  if (params?.action) q.set('action', params.action);
  if (params?.actor)  q.set('actor', params.actor);
  if (params?.limit)  q.set('limit', String(params.limit));
  const res = await authFetch(`${BASE}/audit/?${q}`);
  if (!res.ok) throw new Error('Failed to fetch audit logs');
  return res.json();
}

export async function getBlockAuditHistory(blockId: string) {
  const res = await authFetch(`${BASE}/audit/block/${blockId}`);
  if (!res.ok) throw new Error('Failed to fetch block audit history');
  return res.json();
}

export async function getAuditStats() {
  const res = await authFetch(`${BASE}/audit/stats`);
  if (!res.ok) throw new Error('Failed to fetch audit stats');
  return res.json();
}

export async function enrichFailureRisk() {
  const res = await authFetch(`${BASE}/ml/enrich-all`, {
    method: 'POST',
    body: JSON.stringify({ force_retrain: false }),
  });
  if (!res.ok) throw new Error('Failed to enrich failure risk');
  return res.json();
}

// ── Formal block approval workflow ────────────────────────────────────────

// A browser can dispatch multiple click events before React disables a button.
// Keep this client-level guard so one approved block can produce one download
// at a time regardless of which screen initiated it.
const activeApprovalDocumentDownloads = new Set<string>();

export async function assessBlockApproval(payload: Record<string, unknown>) {
  const res = await authFetch(`${BASE}/block-approvals/assess`, {
    method: 'POST', body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Impact assessment failed' }));
    throw new Error(error.detail || 'Impact assessment failed');
  }
  return res.json();
}

export async function downloadApprovalDocument(assessmentId: string, filename: string) {
  const res = await authFetch(`${BASE}/block-approvals/${assessmentId}/document`, { method: 'POST' });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Document generation failed' }));
    throw new Error(error.detail || 'Document generation failed');
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a'); link.href = url; link.download = filename; link.click();
  URL.revokeObjectURL(url);
}

export async function downloadBlockApprovalDocument(blockId: string) {
  if (activeApprovalDocumentDownloads.has(blockId)) return;
  activeApprovalDocumentDownloads.add(blockId);
  try {
    const res = await authFetch(`${BASE}/blocks/${blockId}/approval-document`, { method: 'POST' });
    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: 'Document generation failed' }));
      throw new Error(error.detail || 'Document generation failed');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a'); link.href = url; link.download = `${blockId}_approval.docx`; link.click();
    URL.revokeObjectURL(url);
  } finally {
    activeApprovalDocumentDownloads.delete(blockId);
  }
}

/** Download the same approval document content as PDF (via ReportLab backend). */
export async function downloadBlockApprovalPdf(blockId: string) {
  if (activeApprovalDocumentDownloads.has(blockId)) return;
  activeApprovalDocumentDownloads.add(blockId);
  try {
    const res = await authFetch(`${BASE}/blocks/${blockId}/approval-document-pdf`, { method: 'POST' });
    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: 'PDF generation failed' }));
      throw new Error(error.detail || 'PDF generation failed');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a'); link.href = url; link.download = `${blockId}_approval.pdf`; link.click();
    URL.revokeObjectURL(url);
  } finally {
    activeApprovalDocumentDownloads.delete(blockId);
  }
}

export async function recordApprovalDecision(assessmentId: string, payload: Record<string, string>) {
  const res = await authFetch(`${BASE}/block-approvals/${assessmentId}/decision`, {
    method: 'POST', body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Could not store inspector decision');
  return res.json();
}

/**
 * Record per-department concurrence on a COMBINED block.
 * Returns updated dept_concurrences map and new block status.
 */
export async function deptConcur(
  blockId: string,
  department: string,
  officerName: string,
  conditions?: string,
) {
  const res = await authFetch(`${BASE}/blocks/${blockId}/concur`, {
    method: 'POST',
    body: JSON.stringify({ department, officer_name: officerName, conditions: conditions ?? '' }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Concurrence failed' }));
    throw new Error(err.detail || 'Concurrence failed');
  }
  return res.json();
}


export async function downloadScheduleDocument(runId?: string) {
  const url = runId ? `${BASE}/solve/schedule-document?run_id=${encodeURIComponent(runId)}` : `${BASE}/solve/schedule-document`;
  const res = await authFetch(url);
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Master schedule download failed' }));
    throw new Error(error.detail || 'Master schedule download failed');
  }
  const blob = await res.blob();
  const blobUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = `IR_Joint_Block_Sanction_Programme.docx`;
  link.click();
  URL.revokeObjectURL(blobUrl);
}


// ── RL Scheduler API ────────────────────────────────────────────────────────

export async function runRLSolver(params?: {
  planning_week_start?: string;
  planning_days?: number;
  max_tasks?: number;
  max_windows?: number;
  fallback_to_cpsat?: boolean;
}) {
  const q = new URLSearchParams();
  if (params?.planning_week_start) q.set('planning_week_start', params.planning_week_start);
  if (params?.planning_days)       q.set('planning_days', String(params.planning_days));
  if (params?.max_tasks)           q.set('max_tasks', String(params.max_tasks));
  if (params?.max_windows)         q.set('max_windows', String(params.max_windows));
  if (params?.fallback_to_cpsat !== undefined) q.set('fallback_to_cpsat', String(params.fallback_to_cpsat));
  const res = await authFetch(`${BASE}/solve/rl?${q}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'RL solver failed' }));
    throw new Error(err.detail || 'RL solver failed');
  }
  return res.json();
}

export async function compareRLvsCPSAT(params?: {
  planning_week_start?: string;
  planning_days?: number;
}) {
  const q = new URLSearchParams();
  if (params?.planning_week_start) q.set('planning_week_start', params.planning_week_start);
  if (params?.planning_days)       q.set('planning_days', String(params.planning_days));
  const res = await authFetch(`${BASE}/solve/compare-rl?${q}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: '3-way comparison failed' }));
    throw new Error(err.detail || '3-way comparison failed');
  }
  return res.json();
}

export async function getSolverStatus() {
  const res = await authFetch(`${BASE}/solve/status`);
  if (!res.ok) throw new Error('Failed to fetch solver status');
  return res.json();
}

export async function listRLModels() {
  const res = await authFetch(`${BASE}/solve/rl/models`);
  if (!res.ok) throw new Error('Failed to list RL models');
  return res.json();
}

export async function activateRLModel(modelId: string) {
  const res = await authFetch(`${BASE}/solve/rl/models/${encodeURIComponent(modelId)}/activate`, {
    method: 'POST',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to activate model' }));
    throw new Error(err.detail || 'Failed to activate model');
  }
  return res.json();
}

export async function triggerRLTraining(params?: {
  stage?: 'bc' | 'rl' | 'both';
  num_scenarios?: number;
  bc_epochs?: number;
  ppo_timesteps?: number;
}) {
  const q = new URLSearchParams();
  if (params?.stage)          q.set('stage', params.stage);
  if (params?.num_scenarios)  q.set('num_scenarios', String(params.num_scenarios));
  if (params?.bc_epochs)      q.set('bc_epochs', String(params.bc_epochs));
  if (params?.ppo_timesteps)  q.set('ppo_timesteps', String(params.ppo_timesteps));
  const res = await authFetch(`${BASE}/solve/rl/train?${q}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Training failed' }));
    throw new Error(err.detail || 'Training failed');
  }
  return res.json();
}


// ── Track Distribution & Divergence API ────────────────────────────────────

export async function getCorridorTrackDistribution(
  corridorId: string,
  targetDate?: string,
  opts?: {
    blocked_track?: string;
    block_start?: string;
    block_end?: string;
    block_from_station?: string;
    block_to_station?: string;
  }
) {
  const q = new URLSearchParams();
  if (targetDate)          q.set('target_date', targetDate);
  if (opts?.blocked_track) q.set('blocked_track', opts.blocked_track);
  if (opts?.block_start)   q.set('block_start', opts.block_start);
  if (opts?.block_end)     q.set('block_end', opts.block_end);
  if (opts?.block_from_station) q.set('block_from_station', opts.block_from_station);
  if (opts?.block_to_station) q.set('block_to_station', opts.block_to_station);
  const res = await authFetch(
    `${BASE}/traffic/corridors/${encodeURIComponent(corridorId)}/track-distribution?${q}`
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Track distribution fetch failed' }));
    throw new Error(err.detail || 'Track distribution fetch failed');
  }
  return res.json();
}

export async function simulateTrainDelay(payload: {
  corridor_id: string;
  target_date?: string;
  blocked_track?: string;
  block_start_time?: string;
  block_end_time?: string;
  block_from_station?: string;
  block_to_station?: string;
  simulated_delays: Record<string, number>;
}) {
  const res = await authFetch(`${BASE}/traffic/simulate-delay`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Delay simulation failed' }));
    throw new Error(err.detail || 'Delay simulation failed');
  }
  return res.json();
}

// ── Traffic Recovery Workflow ──────────────────────────────────────────────

export async function getRecoveryProposals(params?: {
  task_id?: string;
  status?: string;
}) {
  const q = new URLSearchParams();
  if (params?.task_id) q.set('task_id', params.task_id);
  if (params?.status)  q.set('status', params.status);
  const res = await authFetch(`${BASE}/recovery/proposals?${q}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to fetch recovery proposals' }));
    throw new Error(err.detail || 'Failed to fetch recovery proposals');
  }
  return res.json();
}

export async function submitRecoveryDecision(
  proposalId: string,
  payload: {
    decision: 'APPROVED' | 'REJECTED' | 'RETURNED_FOR_REVIEW';
    inspector: string;
    reason: string;
  }
) {
  const res = await authFetch(`${BASE}/recovery/${encodeURIComponent(proposalId)}/decision`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to submit recovery decision' }));
    throw new Error(err.detail || 'Failed to submit recovery decision');
  }
  return res.json();
}

