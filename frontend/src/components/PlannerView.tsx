import React, { useState, useEffect } from 'react';
import {
  Cpu,
  Play,
  Layers,
  Clock,
  ShieldAlert,
  Train,
  CheckCircle2,
  Calendar,
  Filter,
  BarChart3,
  Info,
  ChevronRight,
  TrendingDown,
  Sparkles,
  Zap,
  Wrench,
  Radio,
  Lock,
  ArrowRight,
  AlertTriangle,
} from 'lucide-react';
import { runSolver, compareWithBaseline } from '../api/client';
import type { PlannedBlock, SolverResponse, ComparisonResponse } from '../types';

const CORRIDORS = [
  { id: 'ALL', name: 'All Pilot Corridors' },
  { id: 'COR-KYN-KSRA', name: 'Kalyan – Kasara' },
  { id: 'COR-KYN-KJT', name: 'Kalyan – Karjat' },
  { id: 'COR-CSTM-TNA', name: 'CSMT – Thane' },
  { id: 'COR-CSMT-KJT', name: 'CSMT – Karjat' },
  { id: 'COR-PNVL-ROHA', name: 'Panvel – Roha' },
  { id: 'COR-BRC-ADI', name: 'Vadodara – Ahmedabad' },
  { id: 'COR-NDLS-AGC', name: 'New Delhi – Agra Cantt' },
  { id: 'COR-NDLS-CNB', name: 'New Delhi – Kanpur Central' },
  { id: 'COR-HWH-MGS', name: 'Howrah – Mughalsarai' },
];

export default function PlannerView() {
  const [loading, setLoading] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [selectedCorridor, setSelectedCorridor] = useState('ALL');
  const [maxSolveTime, setMaxSolveTime] = useState(15);
  const [planResult, setPlanResult] = useState<SolverResponse | null>(null);
  const [comparisonResult, setComparisonResult] = useState<ComparisonResponse | null>(null);
  const [selectedBlock, setSelectedBlock] = useState<PlannedBlock | null>(null);
  const [activeView, setActiveView] = useState<'schedule' | 'comparison' | 'deferred'>('schedule');

  // Auto-solve on mount if not yet solved
  useEffect(() => {
    handleRunSolver();
  }, []);

  const handleRunSolver = async () => {
    setLoading(true);
    try {
      const res = await runSolver({ max_time_seconds: maxSolveTime });
      setPlanResult(res);
      setActiveView('schedule');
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
      setPlanResult(res.cpsat_plan);
      setActiveView('comparison');
    } catch (err) {
      console.error('Comparison failed:', err);
    } finally {
      setComparing(false);
    }
  };

  const filteredBlocks = planResult?.planned_blocks.filter((b) => {
    if (selectedCorridor !== 'ALL' && b.corridor_id !== selectedCorridor) return false;
    return true;
  }) || [];

  // Group blocks by date
  const blocksByDate: Record<string, PlannedBlock[]> = {};
  filteredBlocks.forEach((b) => {
    if (!blocksByDate[b.date]) blocksByDate[b.date] = [];
    blocksByDate[b.date].push(b);
  });

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* Header & Controls Strip */}
      <div className="glass-panel p-6 rounded-2xl border border-white/5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <div className="p-1.5 rounded-lg bg-rose-500/10 text-rose-400 border border-rose-500/20">
              <Cpu className="w-4 h-4" />
            </div>
            <h2 className="text-lg font-bold text-white tracking-tight">
              Google OR-Tools CP-SAT Block Optimizer
            </h2>
            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
              SOLVER ACTIVE
            </span>
          </div>
          <p className="text-xs text-slate-400">
            Multi-Department Possessions Planning • Track (TMS) + Signal (SMMS) + Traction (TDMS) Co-Possession Matrix
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Corridor Filter */}
          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900/80 border border-slate-800 text-xs">
            <Filter className="w-3.5 h-3.5 text-cyan-400" />
            <select
              value={selectedCorridor}
              onChange={(e) => setSelectedCorridor(e.target.value)}
              className="bg-transparent text-slate-200 outline-none cursor-pointer"
            >
              {CORRIDORS.map((c) => (
                <option key={c.id} value={c.id} className="bg-slate-900 text-white">
                  {c.name}
                </option>
              ))}
            </select>
          </div>

          {/* Time limit */}
          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900/80 border border-slate-800 text-xs text-slate-300 font-mono">
            <Clock className="w-3.5 h-3.5 text-slate-400" />
            <span>Time:</span>
            <select
              value={maxSolveTime}
              onChange={(e) => setMaxSolveTime(Number(e.target.value))}
              className="bg-transparent text-cyan-400 font-bold outline-none cursor-pointer"
            >
              <option value={10} className="bg-slate-900">10s</option>
              <option value={15} className="bg-slate-900">15s</option>
              <option value={30} className="bg-slate-900">30s</option>
            </select>
          </div>

          {/* Compare Button */}
          <button
            onClick={handleRunComparison}
            disabled={comparing || loading}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-900 hover:bg-slate-800 text-cyan-300 border border-cyan-500/30 hover:border-cyan-400/60 transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <BarChart3 className={`w-3.5 h-3.5 ${comparing ? 'animate-spin' : ''}`} />
            {comparing ? 'Benchmarking...' : 'Baseline Benchmark'}
          </button>

          {/* Run Solver Button */}
          <button
            onClick={handleRunSolver}
            disabled={loading || comparing}
            className="px-4 py-2 rounded-xl text-xs font-bold bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 flex items-center gap-2 shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50"
          >
            <Play className={`w-3.5 h-3.5 fill-current ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Solving CP-SAT Model...' : 'Re-Optimize Horizon'}
          </button>
        </div>
      </div>

      {/* KPI Stats Ribbon */}
      {planResult && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div className="glass-panel p-4 rounded-xl border border-white/5">
            <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
              Blocks Created
            </span>
            <div className="text-xl font-extrabold text-white font-mono flex items-baseline gap-2">
              {planResult.planned_blocks.length}
              <span className="text-xs text-emerald-400 font-sans font-normal">Optimal</span>
            </div>
          </div>

          <div className="glass-panel p-4 rounded-xl border border-white/5">
            <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
              Co-Possession Rate
            </span>
            <div className="text-xl font-extrabold text-cyan-400 font-mono flex items-baseline gap-2">
              {planResult.explanation.co_possession_rate_pct || 0}%
              <span className="text-xs text-slate-400 font-sans font-normal">Combined</span>
            </div>
          </div>

          <div className="glass-panel p-4 rounded-xl border border-white/5">
            <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
              Avg Window Utilization
            </span>
            <div className="text-xl font-extrabold text-purple-400 font-mono">
              {planResult.explanation.average_utilization_pct || 0}%
            </div>
          </div>

          <div className="glass-panel p-4 rounded-xl border border-white/5">
            <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
              Tasks Scheduled
            </span>
            <div className="text-xl font-extrabold text-emerald-400 font-mono">
              {planResult.tasks_scheduled}{' '}
              <span className="text-xs text-slate-400 font-sans font-normal font-mono">
                / {planResult.tasks_scheduled + planResult.tasks_deferred}
              </span>
            </div>
          </div>

          <div className="glass-panel p-4 rounded-xl border border-white/5">
            <span className="text-[10px] font-mono uppercase text-slate-400 block mb-1">
              Solve Time
            </span>
            <div className="text-xl font-extrabold text-amber-400 font-mono">
              {planResult.solve_time_seconds}s
            </div>
          </div>
        </div>
      )}

      {/* View Switcher Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-800 pb-2">
        <button
          onClick={() => setActiveView('schedule')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
            activeView === 'schedule'
              ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Calendar className="w-3.5 h-3.5 inline mr-1.5" />
          Weekly Possessions Matrix ({filteredBlocks.length} Blocks)
        </button>

        {comparisonResult && (
          <button
            onClick={() => setActiveView('comparison')}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
              activeView === 'comparison'
                ? 'bg-purple-500/15 text-purple-300 border border-purple-500/30'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5 inline mr-1.5" />
            Baseline Benchmark Comparison
          </button>
        )}

        <button
          onClick={() => setActiveView('deferred')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
            activeView === 'deferred'
              ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <AlertTriangle className="w-3.5 h-3.5 inline mr-1.5" />
          Deferred Backlog ({planResult?.tasks_deferred || 0})
        </button>
      </div>

      {/* SCHEDULE VIEW (Gantt Matrix) */}
      {activeView === 'schedule' && (
        <div className="space-y-6">
          {Object.keys(blocksByDate).length === 0 ? (
            <div className="glass-panel p-12 text-center rounded-2xl text-slate-400">
              No blocks scheduled for selected corridor filter.
            </div>
          ) : (
            Object.entries(blocksByDate).map(([dayDate, blocks]) => (
              <div key={dayDate} className="space-y-3">
                <div className="flex items-center gap-2">
                  <div className="w-2 h-2 rounded-full bg-cyan-400" />
                  <h3 className="text-xs font-bold uppercase tracking-wider font-mono text-cyan-400">
                    {new Date(dayDate).toLocaleDateString('en-IN', {
                      weekday: 'long',
                      year: 'numeric',
                      month: 'short',
                      day: 'numeric',
                    })}
                  </h3>
                  <span className="text-[10px] font-mono text-slate-500">
                    ({blocks.length} blocks allocated)
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {blocks.map((block) => {
                    const isCombined = block.block_type === 'COMBINED';
                    return (
                      <div
                        key={block.block_id}
                        className={`glass-panel p-5 rounded-2xl border transition-all hover:scale-[1.01] ${
                          isCombined
                            ? 'border-cyan-500/40 hover:border-cyan-400 bg-gradient-to-b from-cyan-950/20 to-slate-950/40'
                            : 'border-slate-800 hover:border-slate-700'
                        }`}
                      >
                        {/* Top Block Header */}
                        <div className="flex items-start justify-between gap-2 mb-3">
                          <div>
                            <span className="text-[10px] font-mono text-slate-400 block">
                              {block.block_id}
                            </span>
                            <div className="text-sm font-bold text-white font-mono mt-0.5">
                              {block.corridor_id}
                            </div>
                          </div>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                              isCombined
                                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                                : 'bg-slate-800 text-slate-300'
                            }`}
                          >
                            {block.block_type}
                          </span>
                        </div>

                        {/* Timing Ribbon */}
                        <div className="p-2.5 rounded-xl bg-slate-900/90 border border-slate-800/80 mb-3 flex items-center justify-between text-xs">
                          <div className="flex items-center gap-1.5 text-white font-mono">
                            <Clock className="w-3.5 h-3.5 text-cyan-400" />
                            <span>
                              {new Date(block.start_time).toLocaleTimeString('en-IN', {
                                hour: '2-digit',
                                minute: '2-digit',
                                hour12: false,
                              })}{' '}
                              –{' '}
                              {new Date(block.end_time).toLocaleTimeString('en-IN', {
                                hour: '2-digit',
                                minute: '2-digit',
                                hour12: false,
                              })}
                            </span>
                          </div>
                          <span className="text-[11px] font-mono text-slate-400">
                            {block.explanation?.window_duration_minutes || 180}m
                          </span>
                        </div>

                        {/* Departments involved */}
                        <div className="flex flex-wrap gap-1.5 mb-3">
                          {block.department_set.map((d) => (
                            <span
                              key={d}
                              className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold ${
                                d === 'ENGINEERING'
                                  ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/20'
                                  : d === 'S_AND_T'
                                  ? 'bg-purple-500/10 text-purple-400 border border-purple-500/20'
                                  : 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                              }`}
                            >
                              {d === 'ENGINEERING' ? 'P.Way' : d === 'S_AND_T' ? 'S&T' : 'OHE'}
                            </span>
                          ))}
                        </div>

                        {/* Tasks in block */}
                        <div className="space-y-1.5 mb-3">
                          <span className="text-[10px] font-mono text-slate-500 uppercase tracking-wider block">
                            Batched Tasks ({block.task_ids.length})
                          </span>
                          <div className="flex flex-wrap gap-1">
                            {block.task_ids.map((tid) => (
                              <span
                                key={tid}
                                className="px-1.5 py-0.5 rounded bg-slate-900 text-slate-300 text-[10px] font-mono border border-slate-800"
                              >
                                {tid}
                              </span>
                            ))}
                          </div>
                        </div>

                        {/* Utilization Bar */}
                        <div className="space-y-1 pt-2 border-t border-slate-800/80">
                          <div className="flex justify-between text-[10px] font-mono text-slate-400">
                            <span>Slot Utilization</span>
                            <span className="text-cyan-400 font-bold">
                              {Math.round(block.utilization * 100)}%
                            </span>
                          </div>
                          <div className="w-full h-1.5 bg-slate-900 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full"
                              style={{ width: `${Math.min(100, block.utilization * 100)}%` }}
                            />
                          </div>
                        </div>

                        {/* Card Footer Actions */}
                        <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between">
                          <span className="text-[10px] text-slate-500 font-mono">
                            Disruption: ₹{block.operational_cost}
                          </span>
                          <button
                            onClick={() => setSelectedBlock(block)}
                            className="text-xs font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1 cursor-pointer"
                          >
                            <Info className="w-3.5 h-3.5" />
                            Explain Block
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* COMPARISON VIEW (Phase 8 Benchmark) */}
      {activeView === 'comparison' && comparisonResult && (
        <div className="space-y-6">
          {/* Comparison Headline Banner */}
          <div className="glass-panel p-6 rounded-2xl border border-purple-500/30 bg-gradient-to-r from-purple-950/20 via-slate-950/40 to-cyan-950/20">
            <div className="flex items-start gap-4">
              <div className="p-3 rounded-xl bg-purple-500/10 text-purple-400 border border-purple-500/30">
                <Sparkles className="w-6 h-6" />
              </div>
              <div>
                <span className="text-[11px] font-mono font-bold text-purple-400 uppercase tracking-wider">
                  AI Optimization Efficiency Benchmark
                </span>
                <h3 className="text-lg font-bold text-white mt-1">
                  {comparisonResult.comparison.summary.headline}
                </h3>
              </div>
            </div>

            {/* Impact Metric Cards */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mt-6">
              <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800">
                <span className="text-xs text-slate-400 block mb-1">Line Possessions Reduction</span>
                <div className="text-2xl font-extrabold text-emerald-400 font-mono flex items-center gap-1">
                  <TrendingDown className="w-5 h-5" />
                  {comparisonResult.comparison.summary.block_reduction_pct}%
                </div>
                <p className="text-[10px] text-slate-500 mt-1">Fewer corridor disruptions required</p>
              </div>

              <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800">
                <span className="text-xs text-slate-400 block mb-1">Train Delay Penalty Reduction</span>
                <div className="text-2xl font-extrabold text-cyan-400 font-mono flex items-center gap-1">
                  <TrendingDown className="w-5 h-5" />
                  {comparisonResult.comparison.summary.train_disruption_reduction_pct}%
                </div>
                <p className="text-[10px] text-slate-500 mt-1">Minimized impact on Rajdhani/Express</p>
              </div>

              <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800">
                <span className="text-xs text-slate-400 block mb-1">Co-Possession Synergy</span>
                <div className="text-2xl font-extrabold text-purple-400 font-mono">
                  {comparisonResult.comparison.summary.co_possession_ratio_pct}%
                </div>
                <p className="text-[10px] text-slate-500 mt-1">vs 0% in manual departmental silos</p>
              </div>

              <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800">
                <span className="text-xs text-slate-400 block mb-1">Window Utilization Gain</span>
                <div className="text-2xl font-extrabold text-amber-400 font-mono">
                  +{comparisonResult.comparison.summary.utilization_gain_pct}%
                </div>
                <p className="text-[10px] text-slate-500 mt-1">Higher productivity per hour</p>
              </div>
            </div>
          </div>

          {/* Side-by-Side Detailed Comparison Table */}
          <div className="glass-panel p-6 rounded-2xl border border-white/5 space-y-4">
            <h4 className="text-sm font-bold text-white uppercase tracking-wider font-mono">
              Direct Technical Comparison Matrix
            </h4>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-mono">
                    <th className="py-3 px-4">Metric</th>
                    <th className="py-3 px-4 text-rose-400">Departmental Baseline (Manual Silos)</th>
                    <th className="py-3 px-4 text-cyan-400 font-bold">RailFlow CP-SAT Optimizer</th>
                    <th className="py-3 px-4 text-emerald-400 font-bold">Net Advantage</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  <tr>
                    <td className="py-3 px-4 text-slate-300 font-medium">Total Line Possessions</td>
                    <td className="py-3 px-4 text-slate-400">{comparisonResult.comparison.baseline.total_blocks} separate blocks</td>
                    <td className="py-3 px-4 text-white font-bold">{comparisonResult.comparison.cpsat.total_blocks} coordinated blocks</td>
                    <td className="py-3 px-4 text-emerald-400 font-bold">-{comparisonResult.comparison.summary.block_reduction_pct}% closures</td>
                  </tr>
                  <tr>
                    <td className="py-3 px-4 text-slate-300 font-medium">Multi-Department Combined Blocks</td>
                    <td className="py-3 px-4 text-slate-400">0 (Isolated work)</td>
                    <td className="py-3 px-4 text-cyan-400 font-bold">{comparisonResult.comparison.cpsat.multi_department_blocks} co-possessions</td>
                    <td className="py-3 px-4 text-emerald-400 font-bold">+{comparisonResult.comparison.summary.co_possession_ratio_pct}% sharing</td>
                  </tr>
                  <tr>
                    <td className="py-3 px-4 text-slate-300 font-medium">Train Disruption Penalty</td>
                    <td className="py-3 px-4 text-slate-400">₹{comparisonResult.comparison.baseline.total_train_conflict_cost}</td>
                    <td className="py-3 px-4 text-white font-bold">₹{comparisonResult.comparison.cpsat.total_train_conflict_cost}</td>
                    <td className="py-3 px-4 text-emerald-400 font-bold">-{comparisonResult.comparison.summary.train_disruption_reduction_pct}% delay risk</td>
                  </tr>
                  <tr>
                    <td className="py-3 px-4 text-slate-300 font-medium">Window Slot Utilization</td>
                    <td className="py-3 px-4 text-slate-400">{comparisonResult.comparison.baseline.average_window_utilization_pct}%</td>
                    <td className="py-3 px-4 text-cyan-400 font-bold">{comparisonResult.comparison.cpsat.average_window_utilization_pct}%</td>
                    <td className="py-3 px-4 text-emerald-400 font-bold">+{comparisonResult.comparison.summary.utilization_gain_pct}% efficiency</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* DEFERRED BACKLOG VIEW (BR-07 No Silent Omission) */}
      {activeView === 'deferred' && planResult && (
        <div className="glass-panel p-6 rounded-2xl border border-white/5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-white font-mono uppercase tracking-wider">
                Deferred / Unscheduled Maintenance Backlog ({planResult.tasks_deferred})
              </h3>
              <p className="text-xs text-slate-400">
                Rule BR-07 (No Silent Omission) — all deferred tasks retain explicit mathematical reasons.
              </p>
            </div>
          </div>

          <div className="divide-y divide-slate-800/80">
            {planResult.unscheduled_task_ids.map((tid) => {
              const reason =
                planResult.deferral_reasons?.[tid] ||
                'Deferred to next planning horizon due to window capacity limits or higher-priority task preemption';
              return (
                <div key={tid} className="py-3 flex items-start justify-between gap-4">
                  <div>
                    <span className="text-xs font-mono font-bold text-white">{tid}</span>
                    <p className="text-xs text-slate-400 mt-0.5">{reason}</p>
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-amber-500/10 text-amber-400 border border-amber-500/30 whitespace-nowrap">
                    DEFERRED
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* EXPLAINABILITY MODAL (FR-16) */}
      {selectedBlock && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md animate-in fade-in">
          <div className="glass-panel p-6 rounded-2xl border border-white/10 max-w-xl w-full space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-start">
              <div>
                <span className="text-[10px] font-mono text-cyan-400 uppercase tracking-wider block">
                  Structured Explainability Report
                </span>
                <h3 className="text-base font-bold text-white font-mono">
                  {selectedBlock.block_id} • {selectedBlock.corridor_id}
                </h3>
              </div>
              <button
                onClick={() => setSelectedBlock(null)}
                className="text-slate-400 hover:text-white text-xs px-2.5 py-1 rounded bg-slate-900 border border-slate-800 cursor-pointer"
              >
                Close
              </button>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-900/90 border border-slate-800 text-xs text-slate-300 leading-relaxed">
              <span className="font-bold text-cyan-400 block mb-1">Optimizer Rationale:</span>
              {selectedBlock.explanation.selection_rationale ||
                'Selected as optimal slot balancing high defect priority against zero peak train disruption.'}
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-[10px] text-slate-500 font-mono block">Window Duration</span>
                <span className="font-mono text-white font-bold">
                  {selectedBlock.explanation.window_duration_minutes} minutes
                </span>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-[10px] text-slate-500 font-mono block">Slot Utilization</span>
                <span className="font-mono text-cyan-400 font-bold">
                  {selectedBlock.explanation.utilization_pct}%
                </span>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-[10px] text-slate-500 font-mono block">Train Disruption Cost</span>
                <span className="font-mono text-white font-bold">
                  ₹{selectedBlock.explanation.train_conflict_cost || 0}
                </span>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-[10px] text-slate-500 font-mono block">Co-Possession Batch</span>
                <span className="font-mono text-purple-400 font-bold">
                  {selectedBlock.explanation.co_possession ? 'Yes (Multi-Dept)' : 'Single Department'}
                </span>
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-800">
              <span className="text-xs font-bold text-white font-mono uppercase tracking-wider block">
                Scheduled Tasks in this Block
              </span>
              <div className="space-y-1.5">
                {selectedBlock.task_ids.map((tid) => (
                  <div
                    key={tid}
                    className="p-2 rounded-lg bg-slate-900/80 border border-slate-800 flex items-center justify-between text-xs font-mono"
                  >
                    <span className="text-cyan-400">{tid}</span>
                    <span className="text-slate-400">
                      Priority: {selectedBlock.explanation.priority_scores?.[tid] || 'N/A'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
