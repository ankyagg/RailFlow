import React, { useState, useEffect, useRef, lazy, Suspense } from 'react';
import './App.css';
import { generateData, getTaskSummary } from './api/client';
import type { DepartmentSummary } from './types';
import TaskTable from './components/TaskTable';
import CandidateWindowsView from './components/CandidateWindowsView';
import PlannerView from './components/PlannerView';
import LoginPage from './components/LoginPage';
import LiveDelayWidget from './components/LiveDelayWidget';
import { useAuth } from './contexts/AuthContext';
import {
  Train, Wrench, Radio, Zap, Cpu, RefreshCw, Activity,
  Layers, ShieldAlert, AlertOctagon, ArrowUpRight, Clock,
  Compass, Sliders, TrendingUp, Database, Wifi,
  BrainCircuit, ChevronRight, Flame, BarChart2
} from 'lucide-react';

// Lazy-load the SVG network map (no heavy Leaflet bundle)
const MaharashtraNetworkMap = lazy(() => import('./components/MaharashtraNetworkMap'));

type Tab = 'dashboard' | 'tms' | 'smms' | 'tdms' | 'coa' | 'planner';

interface TabItem {
  id: Tab;
  label: string;
  badge?: string;
  icon: React.ReactNode;
  dept?: string;
  color?: string;
}

// ── Small reusable atoms ──────────────────────────────────────────────────

function LiveDot() {
  return (
    <span className="relative flex h-2 w-2">
      <span className="animate-radar absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
      <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
    </span>
  );
}

function KpiCard({
  label, value, sub, icon, accent, border,
}: {
  label: string; value: React.ReactNode; sub: string;
  icon: React.ReactNode; accent: string; border: string;
}) {
  return (
    <div className={`glass-panel glass-panel-hover p-5 rounded-2xl relative overflow-hidden border ${border}`}>
      {/* Background accent blob */}
      <div className={`absolute -top-6 -right-6 w-24 h-24 rounded-full blur-2xl opacity-10 ${accent}`} />
      <div className="relative flex justify-between items-start">
        <div>
          <span className="text-[10px] font-mono font-semibold uppercase tracking-widest text-slate-400 block mb-1">{label}</span>
          <h3 className="text-3xl font-black font-mono text-white">{value}</h3>
          <p className="text-xs text-slate-400 mt-1">{sub}</p>
        </div>
        <div className={`p-2.5 rounded-xl ${accent} bg-opacity-10 border border-white/10`}>{icon}</div>
      </div>
    </div>
  );
}

function DeptCard({
  title, sub, count, safety, critical, high, total, color, icon,
  onClick,
}: {
  title: string; sub: string; count: number; safety: number;
  critical: number; high: number; total: number; color: string;
  icon: React.ReactNode; onClick: () => void;
}) {
  const critPct = total ? (critical / total) * 100 : 0;
  const highPct = total ? (high / total) * 100 : 0;
  return (
    <div
      onClick={onClick}
      className={`glass-panel p-6 rounded-2xl cursor-pointer group relative overflow-hidden border border-slate-800 hover:border-${color}-500/50 transition-all duration-300`}
    >
      {/* Top accent line */}
      <div className={`absolute top-0 left-0 right-0 h-0.5 bg-gradient-to-r from-transparent via-${color}-400 to-transparent opacity-60 group-hover:opacity-100 transition-opacity`} />
      <div className={`absolute -bottom-8 -right-8 w-32 h-32 rounded-full blur-3xl opacity-0 group-hover:opacity-10 bg-${color}-500 transition-opacity`} />

      <div className="flex justify-between items-start mb-4 relative">
        <div className="flex items-center gap-3">
          <div className={`p-3 rounded-xl bg-${color}-500/10 text-${color}-400 border border-${color}-500/20 group-hover:scale-110 transition-transform`}>
            {icon}
          </div>
          <div>
            <h3 className={`text-sm font-bold text-white group-hover:text-${color}-400 transition-colors`}>{title}</h3>
            <p className="text-[10px] text-slate-500">{sub}</p>
          </div>
        </div>
        <ChevronRight className={`w-4 h-4 text-slate-600 group-hover:text-${color}-400 group-hover:translate-x-1 transition-all`} />
      </div>

      <div className="mb-4 relative">
        <div className="flex items-baseline gap-2">
          <span className="text-4xl font-black font-mono text-white">{count}</span>
          <span className="text-xs text-slate-400">open tasks</span>
        </div>
        <p className="text-xs text-slate-500 mt-0.5">
          Safety critical: <strong className="text-amber-400 font-mono">{safety}</strong>
        </p>
      </div>

      <div className="space-y-2 pt-3 border-t border-slate-800/80">
        <div className="flex items-center gap-2 text-[11px]">
          <span className="text-rose-400 w-12 font-medium">Critical</span>
          <div className="flex-1 h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-rose-600 to-rose-400 rounded-full transition-all duration-700"
                 style={{ width: `${critPct}%` }} />
          </div>
          <span className="font-mono text-slate-300 w-4 text-right">{critical}</span>
        </div>
        <div className="flex items-center gap-2 text-[11px]">
          <span className="text-amber-400 w-12 font-medium">High</span>
          <div className="flex-1 h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-amber-600 to-amber-400 rounded-full transition-all duration-700"
                 style={{ width: `${highPct}%` }} />
          </div>
          <span className="font-mono text-slate-300 w-4 text-right">{high}</span>
        </div>
      </div>
    </div>
  );
}

// ── Main App ──────────────────────────────────────────────────────────────

function App() {
  const { user, isAuthenticated, isLoading: authLoading, logout } = useAuth();
  const [activeTab, setActiveTab] = useState<Tab>('dashboard');
  const [loading, setLoading] = useState(false);
  const [summary, setSummary] = useState<Record<string, DepartmentSummary> | null>(null);
  const hasLoadedDashboardData = useRef(false);
  const [currentTime, setCurrentTime] = useState(
    new Date().toLocaleTimeString('en-IN', { hour12: false })
  );
  const [currentDate, setCurrentDate] = useState(
    new Date().toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
  );

  // Live IST clock
  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date().toLocaleTimeString('en-IN', { hour12: false }));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      // Just fetch summary, the backend will auto-generate if DB is empty via get_data_store()
      const s = await getTaskSummary();
      setSummary(s);
    } catch (e) {
      console.error('Failed to load data:', e);
    }
    setLoading(false);
  };

  useEffect(() => {
    // A fresh page always starts at login. Load protected data only after a
    // successful login has supplied a JWT.
    if (authLoading) return;
    if (!isAuthenticated) {
      hasLoadedDashboardData.current = false;
      return;
    }
    if (hasLoadedDashboardData.current) return;
    hasLoadedDashboardData.current = true;
    void loadData();
  }, [authLoading, isAuthenticated]);

  const tabs: TabItem[] = [
    { id: 'dashboard', label: 'Operations Matrix', icon: <Activity className="w-4 h-4" />, color: 'cyan' },
    {
      id: 'tms', label: 'TMS — Track',
      icon: <Wrench className="w-4 h-4 text-cyan-400" />,
      badge: summary?.ENGINEERING ? `${summary.ENGINEERING.total}` : undefined,
      dept: 'ENGINEERING', color: 'cyan',
    },
    {
      id: 'smms', label: 'SMMS — Signals',
      icon: <Radio className="w-4 h-4 text-purple-400" />,
      badge: summary?.S_AND_T ? `${summary.S_AND_T.total}` : undefined,
      dept: 'S_AND_T', color: 'purple',
    },
    {
      id: 'tdms', label: 'TDMS — Traction',
      icon: <Zap className="w-4 h-4 text-amber-400" />,
      badge: summary?.TRACTION ? `${summary.TRACTION.total}` : undefined,
      dept: 'TRACTION', color: 'amber',
    },
    { id: 'coa', label: 'COA — Traffic', icon: <Train className="w-4 h-4 text-emerald-400" />, color: 'emerald' },
    { id: 'planner', label: 'AI Block Optimizer', icon: <Cpu className="w-4 h-4 text-rose-400" />, badge: 'CP-SAT', color: 'rose' },
  ];

  const allowedSystems = user?.allowed_systems || [];
  const visibleTabs = tabs.filter(tab => allowedSystems.includes(tab.id));

  const totalTasks = summary ? Object.values(summary).reduce((s, d) => s + d.total, 0) : 0;
  const totalCritical = summary ? Object.values(summary).reduce((s, d) => s + (d.by_severity?.CRITICAL || 0), 0) : 0;
  const totalSafety = summary ? Object.values(summary).reduce((s, d) => s + d.safety_critical, 0) : 0;
  const totalHigh = summary ? Object.values(summary).reduce((s, d) => s + (d.by_severity?.HIGH || 0), 0) : 0;
  const totalCriticalOverdue = summary ? Object.values(summary).reduce((s, d) => s + (d.critical_overdue || 0), 0) : 0;

  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-2 border-cyan-400/20 border-t-cyan-400 rounded-full animate-spin" />
          <span className="text-xs text-slate-500 font-mono tracking-widest uppercase">Authenticating…</span>
        </div>
      </div>
    );
  }
  if (!isAuthenticated) return <LoginPage />;

  return (
    <div className="min-h-screen flex flex-col selection:bg-cyan-500/30 selection:text-cyan-200">
      {/* ── Navigation Bar ───────────────────────────────────────────── */}
      <header className="border-b border-white/[0.06] bg-slate-950/90 backdrop-blur-2xl sticky top-0 z-50 shadow-xl shadow-black/20">
        <div className="max-w-[1600px] mx-auto px-5 py-3 flex items-center justify-between gap-4">

          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="relative flex-shrink-0">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 via-blue-600 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/30 border border-cyan-400/20">
                <Train className="w-4.5 h-4.5 text-white stroke-[2.5]" style={{ width: 18, height: 18 }} />
              </div>
              <span className="absolute -bottom-1 -right-1 flex h-2.5 w-2.5">
                <span className="animate-radar absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-400 border-2 border-slate-950" />
              </span>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-extrabold tracking-tight text-white">
                  Rail<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 to-blue-400">Flow</span>
                </h1>
                <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-cyan-500/15 text-cyan-400 border border-cyan-500/30 hidden sm:inline-block">
                  SIH 26027
                </span>
                <span className="px-1.5 py-0.5 rounded text-[9px] font-mono text-slate-500 bg-slate-900 border border-slate-800 hidden lg:inline-block">
                  CENTRAL DIV · KALYAN
                </span>
              </div>
              <p className="text-[10px] text-slate-500 font-medium leading-none mt-0.5 hidden sm:block">
                AI Block Planning · Multi-Dept Possessions
              </p>
            </div>
          </div>

          {/* Centre — system status pills */}
          <div className="hidden xl:flex items-center gap-2">
            {[
              { label: 'TMS', color: 'cyan' },
              { label: 'SMMS', color: 'purple' },
              { label: 'TDMS', color: 'amber' },
              { label: 'COA', color: 'emerald' },
              { label: 'OR-Tools', color: 'rose' },
              { label: 'XGBoost ML', color: 'blue' },
            ].map(s => (
              <div key={s.label} className="flex items-center gap-1 px-2 py-1 rounded-md bg-slate-900/70 border border-slate-800 text-[9px] font-mono">
                <LiveDot />
                <span className="text-slate-400">{s.label}</span>
              </div>
            ))}
          </div>

          {/* Right */}
          <div className="flex items-center gap-2">
            {/* Clock */}
            <div className="hidden lg:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900/80 border border-slate-800 text-[11px] font-mono text-slate-400">
              <Clock className="w-3 h-3 text-cyan-400" />
              <span className="text-white">{currentTime}</span>
              <span className="text-slate-600 mx-0.5">·</span>
              <span>{currentDate} IST</span>
            </div>

            {/* User badge */}
            {user && (
              <div className="hidden md:flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-slate-900/80 border border-slate-800 text-[11px]">
                <div className="w-5 h-5 rounded-full bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-[9px] font-bold text-white flex-shrink-0">
                  {user.display_name.charAt(0)}
                </div>
                <div className="leading-none">
                  <div className="font-semibold text-white">{user.display_name}</div>
                  <div className="text-[9px] text-slate-500 mt-0.5">{user.designation}</div>
                </div>
              </div>
            )}

            {/* Sync */}
            <button
              onClick={loadData}
              disabled={loading}
              className="px-3 py-1.5 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-bold rounded-lg text-[11px] flex items-center gap-1.5 shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{loading ? 'Syncing…' : 'Sync Feed'}</span>
            </button>

            {/* Logout */}
            <button
              onClick={logout}
              className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 border border-transparent hover:border-rose-500/30 transition-all cursor-pointer"
            >
              Exit
            </button>
          </div>
        </div>

        {/* Tab ribbon */}
        <div className="border-t border-slate-800/60 bg-slate-950/50">
          <div className="max-w-[1600px] mx-auto px-5">
            <div className="flex gap-1 overflow-x-auto py-1.5 scrollbar-none">
              {visibleTabs.map(tab => {
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={`flex items-center gap-1.5 px-3 py-2 text-[11px] font-semibold rounded-lg transition-all cursor-pointer whitespace-nowrap ${
                      isActive
                        ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                        : 'text-slate-500 hover:text-slate-200 hover:bg-slate-900/60 border border-transparent'
                    }`}
                  >
                    {tab.icon}
                    <span>{tab.label}</span>
                    {tab.badge && (
                      <span className={`text-[9px] font-mono px-1.5 py-0.5 rounded-full ${
                        isActive ? 'bg-cyan-400 text-slate-950 font-bold' : 'bg-slate-800 text-slate-400'
                      }`}>
                        {tab.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </header>

      {/* ── Main ─────────────────────────────────────────────────────── */}
      <main className="flex-1 max-w-[1600px] mx-auto w-full px-5 py-6">

        {/* ── DASHBOARD ──────────────────────────────────────────────── */}
        {activeTab === 'dashboard' && (
          <div className="space-y-6 animate-in fade-in duration-300">

            {/* Critical Task Alert Banner */}
            {totalCriticalOverdue > 0 && (
              <div className="bg-rose-500/20 border border-rose-500/50 rounded-xl p-4 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="p-2 bg-rose-500/20 rounded-full animate-pulse">
                    <AlertOctagon className="w-6 h-6 text-rose-400" />
                  </div>
                  <div>
                    <h3 className="text-white font-bold text-sm">Critical Overdue Tasks Alert</h3>
                    <p className="text-rose-200 text-xs mt-0.5">There are {totalCriticalOverdue} HIGH severity tasks overdue by more than 7 days. Immediate action required.</p>
                  </div>
                </div>
                <button onClick={() => setActiveTab('planner')} className="px-3 py-1.5 bg-rose-500 hover:bg-rose-600 text-white text-xs font-bold rounded-lg shadow-lg">
                  Launch Optimizer
                </button>
              </div>
            )}

            {/* Section header */}
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-xl font-extrabold text-white tracking-tight flex items-center gap-2">
                  <Activity className="w-5 h-5 text-cyan-400" />
                  Operations Matrix
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Live maintenance intelligence — TMS + SMMS + TDMS integration
                </p>
              </div>
              <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-[11px] font-mono text-emerald-400">
                <LiveDot />
                All Systems Nominal
              </div>
            </div>

            {/* KPI Row */}
            {summary ? (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <KpiCard
                  label="Total Open Tasks"
                  value={totalTasks}
                  sub="Across 3 infrastructure depts"
                  icon={<Database className="w-5 h-5 text-cyan-400" />}
                  accent="bg-cyan-500"
                  border="border-cyan-500/20"
                />
                <KpiCard
                  label="Critical Defects"
                  value={<span className="text-rose-400">{totalCritical}</span>}
                  sub="Immediate corridor possession needed"
                  icon={<Flame className="w-5 h-5 text-rose-400" />}
                  accent="bg-rose-500"
                  border="border-rose-500/20"
                />
                <KpiCard
                  label="Safety Critical"
                  value={<span className="text-amber-400">{totalSafety}</span>}
                  sub="Direct train safety impact"
                  icon={<ShieldAlert className="w-5 h-5 text-amber-400" />}
                  accent="bg-amber-500"
                  border="border-amber-500/20"
                />
                <KpiCard
                  label="High Priority"
                  value={<span className="text-orange-400">{totalHigh}</span>}
                  sub="Schedule within current week"
                  icon={<TrendingUp className="w-5 h-5 text-orange-400" />}
                  accent="bg-orange-500"
                  border="border-orange-500/20"
                />
              </div>
            ) : (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {[0, 1, 2, 3].map(i => (
                  <div key={i} className="glass-panel rounded-2xl p-5 animate-pulse h-28 border border-slate-800" />
                ))}
              </div>
            )}

            {/* Two-column: Map + Dept cards */}
            <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">

              {/* Map — takes 3/5 columns */}
              <div className="xl:col-span-3 glass-panel rounded-2xl border border-slate-700/50 overflow-hidden">
                <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800/60">
                  <div className="flex items-center gap-2">
                    <Activity className="w-4 h-4 text-cyan-400" />
                    <span className="text-xs font-bold text-white tracking-tight">Maharashtra Railway Network — Station Urgency Graph</span>
                  </div>
                  <span className="text-[9px] font-mono text-slate-500 px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
                    LIVE · corridors_maharashtra_with_locals.csv
                  </span>
                </div>
                <div className="p-3">
                  <Suspense fallback={
                    <div className="flex items-center justify-center h-64 text-slate-500 text-xs font-mono">
                      <div className="flex flex-col items-center gap-2">
                        <div className="w-6 h-6 border border-cyan-400/30 border-t-cyan-400 rounded-full animate-spin" />
                        Loading network…
                      </div>
                    </div>
                  }>
                    <MaharashtraNetworkMap height="420px" onNodeSelect={(_c: string) => {}} />
                  </Suspense>
                </div>
              </div>

              {/* Dept cards — takes 2/5 */}
              {summary && (
                <div className="xl:col-span-2 flex flex-col gap-4">
                  <DeptCard
                    title="TMS — Engineering / P.Way"
                    sub="Tracks, Rails, Switches, Bridges"
                    count={summary.ENGINEERING.total}
                    safety={summary.ENGINEERING.safety_critical}
                    critical={summary.ENGINEERING.by_severity.CRITICAL || 0}
                    high={summary.ENGINEERING.by_severity.HIGH || 0}
                    total={summary.ENGINEERING.total}
                    color="cyan"
                    icon={<Wrench className="w-4 h-4" />}
                    onClick={() => setActiveTab('tms')}
                  />
                  <DeptCard
                    title="SMMS — Signal & Telecom"
                    sub="Interlocking, Point Machines, Axle Counters"
                    count={summary.S_AND_T.total}
                    safety={summary.S_AND_T.safety_critical}
                    critical={summary.S_AND_T.by_severity.CRITICAL || 0}
                    high={summary.S_AND_T.by_severity.HIGH || 0}
                    total={summary.S_AND_T.total}
                    color="purple"
                    icon={<Radio className="w-4 h-4" />}
                    onClick={() => setActiveTab('smms')}
                  />
                  <DeptCard
                    title="TDMS — Traction / OHE"
                    sub="25kV Lines, Isolators, Feeders"
                    count={summary.TRACTION.total}
                    safety={summary.TRACTION.safety_critical}
                    critical={summary.TRACTION.by_severity.CRITICAL || 0}
                    high={summary.TRACTION.by_severity.HIGH || 0}
                    total={summary.TRACTION.total}
                    color="amber"
                    icon={<Zap className="w-4 h-4" />}
                    onClick={() => setActiveTab('tdms')}
                  />
                  
                  {/* Live Delay Widget */}
                  <LiveDelayWidget />
                </div>
              )}
            </div>

            {/* System integration status banner */}
            <div className="glass-panel rounded-2xl border border-slate-700/50 p-5">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-xs font-bold text-white uppercase tracking-widest font-mono flex items-center gap-2">
                  <Wifi className="w-4 h-4 text-emerald-400" />
                  Integration & AI Pipeline Status
                </h3>
                <button
                  onClick={() => setActiveTab('planner')}
                  className="text-[11px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1 transition-colors cursor-pointer"
                >
                  Open AI Planner <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
                {[
                  { label: 'TMS Feed', desc: 'Track defects', color: 'cyan',   count: summary?.ENGINEERING.total ?? 0 },
                  { label: 'SMMS Feed', desc: 'Signal defects', color: 'purple', count: summary?.S_AND_T.total ?? 0 },
                  { label: 'TDMS Feed', desc: 'OHE defects', color: 'amber',  count: summary?.TRACTION.total ?? 0 },
                  { label: 'COA Timetable', desc: 'Train slots', color: 'emerald', count: null },
                  { label: 'CP-SAT Engine', desc: 'OR-Tools v9.10', color: 'rose', count: null },
                  { label: 'XGBoost ML', desc: 'Failure risk AI', color: 'blue', count: null },
                ].map(item => (
                  <div key={item.label} className="bg-slate-900/60 border border-slate-800 rounded-xl p-3 flex flex-col gap-1">
                    <div className="flex items-center gap-1.5">
                      <LiveDot />
                      <span className={`text-[10px] font-bold font-mono text-${item.color}-400`}>{item.label}</span>
                    </div>
                    <span className="text-[9px] text-slate-500">{item.desc}</span>
                    {item.count !== null && (
                      <span className="text-lg font-black font-mono text-white mt-0.5">{item.count}</span>
                    )}
                    {item.count === null && (
                      <span className="text-[9px] font-mono text-emerald-400 mt-0.5">● ACTIVE</span>
                    )}
                  </div>
                ))}
              </div>
            </div>

          </div>
        )}

        {/* ── DEPT TABS ──────────────────────────────────────────────── */}
        {activeTab === 'tms' && (
          <TaskTable department="ENGINEERING" departmentLabel="Track Management System (TMS) — P.Way & Civil" departmentColor="cyan" />
        )}
        {activeTab === 'smms' && (
          <TaskTable department="S_AND_T" departmentLabel="Signal Maintenance & Management System (SMMS)" departmentColor="purple" />
        )}
        {activeTab === 'tdms' && (
          <TaskTable department="TRACTION" departmentLabel="Traction Distribution Management System (TDMS) — OHE" departmentColor="amber" />
        )}
        {activeTab === 'coa' && <CandidateWindowsView />}
        {activeTab === 'planner' && <PlannerView />}
      </main>
    </div>
  );
}

export default App;
