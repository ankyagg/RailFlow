/**
 * RLDashboard.tsx
 *
 * Full-featured dashboard for the RL-based block scheduler.
 * Features:
 *  - Solver status card (CP-SAT + RL availability)
 *  - Run RL Scheduler button
 *  - 3-way comparison (Baseline vs CP-SAT vs RL)
 *  - Model registry viewer + activation control
 *  - Training trigger (BC + PPO)
 *  - Live result metrics display
 */

import React, { useState, useEffect, useCallback } from "react";
import {
  Brain, Cpu, Zap, Play, RefreshCw, CheckCircle2,
  XCircle, ChevronDown, ChevronUp, AlertTriangle,
  Activity, Database, GitMerge, TrendingUp, TrendingDown,
  FlaskConical, ArrowRight, Clock, Shield, Server,
  Layers, Star, RotateCcw, Info,
} from "lucide-react";
import {
  getSolverStatus, runRLSolver, compareRLvsCPSAT,
  listRLModels, activateRLModel, triggerRLTraining,
} from "../api/client";

// ── Types ─────────────────────────────────────────────────────────────────

interface RLModelVersion {
  model_id: string;
  version: string;
  algorithm: string;
  training_stage: string;
  training_episodes: number;
  training_scenarios: number;
  evaluation_metrics: Record<string, number>;
  model_path: string;
  model_type: string;
  is_active: boolean;
}

interface SolverStatus {
  status: string;
  cpsat_available: boolean;
  rl_active_model: RLModelVersion | null;
}

interface ComparisonResult {
  baseline: Record<string, number>;
  cpsat: Record<string, number>;
  rl: Record<string, number>;
  winner: string;
  improvements: Record<string, number>;
}

type RunPhase = "idle" | "running" | "done" | "error";

// ── Utility atoms ─────────────────────────────────────────────────────────

function Badge({ children, color = "slate" }: { children: React.ReactNode; color?: string }) {
  const map: Record<string, string> = {
    green:  "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
    amber:  "bg-amber-500/15   text-amber-400   border-amber-500/30",
    blue:   "bg-blue-500/15    text-blue-400    border-blue-500/30",
    purple: "bg-purple-500/15  text-purple-400  border-purple-500/30",
    rose:   "bg-rose-500/15    text-rose-400    border-rose-500/30",
    slate:  "bg-slate-700/50   text-slate-400   border-slate-600/40",
    cyan:   "bg-cyan-500/15    text-cyan-400    border-cyan-500/30",
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono border ${map[color] ?? map.slate}`}>
      {children}
    </span>
  );
}

function Spinner() {
  return (
    <svg className="animate-spin w-4 h-4" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" strokeDasharray="60 20" />
    </svg>
  );
}

function MetricBar({ label, value, max, color }: { label: string; value: number; max: number; color: string }) {
  const pct = Math.min((value / max) * 100, 100);
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-[10px] font-mono text-slate-400">
        <span>{label}</span>
        <span className="text-slate-300">{value.toFixed(1)}</span>
      </div>
      <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-700 ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

// ── StatusCard ─────────────────────────────────────────────────────────────

function StatusCard({ status }: { status: SolverStatus | null }) {
  if (!status) return (
    <div className="glass-panel rounded-xl p-4 border border-slate-700/50 animate-pulse">
      <div className="h-4 bg-slate-800 rounded w-32 mb-2" />
      <div className="h-3 bg-slate-800 rounded w-48" />
    </div>
  );
  return (
    <div className="glass-panel rounded-xl p-4 border border-slate-700/50">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <Server className="w-4 h-4 text-slate-400" />
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-widest">Solver Status</span>
        </div>
        <Badge color={status.status === "ok" ? "green" : "amber"}>
          {status.status === "ok" ? <CheckCircle2 className="w-2.5 h-2.5" /> : <AlertTriangle className="w-2.5 h-2.5" />}
          {status.status.toUpperCase()}
        </Badge>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="flex items-center gap-2 p-2.5 rounded-lg bg-slate-800/40 border border-slate-700/40">
          <Cpu className={`w-4 h-4 ${status.cpsat_available ? "text-emerald-400" : "text-rose-400"}`} />
          <div>
            <div className="text-[9px] text-slate-500 uppercase font-mono">Optimizer</div>
            <div className={`text-xs font-semibold ${status.cpsat_available ? "text-emerald-400" : "text-rose-400"}`}>
              {status.cpsat_available ? "AVAILABLE" : "UNAVAILABLE"}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2 p-2.5 rounded-lg bg-slate-800/40 border border-slate-700/40">
          <Brain className={`w-4 h-4 ${status.rl_active_model ? "text-purple-400" : "text-slate-500"}`} />
          <div>
            <div className="text-[9px] text-slate-500 uppercase font-mono">RL Model</div>
            <div className={`text-xs font-semibold ${status.rl_active_model ? "text-purple-400" : "text-slate-400"}`}>
              {status.rl_active_model ? status.rl_active_model.algorithm : "NOT TRAINED"}
            </div>
          </div>
        </div>
      </div>
      {status.rl_active_model && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          <Badge color="purple"><Brain className="w-2.5 h-2.5" /> v{status.rl_active_model.version}</Badge>
          <Badge color="cyan"><Activity className="w-2.5 h-2.5" /> {status.rl_active_model.training_stage}</Badge>
          <Badge color="slate">{status.rl_active_model.training_episodes} episodes</Badge>
        </div>
      )}
    </div>
  );
}

// ── RunnerCard ─────────────────────────────────────────────────────────────

function RunnerCard({ onRunRL, onCompare, phase, comparePhase }: {
  onRunRL: () => void; onCompare: () => void;
  phase: RunPhase; comparePhase: RunPhase;
}) {
  return (
    <div className="glass-panel rounded-xl p-4 border border-slate-700/50">
      <div className="flex items-center gap-2 mb-4">
        <Zap className="w-4 h-4 text-amber-400" />
        <span className="text-xs font-semibold text-slate-300 uppercase tracking-widest">Run Scheduler</span>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="space-y-2">
          <div className="text-[10px] text-slate-500 font-mono">PRIMARY — RL Agent</div>
          <button id="btn-run-rl-solver" onClick={onRunRL} disabled={phase === "running"}
            className={`w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-lg text-xs font-semibold transition-all duration-200
              ${phase === "running" ? "bg-purple-500/10 border border-purple-500/30 text-purple-400 cursor-not-allowed"
                : "bg-gradient-to-r from-purple-600 to-violet-600 hover:from-purple-500 hover:to-violet-500 text-white shadow-lg shadow-purple-500/20"}`}>
            {phase === "running" ? <><Spinner /> Scheduling…</> :
             phase === "done"    ? <><CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> Done</> :
             phase === "error"   ? <><XCircle className="w-3.5 h-3.5 text-rose-400" /> Retry RL</> :
             <><Brain className="w-3.5 h-3.5" /> Run RL Planner</>}
          </button>
        </div>
        <div className="space-y-2">
          <div className="text-[10px] text-slate-500 font-mono">3-WAY BENCHMARK</div>
          <button id="btn-compare-rl-cpsat" onClick={onCompare} disabled={comparePhase === "running"}
            className={`w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-lg text-xs font-semibold transition-all duration-200
              ${comparePhase === "running" ? "bg-blue-500/10 border border-blue-500/30 text-blue-400 cursor-not-allowed"
                : "bg-slate-800 hover:bg-slate-700 border border-slate-600/50 text-slate-300 hover:text-white"}`}>
            {comparePhase === "running" ? <><Spinner /> Comparing…</> : <><GitMerge className="w-3.5 h-3.5" /> RL vs Optimizer</>}
          </button>
          <div className="text-[9px] text-slate-600 font-mono text-center">Baseline + Optimizer + RL</div>
        </div>
      </div>
    </div>
  );
}

// ── ResultMetrics ──────────────────────────────────────────────────────────

function ResultMetrics({ result }: { result: Record<string, unknown> | null }) {
  if (!result) return null;
  const schedulerType = result.scheduler_type as string | undefined;
  const fallback = result.fallback_triggered as boolean | undefined;
  const blocks = result.blocks_produced as number | undefined;
  const tasks = result.tasks_scheduled as number | undefined;
  const deferred = result.tasks_deferred as number | undefined;
  const wallSecs = result.solver_wall_seconds as number | undefined;
  const status = result.status as string | undefined;
  const objVal = result.objective_value as number | undefined;
  return (
    <div className="glass-panel rounded-xl p-4 border border-emerald-500/20">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-widest">Last RL Run</span>
        </div>
        <div className="flex gap-1.5">
          {schedulerType && <Badge color={schedulerType.startsWith("RL") ? "purple" : "amber"}><Brain className="w-2.5 h-2.5" /> {schedulerType}</Badge>}
          {fallback && <Badge color="amber"><AlertTriangle className="w-2.5 h-2.5" /> fallback</Badge>}
          {status && <Badge color={status === "OPTIMAL" ? "green" : "blue"}>{status}</Badge>}
        </div>
      </div>
      <div className="grid grid-cols-4 gap-2">
        {[
          { label: "Blocks", value: blocks ?? 0, icon: <Layers className="w-3 h-3" />, color: "text-cyan-400" },
          { label: "Scheduled", value: tasks ?? 0, icon: <CheckCircle2 className="w-3 h-3" />, color: "text-emerald-400" },
          { label: "Deferred", value: deferred ?? 0, icon: <Clock className="w-3 h-3" />, color: "text-amber-400" },
          { label: "Wall s", value: +(wallSecs ?? 0).toFixed(1), icon: <Activity className="w-3 h-3" />, color: "text-slate-400" },
        ].map(({ label, value, icon, color }) => (
          <div key={label} className="bg-slate-800/50 rounded-lg p-2 text-center border border-slate-700/30">
            <div className={`flex justify-center mb-1 ${color}`}>{icon}</div>
            <div className={`text-lg font-bold font-mono ${color}`}>{value}</div>
            <div className="text-[9px] text-slate-500 uppercase font-mono">{label}</div>
          </div>
        ))}
      </div>
      {typeof objVal === "number" && (
        <div className="mt-3">
          <MetricBar label="Objective Score" value={objVal} max={Math.max(objVal * 1.2, 100)} color="bg-purple-500" />
        </div>
      )}
    </div>
  );
}

// ── ComparisonPanel ────────────────────────────────────────────────────────

function ComparisonPanel({ data }: { data: ComparisonResult | null }) {
  if (!data) return null;
  const schedulers = ["baseline", "cpsat", "rl"] as const;
  const metricKeys = Object.keys(data.baseline ?? {}).filter(k =>
    ["tasks_scheduled", "blocks_produced", "objective_value", "solve_time_seconds"].includes(k)
  );
  const labels: Record<string, string> = {
    tasks_scheduled: "Tasks Scheduled",
    blocks_produced: "Blocks Produced",
    objective_value: "Objective Score",
    solve_time_seconds: "Solve Time (s)",
  };
  const colColors: Record<string, { header: string; bar: string }> = {
    baseline: { header: "text-slate-400",  bar: "bg-slate-500" },
    cpsat:    { header: "text-cyan-400",   bar: "bg-cyan-500"  },
    rl:       { header: "text-purple-400", bar: "bg-purple-500"},
  };
  return (
    <div className="glass-panel rounded-xl p-4 border border-blue-500/20">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <GitMerge className="w-4 h-4 text-blue-400" />
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-widest">3-Way Comparison</span>
        </div>
        {data.winner && (
          <Badge color={data.winner === "rl" ? "purple" : data.winner === "cpsat" ? "cyan" : "slate"}>
            <Star className="w-2.5 h-2.5" /> Winner: {data.winner.toUpperCase()}
          </Badge>
        )}
      </div>
      <div className="grid grid-cols-4 gap-2 mb-3">
        <div className="text-[9px] text-slate-600 font-mono uppercase">Metric</div>
        {schedulers.map(s => (
          <div key={s} className={`text-[10px] font-bold font-mono uppercase text-center ${colColors[s].header}`}>
            {s === "baseline" ? "Baseline" : s === "cpsat" ? "Optimizer" : "🧠 RL"}
          </div>
        ))}
      </div>
      <div className="space-y-2">
        {metricKeys.map(mk => {
          const vals = schedulers.map(s => (data[s]?.[mk] as number) ?? 0);
          const maxVal = Math.max(...vals, 0.001);
          return (
            <div key={mk} className="grid grid-cols-4 gap-2 items-center py-1.5 border-b border-slate-800/50 last:border-0">
              <div className="text-[10px] text-slate-400 font-mono">{labels[mk] ?? mk}</div>
              {schedulers.map((s, i) => {
                const v = vals[i];
                const isWinner = data.winner === s;
                return (
                  <div key={s} className="flex flex-col items-center gap-1">
                    <span className={`text-xs font-bold font-mono ${isWinner ? colColors[s].header : "text-slate-300"}`}>
                      {Number.isInteger(v) ? v : v.toFixed(2)}
                    </span>
                    <div className="w-full h-1 bg-slate-800 rounded-full overflow-hidden">
                      <div className={`h-full rounded-full ${colColors[s].bar} transition-all duration-700`}
                        style={{ width: `${(v / maxVal) * 100}%`, opacity: isWinner ? 1 : 0.5 }} />
                    </div>
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
      {data.improvements && Object.keys(data.improvements).length > 0 && (
        <div className="mt-3 p-2.5 rounded-lg bg-purple-500/5 border border-purple-500/15">
          <div className="text-[9px] text-purple-400 font-mono uppercase mb-2">RL Improvements vs Baseline</div>
          <div className="flex flex-wrap gap-3">
            {Object.entries(data.improvements).map(([k, v]) => (
              <div key={k} className="flex items-center gap-1">
                {v >= 0 ? <TrendingUp className="w-3 h-3 text-emerald-400" /> : <TrendingDown className="w-3 h-3 text-rose-400" />}
                <span className="text-[10px] font-mono text-slate-300">{labels[k] ?? k}:</span>
                <span className={`text-[10px] font-bold font-mono ${v >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                  {v >= 0 ? "+" : ""}{typeof v === "number" ? v.toFixed(1) : String(v)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── ModelRegistry ──────────────────────────────────────────────────────────

function ModelRegistry({ models, onRefresh, onActivate, activating }: {
  models: RLModelVersion[];
  onRefresh: () => void;
  onActivate: (id: string) => void;
  activating: string | null;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="glass-panel rounded-xl border border-slate-700/50">
      <button onClick={() => setExpanded(e => !e)} className="w-full flex items-center justify-between p-4">
        <div className="flex items-center gap-2">
          <Database className="w-4 h-4 text-slate-400" />
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-widest">Model Registry</span>
          <Badge color={models.length > 0 ? "purple" : "slate"}>{models.length} models</Badge>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={e => { e.stopPropagation(); onRefresh(); }}
            className="p-1 rounded-md hover:bg-slate-700/50 text-slate-500 hover:text-slate-300 transition-colors">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          {expanded ? <ChevronUp className="w-3.5 h-3.5 text-slate-500" /> : <ChevronDown className="w-3.5 h-3.5 text-slate-500" />}
        </div>
      </button>
      {expanded && (
        <div className="px-4 pb-4 space-y-2">
          {models.length === 0 ? (
            <div className="text-center py-6">
              <Brain className="w-8 h-8 text-slate-700 mx-auto mb-2" />
              <div className="text-xs text-slate-500 font-mono">No trained models yet.</div>
              <div className="text-[10px] text-slate-600 mt-1">Run the Training Pipeline below.</div>
            </div>
          ) : models.map(m => (
            <div key={m.model_id} className={`p-3 rounded-lg border transition-all ${
              m.is_active ? "bg-purple-500/10 border-purple-500/30" : "bg-slate-800/40 border-slate-700/40 hover:border-slate-600/50"}`}>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2 flex-wrap">
                  {m.is_active && <Star className="w-3 h-3 text-purple-400 fill-purple-400" />}
                  <span className="text-xs font-mono font-semibold text-slate-200">{m.algorithm}</span>
                  <Badge color={m.is_active ? "purple" : "slate"}>v{m.version}</Badge>
                  <Badge color={m.training_stage === "rl_finetuned" ? "cyan" : "blue"}>{m.training_stage}</Badge>
                </div>
                {!m.is_active ? (
                  <button onClick={() => onActivate(m.model_id)} disabled={activating === m.model_id}
                    className="text-[10px] font-mono px-2 py-1 rounded-md bg-purple-600/20 hover:bg-purple-600/40 text-purple-400 border border-purple-500/30 transition-colors flex items-center gap-1 disabled:opacity-50">
                    {activating === m.model_id ? <Spinner /> : <ArrowRight className="w-2.5 h-2.5" />} Activate
                  </button>
                ) : (
                  <Badge color="green"><CheckCircle2 className="w-2.5 h-2.5" /> ACTIVE</Badge>
                )}
              </div>
              <div className="text-[10px] font-mono text-slate-500">
                {m.training_episodes} episodes · {m.training_scenarios} scenarios · {m.model_type}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── TrainingPanel ──────────────────────────────────────────────────────────

function TrainingPanel() {
  const [expanded, setExpanded] = useState(false);
  const [stage, setStage] = useState<"bc" | "rl" | "both">("both");
  const [scenarios, setScenarios] = useState(10);
  const [epochs, setEpochs] = useState(5);
  const [timesteps, setTimesteps] = useState(10000);
  const [phase, setPhase] = useState<RunPhase>("idle");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleTrain = async () => {
    setPhase("running"); setError(null);
    try {
      const res = await triggerRLTraining({ stage, num_scenarios: scenarios, bc_epochs: epochs, ppo_timesteps: timesteps });
      setResult(res.results ?? res);
      setPhase("done");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
      setPhase("error");
    }
  };

  return (
    <div className="glass-panel rounded-xl border border-slate-700/50">
      <button onClick={() => setExpanded(e => !e)} className="w-full flex items-center justify-between p-4">
        <div className="flex items-center gap-2">
          <FlaskConical className="w-4 h-4 text-amber-400" />
          <span className="text-xs font-semibold text-slate-300 uppercase tracking-widest">Training Pipeline</span>
          <Badge color="amber">Admin only</Badge>
        </div>
        {expanded ? <ChevronUp className="w-3.5 h-3.5 text-slate-500" /> : <ChevronDown className="w-3.5 h-3.5 text-slate-500" />}
      </button>
      {expanded && (
        <div className="px-4 pb-4 space-y-4">
          <div className="flex gap-2 p-2.5 rounded-lg bg-amber-500/5 border border-amber-500/15">
            <Info className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
            <div className="text-[10px] text-amber-300/80 font-mono leading-relaxed">
              Stage 1 (BC): Supervised pretraining on optimizer expert solutions.<br />
              Stage 2 (RL): MaskablePPO fine-tuning with safety-aware action masking.
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[9px] font-mono text-slate-500 uppercase mb-1.5">Stage</label>
              <select value={stage} onChange={e => setStage(e.target.value as typeof stage)}
                className="w-full bg-slate-800 border border-slate-700/50 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none focus:border-purple-500/50">
                <option value="bc">Behavior Cloning only</option>
                <option value="rl">MaskablePPO only</option>
                <option value="both">Both (recommended)</option>
              </select>
            </div>
            <div>
              <label className="block text-[9px] font-mono text-slate-500 uppercase mb-1.5">Scenarios</label>
              <input type="number" min={1} max={20} value={scenarios} onChange={e => setScenarios(+e.target.value)}
                className="w-full bg-slate-800 border border-slate-700/50 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none focus:border-purple-500/50" />
            </div>
            {(stage === "bc" || stage === "both") && (
              <div>
                <label className="block text-[9px] font-mono text-slate-500 uppercase mb-1.5">BC Epochs</label>
                <input type="number" min={1} max={50} value={epochs} onChange={e => setEpochs(+e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700/50 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none focus:border-purple-500/50" />
              </div>
            )}
            {(stage === "rl" || stage === "both") && (
              <div>
                <label className="block text-[9px] font-mono text-slate-500 uppercase mb-1.5">PPO Timesteps</label>
                <input type="number" min={100} max={50000} step={100} value={timesteps} onChange={e => setTimesteps(+e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700/50 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none focus:border-purple-500/50" />
              </div>
            )}
          </div>
          <button id="btn-trigger-rl-training" onClick={handleTrain} disabled={phase === "running"}
            className={`w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-xs font-semibold transition-all
              ${phase === "running" ? "bg-amber-500/10 border border-amber-500/30 text-amber-400 cursor-not-allowed"
                : "bg-gradient-to-r from-amber-600 to-orange-600 hover:from-amber-500 hover:to-orange-500 text-white shadow-lg shadow-amber-500/20"}`}>
            {phase === "running" ? <><Spinner /> Training…</> : <><Play className="w-3.5 h-3.5" /> Start Training</>}
          </button>
          {phase === "done" && result && (
            <div className="p-3 rounded-lg bg-emerald-500/5 border border-emerald-500/20">
              <div className="flex items-center gap-1.5 mb-2">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                <span className="text-xs text-emerald-400 font-semibold">Training Complete</span>
              </div>
              <pre className="text-[10px] font-mono text-slate-400 whitespace-pre-wrap overflow-x-auto max-h-32">
                {JSON.stringify(result, null, 2)}
              </pre>
            </div>
          )}
          {phase === "error" && error && (
            <div className="p-3 rounded-lg bg-rose-500/5 border border-rose-500/20">
              <div className="flex items-center gap-1.5 mb-1">
                <XCircle className="w-3.5 h-3.5 text-rose-400" />
                <span className="text-xs text-rose-400 font-semibold">Training Failed</span>
              </div>
              <div className="text-[10px] font-mono text-rose-300/70">{error}</div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main export ────────────────────────────────────────────────────────────

export default function RLDashboard() {
  const [status, setStatus] = useState<SolverStatus | null>(null);
  const [models, setModels] = useState<RLModelVersion[]>([]);
  const [rlResult, setRlResult] = useState<Record<string, unknown> | null>(null);
  const [compareResult, setCompareResult] = useState<ComparisonResult | null>(null);
  const [rlPhase, setRlPhase] = useState<RunPhase>("idle");
  const [comparePhase, setComparePhase] = useState<RunPhase>("idle");
  const [activating, setActivating] = useState<string | null>(null);
  const [rlError, setRlError] = useState<string | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    try { setStatus(await getSolverStatus()); } catch { /* ignore */ }
  }, []);

  const loadModels = useCallback(async () => {
    try { const r = await listRLModels(); setModels(r.models ?? []); } catch { /* ignore */ }
  }, []);

  useEffect(() => { loadStatus(); loadModels(); }, [loadStatus, loadModels]);

  const handleRunRL = async () => {
    setRlPhase("running"); setRlError(null);
    try {
      const res = await runRLSolver({ fallback_to_cpsat: true });
      setRlResult(res); setRlPhase("done");
      loadStatus(); loadModels();
    } catch (e: unknown) { setRlError(e instanceof Error ? e.message : String(e)); setRlPhase("error"); }
  };

  const handleCompare = async () => {
    setComparePhase("running"); setCompareError(null);
    try { const res = await compareRLvsCPSAT(); setCompareResult(res); setComparePhase("done"); }
    catch (e: unknown) { setCompareError(e instanceof Error ? e.message : String(e)); setComparePhase("error"); }
  };

  const handleActivate = async (modelId: string) => {
    setActivating(modelId);
    try { await activateRLModel(modelId); await loadModels(); await loadStatus(); }
    catch { /* ignore */ } finally { setActivating(null); }
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-xl bg-purple-500/10 border border-purple-500/20">
            <Brain className="w-5 h-5 text-purple-400" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-200">RL Scheduler</h2>
            <p className="text-[10px] text-slate-500 font-mono">MaskablePPO · Behavior Cloning · Safety-Masked</p>
          </div>
        </div>
        <button onClick={() => { loadStatus(); loadModels(); }}
          className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-500 hover:text-slate-300 transition-colors">
          <RotateCcw className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Architecture note */}
      <div className="flex gap-2 p-3 rounded-xl bg-purple-500/5 border border-purple-500/15">
        <Shield className="w-3.5 h-3.5 text-purple-400 shrink-0 mt-0.5" />
        <div className="text-[10px] text-purple-300/70 font-mono leading-relaxed">
          <strong className="text-purple-300">RL is the primary scheduler</strong> during normal runtime.
          The optimization engine remains as an offline expert and safety fallback. Hard operational constraints
          (approved blocks, safety-critical tasks, corridor locks) are enforced via action masking —
          the RL agent cannot violate them.
        </div>
      </div>

      {/* Status + Runner */}
      <div className="grid grid-cols-2 gap-3">
        <StatusCard status={status} />
        <RunnerCard onRunRL={handleRunRL} onCompare={handleCompare} phase={rlPhase} comparePhase={comparePhase} />
      </div>

      {/* RL error */}
      {rlPhase === "error" && rlError && (
        <div className="flex items-start gap-2 p-3 rounded-xl bg-rose-500/5 border border-rose-500/20">
          <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
          <div className="text-[11px] font-mono text-rose-300">{rlError}</div>
        </div>
      )}

      {/* RL result */}
      {rlResult && <ResultMetrics result={rlResult} />}

      {/* Compare error */}
      {comparePhase === "error" && compareError && (
        <div className="flex items-start gap-2 p-3 rounded-xl bg-rose-500/5 border border-rose-500/20">
          <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
          <div className="text-[11px] font-mono text-rose-300">{compareError}</div>
        </div>
      )}

      {/* 3-way comparison */}
      {compareResult && <ComparisonPanel data={compareResult} />}

      {/* Registry + Training */}
      <ModelRegistry models={models} onRefresh={loadModels} onActivate={handleActivate} activating={activating} />
      <TrainingPanel />
    </div>
  );
}
