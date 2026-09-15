import React, { useState, useEffect, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import {
  Cpu, Play, Clock, Calendar, Filter, BarChart3, Info,
  TrendingUp, Sparkles, Zap, Wrench, Radio, AlertTriangle,
  CheckCircle2, XCircle, ChevronDown, ChevronUp, Activity,
  ArrowRight, Lock, Layers, Target, GitMerge, MapPin, Download,
  ThumbsUp, ThumbsDown, ClipboardList, CalendarDays, ShieldCheck, FileText,
  Split, ShieldAlert, Check, X, Send, RotateCcw
} from 'lucide-react';
import {
  runRLSolver, compareWithBaseline, getCorridors, getLatestPlan,
  listPlannedBlocks,
  assessBlockApproval, downloadBlockApprovalPdf,
  approveBlock, rejectBlock, recordApprovalDecision, deptConcur,
  getAuditLogs, getAuditStats, downloadScheduleDocument,
  getRecoveryProposals, submitRecoveryDecision,
} from '../api/client';

import OfficialCircularPrintView from './OfficialCircularPrintView';
import RLDashboard from './RLDashboard';
import { useAuth } from '../contexts/AuthContext';
import type {
  PlannedBlock, SolverResponse, ComparisonResponse,
  RecoveryPlan, TrafficRecoveryAction, SplitMaintenanceProposal
} from '../types';

// ── Constants ──────────────────────────────────────────────────────────────

const FALLBACK_CORRIDORS = [
  { id: 'ALL', name: 'All Corridors' },
  { id: 'WR-BDTS-BVI', name: 'Mumbai Bandra – Borivali' },
  { id: 'WR-BCT-BVI', name: 'Mumbai Central – Borivali' },
  { id: 'CR-PNVL-ROHA', name: 'Panvel – Roha' },
  { id: 'KR-KUDL-SWV', name: 'Kudal – Sawantwadi Road' },
];

const DEPT_META: Record<string, { color: string; icon: React.ReactNode; bg: string; border: string }> = {
  ENGINEERING: {
    color: 'text-cyan-400', bg: 'bg-cyan-500/10', border: 'border-cyan-500/30',
    icon: <Wrench className="w-3 h-3" />,
  },
  S_AND_T: {
    color: 'text-purple-400', bg: 'bg-purple-500/10', border: 'border-purple-500/30',
    icon: <Radio className="w-3 h-3" />,
  },
  TRACTION: {
    color: 'text-amber-400', bg: 'bg-amber-500/10', border: 'border-amber-500/30',
    icon: <Zap className="w-3 h-3" />,
  },
};

// ── Atoms ──────────────────────────────────────────────────────────────────

function AnimatedNumber({ value, suffix = '' }: { value: number; suffix?: string }) {
  const [display, setDisplay] = useState(0);
  const frame = useRef<ReturnType<typeof requestAnimationFrame>>(undefined);
  useEffect(() => {
    const start = 0;
    const duration = 800;
    const startTime = performance.now();
    const animate = (now: number) => {
      const progress = Math.min((now - startTime) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(Math.round(start + (value - start) * eased));
      if (progress < 1) frame.current = requestAnimationFrame(animate);
    };
    frame.current = requestAnimationFrame(animate);
    return () => { if (frame.current) cancelAnimationFrame(frame.current); };
  }, [value]);
  return <>{display}{suffix}</>;
}

function KpiTile({
  label, value, sub, icon, accent, loading,
}: {
  label: string; value: React.ReactNode; sub?: string;
  icon: React.ReactNode; accent: string; loading?: boolean;
}) {
  return (
    <div className={`glass-panel rounded-xl p-4 border ${accent} relative overflow-hidden`}>
      <div className={`absolute -top-4 -right-4 w-20 h-20 rounded-full blur-2xl opacity-[0.12] ${accent.replace('border-', 'bg-').split('/')[0]}`} />
      <div className="relative">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[9px] font-mono uppercase tracking-widest text-slate-500">{label}</span>
          <div className={`p-1 rounded-lg ${accent.replace('border-', 'bg-').split('/')[0]}/10`}>{icon}</div>
        </div>
        {loading ? (
          <div className="h-7 w-16 bg-slate-800 rounded animate-pulse" />
        ) : (
          <div className="text-2xl font-black font-mono text-white">{value}</div>
        )}
        {sub && <div className="text-[10px] text-slate-500 mt-1">{sub}</div>}
      </div>
    </div>
  );
}

function BlockTypeBadge({ type }: { type: string }) {
  const styles: Record<string, string> = {
    COMBINED: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40',
    TRACK:    'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
    SIGNAL:   'bg-purple-500/15 text-purple-300 border-purple-500/40',
    OHE:      'bg-amber-500/15 text-amber-300 border-amber-500/40',
    TRC:      'bg-rose-500/15 text-rose-300 border-rose-500/40',
  };
  const icons: Record<string, React.ReactNode> = {
    COMBINED: <GitMerge className="w-2.5 h-2.5" />,
    TRACK: <Wrench className="w-2.5 h-2.5" />,
    SIGNAL: <Radio className="w-2.5 h-2.5" />,
    OHE: <Zap className="w-2.5 h-2.5" />,
    TRC: <Activity className="w-2.5 h-2.5" />,
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold border ${styles[type] || styles.TRACK}`}>
      {icons[type]}
      {type}
    </span>
  );
}

// ── Gantt timeline bar ─────────────────────────────────────────────────────

function GanttBar({ blocks }: { blocks: PlannedBlock[] }) {
  const timeToX = (time: string) => {
    const [h, m] = time.split('T')[1]?.split(':').map(Number) ?? time.split(':').map(Number);
    return ((h * 60 + m) / (24 * 60)) * 100;
  };
  const durationPct = (start: string, end: string) => {
    const sx = timeToX(start);
    const ex = timeToX(end);
    return Math.max(0.5, ex > sx ? ex - sx : (100 - sx + ex));
  };
  const colors: Record<string, string> = {
    COMBINED: '#22d3ee',
    TRACK:    '#34d399',
    SIGNAL:   '#c084fc',
    OHE:      '#fbbf24',
  };

  return (
    <div className="relative h-10 rounded-xl overflow-hidden border border-slate-700/80 bg-slate-950/60 shadow-inner shadow-slate-950/40">
      <div className="absolute inset-0 bg-[linear-gradient(to_right,rgba(148,163,184,0.08)_1px,transparent_1px)] bg-[length:12.5%_100%]" />
      {/* Hour ticks */}
      {[0, 6, 12, 18].map(h => (
        <div key={h} className="absolute inset-y-0 w-[1px] bg-gradient-to-b from-slate-500/20 via-slate-400/80 to-slate-500/20"
          style={{ left: `${(h / 24) * 100}%` }}>
          <span className="absolute -top-0.5 left-1.5 rounded-md border border-slate-700/70 bg-slate-950/90 px-1.5 py-0.5 text-[9px] font-mono font-semibold tracking-[0.14em] text-slate-200 shadow-sm">{h.toString().padStart(2, '0')}:00</span>
        </div>
      ))}
      {blocks.map(b => {
        const left = timeToX(b.start_time);
        const width = durationPct(b.start_time, b.end_time);
        const color = colors[b.block_type] || colors.TRACK;
        return (
          <div
            key={b.block_id}
            className="absolute top-1.5 bottom-1.5 rounded-sm opacity-80 hover:opacity-100 transition-opacity cursor-pointer"
            style={{ left: `${left}%`, width: `${Math.max(width, 1)}%`, background: color }}
            title={`${b.block_id} · ${b.explanation?.time_window ?? ''} · ${b.block_type}`}
          />
        );
      })}
    </div>
  );
}

// ── Block card ─────────────────────────────────────────────────────────────

type DeptConcurrence = {
  officer: string;
  timestamp: string;
  status: string;
  conditions: string;
};

const BlockCard = React.memo(function BlockCard({
  block, onExplain, onApprove, onReject, approvalStatus,
  deptConcurrences, onDeptConcur,
}: {
  block: PlannedBlock;
  onExplain: (b: PlannedBlock) => void;
  onApprove?: (b: PlannedBlock, level: 'DEPT' | 'DRM') => void;
  onReject?: (b: PlannedBlock, level: 'DEPT' | 'DRM') => void;
  approvalStatus?: string;
  deptConcurrences?: Record<string, DeptConcurrence>;
  onDeptConcur?: (block: PlannedBlock, department: string) => void;
}) {
  const isCombined = block.block_type === 'COMBINED';
  const util = block.explanation?.utilization_pct ?? Math.round(block.utilization * 100);
  const departments = block.department_set ?? block.explanation?.departments ?? [];
  const utilColor = util >= 80 ? 'bg-emerald-400' : util >= 50 ? 'bg-cyan-400' : 'bg-amber-400';
  const cardBorder = isCombined
    ? 'border-cyan-500/40 hover:border-cyan-400/70 bg-gradient-to-b from-cyan-950/20 to-transparent'
    : 'border-slate-700/60 hover:border-slate-600';

  const isFullyApproved = approvalStatus === 'DRM_APPROVED' || approvalStatus === 'APPROVED';
  const isDeptConcurred = approvalStatus === 'DEPT_CONCURRED';

  // For COMBINED: check if all required depts have concurred
  const allDeptsSigned = isCombined && departments.length > 0
    && departments.every(d => !!(deptConcurrences?.[d]));

  return (
    <div className={`glass-panel p-4 rounded-2xl border transition-all duration-200 hover:shadow-lg hover:shadow-black/30 ${cardBorder}`}>
      {/* Header */}
      <div className="flex items-start justify-between mb-3">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-1.5 flex-wrap">
            <BlockTypeBadge type={block.block_type} />
            {isCombined && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                <Sparkles className="w-2.5 h-2.5" />CO-POSSESSION
              </span>
            )}
            {block.locked && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-slate-700/80 text-slate-300 border border-slate-600">
                <Lock className="w-2.5 h-2.5" />LOCKED
              </span>
            )}
            {/* Approval status badges */}
            {(approvalStatus === 'DEPT_APPROVED') && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-cyan-500/15 text-cyan-400 border border-cyan-500/40">
                <ShieldCheck className="w-2.5 h-2.5" />DEPT APPROVED
              </span>
            )}
            {isDeptConcurred && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-amber-500/15 text-amber-300 border border-amber-500/40">
                <CheckCircle2 className="w-2.5 h-2.5" />ALL DEPTS CONCURRED
              </span>
            )}
            {isFullyApproved && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/40">
                <ShieldCheck className="w-2.5 h-2.5" />LINE CLEAR AUTHORIZED
              </span>
            )}
            {approvalStatus === 'REJECTED' && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-red-500/15 text-red-400 border border-red-500/40">
                <XCircle className="w-2.5 h-2.5" />REJECTED
              </span>
            )}
          </div>
          <span className="text-[10px] font-mono text-slate-500">{block.block_id}</span>
        </div>
        <button
          onClick={() => onExplain(block)}
          className="p-1.5 rounded-lg hover:bg-cyan-500/10 text-slate-500 hover:text-cyan-400 transition-colors cursor-pointer flex-shrink-0"
          title="Explain this block"
        >
          <Info className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Corridor + location */}
      <div className="text-xs font-mono text-white mb-1 truncate flex items-center justify-between gap-1">
        <span className="truncate">{block.corridor_id.replace('COR-', '').replace(/-/g, ' → ')}</span>
        {block.explanation?.km_chainage && (
          <span className="text-[10px] font-mono text-cyan-400 font-bold bg-cyan-950/40 px-1.5 py-0.5 rounded border border-cyan-500/30 flex-shrink-0">
            KM {block.explanation.km_chainage}
          </span>
        )}
      </div>
      <div className="flex items-center gap-1 text-[11px] text-slate-400 mb-3">
        <Clock className="w-3 h-3" />
        {block.explanation?.time_window ?? `${new Date(block.start_time).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })} – ${new Date(block.end_time).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })}`}
      </div>

      {/* ── COMBINED: Tri-Department Joint Concurrence Panel ── */}
      {isCombined && departments.length > 0 ? (
        <div className="mt-1 mb-3">
          {/* Header row */}
          <div className="text-[9px] font-mono text-cyan-400 uppercase tracking-widest mb-2 flex items-center gap-1.5">
            <ShieldCheck className="w-3 h-3" />
            Joint Dept Concurrence Required
            <span className="ml-auto text-slate-600 normal-case">
              {departments.filter(d => !!(deptConcurrences?.[d])).length}/{departments.length} signed
            </span>
          </div>
          <div className="space-y-1.5">
            {departments.map((dept) => {
              const concur = deptConcurrences?.[dept];
              const meta = DEPT_META[dept] || DEPT_META.ENGINEERING;
              const isSigned = !!concur;
              const deptLabel = dept.replace('S_AND_T', 'S&T / Signals')
                                    .replace('ENGINEERING', 'P-Way / Civil')
                                    .replace('TRACTION', 'OHE / TRD');
              return (
                <div
                  key={dept}
                  className={`flex items-center justify-between px-2.5 py-1.5 rounded-lg border text-[10px] font-mono transition-all
                    ${isSigned
                      ? 'bg-emerald-950/30 border-emerald-500/30 text-emerald-300'
                      : 'bg-slate-900/60 border-slate-700/60 text-slate-400'
                    }`}
                >
                  <div className="flex items-center gap-1.5 min-w-0">
                    {isSigned
                      ? <CheckCircle2 className="w-3 h-3 text-emerald-400 flex-shrink-0" />
                      : <Clock className="w-3 h-3 text-slate-500 flex-shrink-0 animate-pulse" />
                    }
                    <span className={`${meta.color} truncate`}>{deptLabel}</span>
                  </div>
                  {isSigned ? (
                    <div className="text-right flex-shrink-0 ml-2">
                      <div className="text-emerald-300 font-bold truncate max-w-[80px]">{concur.officer}</div>
                      <div className="text-[8px] text-slate-500">
                        {new Date(concur.timestamp).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })}
                      </div>
                    </div>
                  ) : (
                    !isFullyApproved && onDeptConcur && (
                      <button
                        onClick={e => { e.stopPropagation(); onDeptConcur(block, dept); }}
                        className="flex-shrink-0 ml-2 px-2 py-0.5 rounded text-[9px] font-bold bg-slate-700 hover:bg-cyan-500/20 text-slate-300 hover:text-cyan-300 border border-slate-600 hover:border-cyan-500/40 transition-all cursor-pointer"
                      >
                        Sign Off
                      </button>
                    )
                  )}
                </div>
              );
            })}
          </div>

          {/* Final Authorize Line Clear button */}
          <div className="mt-2">
            {isFullyApproved ? (
              <div className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                <ShieldCheck className="w-3 h-3" />
                LINE CLEAR AUTHORIZED
              </div>
            ) : isDeptConcurred || allDeptsSigned ? (
              <button
                onClick={e => { e.stopPropagation(); if (onApprove) onApprove(block, 'DRM'); }}
                className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-[10px] font-bold border transition-all bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border-emerald-500/40 cursor-pointer animate-pulse"
              >
                <Lock className="w-3 h-3" />
                Authorize Final Line Clear (Sr.DOM / DRM)
              </button>
            ) : (
              <div className="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-[10px] font-bold border bg-slate-800/50 text-slate-600 border-slate-700/40 cursor-not-allowed select-none">
                <Lock className="w-3 h-3" />
                {`Waiting for ${departments.filter(d => !deptConcurrences?.[d]).length} dept sign-off…`}
              </div>
            )}
            {/* Reject option for combined blocks */}
            {!isFullyApproved && onReject && (
              <button
                onClick={e => { e.stopPropagation(); onReject(block, 'DRM'); }}
                className="w-full mt-1.5 flex items-center justify-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-bold bg-red-500/5 hover:bg-red-500/15 text-red-400/70 hover:text-red-400 border border-red-500/20 hover:border-red-500/40 transition-all cursor-pointer"
              >
                <ThumbsDown className="w-3 h-3" />Reject Block
              </button>
            )}
          </div>
        </div>
      ) : (
        /* Non-COMBINED: simple dept chips */
        <div className="flex flex-wrap gap-1 mb-3">
          {departments.map(d => {
            const m = DEPT_META[d] || DEPT_META.ENGINEERING;
            return (
              <span key={d} className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold ${m.bg} ${m.color} border ${m.border}`}>
                {m.icon}{d.replace('S_AND_T', 'S&T').replace('ENGINEERING', 'ENG').replace('TRACTION', 'TRD')}
              </span>
            );
          })}
        </div>
      )}

      {/* Task IDs */}
      <div className="text-[9px] font-mono text-slate-600 mb-3 truncate">
        {block.task_ids.slice(0, 4).join(' · ')}{block.task_ids.length > 4 ? ` +${block.task_ids.length - 4}` : ''}
      </div>

      {/* Utilization bar */}
      <div className="space-y-1">
        <div className="flex justify-between text-[9px] font-mono text-slate-500">
          <span>Window utilization</span>
          <span className={util >= 80 ? 'text-emerald-400' : util >= 50 ? 'text-cyan-400' : 'text-amber-400'}>
            {util}%
          </span>
        </div>
        <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-1000 ${utilColor}`}
            style={{ width: `${util}%` }}
          />
        </div>
      </div>

      {/* Isolation chips */}
      {block.isolation_requirements.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-2">
          {block.isolation_requirements.map(r => {
            const label = r.replace('_', ' ');
            const isPower = /power|isolation/i.test(label);
            return (
              <span
                key={r}
                className={`text-[8px] font-mono px-1.5 py-0.5 rounded border ${
                  isPower
                    ? 'bg-rose-100 text-rose-600 border-rose-300'
                    : 'bg-sky-100 text-sky-700 border-sky-300'
                }`}
              >
                {label}
              </span>
            );
          })}
        </div>
      )}

      {/* Non-COMBINED: standard approve / reject buttons */}
      {!isCombined && (!approvalStatus || approvalStatus === 'PROPOSED') && onApprove && onReject && (
        <div className="flex gap-2 mt-3 pt-3 border-t border-slate-800/60">
          <button
            onClick={e => { e.stopPropagation(); onApprove(block, 'DEPT'); }}
            className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-bold bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-400 border border-cyan-500/30 hover:border-cyan-400/60 transition-all cursor-pointer"
          >
            <ThumbsUp className="w-3 h-3" />Approve (Dept)
          </button>
          <button
            onClick={e => { e.stopPropagation(); onReject(block, 'DEPT'); }}
            className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-bold bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/30 hover:border-red-400/60 transition-all cursor-pointer"
          >
            <ThumbsDown className="w-3 h-3" />Reject
          </button>
        </div>
      )}
      {!isCombined && approvalStatus === 'DEPT_APPROVED' && onApprove && onReject && (
        <div className="flex gap-2 mt-3 pt-3 border-t border-slate-800/60">
          <button
            onClick={e => { e.stopPropagation(); onApprove(block, 'DRM'); }}
            className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-bold bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 hover:border-emerald-400/60 transition-all cursor-pointer"
          >
            <ShieldCheck className="w-3 h-3" />Approve (DRM)
          </button>
          <button
            onClick={e => { e.stopPropagation(); onReject(block, 'DRM'); }}
            className="flex-1 flex items-center justify-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-bold bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/30 hover:border-red-400/60 transition-all cursor-pointer"
          >
            <ThumbsDown className="w-3 h-3" />Reject
          </button>
        </div>
      )}
    </div>
  );
});


// ── Explain Modal ──────────────────────────────────────────────────────────


function ExplainModal({ block, onClose }: { block: PlannedBlock; onClose: () => void }) {
  const ex = block.explanation ?? {};
  const departments = block.department_set ?? ex.departments ?? [];
  const [generatingDocument, setGeneratingDocument] = useState(false);
  const [documentError, setDocumentError] = useState('');

  const generateDetailedReport = async () => {
    setGeneratingDocument(true);
    setDocumentError('');
    try {
      const timeOnly = (value: string) => value.includes('T') ? value.split('T')[1].slice(0, 5) : value.slice(0, 5);
      // This is a fresh server assessment, not a client-side export. Source
      // task IDs let the backend populate scope from stored task records.
      const assessment = await assessBlockApproval({
        block_id: block.block_id,
        block_date: ex.date ?? block.date,
        start_time: timeOnly(block.start_time),
        end_time: timeOnly(block.end_time),
        corridor_id: block.corridor_id,
        track_ids: ex.lines ? ex.lines.split(',').map((line: string) => line.trim()).filter(Boolean) : ['Data unavailable - manual verification required'],
        work_type: block.block_type,
        block_type: block.block_type,
        departments,
        work_purpose: 'Resolved from stored source task records',
        detailed_work_description: 'Resolved from stored source task records',
        protection_requirements: block.isolation_requirements.join(', ') || 'Data unavailable - manual verification required',
        personnel_equipment_departments: 'Resolved from stored source task records',
        prepared_by: 'RailFlow Block Optimizer',
        source_task_ids: block.task_ids,
      });
      // Download the formal approval PDF from the backend (same content as DOCX)
      await downloadBlockApprovalPdf(block.block_id);
    } catch (error: any) {
      setDocumentError(error.message || 'Could not generate the approval PDF.');
    } finally {
      setGeneratingDocument(false);
    }
  };

  // Lock body scroll while modal is open
  useEffect(() => {
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = 'unset'; };
  }, []);

  return createPortal(
    <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm" onClick={onClose}>
      <div className="glass-panel rounded-2xl border border-cyan-500/30 p-6 max-w-lg w-full max-h-[90vh] overflow-y-auto shadow-2xl shadow-cyan-500/10"
        onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-5">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <Info className="w-4 h-4 text-cyan-400" />
              <h3 className="text-sm font-bold text-white">Block Explanation</h3>
              {ex.co_possession && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                  <Sparkles className="w-2.5 h-2.5" />CO-POSSESSION
                </span>
              )}
            </div>
            <div className="text-[10px] font-mono text-slate-500">{block.block_id}</div>
          </div>
          <button onClick={onClose} className="text-slate-500 hover:text-white transition-colors cursor-pointer p-1.5 hover:bg-slate-800 rounded-lg">
            <XCircle className="w-4 h-4" />
          </button>
        </div>

        {/* Rationale */}
        {ex.selection_rationale && (
          <div className="mb-4 p-3 rounded-xl bg-cyan-950/30 border border-cyan-500/20 text-xs text-cyan-200 leading-relaxed">
            {ex.selection_rationale}
          </div>
        )}

        {/* Location & KM Chainage */}
        {(ex.km_chainage || ex.lines || ex.location_summary) && (
          <div className="mb-4 p-3 rounded-xl bg-slate-900/80 border border-slate-700/60">
            <div className="text-[9px] font-mono text-cyan-400 uppercase tracking-widest mb-1 flex items-center gap-1">
              <MapPin className="w-3 h-3 text-cyan-400" />
              Railway Location Identification
            </div>
            {ex.lines && (
              <div className="text-xs font-semibold text-white mb-0.5">
                Line: <span className="text-cyan-300 font-mono">{ex.lines}</span>
                {ex.km_chainage && <span className="text-slate-300 font-mono font-bold"> @ KM {ex.km_chainage}</span>}
              </div>
            )}
            {ex.location_summary && (
              <div className="text-[11px] font-mono text-slate-400 mt-1 leading-snug">
                {ex.location_summary}
              </div>
            )}
          </div>
        )}

        {/* Window stats grid */}
        <div className="grid grid-cols-2 gap-3 mb-4">
          {[
            { label: 'Corridor', value: ex.corridor ?? block.corridor_id },
            { label: 'Date', value: ex.date ?? block.date },
            { label: 'Time Window', value: ex.time_window ?? '—' },
            { label: 'Departments', value: departments.join(', ').replace('S_AND_T', 'S&T') || '—' },
            { label: 'Work Time', value: `${ex.total_work_minutes ?? '—'} min` },
            { label: 'Window', value: `${ex.window_duration_minutes ?? '—'} min` },
            { label: 'Utilization', value: `${ex.utilization_pct ?? Math.round(block.utilization * 100)}%` },
            { label: 'Train Cost', value: (ex.train_conflict_cost ?? 0).toFixed(1) },
          ].map(({ label, value }) => (
            <div key={label} className="bg-slate-900/60 rounded-lg p-2.5 border border-slate-800">
              <div className="text-[9px] font-mono text-slate-500 uppercase tracking-wider mb-0.5">{label}</div>
              <div className="text-xs font-semibold text-white truncate">{value}</div>
            </div>
          ))}
        </div>

        {/* Train-level cost traceability */}
        {(ex.train_conflict_cost ?? 0) > 0 && (
          <div className="mb-4 p-3 rounded-xl bg-amber-950/20 border border-amber-500/20">
            <div className="flex items-center justify-between gap-3 mb-2">
              <div className="text-[9px] font-mono text-amber-400 uppercase tracking-widest">Affected Trains</div>
              <span className="text-[9px] font-mono text-amber-300">Cost contribution</span>
            </div>
            {ex.affected_trains?.length ? (
              <div className="space-y-2">
                {ex.affected_trains.map((train, index) => {
                  const isProximity = train.impact_type === 'PROXIMITY';
                  const impactLabel = isProximity
                    ? `Within ${train.proximity_minutes.toFixed(0)} min buffer`
                    : train.impact_type === 'SHIFTED'
                      ? `Shifted via TAL · ${train.direct_overlap_minutes.toFixed(0)} min overlap`
                      : `Regulated · ${train.direct_overlap_minutes.toFixed(0)} min overlap`;
                  return (
                    <div key={`${train.train_id}-${index}`} className="flex items-center gap-2 rounded-lg bg-slate-950/50 border border-slate-800 px-2.5 py-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="text-[11px] font-mono font-bold text-white">{train.train_number}</span>
                          <span className="text-[10px] text-slate-300 truncate">{train.train_name}</span>
                          <span className="text-[8px] font-mono px-1 py-0.5 rounded bg-slate-800 text-slate-400 flex-shrink-0">{train.priority_class}</span>
                        </div>
                        <div className="text-[9px] font-mono text-slate-500 mt-0.5">{impactLabel}</div>
                      </div>
                      <span className="text-[11px] font-mono font-bold text-amber-300 flex-shrink-0">{train.cost.toFixed(1)}</span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-[10px] text-amber-200/70 leading-relaxed">
                Train-level impact details are unavailable for this plan version. Re-run the plan to populate the affected services.
              </p>
            )}
          </div>
        )}

        <div className="mb-4 pt-4 border-t border-slate-800">
          <button
            onClick={generateDetailedReport}
            disabled={generatingDocument}
            className="w-full px-3 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 text-xs font-bold flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <Download className="w-4 h-4" />
            {generatingDocument ? 'Preparing detailed report…' : 'Generate detailed approval report (.docx)'}
          </button>
          <p className="mt-1.5 text-[9px] text-slate-500 text-center">Uses this planned block, source tasks, master corridor, timetable and train-cost engine.</p>
          {documentError && <p className="mt-2 text-[10px] text-rose-300">{documentError}</p>}
        </div>

        {/* Per-task priority scores */}
        {ex.priority_scores && Object.keys(ex.priority_scores).length > 0 && (
          <div>
            <div className="text-[10px] font-mono text-slate-500 uppercase tracking-widest mb-2">Task Priority Scores</div>
            <div className="space-y-1.5">
              {Object.entries(ex.priority_scores as Record<string, number>).map(([tid, score]) => (
                <div key={tid} className="flex items-center gap-2">
                  <span className="text-[10px] font-mono text-slate-400 w-32 truncate flex-shrink-0">{tid}</span>
                  <div className="flex-1 h-1.5 bg-slate-800 rounded-full overflow-hidden">
                    <div className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full"
                      style={{ width: `${Math.round(score)}%` }} />
                  </div>
                  <span className="text-[10px] font-mono text-cyan-400 w-8 text-right">{score.toFixed(0)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Isolation requirements */}
        {block.isolation_requirements.length > 0 && (
          <div className="mt-4 p-3 rounded-xl bg-rose-950/20 border border-rose-500/20">
            <div className="text-[9px] font-mono text-rose-400 uppercase tracking-widest mb-1">Isolation Required</div>
            <div className="flex flex-wrap gap-1">
              {block.isolation_requirements.map(r => (
                <span key={r} className="text-[10px] font-mono text-rose-300">{r.replace(/_/g, ' ')}</span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

function RecoveryDetailModal({ proposal, onClose }: { proposal: TrafficRecoveryAction; onClose: () => void }) {
  const windowDetails = proposal.window_details;

  useEffect(() => {
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = 'unset'; };
  }, []);

  const detailRows = [
    ['Corridor', proposal.corridor_id],
    ['Action', proposal.action_type.replace(/_/g, ' ')],
    ['Status', proposal.status.replace(/_/g, ' ')],
    ['Task IDs', proposal.task_ids.join(', ') || '—'],
    ['Proposed window', windowDetails ? `${windowDetails.date || '—'} · ${windowDetails.start_time || '—'} – ${windowDetails.end_time || '—'}` : '—'],
    ['Window duration', windowDetails?.duration_minutes ? `${windowDetails.duration_minutes} min` : '—'],
    ['Conflict cost', windowDetails?.conflict_cost !== undefined ? Number(windowDetails.conflict_cost).toFixed(1) : '—'],
    ['Proposed delay', proposal.proposed_delay_minutes ? `${proposal.proposed_delay_minutes} min` : '0 min'],
    ['Hold location', proposal.station_or_loop || '—'],
  ];

  return createPortal(
    <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm" onClick={onClose}>
      <div className="glass-panel rounded-2xl border border-cyan-500/30 p-6 max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-2xl shadow-cyan-500/10" onClick={event => event.stopPropagation()}>
        <div className="flex items-center justify-between mb-5">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <Info className="w-4 h-4 text-cyan-400" />
              <h3 className="text-sm font-bold text-white">Recovery Option Details</h3>
            </div>
            <div className="text-[10px] font-mono text-slate-500">{proposal.proposal_id}</div>
          </div>
          <button onClick={onClose} className="text-slate-500 hover:text-white transition-colors cursor-pointer p-1.5 hover:bg-slate-800 rounded-lg" title="Close details">
            <XCircle className="w-4 h-4" />
          </button>
        </div>

        <div className="mb-4 p-3 rounded-xl bg-cyan-950/30 border border-cyan-500/20 text-xs text-cyan-200 leading-relaxed">
          {proposal.reason || 'No operational rationale recorded.'}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
          {detailRows.map(([label, value]) => (
            <div key={label} className="bg-slate-900/60 rounded-lg p-2.5 border border-slate-800">
              <div className="text-[9px] font-mono text-slate-500 uppercase tracking-wider mb-0.5">{label}</div>
              <div className="text-xs font-semibold text-white break-words">{value}</div>
            </div>
          ))}
        </div>

        {proposal.impact_basis && (
          <div className="mb-4 p-3 rounded-xl bg-amber-950/20 border border-amber-500/20">
            <div className="text-[9px] font-mono text-amber-400 uppercase tracking-widest mb-1">Impact calculation</div>
            <div className="text-[11px] text-amber-100 leading-relaxed">{proposal.impact_basis}</div>
          </div>
        )}

        {proposal.affected_train_details && proposal.affected_train_details.length > 0 && (
          <div className="mb-4 p-3 rounded-xl bg-slate-900/70 border border-slate-700/60">
            <div className="flex items-center justify-between gap-3 mb-2">
              <div className="text-[9px] font-mono text-cyan-400 uppercase tracking-widest">Affected / assessed train services</div>
              <span className="text-[9px] font-mono text-slate-400">{proposal.affected_train_details.length} services</span>
            </div>
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {proposal.affected_train_details.map((train, index) => (
                <div key={`${train.train_id}-${index}`} className="flex items-center justify-between gap-3 rounded-lg bg-slate-950/60 border border-slate-800 px-2.5 py-2">
                  <div className="min-w-0">
                    <div className="text-[11px] font-mono font-bold text-white truncate">{train.train_no || train.train_id} · {train.train_name || 'Train service'}</div>
                    <div className="text-[9px] font-mono text-slate-500 mt-0.5">{train.service_date || 'Date unavailable'} · {train.priority_class || 'Priority unavailable'}</div>
                  </div>
                  <span className="text-[10px] font-mono font-bold text-amber-300 flex-shrink-0">{train.proposed_delay_minutes || 0}m delay</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {proposal.safety_notes && (
          <div className="p-3 rounded-xl bg-rose-950/20 border border-rose-500/20 text-[11px] text-rose-200 leading-relaxed">
            <span className="font-semibold text-rose-300">Safety directive: </span>{proposal.safety_notes}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

// ── Main Component ─────────────────────────────────────────────────────────

export default function PlannerView() {
  const [corridors, setCorridors] = useState<Array<{ id: string; name: string }>>(FALLBACK_CORRIDORS);
  const [loading, setLoading] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [selectedCorridor, setSelectedCorridor] = useState('ALL');

  useEffect(() => {
    getCorridors()
      .then((res) => {
        if (res.corridors && res.corridors.length > 0) {
          const list = res.corridors.map((c: any) => ({
            id: c.corridor_id,
            name: `${c.from_name} – ${c.to_name} [${c.corridor_id}]`,
          }));
          setCorridors([{ id: 'ALL', name: 'All Corridors' }, ...list]);
        }
      })
      .catch((err) => console.error('Failed to load corridors in PlannerView:', err));
  }, []);
  const [maxSolveTime, setMaxSolveTime] = useState(15);
  const [planResult, setPlanResult] = useState<SolverResponse | null>(null);
  const [latestRunMeta, setLatestRunMeta] = useState<{ run_id: string; completed_at: string; trigger: string; blocks_produced: number; locked_blocks_protected: number } | null>(null);

  // On mount — load the last persisted plan from DB, never auto-run the solver
  useEffect(() => {
    getLatestPlan()
      .then((run) => {
        if (run && run.result_snapshot) {
          setPlanResult(run.result_snapshot as SolverResponse);
          setLatestRunMeta({
            run_id: run.run_id,
            completed_at: run.completed_at,
            trigger: run.trigger,
            blocks_produced: run.blocks_produced,
            locked_blocks_protected: run.locked_blocks_protected,
          });
        }
      })
      .catch(() => { }); // 404 = no plan yet, silently ignore
  }, []);

  const [comparisonResult, setComparisonResult] = useState<ComparisonResponse | null>(null);
  const [explainBlock, setExplainBlock] = useState<PlannedBlock | null>(null);
  const [activeView, setActiveView] = useState<'schedule' | 'comparison' | 'deferred' | 'audit' | 'monthly' | 'rl'>('schedule');
  const [expandedDates, setExpandedDates] = useState<Record<string, boolean>>({});
  // Approval
  const [approvalStatuses, setApprovalStatuses] = useState<Record<string, string>>({});
  const [approvedBlockIds, setApprovedBlockIds] = useState<Set<string>>(new Set());
  const [approvalModal, setApprovalModal] = useState<{ block: PlannedBlock; type: 'approve' | 'reject'; level: 'DEPT' | 'DRM' } | null>(null);
  const [approvalInspector, setApprovalInspector] = useState('');
  const [approvalReason, setApprovalReason] = useState('');
  const [approvalLoading, setApprovalLoading] = useState(false);
  // Dept concurrence (COMBINED blocks)
  const [deptConcurrencesMap, setDeptConcurrencesMap] = useState<Record<string, Record<string, DeptConcurrence>>>({});
  const [concurModal, setConcurModal] = useState<{ block: PlannedBlock; department: string } | null>(null);
  const [concurOfficer, setConcurOfficer] = useState('');
  const [concurConditions, setConcurConditions] = useState('');
  const [concurLoading, setConcurLoading] = useState(false);
  const [concurError, setConcurError] = useState('');
  // Audit

  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [auditStats, setAuditStats] = useState<any>(null);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditAction, setAuditAction] = useState('');
  const [downloadingAuditDocument, setDownloadingAuditDocument] = useState<string | null>(null);
  // Monthly
  const [monthlyResult, setMonthlyResult] = useState<SolverResponse | null>(null);
  const [monthlyLoading, setMonthlyLoading] = useState(false);

  // Traffic Recovery Workflow
  const { user } = useAuth();
  // Traffic recovery decisions belong to the COA controller queue.
  const isCoaTraffic = user?.role === 'COA_TRAFFIC';
  const canSeeDeferred = isCoaTraffic || user?.role === 'ADMIN';

  const [recoveryPlans, setRecoveryPlans] = useState<RecoveryPlan[]>([]);
  const [recoveryLoading, setRecoveryLoading] = useState(false);
  const [expandedRecovery, setExpandedRecovery] = useState<Record<string, boolean>>({});
  const [decisionModal, setDecisionModal] = useState<{
    proposal: TrafficRecoveryAction;
    decision: 'APPROVED' | 'REJECTED' | 'RETURNED_FOR_REVIEW';
  } | null>(null);
  const [recoveryDetailProposal, setRecoveryDetailProposal] = useState<TrafficRecoveryAction | null>(null);
  const [decisionInspector, setDecisionInspector] = useState('');
  const [decisionReason, setDecisionReason] = useState('');
  const [decisionSubmitting, setDecisionSubmitting] = useState(false);
  const [decisionFeedback, setDecisionFeedback] = useState<{ msg: string; type: 'success' | 'error' } | null>(null);

  useEffect(() => {
    listPlannedBlocks({ status: 'APPROVED' })
      .then((res) => {
        const ids = (res.blocks ?? []).map((block: PlannedBlock) => block.block_id);
        setApprovedBlockIds(new Set(ids));
      })
      .catch(() => { /* Approval filtering remains local if the registry is unavailable. */ });
  }, []);

  // Seed dept_concurrences from already-stored blocks (after plan loads or on mount)
  useEffect(() => {
    listPlannedBlocks()
      .then((res) => {
        const map: Record<string, Record<string, DeptConcurrence>> = {};
        for (const block of (res.blocks ?? [])) {
          if (block.block_type === 'COMBINED' && (block as any).dept_concurrences) {
            map[block.block_id] = (block as any).dept_concurrences;
          }
        }
        if (Object.keys(map).length > 0) {
          setDeptConcurrencesMap(prev => ({ ...prev, ...map }));
        }
      })
      .catch(() => {});
  }, []);

  const handleDeptConcur = useCallback((block: PlannedBlock, department: string) => {
    setConcurModal({ block, department });
    setConcurOfficer(user?.display_name || user?.username || '');
    setConcurConditions('');
    setConcurError('');
  }, [user]);

  const submitConcurrence = useCallback(async () => {
    if (!concurModal) return;
    if (!concurOfficer.trim()) { setConcurError('Officer name is required.'); return; }
    setConcurLoading(true);
    setConcurError('');
    try {
      const res = await deptConcur(
        concurModal.block.block_id,
        concurModal.department,
        concurOfficer.trim(),
        concurConditions.trim() || undefined,
      );
      // Update local concurrences map
      setDeptConcurrencesMap(prev => ({
        ...prev,
        [concurModal.block.block_id]: res.dept_concurrences,
      }));
      // If all depts have concurred, advance the local approval status display
      if (res.all_concurred) {
        setApprovalStatuses(prev => ({ ...prev, [concurModal.block.block_id]: 'DEPT_CONCURRED' }));
      }
      setConcurModal(null);
    } catch (err: any) {
      setConcurError(err.message || 'Concurrence failed. Please try again.');
    } finally {
      setConcurLoading(false);
    }
  }, [concurModal, concurOfficer, concurConditions]);



  const fetchRecoveryProposals = useCallback(async () => {
    setRecoveryLoading(true);
    try {
      const data = await getRecoveryProposals();
      if (data && data.proposals) {
        setRecoveryPlans(data.proposals);
      }
    } catch (e) {
      console.error('Failed to fetch recovery proposals:', e);
    } finally {
      setRecoveryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeView === 'deferred' && isCoaTraffic) {
      fetchRecoveryProposals();
    }
  }, [activeView, fetchRecoveryProposals, isCoaTraffic]);

  const handleOpenDecisionModal = (proposal: TrafficRecoveryAction, decision: 'APPROVED' | 'REJECTED' | 'RETURNED_FOR_REVIEW') => {
    setDecisionModal({ proposal, decision });
    setDecisionInspector(user?.display_name || user?.username || 'Section Controller');
    setDecisionReason('');
    setDecisionFeedback(null);
  };

  const handleConfirmDecision = async () => {
    if (!decisionModal) return;
    if (!decisionReason.trim()) {
      setDecisionFeedback({ msg: 'Please enter a justification or reason for this operational decision.', type: 'error' });
      return;
    }
    setDecisionSubmitting(true);
    setDecisionFeedback(null);
    try {
      const res = await submitRecoveryDecision(decisionModal.proposal.proposal_id, {
        decision: decisionModal.decision,
        inspector: decisionInspector,
        reason: decisionReason,
      });
      setDecisionFeedback({
        msg: `Decision recorded successfully (${decisionModal.decision}). ${res.replan ? 'Protected re-planning was triggered.' : ''}`,
        type: 'success',
      });
      setTimeout(() => {
        setDecisionModal(null);
        fetchRecoveryProposals();
      }, 1500);
    } catch (e: any) {
      setDecisionFeedback({ msg: e.message || 'Failed to submit recovery decision.', type: 'error' });
    } finally {
      setDecisionSubmitting(false);
    }
  };

  const handleRunSolver = async () => {
    setLoading(true);
    try {
      const res = await runRLSolver({ fallback_to_cpsat: true });
      setPlanResult(res);
      setActiveView('schedule');
      // Auto-expand first 2 dates
      const dates = [...new Set(res.planned_blocks.map((b: PlannedBlock) => b.date))].slice(0, 2) as string[];
      const exp: Record<string, boolean> = {};
      dates.forEach((d: string) => { exp[d] = true; });
      setExpandedDates(exp);
    } catch (err) {
      console.error('Solver failed:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleRunComparison = async () => {
    setComparing(true);
    try {
      const res = await compareWithBaseline({ max_time_seconds: maxSolveTime });
      setComparisonResult(res);
      setPlanResult({ ...res.cpsat_plan, scheduler_type: 'CPSAT' });
      setActiveView('comparison');
    } catch (err) {
      console.error('Comparison failed:', err);
    } finally {
      setComparing(false);
    }
  };

  // ── Approval handlers ──────────────────────────────────────────────────
  const handleApprove = (block: PlannedBlock, level: 'DEPT' | 'DRM') => {
    setApprovalModal({ block, type: 'approve', level });
    setApprovalInspector('');
    setApprovalReason('');
  };

  const handleReject = (block: PlannedBlock, level: 'DEPT' | 'DRM') => {
    setApprovalModal({ block, type: 'reject', level });
    setApprovalInspector('');
    setApprovalReason('');
  };

  const submitApproval = async () => {
    if (!approvalModal || !approvalInspector.trim()) return;
    setApprovalLoading(true);
    try {
      if (approvalModal.type === 'approve') {
        await approveBlock(approvalModal.block.block_id, approvalInspector, approvalReason);
        const newStatus = approvalModal.level === 'DEPT' ? 'DEPT_APPROVED' : 'DRM_APPROVED';
        setApprovalStatuses(prev => ({ ...prev, [approvalModal.block.block_id]: newStatus }));
        setApprovedBlockIds(prev => new Set(prev).add(approvalModal.block.block_id));

        // BDMS Download loop: Generate assessment on the fly and trigger download
        try {
          const block = approvalModal.block;
          const timeOnly = (value: string) => value.includes('T') ? value.split('T')[1].slice(0, 5) : value.slice(0, 5);
          const ex = block.explanation ?? {};
          const departments = block.department_set ?? ex.departments ?? [];
          const assessment = await assessBlockApproval({
            block_id: block.block_id,
            block_date: ex.date ?? block.date,
            start_time: timeOnly(block.start_time),
            end_time: timeOnly(block.end_time),
            corridor_id: block.corridor_id,
            track_ids: ex.lines ? ex.lines.split(',').map((line: string) => line.trim()).filter(Boolean) : ['Data unavailable - manual verification required'],
            work_type: block.block_type,
            block_type: block.block_type,
            departments,
            work_purpose: 'Resolved from stored source task records',
            detailed_work_description: 'Resolved from stored source task records',
            protection_requirements: block.isolation_requirements.join(', ') || 'Data unavailable - manual verification required',
            personnel_equipment_departments: 'Resolved from stored source task records',
            prepared_by: 'RailFlow Block Optimizer',
            source_task_ids: block.task_ids,
          });
          // The planned-block approval has just been recorded above. Mirror that
          // human decision onto the formal assessment before exporting it; a
          // standalone assessment intentionally starts as DRAFT.
          const conditions = approvalReason.trim();
          await recordApprovalDecision(assessment.assessment_id, {
            decision: conditions ? 'APPROVED_WITH_CONDITIONS' : 'APPROVED',
            inspector: approvalInspector.trim(),
            reason_or_conditions: conditions || 'Approved through the planner workflow.',
          });
          // Download the formal approval PDF from the backend
          try {
            await downloadBlockApprovalPdf(block.block_id);
          } catch (docErr) {
            console.error('Failed to auto-generate approval PDF after approval:', docErr);
          }
        } catch (docErr) {
          console.error('BDMS assessment failed — approval is still recorded:', docErr);
        }

      } else {
        if (!approvalReason.trim()) return;
        await rejectBlock(approvalModal.block.block_id, approvalInspector, approvalReason);
        setApprovalStatuses(prev => ({ ...prev, [approvalModal.block.block_id]: 'REJECTED' }));
      }
      setApprovalModal(null);
    } catch (err: any) {
      console.error('Approval action failed:', err);
    } finally {
      setApprovalLoading(false);
    }
  };

  // ── Audit log loader ──────────────────────────────────────────────────
  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    try {
      const [logs, stats] = await Promise.all([getAuditLogs({ limit: 500, action: auditAction || undefined }), getAuditStats()]);
      setAuditLogs(logs.logs || []);
      setAuditStats(stats);
    } catch { /* ignore */ } finally {
      setAuditLoading(false);
    }
  }, [auditAction]);

  useEffect(() => {
    if (activeView === 'audit') loadAudit();
  }, [activeView, loadAudit]);

  const downloadAuditDocument = async (blockId: string) => {
    if (downloadingAuditDocument) return;
    setDownloadingAuditDocument(blockId);
    try {
      await downloadBlockApprovalPdf(blockId);
    } catch (error) {
      console.error('Approval PDF download failed:', error);
    } finally {
      setDownloadingAuditDocument(null);
    }
  };

  // ── Monthly planning ─────────────────────────────────────────────────
  const handleRunMonthly = async () => {
    setMonthlyLoading(true);
    try {
      const res = await runRLSolver({ planning_days: 30, fallback_to_cpsat: true });
      setMonthlyResult(res);
      setActiveView('monthly');
    } catch (err) {
      console.error('Monthly solve failed:', err);
    } finally {
      setMonthlyLoading(false);
    }
  };

  const isCorridorMatch = (itemCorridor: string, targetCorridor: string) => {
    if (targetCorridor === 'ALL') return true;
    if (!itemCorridor) return false;
    if (itemCorridor === targetCorridor) return true;

    // WR-CCG-BVI (Churchgate – Borivali) is the main Western Suburban corridor.
    // Sub-segments like WR-BCT-MEL (Mumbai Central – Marine Lines), WR-BDTS-BVI, WR-BVI-DDR fall under WR-CCG-BVI.
    if (targetCorridor === 'WR-CCG-BVI' && itemCorridor.startsWith('WR-')) return true;
    if (targetCorridor.startsWith('WR-') && itemCorridor === 'WR-CCG-BVI') return true;

    const cleanTarget = targetCorridor.replace('COR-', '');
    const cleanItem = itemCorridor.replace('COR-', '');
    return cleanItem.includes(cleanTarget) || cleanTarget.includes(cleanItem);
  };

  const isApprovedBlock = (block: PlannedBlock) => {
    const status = approvalStatuses[block.block_id] || block.status;
    return approvedBlockIds.has(block.block_id)
      || status === 'APPROVED' || status === 'DEPT_APPROVED' || status === 'DRM_APPROVED';
  };

  const filteredBlocks = planResult?.planned_blocks.filter(b =>
    isCorridorMatch(b.corridor_id, selectedCorridor) && !isApprovedBlock(b)
  ) ?? [];

  const blocksByDate: Record<string, PlannedBlock[]> = {};
  filteredBlocks.forEach(b => {
    if (!blocksByDate[b.date]) blocksByDate[b.date] = [];
    blocksByDate[b.date].push(b);
  });

  const toggleDate = (date: string) =>
    setExpandedDates(prev => ({ ...prev, [date]: !prev[date] }));

  const combinedBlocks = filteredBlocks.filter(b => b.block_type === 'COMBINED').length;
  const avgUtil = filteredBlocks.length
    ? Math.round(filteredBlocks.reduce((s, b) => s + (b.explanation?.utilization_pct ?? b.utilization * 100), 0) / filteredBlocks.length)
    : 0;

  const filteredDeferredTasks = planResult?.unscheduled_task_ids?.filter(tid => {
    if (selectedCorridor === 'ALL') return true;
    const recoveryPlan = recoveryPlans.find(p => p.task_id === tid);
    if (recoveryPlan?.corridor_id) {
      return isCorridorMatch(recoveryPlan.corridor_id, selectedCorridor);
    }
    const reason = planResult.deferral_reasons?.[tid] || '';
    const match = reason.match(/corridor\s+([A-Z0-9-]+)/i);
    const taskCorridor = match ? match[1] : '';
    return isCorridorMatch(taskCorridor, selectedCorridor) || reason.includes(selectedCorridor);
  }) ?? [];

  const schedulerLabel = planResult?.scheduler_type === 'RL'
    ? 'RL MaskablePPO'
    : planResult?.scheduler_type === 'CPSAT_FALLBACK'
      ? 'Optimizer Safety Fallback'
      : 'RailFlow Optimizer';

  return (
    <div className="space-y-5 animate-in fade-in duration-300">
      {/* ── Header ── */}
      <div className="glass-panel p-5 rounded-2xl border border-slate-700/50 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <div className="p-1.5 rounded-lg bg-rose-500/10 text-rose-400 border border-rose-500/20">
              <Cpu className="w-4 h-4" />
            </div>
            <h2 className="text-sm font-bold text-white tracking-tight">
              RailFlow Block Optimizer
            </h2>
            
          </div>
          
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Corridor filter */}
          <div className="w-48 flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900/80 border border-slate-700 text-xs">
            <Filter className="w-3 h-3 text-cyan-400" />
            <select
              value={selectedCorridor}
              onChange={e => setSelectedCorridor(e.target.value)}
              className="min-w-0 w-full bg-transparent text-slate-200 outline-none cursor-pointer text-xs truncate"
            >
              {corridors.map(c => (
                <option key={c.id} value={c.id} className="bg-slate-900">{c.name}</option>
              ))}
            </select>
          </div>

          {/* Baseline Benchmark */}
          <button
            onClick={handleRunComparison}
            disabled={comparing || loading}
            className="planner-primary-action px-3 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <BarChart3 className={`w-3.5 h-3.5 ${comparing ? 'animate-spin' : ''}`} />
            {comparing ? 'Benchmarking…' : 'Baseline Benchmark'}
          </button>

          

          {/* Export PDF (Official Circular Print) */}
          <button
            onClick={() => window.print()}
            disabled={loading || !planResult}
            title="Print official Indian Railways Joint Block Sanction Circular (Save as PDF)"
            className="planner-primary-action px-3 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            Export PDF
          </button>

          {/* Download Official Circular DOCX */}
          <button
            onClick={async () => {
              try {
                await downloadScheduleDocument(planResult?.planning_run?.run_id);
              } catch (e) {
                console.error('Schedule DOCX download failed:', e);
              }
            }}
            disabled={loading || !planResult}
            title="Download formal Joint Block Sanction Bulletin as .docx (Word)"
            className="planner-primary-action px-3 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <ClipboardList className="w-3.5 h-3.5" />
            Official Circular
          </button>

          {/* Run Solver */}
          <button
            onClick={activeView === 'monthly' ? handleRunMonthly : handleRunSolver}
            disabled={loading || monthlyLoading || comparing}
            className="planner-primary-action px-4 py-2 rounded-xl text-xs font-bold bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-600 hover:from-cyan-400 hover:to-blue-500 text-white flex items-center gap-2 shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50"
          >
            <Play className={`w-3.5 h-3.5 fill-current ${loading || monthlyLoading ? 'animate-spin' : ''}`} />
            {loading || monthlyLoading ? 'Optimizing…' : 'Re-optimize Plan'}
          </button>
        </div>
      </div>

      {/* ── KPI Ribbon ── */}
      {(loading || planResult) && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <KpiTile label="Blocks Created" loading={loading}
            value={planResult ? <AnimatedNumber value={planResult.planned_blocks.length} /> : '—'}
            icon={<Layers className="w-3.5 h-3.5 text-cyan-400" />} accent="border-cyan-500/20" />
          <KpiTile label="Co-Possession Rate" loading={loading}
            value={planResult ? <><AnimatedNumber value={planResult.explanation.co_possession_rate_pct ?? 0} />%</> : '—'}
            sub="Multi-dept blocks"
            icon={<GitMerge className="w-3.5 h-3.5 text-emerald-400" />} accent="border-emerald-500/20" />
          <KpiTile label="Avg Utilization" loading={loading}
            value={planResult ? <><AnimatedNumber value={planResult.explanation.average_utilization_pct ?? 0} />%</> : '—'}
            icon={<Target className="w-3.5 h-3.5 text-purple-400" />} accent="border-purple-500/20" />
          <KpiTile label="Tasks Scheduled" loading={loading}
            value={planResult ? (
              <><AnimatedNumber value={planResult.tasks_scheduled} />
                <span className="text-sm text-slate-500 font-normal"> / {planResult.tasks_scheduled + planResult.tasks_deferred}</span></>
            ) : '—'}
            icon={<CheckCircle2 className="w-3.5 h-3.5 text-indigo-400" />} accent="border-indigo-500/20" />
          <KpiTile label="Solve Time" loading={loading}
            value={planResult ? <>{planResult.solve_time_seconds.toFixed(1)}s</> : '—'}
            sub={planResult?.status}
            icon={<Activity className="w-3.5 h-3.5 text-amber-400" />} accent="border-amber-500/20" />
        </div>
      )}

      {/* ── View Tabs ── */}
      <div className="flex items-center gap-2 border-b border-slate-800/80 pb-2 flex-wrap">
        {[
          { id: 'schedule', label: `Schedule (${filteredBlocks.length})`, icon: <Calendar className="w-3.5 h-3.5" /> },
          ...(comparisonResult ? [{ id: 'comparison', label: 'Baseline Comparison', icon: <BarChart3 className="w-3.5 h-3.5" /> }] : []),
          ...(canSeeDeferred ? [{ id: 'deferred', label: isCoaTraffic ? `COA Recovery (${filteredDeferredTasks.length})` : `Deferred (${filteredDeferredTasks.length})`, icon: <AlertTriangle className="w-3.5 h-3.5" /> }] : []),
          { id: 'monthly', label: 'Monthly Plan', icon: <CalendarDays className="w-3.5 h-3.5" /> },
          { id: 'audit', label: 'Audit Trail', icon: <ClipboardList className="w-3.5 h-3.5" /> },
          { id: 'rl', label: 'RL Scheduler', icon: <Sparkles className="w-3.5 h-3.5" /> },
        ].map(v => (
          <button
            key={v.id}
            onClick={() => {
              setActiveView(v.id as any);
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer flex items-center gap-1.5 ${activeView === v.id
                ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                : 'text-slate-500 hover:text-slate-200'
              }`}
          >
            {v.icon}{v.label}
          </button>
        ))}
      </div>

      {/* ── SCHEDULE VIEW ── */}
      {activeView === 'schedule' && (
        <div className="space-y-5">
          {Object.keys(blocksByDate).length === 0 && !loading ? (
            <div className="glass-panel p-12 text-center rounded-2xl text-slate-500 border border-slate-800">
              {selectedCorridor !== 'ALL'
                ? 'No blocks for selected corridor.'
                : 'Run the optimizer when you are ready. Operational events trigger protected re-planning automatically.'}
            </div>
          ) : (
            Object.entries(blocksByDate).map(([dayDate, blocks]) => {
              const isOpen = expandedDates[dayDate] !== false;
              const dateLabel = new Date(dayDate).toLocaleDateString('en-IN', {
                weekday: 'long', year: 'numeric', month: 'short', day: 'numeric',
              });
              const hasMultiDept = blocks.some(b => b.block_type === 'COMBINED');
              return (
                <div key={dayDate} className="glass-panel rounded-2xl border border-slate-800/60 overflow-hidden">
                  {/* Day header — clickable */}
                  <button
                    onClick={() => toggleDate(dayDate)}
                    className="w-full flex items-center justify-between px-5 py-3.5 hover:bg-slate-800/30 transition-colors cursor-pointer text-left border-b border-slate-800/60"
                  >
                    <div className="flex items-center gap-3">
                      <div className="w-2 h-2 rounded-full bg-cyan-400 flex-shrink-0" />
                      <span className="text-xs font-bold uppercase tracking-wider font-mono text-cyan-400">{dateLabel}</span>
                      <span className="text-[10px] font-mono text-slate-500">{blocks.length} block{blocks.length > 1 ? 's' : ''}</span>
                      {hasMultiDept && (
                        <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 font-mono">
                          ✦ co-possession
                        </span>
                      )}
                    </div>
                    {isOpen ? <ChevronUp className="w-4 h-4 text-slate-500" /> : <ChevronDown className="w-4 h-4 text-slate-500" />}
                  </button>

                  {isOpen && (
                    <div className="p-4 space-y-4">
                      {/* Gantt timeline for this day */}
                      <GanttBar blocks={blocks} />
                      {/* Block cards grid */}
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                        {blocks.map(block => (
                          <BlockCard
                            key={block.block_id}
                            block={block}
                            onExplain={setExplainBlock}
                            onApprove={handleApprove}
                            onReject={handleReject}
                            approvalStatus={approvalStatuses[block.block_id] || block.status}
                            deptConcurrences={deptConcurrencesMap[block.block_id] ?? (block as any).dept_concurrences}
                            onDeptConcur={handleDeptConcur}
                          />
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {/* ── COMPARISON VIEW ── */}
      {activeView === 'comparison' && comparisonResult && (
        <div className="space-y-5 animate-in fade-in duration-300">
          {/* Headline */}
          <div className="glass-panel p-5 rounded-2xl border border-emerald-500/20 bg-gradient-to-r from-emerald-950/20 to-cyan-950/10">
            <p className="text-sm font-bold text-emerald-300 mb-1">
              {comparisonResult.comparison.summary.headline}
            </p>
            <p className="text-xs text-slate-400">
              RailFlow optimizer vs. current manual/greedy departmental planning
            </p>
          </div>

          {/* 4 improvement metrics */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              {
                label: 'Block Reduction',
                value: `${comparisonResult.comparison.summary.block_reduction_pct}%`,
                desc: 'Fewer possessions needed',
                color: 'text-emerald-400', border: 'border-emerald-500/20',
              },
              {
                label: 'Train Disruption ↓',
                value: `${comparisonResult.comparison.summary.train_disruption_reduction_pct}%`,
                desc: 'Less impact on services',
                color: 'text-cyan-400', border: 'border-cyan-500/20',
              },
              {
                label: 'Co-Possession Rate',
                value: `${comparisonResult.comparison.summary.co_possession_ratio_pct}%`,
                desc: 'Multi-dept shared blocks',
                color: 'text-purple-400', border: 'border-purple-500/20',
              },
              {
                label: 'Utilization Gain',
                value: `+${comparisonResult.comparison.summary.utilization_gain_pct}%`,
                desc: 'Better window efficiency',
                color: 'text-amber-400', border: 'border-amber-500/20',
              },
            ].map(m => (
              <div key={m.label} className={`glass-panel p-5 rounded-2xl border ${m.border}`}>
                <div className="text-[10px] font-mono uppercase tracking-widest text-slate-500 mb-1">{m.label}</div>
                <div className={`text-3xl font-black font-mono ${m.color}`}>{m.value}</div>
                <div className="text-xs text-slate-500 mt-1">{m.desc}</div>
              </div>
            ))}
          </div>

          {/* Side-by-side table */}
          <div className="glass-panel rounded-2xl border border-slate-700/50 overflow-hidden">
            <div className="grid grid-cols-3 text-[11px] font-mono font-bold uppercase tracking-wider border-b border-slate-800">
              <div className="p-4 text-slate-500">Metric</div>
              <div className="p-4 text-rose-400 border-l border-slate-800">Baseline (Manual)</div>
              <div className="p-4 text-emerald-400 border-l border-slate-800">RailFlow (Optimized)</div>
            </div>
            {[
              {
                label: 'Total Blocks',
                baseline: comparisonResult.comparison.baseline.total_blocks,
                cpsat: comparisonResult.comparison.cpsat.total_blocks,
                better: 'lower',
              },
              {
                label: 'Tasks Scheduled',
                baseline: comparisonResult.comparison.baseline.tasks_scheduled,
                cpsat: comparisonResult.comparison.cpsat.tasks_scheduled,
                better: 'higher',
              },
              {
                label: 'Co-Possession Blocks',
                baseline: comparisonResult.comparison.baseline.multi_department_blocks,
                cpsat: comparisonResult.comparison.cpsat.multi_department_blocks,
                better: 'higher',
              },
              {
                label: 'Train Conflict Cost',
                baseline: comparisonResult.comparison.baseline.total_train_conflict_cost.toFixed(1),
                cpsat: comparisonResult.comparison.cpsat.total_train_conflict_cost.toFixed(1),
                better: 'lower',
              },
              {
                label: 'Avg Window Utilization',
                baseline: `${comparisonResult.comparison.baseline.average_window_utilization_pct}%`,
                cpsat: `${comparisonResult.comparison.cpsat.average_window_utilization_pct}%`,
                better: 'higher',
              },
            ].map((row, i) => {
              const baseV = Number(row.baseline);
              const cpsatV = Number(row.cpsat);
              const cpsatWins = row.better === 'higher' ? cpsatV >= baseV : cpsatV <= baseV;
              return (
                <div key={i} className="grid grid-cols-3 text-xs border-b border-slate-800/60 last:border-0 hover:bg-slate-800/20 transition-colors">
                  <div className="p-3.5 text-slate-400 font-mono">{row.label}</div>
                  <div className="p-3.5 font-mono text-slate-300 border-l border-slate-800/60">{row.baseline}</div>
                  <div className={`p-3.5 font-mono font-bold border-l border-slate-800/60 flex items-center gap-1.5 ${cpsatWins ? 'text-emerald-400' : 'text-slate-300'}`}>
                    {row.cpsat}
                    {cpsatWins && <TrendingUp className="w-3 h-3" />}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── DEFERRED & RECOVERY VIEW ── */}
      {activeView === 'deferred' && (
        <div className="space-y-4 animate-in fade-in duration-300">
          {/* Top Operational Banner */}
          <div className="glass-panel p-4 rounded-xl border border-blue-500/20 bg-blue-950/20 flex items-start gap-3">
            <ShieldAlert className="w-5 h-5 text-blue-400 mt-0.5 flex-shrink-0" />
            <div className="text-xs">
              <div className="font-semibold text-white mb-0.5">{isCoaTraffic ? 'Maintenance Recovery Options (Decision-Support)' : 'Deferred Tasks (Review Only)'}</div>
              <p className="text-slate-300 leading-relaxed">
                {isCoaTraffic
                  ? 'RailFlow recommends operational options only. Train delay, diversion, hold, and cancellation require COA/controller approval and are not executed automatically.'
                  : 'Deferred tasks are shown for operational awareness. Recovery decisions and train regulation remain with the COA controller.'}
              </p>
            </div>
          </div>

          {filteredDeferredTasks.length === 0 ? (
            <div className="glass-panel p-8 text-center rounded-2xl text-slate-500 border border-slate-800">
              {selectedCorridor !== 'ALL' ? 'No deferred tasks for selected corridor.' : 'No deferred tasks — all tasks were scheduled.'}
            </div>
          ) : (
            filteredDeferredTasks.map(tid => {
              const plan = recoveryPlans.find(p => p.task_id === tid);
              const recAction = plan?.recommended_action;
              const isExpanded = expandedRecovery[tid] ?? true;
              const reasonText = plan?.failure_reason || planResult?.deferral_reasons?.[tid] || 'No suitable window found within planning horizon.';
              const corridorFromReason = (planResult?.deferral_reasons?.[tid] || '').match(/corridor\s+([A-Z0-9-]+)/i)?.[1];
              const deferredCorridor = plan?.corridor_id || corridorFromReason || 'Corridor unavailable';

              return (
                <div key={tid} className="glass-panel rounded-2xl border border-slate-700/60 overflow-hidden shadow-lg">
                  {/* Task Header */}
                  <div className="p-4 bg-slate-900/70 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      <div className="p-1.5 rounded-lg bg-amber-500/10 text-amber-400 border border-amber-500/30">
                        <AlertTriangle className="w-4 h-4" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-mono font-bold text-white">{tid}</span>
                          <span className="text-[9px] font-mono px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 font-semibold">
                            DEFERRED
                          </span>
                          {plan?.escalation_required && (
                            <span className="text-[9px] font-mono px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/40 font-bold animate-pulse">
                              SAFETY CRITICAL — ESCALATION REQUIRED
                            </span>
                          )}
                        </div>
                        <div className="text-[10px] font-mono text-slate-400 mt-0.5">
                          Planned corridor: <span className={deferredCorridor === 'Corridor unavailable' ? 'text-amber-300' : 'text-slate-200'}>{deferredCorridor}</span>
                        </div>
                      </div>
                    </div>

                    {isCoaTraffic && <button
                      onClick={() => setExpandedRecovery(prev => ({ ...prev, [tid]: !isExpanded }))}
                      className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 flex items-center gap-1.5 transition-colors cursor-pointer"
                    >
                      <span>{isExpanded ? 'Hide Options' : 'Review Recovery Options'}</span>
                      {isExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                    </button>}
                  </div>

                  {/* Deferral Rationale */}
                  <div className="px-5 py-3 bg-slate-800/90 border-b border-slate-700 text-xs text-slate-200 flex items-start gap-2">
                    <Info className="w-3.5 h-3.5 text-amber-300 mt-0.5 flex-shrink-0" />
                    <div>
                      <span className="font-semibold text-amber-200">Deferral Cause: </span>
                      <span>{reasonText}</span>
                    </div>
                  </div>

                  {isExpanded && isCoaTraffic && (
                    <div className="p-5 space-y-5">
                      {/* 1. Recommended Action Card */}
                      {recAction && (
                        <div className="rounded-xl border border-cyan-500/40 bg-slate-800/95 p-4 shadow-inner shadow-cyan-950/20">
                          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                            <div className="flex items-center gap-2">
                              <span className="text-[10px] font-mono font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-cyan-950 text-cyan-200 border border-cyan-400/50">
                                Recommended Action: {recAction.action_type.replace(/_/g, ' ')}
                              </span>
                              <span className={`text-[9px] font-mono px-2 py-0.5 rounded border ${
                                recAction.status === 'APPROVED'
                                  ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                                  : recAction.status === 'REJECTED'
                                    ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                                    : 'bg-amber-950 text-amber-200 border-amber-400/50'
                              }`}>
                                {recAction.status === 'APPROVED' ? 'APPROVED BY COA' : 'COA Approval Required'}
                              </span>
                            </div>
                            <div className="flex items-center gap-2">
                              <div className="text-[10px] font-mono text-slate-400">
                                Disruption Score: <span className="text-cyan-300 font-bold">{recAction.priority_score.toFixed(1)}</span>
                              </div>
                              <button
                                type="button"
                                onClick={() => setRecoveryDetailProposal(recAction)}
                                className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-cyan-400/50 bg-cyan-500/10 text-cyan-200 hover:bg-cyan-500/25 hover:text-white transition-colors cursor-pointer"
                                title="View detailed recovery and block impact"
                                aria-label="View detailed recovery and block impact"
                              >
                                <Info className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </div>

                          <p className="text-xs text-white leading-relaxed mb-2 font-medium">
                            {recAction.reason}
                          </p>
                          {recAction.safety_notes && (
                            <p className="text-[11px] text-slate-400 italic mb-3">
                              Safety Directive: {recAction.safety_notes}
                            </p>
                          )}

                          {recAction.station_or_loop && (
                            <div className="text-[11px] font-mono text-amber-100 bg-amber-950 px-2.5 py-1 rounded border border-amber-400/50 inline-block mb-3">
                              Hold Location: {recAction.station_or_loop}
                            </div>
                          )}

                          {recAction.train_ids && recAction.train_ids.length > 0 && (
                            <div className="text-[11px] font-mono text-slate-300 mb-3">
                              Target Train Services: <span className="text-cyan-300">{recAction.train_ids.join(', ')}</span>
                              {recAction.proposed_delay_minutes ? ` · Expected Delay: ${recAction.proposed_delay_minutes} min` : ''}
                            </div>
                          )}

                          {/* Approval Actions */}
                              {isCoaTraffic && recAction.status !== 'APPROVED' && (
                            <div className="flex items-center gap-2 pt-2 border-t border-slate-800">
                              <button
                                onClick={() => handleOpenDecisionModal(recAction, 'APPROVED')}
                                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 transition-colors flex items-center gap-1.5 cursor-pointer"
                              >
                                <Check className="w-3.5 h-3.5" /> Approve (COA)
                              </button>
                              <button
                                onClick={() => handleOpenDecisionModal(recAction, 'REJECTED')}
                                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 border border-rose-500/40 transition-colors flex items-center gap-1.5 cursor-pointer"
                              >
                                <X className="w-3.5 h-3.5" /> Reject
                              </button>
                              <button
                                onClick={() => handleOpenDecisionModal(recAction, 'RETURNED_FOR_REVIEW')}
                                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/40 transition-colors flex items-center gap-1.5 cursor-pointer"
                              >
                                <RotateCcw className="w-3.5 h-3.5" /> Return for Review
                              </button>
                            </div>
                          )}
                        </div>
                      )}

                      {/* 2. Next Available Windows */}
                      {plan?.next_windows && plan.next_windows.length > 0 && (
                        <div>
                          <h4 className="text-xs font-bold font-mono text-cyan-400 uppercase tracking-wider mb-2.5 flex items-center gap-1.5">
                            <Clock className="w-3.5 h-3.5" /> Next Available Windows (Outside Current Horizon)
                          </h4>
                          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                            {plan.next_windows.map((w, idx) => (
                              <div key={idx} className="bg-slate-900/80 rounded-xl p-3 border border-slate-800 text-xs">
                                <div className="flex items-center justify-between mb-1">
                                  <span className="font-mono text-white font-semibold">{w.date}</span>
                                  <span className="text-[10px] font-mono text-cyan-400 bg-cyan-950 px-1.5 py-0.5 rounded border border-cyan-800">
                                    {w.duration_minutes} min
                                  </span>
                                </div>
                                <div className="text-[11px] text-slate-400 mb-1">
                                  {new Date(w.start_time).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })} – {new Date(w.end_time).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })}
                                </div>
                                <div className="text-[10px] font-mono text-slate-500 flex justify-between">
                                  <span>Conflict Disruption:</span>
                                  <span className="text-slate-300">{Number(w.conflict_cost || 0).toFixed(1)}</span>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* 3. Maintenance Splitting Proposal */}
                      {plan?.split_proposal && (
                        <div className="rounded-xl border border-purple-400/40 bg-slate-800/95 p-4 shadow-inner shadow-purple-950/20">
                          <div className="flex items-center justify-between gap-2 mb-2">
                            <div className="flex items-center gap-2">
                              <Split className="w-4 h-4 text-purple-400" />
                              <span className="text-xs font-bold text-white font-mono">
                                Maintenance Splitting Proposal
                              </span>
                            </div>
                            <span className="text-[9px] font-mono px-2 py-0.5 rounded bg-purple-950 text-purple-200 border border-purple-400/50">
                              Engineering Validation Required
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-400 mb-3">
                            {plan.split_proposal.provenance}
                          </p>
                          <div className="space-y-2">
                            {plan.split_proposal.phases.map((ph, pIdx) => (
                              <div key={pIdx} className="bg-slate-900/90 rounded-lg p-3 border border-slate-800 text-xs flex flex-col md:flex-row md:items-center justify-between gap-2">
                                <div>
                                  <div className="font-semibold text-white">{ph.phase_name}</div>
                                  <div className="text-[11px] text-slate-400 mt-0.5">
                                    Crew: {ph.required_crew_type || 'Standard Gang'} ({ph.required_crew_count} staff)
                                    {ph.isolation_requirements?.length ? ` · Isolation: ${ph.isolation_requirements.join(', ')}` : ''}
                                  </div>
                                </div>
                                <span className="font-mono text-purple-100 font-bold text-[11px] bg-purple-950 px-2 py-1 rounded border border-purple-400/40 flex-shrink-0">
                                  {ph.estimated_duration_minutes} min
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* 4. Alternative Options */}
                      {plan?.alternatives && plan.alternatives.length > 0 && (
                        <div>
                          <h4 className="text-xs font-bold font-mono text-slate-400 uppercase tracking-wider mb-2 flex items-center gap-1.5">
                            <Layers className="w-3.5 h-3.5" /> Alternative Regulation Options
                          </h4>
                          <div className="space-y-2">
                            {plan.alternatives.map((alt, aIdx) => (
                              <div key={aIdx} className="bg-slate-900/60 rounded-xl p-3 border border-slate-800/80 text-xs flex flex-col md:flex-row md:items-center justify-between gap-3">
                                <div className="flex-1">
                                  <div className="flex items-center gap-2 mb-1">
                                    <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                                      {alt.action_type.replace(/_/g, ' ')}
                                    </span>
                                    <span className="text-[10px] font-mono text-slate-500">
                                      Score: {alt.priority_score.toFixed(1)}
                                    </span>
                                  </div>
                                  <p className="text-slate-300 text-[11px] leading-snug">{alt.reason}</p>
                                </div>
                                <div className="flex items-center gap-2 flex-shrink-0">
                                  <button
                                    type="button"
                                    onClick={() => setRecoveryDetailProposal(alt)}
                                    className="inline-flex h-7 w-7 items-center justify-center rounded-full text-cyan-200 bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/30 transition-colors cursor-pointer"
                                    title="View detailed recovery and block impact"
                                    aria-label="View detailed recovery and block impact"
                                  >
                                    <Info className="w-3.5 h-3.5" />
                                  </button>
                                  {isCoaTraffic && alt.status !== 'APPROVED' && (
                                    <button
                                      onClick={() => handleOpenDecisionModal(alt, 'APPROVED')}
                                      className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/30 transition-colors cursor-pointer"
                                    >
                                      Approve This Option
                                    </button>
                                  )}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {/* ── MONTHLY VIEW ── */}
      {activeView === 'monthly' && (
        <div className="space-y-5 animate-in fade-in duration-300">
          <div className="glass-panel p-5 rounded-2xl border border-purple-500/20 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-white mb-1 flex items-center gap-2">
                <CalendarDays className="w-4 h-4 text-purple-400" />
                30-Day Monthly Planning Horizon
              </h3>
              <p className="text-xs text-slate-400">
                Extends the optimizer to plan 30 days ahead — supports long-term maintenance cycles,
                annual OHE inspections, and tamping schedules.
              </p>
            </div>
            <button
              onClick={handleRunMonthly}
              disabled={monthlyLoading}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-gradient-to-r from-purple-500 to-indigo-600 hover:from-purple-400 hover:to-indigo-500 text-white flex items-center gap-2 shadow-lg shadow-purple-500/20 transition-all cursor-pointer disabled:opacity-50 flex-shrink-0 ml-4"
            >
              <CalendarDays className={`w-3.5 h-3.5 ${monthlyLoading ? 'animate-spin' : ''}`} />
              {monthlyLoading ? 'Planning 30 days…' : 'Run Monthly Plan'}
            </button>
          </div>

          {monthlyResult && (
            <>
              {/* Monthly KPIs */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                {[
                  { label: 'Blocks (30 days)', value: monthlyResult.planned_blocks.length, color: 'text-purple-400' },
                  { label: 'Tasks Scheduled', value: monthlyResult.tasks_scheduled, color: 'text-emerald-400' },
                  { label: 'Tasks Deferred', value: monthlyResult.tasks_deferred, color: 'text-amber-400' },
                  { label: 'Solve Time', value: `${monthlyResult.solve_time_seconds?.toFixed(1)}s`, color: 'text-cyan-400' },
                ].map(k => (
                  <div key={k.label} className="glass-panel rounded-xl p-4 border border-slate-700/50">
                    <div className="text-[9px] font-mono uppercase tracking-widest text-slate-500 mb-1">{k.label}</div>
                    <div className={`text-2xl font-black font-mono ${k.color}`}>{k.value}</div>
                  </div>
                ))}
              </div>

              {/* Monthly calendar grid */}
              <div className="glass-panel rounded-2xl border border-slate-700/50 overflow-hidden">
                <div className="px-5 py-3 border-b border-slate-800/60 flex items-center gap-2">
                  <CalendarDays className="w-4 h-4 text-purple-400" />
                  <span className="text-xs font-bold text-white">30-Day Block Calendar</span>
                  <span className="text-[10px] font-mono text-slate-500 ml-2">
                    {monthlyResult.planned_blocks.length} blocks across {[...new Set(monthlyResult.planned_blocks.map(b => b.date))].length} days
                  </span>
                </div>
                <div className="p-4">
                  {/* Group by week */}
                  {(() => {
                    const byDate: Record<string, typeof monthlyResult.planned_blocks> = {};
                    monthlyResult.planned_blocks.forEach(b => {
                      if (!byDate[b.date]) byDate[b.date] = [];
                      byDate[b.date].push(b);
                    });
                    return Object.entries(byDate).map(([d, blocks]) => (
                      <div key={d} className="flex items-center gap-3 py-2 border-b border-slate-800/40 last:border-0">
                        <div className="w-28 flex-shrink-0">
                          <div className="text-[10px] font-mono text-slate-400">
                            {new Date(d).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })}
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-1.5 flex-1">
                          {blocks.map(b => (
                            <div key={b.block_id}
                              className={`px-2 py-0.5 rounded text-[9px] font-mono border ${b.block_type === 'COMBINED'
                                  ? 'bg-cyan-950/40 border-cyan-500/40 text-cyan-300'
                                  : b.block_type === 'SIGNAL'
                                    ? 'bg-purple-950/40 border-purple-500/40 text-purple-300'
                                    : b.block_type === 'OHE'
                                      ? 'bg-amber-950/40 border-amber-500/40 text-amber-300'
                                      : 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300'
                                }`}
                            >
                              {b.explanation?.time_window ?? '—'} · {b.block_type}
                            </div>
                          ))}
                        </div>
                        <div className="text-[9px] font-mono text-slate-600 flex-shrink-0">
                          {blocks.length} block{blocks.length > 1 ? 's' : ''}
                        </div>
                      </div>
                    ));
                  })()}
                </div>
              </div>
            </>
          )}

          {!monthlyResult && !monthlyLoading && (
            <div className="glass-panel p-12 text-center rounded-2xl text-slate-500 border border-slate-800">
              Click "Run Monthly Plan" to generate a 30-day optimised block schedule.
            </div>
          )}
        </div>
      )}

      {/* ── AUDIT VIEW ── */}
      {activeView === 'audit' && (
        <div className="space-y-4 animate-in fade-in duration-300">
          {/* Stats row */}
          {auditStats && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[
                { label: 'Total Events', value: auditStats.total_events, color: 'text-cyan-400' },
                { label: 'Blocks Approved', value: auditStats.approved_blocks, color: 'text-emerald-400' },
                { label: 'Blocks Rejected', value: auditStats.rejected_blocks, color: 'text-red-400' },
                { label: 'Assessments Run', value: auditStats.assessments_run, color: 'text-purple-400' },
              ].map(k => (
                <div key={k.label} className="glass-panel rounded-xl p-4 border border-slate-700/50">
                  <div className="text-[9px] font-mono uppercase tracking-widest text-slate-500 mb-1">{k.label}</div>
                  <div className={`text-2xl font-black font-mono ${k.color}`}>{k.value}</div>
                </div>
              ))}
            </div>
          )}

          {/* Log table */}
          <div className="glass-panel rounded-2xl border border-slate-700/50 overflow-hidden">
            <div className="px-5 py-3 border-b border-slate-800/60 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ClipboardList className="w-4 h-4 text-cyan-400" />
                <span className="text-xs font-bold text-white">Audit Trail</span>
              </div>
              <div className="flex items-center gap-3">
                <select value={auditAction} onChange={e => setAuditAction(e.target.value)} className="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-[10px] text-slate-300 outline-none">
                  <option value="">All events</option>
                  <option value="APPROVE">Approvals</option>
                  <option value="REJECT">Rejections</option>
                  <option value="ASSESS">Assessments</option>
                </select>
                <button onClick={loadAudit} disabled={auditLoading}
                  className="text-[10px] font-mono text-slate-400 hover:text-cyan-400 transition-colors cursor-pointer disabled:opacity-40 flex items-center gap-1">
                  <Activity className={`w-3 h-3 ${auditLoading ? 'animate-spin' : ''}`} />Refresh
                </button>
              </div>
            </div>

            {auditLoading ? (
              <div className="p-8 text-center text-slate-500 text-xs font-mono">Loading audit records…</div>
            ) : auditLogs.length === 0 ? (
              <div className="p-8 text-center text-slate-500 text-xs font-mono">
                No audit events yet. Approve or reject a block to create the first entry.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[11px]">
                  <thead>
                    <tr className="border-b border-slate-800">
                      {['Timestamp', 'Action', 'Block ID', 'Actor', 'Reason', 'Document'].map(h => (
                        <th key={h} className="px-4 py-2.5 text-left text-[9px] font-mono uppercase tracking-wider text-slate-500">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.map((log, i) => (
                      <tr key={i} className="border-b border-slate-800/40 hover:bg-slate-800/20 transition-colors">
                        <td className="px-4 py-2.5 font-mono text-slate-400 whitespace-nowrap">
                          {new Date(log.timestamp).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'short' })}
                        </td>
                        <td className="px-4 py-2.5">
                          <span className={`px-2 py-0.5 rounded-full text-[9px] font-mono font-bold border ${log.action === 'APPROVE' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                              log.action === 'REJECT' ? 'bg-red-500/10 text-red-400 border-red-500/30' :
                                log.action === 'DEPT_APPROVE' ? 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30' :
                                  log.action === 'DRM_APPROVE' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                                    log.action === 'LOCK' ? 'bg-slate-700/80 text-slate-300 border-slate-600' :
                                      'bg-cyan-500/10 text-cyan-400 border-cyan-500/30'
                            }`}>
                            {log.action}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-white">{log.entity_id}</td>
                        <td className="px-4 py-2.5 text-slate-300">{log.actor}</td>
                        <td className="px-4 py-2.5 text-slate-400 max-w-xs truncate">{log.reason || '—'}</td>
                        <td className="px-4 py-2.5">
                          {log.action === 'APPROVE' ? (
                            <button
                              onClick={() => downloadAuditDocument(log.entity_id)}
                              disabled={downloadingAuditDocument !== null}
                              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-mono font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30 hover:bg-cyan-500/20 hover:text-cyan-100 transition-all cursor-pointer disabled:opacity-50 disabled:cursor-wait"
                            >
                              <FileText className="w-3 h-3" />
                              {downloadingAuditDocument === log.entity_id ? 'Generating…' : 'Export PDF'}
                            </button>
                          ) : <span className="text-slate-600">—</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── RL DASHBOARD VIEW ── */}
      {activeView === 'rl' && (
        <div className="animate-in fade-in duration-300">
          <RLDashboard />
        </div>
      )}

      {/* ── Approval Modal ── */}
      {approvalModal && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm"
          onClick={() => setApprovalModal(null)}>
          <div className="glass-panel rounded-2xl border border-slate-600/50 p-6 max-w-md w-full shadow-2xl"
            onClick={e => e.stopPropagation()}>
            <div className="flex items-center gap-3 mb-5">
              {approvalModal.type === 'approve'
                ? <div className="p-2 rounded-xl bg-emerald-500/10 border border-emerald-500/30"><ThumbsUp className="w-5 h-5 text-emerald-400" /></div>
                : <div className="p-2 rounded-xl bg-red-500/10 border border-red-500/30"><ThumbsDown className="w-5 h-5 text-red-400" /></div>
              }
              <div>
                <h3 className="text-sm font-bold text-white">
                  {approvalModal.type === 'approve'
                    ? `Approve Block (${approvalModal.level === 'DEPT' ? 'Department Head' : 'DRM'})`
                    : `Reject Block (${approvalModal.level === 'DEPT' ? 'Department Head' : 'DRM'})`}
                </h3>
                <div className="text-[10px] font-mono text-slate-500">{approvalModal.block.block_id}</div>
              </div>
              <button onClick={() => setApprovalModal(null)} className="ml-auto text-slate-500 hover:text-white cursor-pointer">
                <XCircle className="w-4 h-4" />
              </button>
            </div>

            {/* Block summary */}
            <div className="bg-slate-900/60 rounded-xl p-3 border border-slate-800 mb-4 text-xs">
              <div className="text-slate-400 mb-1">
                <span className="text-white font-mono">{approvalModal.block.corridor_id}</span>
                {' · '}{approvalModal.block.explanation?.time_window ?? '—'}
              </div>
              <div className="text-slate-500">
                {approvalModal.block.task_ids.length} tasks · {approvalModal.block.block_type}
                {approvalModal.block.block_type === 'COMBINED' && ' · Co-possession'}
              </div>
            </div>

            {/* Inspector name */}
            <div className="mb-3">
              <label className="text-[10px] font-mono text-slate-400 uppercase tracking-wider block mb-1">
                Inspector Name / ID *
              </label>
              <input
                type="text"
                value={approvalInspector}
                onChange={e => setApprovalInspector(e.target.value)}
                placeholder="e.g. SE/P.Way/KYN or Rajesh Kumar"
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 outline-none focus:border-cyan-500/60 transition-colors"
              />
            </div>

            {/* Reason/conditions */}
            <div className="mb-5">
              <label className="text-[10px] font-mono text-slate-400 uppercase tracking-wider block mb-1">
                {approvalModal.type === 'approve' ? 'Conditions (optional)' : 'Reason for rejection *'}
              </label>
              <textarea
                rows={3}
                value={approvalReason}
                onChange={e => setApprovalReason(e.target.value)}
                placeholder={
                  approvalModal.type === 'approve'
                    ? 'e.g. Ensure protection established before possession'
                    : 'e.g. Traffic constraints on that date, reschedule to next week'
                }
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 outline-none focus:border-cyan-500/60 transition-colors resize-none"
              />
            </div>

            <div className="flex gap-3">
              <button onClick={() => setApprovalModal(null)}
                className="flex-1 py-2 rounded-xl text-xs font-semibold text-slate-400 border border-slate-700 hover:text-white hover:border-slate-600 transition-all cursor-pointer">
                Cancel
              </button>
              <button
                onClick={submitApproval}
                disabled={approvalLoading || !approvalInspector.trim() || (approvalModal.type === 'reject' && !approvalReason.trim())}
                className={`flex-1 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer disabled:opacity-50 ${approvalModal.type === 'approve'
                    ? 'bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 border border-emerald-500/40'
                    : 'bg-red-500/20 hover:bg-red-500/30 text-red-400 border border-red-500/40'
                  }`}
              >
                {approvalLoading ? '…' : approvalModal.type === 'approve' ? 'Confirm Approval' : 'Confirm Rejection'}
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}

      {/* ── Recovery Decision Modal ── */}
      {decisionModal && createPortal(
        <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm"
          onClick={() => setDecisionModal(null)}>
          <div className="glass-panel rounded-2xl border border-slate-600/50 p-6 max-w-md w-full shadow-2xl"
            onClick={e => e.stopPropagation()}>
            <div className="flex items-center gap-3 mb-5">
              <div className={`p-2 rounded-xl border ${
                decisionModal.decision === 'APPROVED'
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  : decisionModal.decision === 'REJECTED'
                    ? 'bg-red-500/10 border-red-500/30 text-red-400'
                    : 'bg-amber-500/10 border-amber-500/30 text-amber-400'
              }`}>
                {decisionModal.decision === 'APPROVED' ? <Check className="w-5 h-5" /> : <X className="w-5 h-5" />}
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">
                  COA Recovery Decision: {decisionModal.decision.replace(/_/g, ' ')}
                </h3>
                <div className="text-[10px] font-mono text-slate-500">{decisionModal.proposal.proposal_id}</div>
              </div>
              <button onClick={() => setDecisionModal(null)} className="ml-auto text-slate-500 hover:text-white cursor-pointer">
                <XCircle className="w-4 h-4" />
              </button>
            </div>

            {/* Proposal summary */}
            <div className="bg-slate-900/60 rounded-xl p-3 border border-slate-800 mb-4 text-xs">
              <div className="text-slate-400 mb-1">
                <span className="text-white font-mono">{decisionModal.proposal.corridor_id}</span>
                {' · '}{decisionModal.proposal.action_type.replace(/_/g, ' ')}
              </div>
              <div className="text-slate-300 leading-snug">
                {decisionModal.proposal.reason}
              </div>
            </div>

            {decisionFeedback && (
              <div className={`mb-4 p-3 rounded-lg text-xs border ${
                decisionFeedback.type === 'success'
                  ? 'bg-emerald-950/30 border-emerald-500/30 text-emerald-300'
                  : 'bg-rose-950/30 border-rose-500/30 text-rose-300'
              }`}>
                {decisionFeedback.msg}
              </div>
            )}

            {/* Inspector Identity */}
            <div className="mb-3">
              <label className="text-[10px] font-mono text-slate-400 uppercase tracking-wider block mb-1">
                Authorizing Controller / Inspector Name *
              </label>
              <input
                type="text"
                value={decisionInspector}
                onChange={e => setDecisionInspector(e.target.value)}
                placeholder="e.g. Chief Controller / Section Controller (COA)"
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 outline-none focus:border-cyan-500/60 transition-colors"
              />
            </div>

            {/* Decision Reason */}
            <div className="mb-5">
              <label className="text-[10px] font-mono text-slate-400 uppercase tracking-wider block mb-1">
                Operational Rationale / Conditions *
              </label>
              <textarea
                rows={3}
                value={decisionReason}
                onChange={e => setDecisionReason(e.target.value)}
                placeholder="e.g. Approved due to urgent ultrasonic flaw detection finding; passenger regulation accepted."
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 outline-none focus:border-cyan-500/60 transition-colors resize-none"
              />
            </div>

            <div className="flex gap-3">
              <button
                onClick={() => setDecisionModal(null)}
                className="flex-1 py-2 rounded-xl text-xs font-semibold text-slate-400 border border-slate-700 hover:text-white hover:border-slate-600 transition-all cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmDecision}
                disabled={decisionSubmitting || !decisionInspector.trim() || !decisionReason.trim()}
                className={`flex-1 py-2 rounded-xl text-xs font-bold transition-all cursor-pointer disabled:opacity-50 ${
                  decisionModal.decision === 'APPROVED'
                    ? 'bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 border border-emerald-500/40'
                    : 'bg-red-500/20 hover:bg-red-500/30 text-red-400 border border-red-500/40'
                }`}
              >
                {decisionSubmitting ? 'Recording…' : `Confirm ${decisionModal.decision.replace(/_/g, ' ')}`}
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}

      {/* ── Dept Concurrence Sign-Off Modal ── */}
      {concurModal && createPortal(
        <div className="fixed inset-0 z-[9000] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="glass-panel w-full max-w-md rounded-2xl border border-cyan-500/30 bg-slate-900/95 p-6 shadow-2xl shadow-black/60">
            {/* Header */}
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="flex items-center gap-2 text-cyan-400">
                  <ShieldCheck className="w-4 h-4" />
                  <h3 className="text-sm font-bold">Department Concurrence</h3>
                </div>
                <p className="text-[10px] font-mono text-slate-500 mt-1">
                  COMBINED block · {concurModal.block.block_id}
                </p>
              </div>
              <button onClick={() => setConcurModal(null)} className="p-1.5 rounded-lg text-slate-500 hover:text-slate-300 hover:bg-slate-800 transition-colors cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Department badge */}
            <div className="mb-4 px-3 py-2 rounded-lg bg-cyan-950/30 border border-cyan-500/20">
              <div className="text-[9px] font-mono text-slate-500 uppercase tracking-widest mb-0.5">Recording concurrence for</div>
              <div className="text-sm font-bold text-cyan-300">
                {concurModal.department.replace('S_AND_T', 'S&T / Signals').replace('ENGINEERING', 'P-Way / Civil').replace('TRACTION', 'OHE / TRD')} Department
              </div>
            </div>

            {/* Officer name */}
            <div className="mb-3">
              <label className="text-[10px] font-mono text-slate-400 uppercase tracking-wider block mb-1">
                Concurring Officer Name *
              </label>
              <input
                type="text"
                value={concurOfficer}
                onChange={e => setConcurOfficer(e.target.value)}
                placeholder="e.g. JE Kumar / SSE Patil"
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 outline-none focus:border-cyan-500/60 transition-colors"
                autoFocus
              />
            </div>

            {/* Conditions */}
            <div className="mb-4">
              <label className="text-[10px] font-mono text-slate-400 uppercase tracking-wider block mb-1">
                Conditions / Notes <span className="text-slate-600">(optional)</span>
              </label>
              <textarea
                rows={2}
                value={concurConditions}
                onChange={e => setConcurConditions(e.target.value)}
                placeholder="Any department-specific conditions or safety notes…"
                className="w-full bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 outline-none focus:border-cyan-500/60 transition-colors resize-none"
              />
            </div>

            {/* Error */}
            {concurError && (
              <div className="mb-3 px-3 py-2 rounded-lg bg-red-950/40 border border-red-500/30 text-[11px] text-red-400">
                {concurError}
              </div>
            )}

            {/* Actions */}
            <div className="flex gap-2">
              <button
                onClick={() => setConcurModal(null)}
                className="flex-1 py-2 rounded-xl text-xs font-bold text-slate-400 bg-slate-800/60 hover:bg-slate-700/60 border border-slate-700 transition-all cursor-pointer"
              >
                Cancel
              </button>
              <button
                onClick={submitConcurrence}
                disabled={concurLoading || !concurOfficer.trim()}
                className="flex-1 py-2 rounded-xl text-xs font-bold bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {concurLoading ? 'Recording…' : '✓ Record Concurrence'}
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}

      {recoveryDetailProposal && (
        <RecoveryDetailModal
          proposal={recoveryDetailProposal}
          onClose={() => setRecoveryDetailProposal(null)}
        />
      )}

      {explainBlock && (
        <ExplainModal block={explainBlock} onClose={() => setExplainBlock(null)} />
      )}

      {/* Official Railway Circular — invisible in UI; captured by pdfExport for PDF generation */}
      {planResult && createPortal(
        <OfficialCircularPrintView planResult={planResult} />,
        document.body
      )}
    </div>
  );
}


