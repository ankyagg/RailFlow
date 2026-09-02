// API client for RailFlow backend (proxied via Vite)

const BASE = '/api';

export async function generateData() {
  const res = await fetch(`${BASE}/data/generate`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to generate data');
  return res.json();
}

export async function getDataStore() {
  const res = await fetch(`${BASE}/data/store`);
  return res.json();
}

export async function getTasks(params?: {
  department?: string;
  severity?: string;
  safety_critical?: boolean;
  corridor_id?: string;
  scored?: boolean;
}) {
  const query = new URLSearchParams();
  if (params?.department) query.set('department', params.department);
  if (params?.severity) query.set('severity', params.severity);
  if (params?.safety_critical !== undefined) query.set('safety_critical', String(params.safety_critical));
  if (params?.corridor_id) query.set('corridor_id', params.corridor_id);
  if (params?.scored) query.set('scored', 'true');

  const res = await fetch(`${BASE}/tasks/?${query.toString()}`);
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

export async function getCandidateWindows(params: {
  corridor_id: string;
  target_date?: string;
  min_duration?: number;
}) {
  const query = new URLSearchParams();
  query.set('corridor_id', params.corridor_id);
  if (params.target_date) query.set('target_date', params.target_date);
  if (params.min_duration) query.set('min_duration', String(params.min_duration));

  const res = await fetch(`${BASE}/windows/?${query.toString()}`);
  if (!res.ok) throw new Error('Failed to fetch candidate windows');
  return res.json();
}


