import React, { useState, useEffect, useRef, useMemo, useCallback, lazy, Suspense } from 'react';
import { createPortal } from 'react-dom';
import { getCandidateWindows, getCorridors, getTrainMovements, recomputeAvailability, listPlannedBlocks, getRecoveryProposals, submitRecoveryDecision, getTask } from '../api/client';
import type { CorridorSegment, PlannedBlock, RecoveryPlan, TrafficRecoveryAction } from '../types';
import { useAuth } from '../contexts/AuthContext';
import {
  Clock,
  CheckCircle2,
  AlertTriangle,
  Layers,
  Sparkles,
  Train as TrainIcon,
  Package,
  ArrowUpRight,
  ArrowDownRight,
  LayoutGrid,
  SlidersHorizontal,
  Eye,
  Activity,
  Zap,
  Network,
  Loader2,
  Info,
} from 'lucide-react';
import DynamicTrackDistributionView from './DynamicTrackDistributionView';

interface WindowItem {
  window_id: string;
  corridor_id: string;
  date: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  train_conflict_cost: number;
  goods_conflict_cost: number;
  existing_block_conflict: boolean;
  candidate_status: string;
}

interface TrainMovementItem {
  movement_id: string;
  train_id: string;
  train_no?: string;
  train_name?: string;
  train_type?: string;
  priority_class?: string;
  priority_weight?: number;
  corridor_id: string;
  service_date: string;
  direction: string;
  entry_time: string;
  exit_time: string;
  source: string;
}

interface EnrichedTrainMovement extends TrainMovementItem {
  startMin: number; // minutes from midnight (0..1440)
  endMin: number;   // minutes from midnight (0..1440)
}

interface GoodsForecastItem {
  forecast_id: string;
  corridor_id: string;
  service_date: string;
  window_start: string;
  window_end: string;
  expected_goods_trains: number;
  confidence: number;
}

const TIME_SLOTS = [
  { id: 'ALL', label: 'All 24 Hours', start: 0, end: 24 },
  { id: 'NIGHT', label: '00:00–06:00 (Night Slot)', start: 0, end: 6 },
  { id: 'MORNING', label: '06:00–12:00 (Morning)', start: 6, end: 12 },
  { id: 'AFTERNOON', label: '12:00–18:00 (Afternoon)', start: 12, end: 18 },
  { id: 'EVENING', label: '18:00–24:00 (Evening)', start: 18, end: 24 },
];

function formatCorridorLabel(corridor: CorridorSegment) {
  const distance = corridor.length_km === null ? '' : ` · ${corridor.length_km} km`;
  return `${corridor.from_name} – ${corridor.to_name}${distance} · ${corridor.zone || 'Indian Railways'} [${corridor.corridor_id}]`;
}

// Fast non-allocating string parsing for ISO datetime string "YYYY-MM-DDTHH:MM:SS" -> minutes from midnight
function parseMinutesFromIso(isoStr: string): number {
  if (!isoStr) return 0;
  const tIdx = isoStr.indexOf('T');
  if (tIdx !== -1) {
    const timePart = isoStr.substring(tIdx + 1);
    const parts = timePart.split(':');
    const h = parseInt(parts[0], 10) || 0;
    const m = parseInt(parts[1], 10) || 0;
    return h * 60 + m;
  }
  const d = new Date(isoStr);
  return d.getHours() * 60 + d.getMinutes();
}

function formatMinutes(mins: number): string {
  const h = Math.floor((mins % 1440) / 60);
  const m = Math.floor(mins % 60);
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

function localIsoDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function addDays(date: Date, days: number): Date {
  const result = new Date(date);
  result.setDate(result.getDate() + days);
  return result;
}

function COARecoveryDetailModal({ proposal, onClose }: { proposal: TrafficRecoveryAction; onClose: () => void }) {
  const [taskRecords, setTaskRecords] = useState<any[]>([]);

  useEffect(() => {
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = 'unset'; };
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all((proposal.task_ids || []).map(taskId => getTask(taskId).then(result => result.task).catch(() => null)))
      .then(records => { if (active) setTaskRecords(records.filter(Boolean)); });
    return () => { active = false; };
  }, [proposal.task_ids]);

  const windowDetails = proposal.window_details;
  const task = taskRecords[0];
  const departments = Array.from(new Set(taskRecords.map(record => record.department).filter(Boolean)));
  const totalWorkMinutes = taskRecords.reduce((total, record) => total + Number(record.estimated_work_minutes || 0), 0);
  const totalWindowMinutes = Number(windowDetails?.duration_minutes || 0);
  const utilization = totalWindowMinutes ? Math.round((totalWorkMinutes / totalWindowMinutes) * 1000) / 10 : null;
  return createPortal(
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/70 p-4" onClick={onClose}>
      <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl border border-cyan-500/30 bg-slate-950 p-5 text-slate-200 shadow-2xl" onClick={event => event.stopPropagation()}>
        <div className="flex items-center justify-between gap-3 mb-4">
          <div>
            <div className="flex items-center gap-2 text-cyan-300">
              <Info className="w-4 h-4" />
              <h3 className="text-sm font-bold">Recovery Option Details</h3>
            </div>
            <div className="mt-1 text-[10px] font-mono text-slate-500">{proposal.proposal_id}</div>
          </div>
          <button onClick={onClose} className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-400 hover:text-white">Close</button>
        </div>

        <div className="rounded-xl border border-cyan-500/20 bg-cyan-950/30 p-3 text-xs leading-relaxed text-cyan-100">{proposal.reason}</div>

        <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-2">
          {[
            ['Corridor', proposal.corridor_id],
            ['Action', proposal.action_type.replace(/_/g, ' ')],
            ['Status', proposal.status.replace(/_/g, ' ')],
            ['Task IDs', proposal.task_ids.join(', ') || 'Unavailable'],
            ['Maintenance window', windowDetails ? `${windowDetails.date || '—'} · ${windowDetails.start_time || '—'} – ${windowDetails.end_time || '—'}` : 'Not specified'],
            ['Duration', windowDetails?.duration_minutes ? `${windowDetails.duration_minutes} min` : '—'],
            ['Conflict cost', windowDetails?.conflict_cost !== undefined ? String(windowDetails.conflict_cost) : '—'],
            ['Hold location', proposal.station_or_loop || '—'],
          ].map(([label, value]) => (
            <div key={label} className="rounded-lg border border-slate-800 bg-slate-900/80 p-2.5">
              <div className="text-[9px] font-mono uppercase tracking-wider text-slate-500">{label}</div>
              <div className="mt-0.5 break-words text-xs font-semibold text-white">{value}</div>
            </div>
          ))}
        </div>

        {task && (
          <>
            {(task.location_description || task.line || task.km_chainage) && (
              <div className="mt-4 rounded-xl border border-slate-700 bg-slate-900/80 p-3">
                <div className="text-[9px] font-mono uppercase tracking-widest text-cyan-300">Railway location identification</div>
                <div className="mt-1 text-xs font-semibold text-white">{task.line || 'Line unavailable'}{task.km_chainage ? ` @ KM ${task.km_chainage}` : ''}</div>
                {task.location_description && <div className="mt-1 text-[11px] font-mono text-slate-400">{task.location_description}</div>}
              </div>
            )}
            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-2">
              {[
                ['Departments', departments.join(', ').replace('S_AND_T', 'S&T') || task.department || '—'],
                ['Work time', `${totalWorkMinutes || task.estimated_work_minutes || '—'} min`],
                ['Utilization', utilization === null ? '—' : `${utilization}%`],
                ['Train cost', windowDetails?.conflict_cost !== undefined ? String(windowDetails.conflict_cost) : '—'],
                ['Work scope', task.defect_type || '—'],
                ['Priority score', task.priority_score === null || task.priority_score === undefined ? '—' : String(task.priority_score)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                  <div className="text-[9px] font-mono uppercase tracking-wider text-slate-500">{label}</div>
                  <div className="mt-0.5 break-words text-xs font-semibold text-white">{value}</div>
                </div>
              ))}
            </div>
            <div className="mt-4 rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-[11px] text-slate-300">
              <span className="font-semibold text-cyan-300">Task controls: </span>
              {[
                task.track_occupation_required && 'Track occupation',
                task.signal_disconnection_required && 'Signal disconnection',
                task.power_isolation_required && 'Power isolation',
              ].filter(Boolean).join(' · ') || 'No additional isolation controls recorded.'}
            </div>
          </>
        )}

        {proposal.impact_basis && <div className="mt-4 rounded-xl border border-amber-500/20 bg-amber-950/20 p-3 text-[11px] text-amber-100"><span className="font-semibold text-amber-300">Impact calculation: </span>{proposal.impact_basis}</div>}
        {proposal.affected_train_details?.length ? (
          <div className="mt-4 rounded-xl border border-slate-700 bg-slate-900/80 p-3">
            <div className="flex items-center justify-between text-[9px] font-mono uppercase tracking-wider text-cyan-300"><span>Affected / assessed services</span><span>{proposal.affected_train_details.length}</span></div>
            <div className="mt-2 space-y-1.5">
              {proposal.affected_train_details.map((train, index) => (
                <div key={`${proposal.proposal_id}-${train.train_id}-${index}`} className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-2">
                  <div className="min-w-0"><div className="truncate text-[11px] font-semibold text-white">{train.train_no || train.train_id} · {train.train_name || 'Unknown service'}</div><div className="text-[9px] text-slate-500">{train.train_type || 'Unknown'} · {train.priority_class || 'MEDIUM'} · {train.service_date || 'Date unavailable'}</div></div>
                  <span className="shrink-0 text-[10px] font-mono text-amber-300">{proposal.action_type === 'CANCEL' ? 'CANCEL' : `${train.proposed_delay_minutes ?? proposal.proposed_delay_minutes ?? 0}m delay`}</span>
                </div>
              ))}
            </div>
          </div>
        ) : null}
        {proposal.split_phases?.length ? (
          <div className="mt-4 rounded-xl border border-cyan-500/20 bg-cyan-950/20 p-3"><div className="text-[9px] font-mono uppercase tracking-wider text-cyan-300">Execution phases</div><div className="mt-2 space-y-2">{proposal.split_phases.map(phase => <div key={phase.dependency_order} className="border-l-2 border-cyan-400/50 pl-2 text-[10px]"><div className="font-semibold text-white">{phase.phase_name}</div><div className="text-slate-400">{phase.estimated_duration_minutes} min · {phase.required_crew_count} × {phase.required_crew_type || 'crew'}</div><div className="text-slate-400">Isolation: {phase.isolation_requirements.join(', ') || 'To be confirmed'}</div>{phase.requires_engineering_validation && <div className="font-semibold text-amber-300">Engineering validation required</div>}</div>)}</div></div>
        ) : null}
        {proposal.safety_notes && <div className="mt-4 rounded-xl border border-rose-500/20 bg-rose-950/20 p-3 text-[11px] text-rose-200"><span className="font-semibold text-rose-300">Safety directive: </span>{proposal.safety_notes}</div>}
      </div>
    </div>,
    document.body
  );
}

export function COARecoveryInbox() {
  const { user } = useAuth();
  const [plans, setPlans] = useState<RecoveryPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [decision, setDecision] = useState<{ proposal: TrafficRecoveryAction; value: 'APPROVED' | 'REJECTED' | 'RETURNED_FOR_REVIEW' } | null>(null);
  const [inspector, setInspector] = useState('');
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [detailProposal, setDetailProposal] = useState<TrafficRecoveryAction | null>(null);

  const loadProposals = useCallback(async () => {
    if (user?.role !== 'COA_TRAFFIC') return;
    setLoading(true);
    setLoadError(null);
    try {
      const response = await getRecoveryProposals();
      setPlans(response.proposals ?? []);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Unable to load recovery proposals.');
    } finally {
      setLoading(false);
    }
  }, [user?.role]);

  useEffect(() => { loadProposals(); }, [loadProposals]);

  if (user?.role !== 'COA_TRAFFIC') return null;

  const proposals = plans.flatMap(plan => [plan.recommended_action, ...plan.alternatives].filter(
    (action): action is TrafficRecoveryAction => action != null && action.status !== 'APPROVED'
  ));

  const openDecision = (proposal: TrafficRecoveryAction, value: 'APPROVED' | 'REJECTED' | 'RETURNED_FOR_REVIEW') => {
    setDecision({ proposal, value });
    setInspector(user.display_name || user.username);
    setReason('');
    setFeedback(null);
  };

  const submitDecision = async () => {
    if (!decision || !inspector.trim() || !reason.trim()) {
      setFeedback('Controller name and operational justification are required.');
      return;
    }
    setSubmitting(true);
    try {
      const result = await submitRecoveryDecision(decision.proposal.proposal_id, {
        decision: decision.value,
        inspector: inspector.trim(),
        reason: reason.trim(),
      });
      setFeedback(result.replan ? 'Decision recorded. Protected re-planning was triggered.' : 'Decision recorded successfully.');
      setDecision(null);
      await loadProposals();
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : 'Unable to submit decision.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <div className="glass-panel rounded-2xl border border-emerald-200 bg-white p-5 space-y-4 text-slate-800">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-emerald-800">
              <CheckCircle2 className="w-4 h-4" />
              <h3 className="text-sm font-bold uppercase tracking-wider">COA Recovery Approval Queue</h3>
            </div>
            <p className="text-xs text-slate-600 mt-1">Review train delay, diversion, hold, cancellation, and maintenance recovery proposals. No action is executed without your decision.</p>
          </div>
          <button onClick={loadProposals} disabled={loading} className="px-3 py-1.5 rounded-lg text-xs font-semibold text-emerald-800 border border-emerald-300 hover:bg-emerald-50 disabled:opacity-50">
            {loading ? 'Loading…' : 'Refresh Queue'}
          </button>
        </div>
        {feedback && !decision && !loadError && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{feedback}</div>}
        {loading && !loadError ? (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-slate-600 flex items-center gap-2">
            <span className="w-3.5 h-3.5 rounded-full border-2 border-emerald-300 border-t-emerald-700 animate-spin" />
            Loading pending recovery proposals...
          </div>
        ) : loadError ? (
          <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-xs text-rose-800">
            <div className="font-semibold">Unable to load COA recovery proposals</div>
            <div className="mt-1">{loadError}</div>
            <button onClick={loadProposals} className="mt-3 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-[11px] font-semibold text-rose-800 hover:bg-rose-100">Retry</button>
          </div>
        ) : proposals.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">No pending recovery proposals for COA review.</div>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {proposals.map(proposal => {
              const impactVerified = proposal.action_type === 'SPLIT_MAINTENANCE'
                ? Boolean(proposal.split_phases?.length)
                : proposal.action_type === 'DELAY'
                  ? Boolean(proposal.affected_train_details?.length && proposal.impact_basis)
                : !['CANCEL', 'DELAY'].includes(proposal.action_type)
                  || Boolean(proposal.affected_train_details?.length);
              return (
              <div key={proposal.proposal_id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="rounded bg-emerald-50 px-2 py-1 text-[10px] font-mono font-bold text-emerald-800 border border-emerald-200">{proposal.action_type.replace(/_/g, ' ')}</span>
                  <div className="flex items-center gap-2"><span className="text-[10px] font-mono text-slate-500">{proposal.proposal_id}</span><button type="button" onClick={() => setDetailProposal(proposal)} className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-cyan-300 bg-cyan-50 text-cyan-700 hover:bg-cyan-100" title="View recovery details" aria-label="View recovery details"><Info className="w-3.5 h-3.5" /></button></div>
                </div>
                <div className="text-xs text-slate-800 leading-relaxed">{proposal.reason}</div>
                <div className="mt-2 text-[11px] text-slate-600">Corridor: <span className="text-slate-800">{proposal.corridor_id}</span>{proposal.train_ids?.length ? ` · Trains: ${proposal.train_ids.join(', ')}` : ''}</div>
                {proposal.impact_basis && (
                  <div className="mt-2 text-[10px] text-slate-600"><span className="font-semibold text-slate-800">Impact calculation:</span> {proposal.impact_basis}</div>
                )}
                {proposal.action_type === 'DELAY' && !proposal.impact_basis && (
                  <div className="mt-3 rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-2 text-[10px] text-rose-800">Delay amount is not backed by a current timetable-window calculation. Recalculate before approval.</div>
                )}
                {proposal.affected_train_details?.length ? (
                  <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-2.5">
                    <div className="flex items-center justify-between gap-2 text-[10px] font-mono uppercase tracking-wider text-amber-800">
                      <span>Decision impact</span>
                      <span>{proposal.affected_train_details.length} service{proposal.affected_train_details.length === 1 ? '' : 's'}</span>
                    </div>
                    <div className="mt-2 space-y-1.5">
                      {proposal.affected_train_details.map((train) => (
                        <div key={`${proposal.proposal_id}-${train.train_id}`} className="flex items-start justify-between gap-2 text-[10px]">
                          <div className="min-w-0">
                            <div className="truncate font-semibold text-slate-800">{train.train_no || train.train_id} · {train.train_name || 'Unknown service'}</div>
                            <div className="text-slate-600">{train.train_type || 'Unknown'} · {train.priority_class || 'MEDIUM'} priority · {train.service_date || 'Date unavailable'}</div>
                          </div>
                          <span className="shrink-0 font-mono font-semibold text-amber-800">{proposal.action_type === 'CANCEL' ? 'CANCEL' : `${train.proposed_delay_minutes ?? proposal.proposed_delay_minutes ?? 0}m delay`}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : ['CANCEL', 'DELAY'].includes(proposal.action_type) ? (
                  <div className="mt-3 rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-2 text-[10px] text-rose-800">Impact manifest unavailable. Do not approve until affected services are verified.</div>
                ) : null}
                {proposal.action_type === 'NEXT_WINDOW' && proposal.window_details && (
                  <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-[10px] text-slate-700">
                    <div className="flex items-center justify-between gap-2 font-mono uppercase tracking-wider text-emerald-800">
                      <span>Window assessment</span>
                      <span>{proposal.window_details.is_admissible === false ? 'Review required' : 'Admissible'}</span>
                    </div>
                    <div className="mt-1.5 grid grid-cols-2 gap-1 text-slate-600">
                      <span>Date: <strong className="text-slate-800">{proposal.window_details.date || 'Unavailable'}</strong></span>
                      <span>Duration: <strong className="text-slate-800">{proposal.window_details.duration_minutes ?? '—'} min</strong></span>
                      <span>Conflict cost: <strong className="text-slate-800">{proposal.window_details.conflict_cost ?? '—'}</strong></span>
                      <span>Services affected: <strong className="text-slate-800">{proposal.window_details.affected_train_count ?? 0}</strong></span>
                    </div>
                  </div>
                )}
                {proposal.action_type === 'SPLIT_MAINTENANCE' && proposal.split_phases?.length ? (
                  <div className="mt-3 rounded-lg border border-cyan-200 bg-cyan-50 p-2.5">
                    <div className="flex items-center justify-between gap-2 text-[10px] font-mono uppercase tracking-wider text-cyan-800">
                      <span>Execution plan</span>
                      <span>{proposal.split_phases.length} phases</span>
                    </div>
                    <div className="mt-2 space-y-2">
                      {proposal.split_phases.map((phase) => (
                        <div key={`${proposal.proposal_id}-${phase.dependency_order}`} className="border-l-2 border-cyan-500/40 pl-2 text-[10px]">
                          <div className="font-semibold text-slate-800">{phase.phase_name}</div>
                          <div className="text-slate-600">{phase.estimated_duration_minutes} min · {phase.required_crew_count} × {phase.required_crew_type || 'crew'}</div>
                          <div className="text-slate-600">Isolation: {phase.isolation_requirements.join(', ') || 'To be confirmed'}</div>
                          <div className="text-slate-600">Equipment: {phase.equipment_requirements.join(', ') || 'None specified'}</div>
                          {phase.requires_engineering_validation && <div className="font-semibold text-amber-700">Engineering validation required before phase release</div>}
                        </div>
                      ))}
                    </div>
                    {proposal.split_provenance && <div className="mt-2 text-[10px] italic text-slate-600">{proposal.split_provenance}</div>}
                  </div>
                ) : proposal.action_type === 'SPLIT_MAINTENANCE' ? (
                  <div className="mt-3 rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-2 text-[10px] text-rose-800">Execution plan unavailable. Do not approve until phase scope, resources, and isolation controls are verified.</div>
                ) : null}
                <div className="mt-3 flex flex-wrap gap-2">
                  <button onClick={() => openDecision(proposal, 'APPROVED')} disabled={!impactVerified} title={!impactVerified ? 'Verify the impact or execution plan before approval' : undefined} className="rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-[11px] font-semibold text-emerald-800 disabled:cursor-not-allowed disabled:opacity-40">Approve</button>
                  <button onClick={() => openDecision(proposal, 'REJECTED')} className="rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-1.5 text-[11px] font-semibold text-rose-800">Reject</button>
                  <button onClick={() => openDecision(proposal, 'RETURNED_FOR_REVIEW')} className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-[11px] font-semibold text-amber-800">Return for review</button>
                </div>
              </div>
              );
            })}
          </div>
        )}
      </div>

      {decision && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/70 p-4" onClick={() => setDecision(null)}>
          <div className="glass-panel w-full max-w-md rounded-2xl border border-emerald-500/30 p-5" onClick={event => event.stopPropagation()}>
            <h3 className="text-sm font-bold text-white">COA Decision: {decision.value.replace(/_/g, ' ')}</h3>
            <p className="mt-2 text-xs text-slate-300">{decision.proposal.reason}</p>
            <input value={inspector} onChange={event => setInspector(event.target.value)} placeholder="Authorizing controller" className="mt-4 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white outline-none focus:border-emerald-500" />
            <textarea value={reason} onChange={event => setReason(event.target.value)} placeholder="Operational justification / conditions" rows={3} className="mt-3 w-full resize-none rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white outline-none focus:border-emerald-500" />
            {feedback && <div className="mt-3 text-xs text-rose-300">{feedback}</div>}
            <div className="mt-4 flex gap-2">
              <button onClick={() => setDecision(null)} className="flex-1 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300">Cancel</button>
              <button onClick={submitDecision} disabled={submitting} className="flex-1 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">{submitting ? 'Submitting…' : 'Record COA Decision'}</button>
            </div>
          </div>
        </div>, document.body
      )}
      {detailProposal && <COARecoveryDetailModal proposal={detailProposal} onClose={() => setDetailProposal(null)} />}
    </>
  );
}

// ── Ultra-Fast Canvas Timeline Swimlane ──────────────────────────────────────────
interface TrafficCanvasSwimlaneProps {
  movements: EnrichedTrainMovement[];
  direction: 'UP' | 'DOWN';
  slotStartHour: number;
  slotEndHour: number;
  height?: number;
  onHover: (info: { movement: EnrichedTrainMovement; x: number; y: number } | null) => void;
}

function TrafficCanvasSwimlane({
  movements,
  direction,
  slotStartHour,
  slotEndHour,
  height = 40,
  onHover,
}: TrafficCanvasSwimlaneProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [containerWidth, setContainerWidth] = useState(1000);

  // Measure container responsive width with ResizeObserver
  useEffect(() => {
    if (!containerRef.current) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          setContainerWidth(Math.round(entry.contentRect.width));
        }
      }
    });
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, []);

  const slotStartMin = slotStartHour * 60;
  const slotEndMin = slotEndHour * 60;
  const slotTotalMin = Math.max(1, slotEndMin - slotStartMin);

  // Paint the canvas with GPU-accelerated draw calls
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = containerWidth * dpr;
    canvas.height = height * dpr;
    ctx.scale(dpr, dpr);

    ctx.clearRect(0, 0, containerWidth, height);

    // Subtle background track lane
    ctx.fillStyle = direction === 'UP' ? 'rgba(30, 27, 75, 0.4)' : 'rgba(15, 23, 42, 0.4)';
    ctx.fillRect(0, 0, containerWidth, height);

    if (movements.length === 0) {
      ctx.fillStyle = 'rgba(148, 163, 184, 0.4)';
      ctx.font = '10px monospace';
      ctx.fillText('No scheduled services in window', 12, height / 2 + 3);
      return;
    }

    const isUp = direction === 'UP';

    // Batch draw trains
    for (let i = 0; i < movements.length; i++) {
      const m = movements[i];
      if (m.endMin < slotStartMin || m.startMin > slotEndMin) continue;

      const leftPct = (m.startMin - slotStartMin) / slotTotalMin;
      const rightPct = (m.endMin - slotStartMin) / slotTotalMin;

      const x = Math.max(0, leftPct * containerWidth);
      const w = Math.max(2, (rightPct - leftPct) * containerWidth);
      const y = 3;
      const h = height - 6;

      const isPremium = m.priority_class === 'HIGHEST';

      // Colors tailored to direction and priority
      if (isPremium) {
        ctx.fillStyle = 'rgba(225, 29, 72, 0.85)'; // Rose-600
        ctx.strokeStyle = '#fda4af';
      } else if (isUp) {
        ctx.fillStyle = 'rgba(139, 92, 246, 0.80)'; // Violet-500
        ctx.strokeStyle = '#c4b5fd';
      } else {
        ctx.fillStyle = 'rgba(59, 130, 246, 0.80)'; // Blue-500
        ctx.strokeStyle = '#93c5fd';
      }

      // Draw rounded rectangle
      ctx.lineWidth = 1;
      if (ctx.roundRect) {
        ctx.beginPath();
        ctx.roundRect(x, y, w, h, 3);
        ctx.fill();
        ctx.stroke();
      } else {
        ctx.fillRect(x, y, w, h);
        ctx.strokeRect(x, y, w, h);
      }

      // If bar is wide enough (e.g. zoomed-in slot), draw train number text
      if (w >= 36) {
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 9px monospace';
        const label = m.train_no ? `#${m.train_no}` : 'Train';
        ctx.save();
        ctx.beginPath();
        ctx.rect(x + 2, y, w - 4, h);
        ctx.clip();
        ctx.fillText(label, x + 4, y + h / 2 + 3);
        ctx.restore();
      }
    }
  }, [movements, direction, slotStartMin, slotEndMin, slotTotalMin, containerWidth, height]);

  // Handle mouse move to find train under cursor
  const handleMouseMove = useCallback(
    (e: React.MouseEvent<HTMLCanvasElement>) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      const mouseRatio = mouseX / rect.width;
      const cursorMin = slotStartMin + mouseRatio * slotTotalMin;

      // Find overlapping movement(s) under cursor
      let matched: EnrichedTrainMovement | null = null;
      for (let i = movements.length - 1; i >= 0; i--) {
        const m = movements[i];
        if (cursorMin >= m.startMin - 2 && cursorMin <= m.endMin + 2) {
          matched = m;
          break;
        }
      }

      if (matched) {
        onHover({ movement: matched, x: e.clientX, y: e.clientY });
      } else {
        onHover(null);
      }
    },
    [movements, slotStartMin, slotTotalMin, onHover]
  );

  return (
    <div ref={containerRef} className="relative w-full rounded-xl overflow-hidden border border-white/10 shadow-inner">
      <canvas
        ref={canvasRef}
        style={{ width: `${containerWidth}px`, height: `${height}px` }}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => onHover(null)}
        className="block cursor-crosshair"
      />
    </div>
  );
}

// ── Main View Component ──────────────────────────────────────────────────────────
export default function CandidateWindowsView() {
  const [corridors, setCorridors] = useState<CorridorSegment[]>([]);
  const [databaseCorridorCount, setDatabaseCorridorCount] = useState<number | null>(null);
  const [selectedCorridor, setSelectedCorridor] = useState('');
  const [corridorQuery, setCorridorQuery] = useState('');
  const [isCorridorMenuOpen, setIsCorridorMenuOpen] = useState(false);
  const [corridorMenuRect, setCorridorMenuRect] = useState<{ left: number; top: number; width: number } | null>(null);
  const corridorInputRef = useRef<HTMLInputElement>(null);
  const [selectedDate, setSelectedDate] = useState(() => localIsoDate(new Date()));
  const [minDuration, setMinDuration] = useState(30);
  const [viewMode, setViewMode] = useState<'SWIMLANES' | 'HEATMAP' | 'TRACK_FLOW'>('SWIMLANES');
  const [timeFilter, setTimeFilter] = useState('ALL');

  const [windows, setWindows] = useState<WindowItem[]>([]);
  const [plannedBlocks, setPlannedBlocks] = useState<PlannedBlock[]>([]);
  const [movements, setMovements] = useState<EnrichedTrainMovement[]>([]);
  const [goodsForecasts, setGoodsForecasts] = useState<GoodsForecastItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadingWindows, setLoadingWindows] = useState(false);
  const [totalCount, setTotalCount] = useState(0);

  // Floating HUD Tooltip State
  const [hoveredTrain, setHoveredTrain] = useState<{
    movement: EnrichedTrainMovement;
    x: number;
    y: number;
  } | null>(null);

  // Initial load of corridors
  useEffect(() => {
    getCorridors()
      .then((response) => {
        const loadedCorridors = (response.corridors || []) as CorridorSegment[];
        setCorridors(loadedCorridors);
        setDatabaseCorridorCount(typeof response.database_count === 'number' ? response.database_count : null);
        if (loadedCorridors.length > 0) {
          setSelectedCorridor(loadedCorridors[0].corridor_id);
          setCorridorQuery(formatCorridorLabel(loadedCorridors[0]));
        }
      })
      .catch((error) => console.error('Failed to load Maharashtra corridors:', error));
  }, []);

  // 1. Fetch Movements ONLY when corridor or date changes (avoids re-fetching 1,456 movements on slider change)
  useEffect(() => {
    if (!selectedCorridor) return;
    setLoading(true);

    getTrainMovements({
      corridor_id: selectedCorridor,
      service_date: selectedDate,
    })
      .then((movRes) => {
        const rawMovs = (movRes.movements || []) as TrainMovementItem[];
        // Pre-compute minute timestamps once upon ingestion
        const enriched: EnrichedTrainMovement[] = rawMovs.map((m) => ({
          ...m,
          startMin: parseMinutesFromIso(m.entry_time),
          endMin: parseMinutesFromIso(m.exit_time),
        }));
        setMovements(enriched);
      })
      .catch((err) => console.error('Failed to fetch train movements:', err))
      .finally(() => setLoading(false));
  }, [selectedCorridor, selectedDate]);

  // 2. Debounced Fetch for Candidate Windows when duration slider or corridor changes
  useEffect(() => {
    if (!selectedCorridor) return;
    setLoadingWindows(true);

    const debounceTimer = setTimeout(() => {
      Promise.all([
        getCandidateWindows({
          corridor_id: selectedCorridor,
          target_date: selectedDate,
          min_duration: minDuration,
        }),
        listPlannedBlocks({ status: 'APPROVED', corridor_id: selectedCorridor })
      ])
        .then(([winRes, blocksRes]) => {
          setWindows(winRes.windows || []);
          setTotalCount(winRes.count || 0);
          setGoodsForecasts(winRes.goods_forecasts || []);
          
          if (blocksRes && blocksRes.blocks) {
            setPlannedBlocks(blocksRes.blocks.filter((b: PlannedBlock) => b.date === selectedDate));
          }
        })
        .catch((err) => console.error('Failed to fetch candidate windows/blocks:', err))
        .finally(() => setLoadingWindows(false));
    }, 250); // 250ms smooth debounce

    return () => clearTimeout(debounceTimer);
  }, [selectedCorridor, selectedDate, minDuration]);

  // Re-compute availability explicitly
  const handleRecompute = async () => {
    if (!selectedCorridor) return;
    setLoading(true);
    setLoadingWindows(true);
    try {
      const res = await recomputeAvailability({
        corridor_id: selectedCorridor,
        target_date: selectedDate,
        min_duration: minDuration,
      });
      setWindows(res.windows || []);
      setTotalCount(res.count || 0);
      setGoodsForecasts(res.goods_forecasts || []);
      
      const blocksRes = await listPlannedBlocks({ status: 'APPROVED', corridor_id: selectedCorridor });
      if (blocksRes && blocksRes.blocks) {
        setPlannedBlocks(blocksRes.blocks.filter((b: PlannedBlock) => b.date === selectedDate));
      }

      if (res.movements) {
        const enriched: EnrichedTrainMovement[] = (res.movements as TrainMovementItem[]).map((m) => ({
          ...m,
          startMin: parseMinutesFromIso(m.entry_time),
          endMin: parseMinutesFromIso(m.exit_time),
        }));
        setMovements(enriched);
      }
    } catch (e) {
      console.error('Failed to recompute availability:', e);
    }
    setLoading(false);
    setLoadingWindows(false);
  };

  const handleCorridorSearch = (value: string) => {
    setCorridorQuery(value);
    const matchingCorridor = corridors.find(
      (corridor) => value === formatCorridorLabel(corridor) || value === corridor.corridor_id
    );
    if (matchingCorridor) setSelectedCorridor(matchingCorridor.corridor_id);
  };

  const matchingCorridors = useMemo(() => {
    const query = corridorQuery.trim().toLowerCase();
    if (!query) return corridors;
    return corridors.filter((corridor) =>
      [corridor.corridor_id, corridor.from_name, corridor.to_name, corridor.zone, corridor.division]
        .concat(corridor.mapped_station_names || [])
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query))
    );
  }, [corridors, corridorQuery]);

  const chooseCorridor = (corridor: CorridorSegment) => {
    setSelectedCorridor(corridor.corridor_id);
    setCorridorQuery(formatCorridorLabel(corridor));
    setIsCorridorMenuOpen(false);
  };

  const chooseAlternateRouteShowcase = (corridorId: string) => {
    const corridor = corridors.find((item) => item.corridor_id === corridorId);
    if (!corridor) return;
    chooseCorridor(corridor);
    setViewMode('TRACK_FLOW');
  };

  const openCorridorMenu = () => {
    const rect = corridorInputRef.current?.getBoundingClientRect();
    if (rect) setCorridorMenuRect({ left: rect.left, top: rect.bottom + 4, width: rect.width });
    setIsCorridorMenuOpen(true);
  };

  useEffect(() => {
    if (!isCorridorMenuOpen) return;
    const updatePosition = () => openCorridorMenu();
    window.addEventListener('resize', updatePosition);
    window.addEventListener('scroll', updatePosition, true);
    return () => { window.removeEventListener('resize', updatePosition); window.removeEventListener('scroll', updatePosition, true); };
  }, [isCorridorMenuOpen]);

  const totalMinutes = windows.reduce((sum, w) => sum + w.duration_minutes, 0);
  const totalHours = (totalMinutes / 60).toFixed(1);
  const maxDuration = windows.length > 0 ? Math.max(...windows.map((w) => w.duration_minutes)) : 0;

  const corridorSearchOverlay = isCorridorMenuOpen && corridorMenuRect && corridors.length > 0
    ? createPortal(
      <div style={{ position: 'fixed', left: corridorMenuRect.left, top: corridorMenuRect.top, width: corridorMenuRect.width, zIndex: 2147483647 }} className="max-h-72 overflow-y-auto rounded-lg border border-slate-700 bg-slate-950 shadow-2xl">
        <div className="sticky top-0 px-3 py-2 bg-slate-900 border-b border-slate-800 text-[10px] font-mono text-emerald-300">
          {matchingCorridors.length} of {corridors.length} Maharashtra corridors
        </div>
        {matchingCorridors.map((corridor) => (
          <button key={corridor.corridor_id} type="button" onMouseDown={(event) => event.preventDefault()} onClick={() => chooseCorridor(corridor)}
            className={`w-full text-left px-3 py-2.5 border-b border-slate-800/80 hover:bg-emerald-500/10 transition-colors ${selectedCorridor === corridor.corridor_id ? 'bg-emerald-500/10' : ''}`}>
            <div className="flex items-center justify-between gap-2"><span className="text-xs text-white font-semibold truncate">{corridor.from_name} → {corridor.to_name}</span><span className="text-[10px] font-mono text-emerald-300 shrink-0">{corridor.corridor_id}</span></div>
            <div className="mt-0.5 text-[10px] text-slate-500 font-mono">{corridor.length_km ?? '—'} km · {corridor.number_of_tracks || 1} track(s) · {corridor.division || corridor.zone || 'Maharashtra'}</div>
          </button>
        ))}
        {matchingCorridors.length === 0 && <div className="px-3 py-5 text-center text-xs text-slate-500 space-y-2"><p>No corridor matches this search.</p><button type="button" onClick={() => setCorridorQuery('')} className="text-emerald-300 hover:text-emerald-200">Clear search and show all {corridors.length}</button></div>}
      </div>, document.body)
    : null;

  const formatTime = (isoStr: string) => {
    return formatMinutes(parseMinutesFromIso(isoStr));
  };

  const selectedSlot = TIME_SLOTS.find((s) => s.id === timeFilter) || TIME_SLOTS[0];
  const slotStartHour = selectedSlot.start;
  const slotEndHour = selectedSlot.end;

  // Memoized filter for UP and DOWN movements
  const { upMovements, downMovements } = useMemo(() => {
    const slotStartMin = slotStartHour * 60;
    const slotEndMin = slotEndHour * 60;

    const isVisibleInSlot = (m: EnrichedTrainMovement) => {
      return m.endMin >= slotStartMin && m.startMin <= slotEndMin;
    };

    return {
      upMovements: movements.filter((m) => m.direction === 'UP' && isVisibleInSlot(m)),
      downMovements: movements.filter((m) => m.direction === 'DOWN' && isVisibleInSlot(m)),
    };
  }, [movements, slotStartHour, slotEndHour]);

  // Traffic density buckets (trains per hour across 24h) for the Heatmap mode
  const hourlyDensity = useMemo(() => {
    const buckets = new Array(24).fill(0);
    for (let i = 0; i < movements.length; i++) {
      const m = movements[i];
      const startH = Math.floor((m.startMin % 1440) / 60);
      const endH = Math.floor((m.endMin % 1440) / 60);
      for (let h = startH; h <= endH; h++) {
        if (h >= 0 && h < 24) buckets[h]++;
      }
    }
    const maxDensity = Math.max(1, ...buckets);
    return buckets.map((count, hour) => ({
      hour,
      count,
      intensityPct: Math.round((count / maxDensity) * 100),
    }));
  }, [movements]);

  // Helper for timeline positioning in 0..100%
  const getPositionPercent = useCallback(
    (isoStr: string, sHour: number, eHour: number) => {
      const mins = parseMinutesFromIso(isoStr);
      const startMins = sHour * 60;
      const totalMins = (eHour - sHour) * 60;
      const pct = ((mins - startMins) / totalMins) * 100;
      return Math.max(0, Math.min(100, pct));
    },
    []
  );

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className={`glass-panel p-6 rounded-2xl border border-white/10 relative ${isCorridorMenuOpen ? 'z-[100] overflow-visible' : 'overflow-hidden'}`}>
        <div className="absolute -right-10 -bottom-10 w-60 h-60 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />

        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <h2 className="text-xl font-bold text-white tracking-tight flex items-center gap-2">
                Corridor Availability & Candidate Windows Engine
              </h2>
            </div>
            <p className="text-xs text-slate-400">
              Computes operational maintenance possession windows by subtracting scheduled train movements, safety headway buffers, and freight forecast slots from 24h timeline.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span className="px-3 py-1.5 rounded-xl bg-purple-500/10 border border-purple-500/30 text-xs font-mono font-bold text-purple-300 flex items-center gap-1.5">
              <TrainIcon className="w-3.5 h-3.5 text-purple-400" />
              {movements.length} COA Trains Active
            </span>
            <button
              onClick={handleRecompute}
              disabled={loading || loadingWindows}
              className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs font-semibold text-white hover:bg-slate-800 transition-all flex items-center gap-2 disabled:opacity-50"
            >
              <Sparkles className={`w-3.5 h-3.5 text-emerald-400 ${loading || loadingWindows ? 'animate-spin' : ''}`} />
              Re-compute Availability
            </button>
          </div>
        </div>
      </div>

      {/* Control Bar: Filters & Options */}
      <div className="glass-panel p-4 rounded-xl border border-white/5 grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Corridor Selection */}
        <div>
          <label className="block text-[11px] font-medium text-slate-400 mb-1.5 uppercase tracking-wider font-mono">
            Select Indian Railways Corridor
          </label>
          <div className="relative z-[110]">
            <input
              ref={corridorInputRef}
              type="search"
              value={corridorQuery}
              onFocus={openCorridorMenu}
              onChange={(e) => { setCorridorQuery(e.target.value); openCorridorMenu(); }}
              placeholder={corridors.length ? 'Search by corridor ID, station, zone or division…' : 'Loading corridors…'}
              disabled={!corridors.length}
              className="w-full bg-slate-900/90 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white font-medium focus:border-emerald-500 focus:outline-none"
            />
          </div>
          <p className="mt-1 text-[10px] text-slate-500">
            {corridors.length ? `${corridors.length} CSV corridors${databaseCorridorCount !== null ? ` · DB: ${databaseCorridorCount}` : ''} · Maharashtra COA catalogue` : 'Loading COA reference dataset…'}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {[
              ['WR-BVI-VR', 'Borivali → Virar'],
              ['WR-CCG-BVI', 'Churchgate → Borivali'],
              ['CR-PNVL-ROHA', 'Panvel → Roha'],
            ].map(([corridorId, label]) => corridors.some((corridor) => corridor.corridor_id === corridorId) && (
              <button
                key={corridorId}
                type="button"
                onClick={() => chooseAlternateRouteShowcase(corridorId)}
                className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-[10px] font-mono text-emerald-300 hover:bg-emerald-500/20"
                title="Open this corridor in Track Flow and inspect the blocked-section diversion"
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Target Date Selection */}
        <div>
          <label className="block text-[11px] font-medium text-slate-400 mb-1.5 uppercase tracking-wider font-mono">
            Planning Service Date
          </label>
          <select
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="w-full bg-slate-900/90 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white font-medium focus:border-emerald-500 focus:outline-none"
          >
            {[...Array(14)].map((_, i) => {
              const d = addDays(new Date(), i);
              const iso = localIsoDate(d);
              return (
                <option key={iso} value={iso}>
                  {iso} ({d.toLocaleDateString('en-US', { weekday: 'short' })})
                </option>
              );
            })}
          </select>
        </div>

        {/* Min Duration Slider with Instant Local State & Debounced API */}
        <div>
          <div className="flex justify-between items-center mb-1.5">
            <label className="text-[11px] font-medium text-slate-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
              Min Window Threshold
              {loadingWindows && <Sparkles className="w-2.5 h-2.5 text-emerald-400 animate-spin" />}
            </label>
            <span className="text-xs font-mono font-bold text-emerald-400">{minDuration} min</span>
          </div>
          <input
            type="range"
            min="15"
            max="180"
            step="15"
            value={minDuration}
            onChange={(e) => setMinDuration(Number(e.target.value))}
            className="w-full accent-emerald-400 cursor-pointer"
          />
        </div>
      </div>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="glass-panel p-4 rounded-xl border border-white/5">
          <div className="text-[11px] text-slate-400 font-mono">CANDIDATE POSSESSIONS</div>
          <div className="text-2xl font-black font-mono text-emerald-400 mt-1">{totalCount}</div>
          <div className="text-[10px] text-slate-500 mt-1">Feasible maintenance blocks (≥ {minDuration}m)</div>
        </div>

        <div className="glass-panel p-4 rounded-xl border border-white/5">
          <div className="text-[11px] text-slate-400 font-mono">TOTAL CORRIDOR UPTIME</div>
          <div className="text-2xl font-black font-mono text-cyan-400 mt-1">{totalHours} hrs</div>
          <div className="text-[10px] text-slate-500 mt-1">Aggregated free possession time</div>
        </div>

        <div className="glass-panel p-4 rounded-xl border border-white/5">
          <div className="text-[11px] text-slate-400 font-mono">LONGEST CONTINUOUS POSSESSION</div>
          <div className="text-2xl font-black font-mono text-indigo-400 mt-1">{maxDuration} min</div>
          <div className="text-[10px] text-slate-500 mt-1">Ideal for major re-railing / OHE work</div>
        </div>

        <div className="glass-panel p-4 rounded-xl border border-white/5">
          <div className="text-[11px] text-slate-400 font-mono">ACTIVE COA TRAIN SERVICES</div>
          <div className="text-2xl font-black font-mono text-purple-400 mt-1">{movements.length}</div>
          <div className="text-[10px] text-slate-500 mt-1">Scheduled IR train movements on date</div>
        </div>
      </div>

      {/* De-congested Timeline Section Header & View Toggles */}
      <div className="glass-panel p-6 rounded-2xl border border-white/5 space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-white/5">
          <div>
            <h3 className="text-sm font-bold text-white uppercase tracking-wider font-mono flex items-center gap-2">
              <Clock className="w-4 h-4 text-emerald-400" />
              Corridor Possession & Traffic Timeline ({selectedDate})
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              High-speed GPU canvas timeline separating maintenance possession blocks, directional traffic, and freight occupancy.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* View Mode Toggle */}
            <div className="bg-slate-900 p-1 rounded-xl border border-slate-800 flex items-center text-xs">
              <button
                onClick={() => setViewMode('SWIMLANES')}
                className={`px-3 py-1.5 rounded-lg font-mono font-bold transition-all flex items-center gap-1.5 ${
                  viewMode === 'SWIMLANES'
                    ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
                Possession Timeline
              </button>
              <button
                onClick={() => setViewMode('HEATMAP')}
                className={`px-3 py-1.5 rounded-lg font-mono font-bold transition-all flex items-center gap-1.5 ${
                  viewMode === 'HEATMAP'
                    ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <Eye className="w-3.5 h-3.5" />
                Train Traffic
              </button>
              <button
                onClick={() => setViewMode('TRACK_FLOW')}
                className={`px-3 py-1.5 rounded-lg font-mono font-bold transition-all flex items-center gap-1.5 ${
                  viewMode === 'TRACK_FLOW'
                    ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <Network className="w-3.5 h-3.5" />
                Track Allocation
              </button>
            </div>
          </div>
        </div>

        {/* Time Window Filter Chips */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-mono text-slate-400 flex items-center gap-1 mr-1">
            <SlidersHorizontal className="w-3 h-3 text-cyan-400" />
            TIME WINDOW:
          </span>
          {TIME_SLOTS.map((slot) => (
            <button
              key={slot.id}
              onClick={() => setTimeFilter(slot.id)}
              className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-all ${
                timeFilter === slot.id
                  ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/40 shadow-sm'
                  : 'bg-slate-900/80 text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              {slot.label}
            </button>
          ))}
        </div>

        {/* --- DE-CONGESTED SWIMLANES VIEW (CANVAS ACCELERATED) --- */}
        {viewMode === 'SWIMLANES' ? (
          <div className="space-y-5 pt-2">
            
            {/* Swimlane 0.5: Planned Blocks (APPROVED OVERLAY) */}
            {plannedBlocks.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs font-mono font-bold text-rose-400 px-1">
                  <span className="flex items-center gap-1.5">
                    <Zap className="w-4 h-4 text-rose-400" />
                    APPROVED BLOCKS ({plannedBlocks.length} PLANNED POSSESSIONS)
                  </span>
                  <span className="text-[10px] text-rose-400/80">LOCKED MAINTENANCE BLOCKS</span>
                </div>
                <div className="relative h-12 bg-slate-950/90 rounded-xl border border-rose-500/20 p-1 flex items-center overflow-hidden">
                  {plannedBlocks.map((b) => {
                    const leftPct = getPositionPercent(b.start_time, slotStartHour, slotEndHour);
                    const endPct = getPositionPercent(b.end_time, slotStartHour, slotEndHour);
                    const widthPct = Math.max(1, endPct - leftPct);

                    if (leftPct < 0 || leftPct > 100) return null;

                    return (
                      <div
                        key={b.block_id}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        className="absolute top-1 bottom-1 bg-gradient-to-r from-rose-500/90 via-pink-500/90 to-rose-500/90 border border-rose-300 rounded-lg flex items-center justify-center text-[10px] font-mono font-black text-white shadow-md shadow-rose-500/40 cursor-pointer hover:brightness-125 z-10"
                        title={`APPROVED BLOCK ${b.block_id}\nInterval: ${formatTime(b.start_time)} - ${formatTime(b.end_time)}\nTasks: ${b.task_ids?.length || 0}`}
                      >
                        <span className="truncate px-1.5">
                          {b.block_id} ({formatTime(b.start_time)}–{formatTime(b.end_time)})
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Swimlane 1: Candidate Possession Windows (EMERALD) */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-mono font-bold text-emerald-400 px-1">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  CANDIDATE POSSESSION WINDOWS ({windows.length} FEASIBLE BLOCKS ≥ {minDuration}M)
                </span>
                <span className="text-[10px] text-emerald-400/80">CLEAR MAINTENANCE TIME SLOTS</span>
              </div>
              <div className="relative h-12 bg-slate-950/90 rounded-xl border border-emerald-500/20 p-1 flex items-center overflow-hidden">
                {windows.length === 0 ? (
                  <div className="w-full text-center text-slate-500 text-xs font-mono">
                    No conflict-free candidate windows ≥ {minDuration}m in selected horizon
                  </div>
                ) : (
                  windows.map((w) => {
                    const leftPct = getPositionPercent(w.start_time, slotStartHour, slotEndHour);
                    const endPct = getPositionPercent(w.end_time, slotStartHour, slotEndHour);
                    const widthPct = Math.max(1, endPct - leftPct);

                    if (leftPct < 0 || leftPct > 100) return null;

                    return (
                      <div
                        key={w.window_id}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        className="absolute top-1 bottom-1 bg-gradient-to-r from-emerald-500/90 via-teal-400/90 to-emerald-500/90 border border-emerald-300 rounded-lg flex items-center justify-center text-[10px] font-mono font-black text-slate-950 shadow-md shadow-emerald-500/40 cursor-pointer hover:brightness-125 z-10"
                        title={`POSSESSION WINDOW ${w.window_id}\nInterval: ${formatTime(w.start_time)} - ${formatTime(w.end_time)}\nDuration: ${w.duration_minutes} min\nConflict Score: ${w.train_conflict_cost}`}
                      >
                        <span className="truncate px-1.5">
                          {formatTime(w.start_time)}–{formatTime(w.end_time)} ({w.duration_minutes}m)
                        </span>
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            {/* Swimlane 2: UP Line COA Passenger Trains (CANVAS) */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-mono font-bold text-purple-400 px-1">
                <span className="flex items-center gap-1.5">
                  <ArrowUpRight className="w-4 h-4 text-purple-400" />
                  UP LINE TRAIN TRAFFIC ({upMovements.length} SERVICES IN WINDOW)
                </span>
                <span className="text-[10px] text-slate-400 font-mono">
                  NORTHBOUND / INBOUND • HOVER CANVAS TO INSPECT TRAIN
                </span>
              </div>
              <TrafficCanvasSwimlane
                movements={upMovements}
                direction="UP"
                slotStartHour={slotStartHour}
                slotEndHour={slotEndHour}
                height={38}
                onHover={setHoveredTrain}
              />
            </div>

            {/* Swimlane 3: DOWN Line COA Passenger Trains (CANVAS) */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-mono font-bold text-indigo-400 px-1">
                <span className="flex items-center gap-1.5">
                  <ArrowDownRight className="w-4 h-4 text-indigo-400" />
                  DOWN LINE TRAIN TRAFFIC ({downMovements.length} SERVICES IN WINDOW)
                </span>
                <span className="text-[10px] text-slate-400 font-mono">
                  SOUTHBOUND / OUTBOUND • HOVER CANVAS TO INSPECT TRAIN
                </span>
              </div>
              <TrafficCanvasSwimlane
                movements={downMovements}
                direction="DOWN"
                slotStartHour={slotStartHour}
                slotEndHour={slotEndHour}
                height={38}
                onHover={setHoveredTrain}
              />
            </div>

            {/* Swimlane 4: Freight & Goods Train Forecasts */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-mono font-bold text-amber-400 px-1">
                <span className="flex items-center gap-1.5">
                  <Package className="w-4 h-4 text-amber-400" />
                  FREIGHT & GOODS TRAIN SLOTS ({goodsForecasts.length} OCCUPANCY WINDOWS)
                </span>
                <span className="text-[10px] text-amber-400/80 font-normal">HEAVY GOODS CORRIDOR OCCUPANCY</span>
              </div>
              <div className="relative h-10 bg-slate-950/80 rounded-xl border border-amber-500/20 p-1 flex items-center overflow-hidden">
                {goodsForecasts.length === 0 ? (
                  <div className="w-full text-center text-slate-600 text-xs font-mono">
                    No scheduled heavy goods train slots on this section
                  </div>
                ) : (
                  goodsForecasts.map((g) => {
                    const leftPct = getPositionPercent(g.window_start, slotStartHour, slotEndHour);
                    const endPct = getPositionPercent(g.window_end, slotStartHour, slotEndHour);
                    const widthPct = Math.max(1, endPct - leftPct);

                    if (leftPct < 0 || leftPct > 100) return null;

                    return (
                      <div
                        key={g.forecast_id}
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        className="absolute top-1 bottom-1 border border-amber-400/90 bg-gradient-to-r from-amber-600/90 via-yellow-600/90 to-amber-600/90 rounded-lg flex items-center justify-center text-[9px] font-mono font-bold text-amber-950 shadow-md cursor-pointer hover:brightness-125 z-10"
                        title={`[FREIGHT SLOT] Goods Train Occupancy Window\nInterval: ${formatTime(g.window_start)} - ${formatTime(g.window_end)}\nExpected Goods Trains: ${g.expected_goods_trains}`}
                      >
                        <span className="truncate px-1.5 uppercase font-bold tracking-tight">
                          Freight ({formatTime(g.window_start)}–{formatTime(g.window_end)})
                        </span>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        ) : viewMode === 'HEATMAP' ? (
          /* --- CLEAN AGGREGATE TRAFFIC DENSITY WAVE --- */
          <div className="space-y-4 pt-2">
            <div className="text-xs font-mono font-bold text-slate-300 flex items-center justify-between">
              <span className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-purple-400" />
                HOURLY TRAFFIC FREQUENCY HISTOGRAM (24H DISTRIBUTION)
              </span>
              <span className="text-emerald-400 font-mono">GREEN OVERLAY = FREE POSSESSION SLOTS</span>
            </div>

            {/* Hourly Density Bars */}
            <div className="relative h-28 bg-slate-950 rounded-xl overflow-hidden border border-slate-800 p-3 flex flex-col justify-end">
              <div className="flex items-end justify-between h-full gap-1">
                {hourlyDensity.map(({ hour, count, intensityPct }) => {
                  return (
                    <div key={hour} className="flex-1 flex flex-col items-center justify-end h-full group relative">
                      <div
                        style={{ height: `${Math.max(4, intensityPct)}%` }}
                        className={`w-full rounded-t transition-all ${
                          count > 25
                            ? 'bg-rose-500/80 group-hover:bg-rose-400'
                            : count > 10
                            ? 'bg-purple-600/80 group-hover:bg-purple-500'
                            : 'bg-indigo-600/50 group-hover:bg-indigo-400'
                        }`}
                        title={`${String(hour).padStart(2, '0')}:00 – ${count} trains`}
                      />
                      <span className="text-[8px] font-mono text-slate-500 mt-1">{String(hour).padStart(2, '0')}</span>
                    </div>
                  );
                })}
              </div>

              {/* Free Possessions Overlay */}
              {windows.map((w) => {
                const leftPct = getPositionPercent(w.start_time, 0, 24);
                const endPct = getPositionPercent(w.end_time, 0, 24);
                const widthPct = Math.max(1, endPct - leftPct);

                if (leftPct < 0 || leftPct > 100) return null;

                return (
                  <div
                    key={w.window_id}
                    style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                    className="absolute top-2 bottom-6 bg-emerald-500/30 border border-emerald-400/90 rounded-lg flex items-center justify-center text-[10px] font-mono font-black text-emerald-200 backdrop-blur-sm pointer-events-none z-10"
                  >
                    <span className="truncate px-1 text-center bg-slate-950/80 rounded px-1.5 py-0.5 border border-emerald-500/40">
                      POSSESSION: {formatTime(w.start_time)}–{formatTime(w.end_time)} ({w.duration_minutes}m)
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        ) : null}

        {/* --- DYNAMIC TRACK & LOOP FLOW VIEW --- */}
        {viewMode === 'TRACK_FLOW' && selectedCorridor && (
          <div className="pt-2">
            <DynamicTrackDistributionView
              corridorId={selectedCorridor}
              selectedDate={selectedDate}
              plannedBlocks={plannedBlocks}
            />
          </div>
        )}
        {viewMode === 'TRACK_FLOW' && !selectedCorridor && (
          <div className="flex flex-col items-center justify-center py-16 gap-3 text-slate-400">
            <Network className="w-10 h-10 opacity-30 text-cyan-400" />
            <p className="text-sm font-mono">Select a corridor in the control bar above to load the Track Topology.</p>
          </div>
        )}

        {/* Timeline hour markers */}
        <div className="flex justify-between text-[10px] font-mono text-slate-500 px-1 pt-1 border-t border-white/5">
          <span>{String(slotStartHour).padStart(2, '0')}:00</span>
          <span>{String(slotStartHour + Math.round((slotEndHour - slotStartHour) * 0.25)).padStart(2, '0')}:00</span>
          <span>{String(slotStartHour + Math.round((slotEndHour - slotStartHour) * 0.50)).padStart(2, '0')}:00</span>
          <span>{String(slotStartHour + Math.round((slotEndHour - slotStartHour) * 0.75)).padStart(2, '0')}:00</span>
          <span>{String(slotEndHour).padStart(2, '0')}:00</span>
        </div>
      </div>

      {/* Floating HUD Scrubber Tooltip */}
      {hoveredTrain && (
        <div
          style={{
            position: 'fixed',
            left: `${Math.min(window.innerWidth - 260, hoveredTrain.x + 15)}px`,
            top: `${Math.min(window.innerHeight - 140, hoveredTrain.y - 45)}px`,
          }}
          className="pointer-events-none z-50 bg-slate-900/95 backdrop-blur-md border border-purple-500/30 rounded-xl p-3 shadow-2xl text-xs space-y-1 w-60"
        >
          <div className="flex items-center justify-between">
            <span
              className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold ${
                hoveredTrain.movement.direction === 'UP'
                  ? 'bg-purple-500/20 text-purple-300 border border-purple-500/30'
                  : 'bg-blue-500/20 text-blue-300 border border-blue-500/30'
              }`}
            >
              {hoveredTrain.movement.direction} TRAIN
            </span>
            <span
              className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold ${
                hoveredTrain.movement.priority_class === 'HIGHEST'
                  ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                  : 'bg-slate-800 text-slate-400'
              }`}
            >
              {hoveredTrain.movement.priority_class || 'NORMAL'}
            </span>
          </div>
          <div className="font-bold text-white font-mono truncate">
            {hoveredTrain.movement.train_no ? `#${hoveredTrain.movement.train_no} ` : ''}
            {hoveredTrain.movement.train_name || 'Train Movement'}
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between pt-1 border-t border-white/5">
            <span>Interval:</span>
            <span className="text-cyan-300 font-mono font-bold">
              {formatTime(hoveredTrain.movement.entry_time)} – {formatTime(hoveredTrain.movement.exit_time)}
            </span>
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between">
            <span>Type:</span>
            <span className="text-slate-300 font-medium truncate max-w-[140px]">
              {hoveredTrain.movement.train_type || 'Suburban Local'}
            </span>
          </div>
        </div>
      )}

      {/* Candidate Windows Detail Table */}
      <div className="glass-panel rounded-2xl border border-white/5 overflow-hidden">
        <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider font-mono flex items-center gap-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            Candidate Maintenance Possession Windows ({windows.length})
          </h3>
        </div>

        {loading || loadingWindows ? (
          <div className="p-12 text-center text-slate-400 font-mono text-xs flex items-center justify-center gap-2">
            <Sparkles className="w-4 h-4 animate-spin text-emerald-400" />
            Calculating availability matrix across corridor timetable...
          </div>
        ) : windows.length === 0 ? (
          <div className="p-12 text-center text-slate-400 space-y-2">
            <AlertTriangle className="w-8 h-8 text-amber-400 mx-auto opacity-80" />
            <p className="text-sm font-semibold text-white">No candidate windows meet ≥ {minDuration}m threshold</p>
            <p className="text-xs text-slate-500">
              There are {movements.length} COA trains and {goodsForecasts.length} freight slots running on this corridor today. Try reducing the minimum duration threshold slider to 15m or 30m to view available gaps.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-white/5 bg-slate-900/50 text-[11px] font-mono text-slate-400 uppercase tracking-wider">
                  <th className="py-3 px-4">Window ID</th>
                  <th className="py-3 px-4">Time Interval</th>
                  <th className="py-3 px-4">Duration</th>
                  <th className="py-3 px-4">Train Conflict</th>
                  <th className="py-3 px-4">Freight Impact</th>
                  <th className="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 text-xs">
                {windows.map((w) => (
                  <tr key={w.window_id} className="hover:bg-slate-900/60 transition-colors">
                    <td className="py-3 px-4 font-mono font-bold text-white">{w.window_id}</td>
                    <td className="py-3 px-4 font-mono text-cyan-300 font-semibold">
                      {formatTime(w.start_time)} – {formatTime(w.end_time)}
                    </td>
                    <td className="py-3 px-4">
                      <span className="px-2.5 py-1 rounded bg-emerald-500/10 text-emerald-400 font-mono font-bold border border-emerald-500/20">
                        {w.duration_minutes} min
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-400">
                      {w.train_conflict_cost === 0 ? (
                        <span className="text-emerald-400 font-semibold">0.0 (Clean)</span>
                      ) : (
                        <span className="text-amber-400 font-semibold">{w.train_conflict_cost}</span>
                      )}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-400">
                      {w.goods_conflict_cost > 0 ? (
                        <span className="text-slate-300">₹{w.goods_conflict_cost}</span>
                      ) : (
                        <span className="text-slate-500">None</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1 w-fit">
                        <CheckCircle2 className="w-3 h-3" />
                        {w.candidate_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {corridorSearchOverlay}
    </div>
  );
}
