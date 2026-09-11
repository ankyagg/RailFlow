import React, { useState, useEffect, useRef, lazy, Suspense } from 'react';
import './App.css';
import { generateData, getTaskSummary } from './api/client';
import type { DepartmentSummary } from './types';
import TaskTable from './components/TaskTable';
import CandidateWindowsView from './components/CandidateWindowsView';
import PlannerView from './components/PlannerView';
import LoginPage from './components/LoginPage';
import LiveDelayWidget from './components/LiveDelayWidget';
import UserManagementModal from './components/UserManagementModal';
import { useAuth } from './contexts/AuthContext';
import {
  Train, Wrench, Radio, Zap, Cpu, RefreshCw, Activity,
  Layers, ShieldAlert, AlertOctagon, ArrowUpRight, Clock,
  Compass, Sliders, TrendingUp, Database, Wifi,
  BrainCircuit, ChevronRight, Flame, BarChart2, MapPin, Signal, ShieldPlus
} from 'lucide-react';

const MaharashtraNetworkMap = lazy(() => import('./components/MaharashtraNetworkMap'));

type Tab = 'dashboard' | 'tms' | 'smms' | 'tdms' | 'coa' | 'planner';

interface TabItem {
  id: Tab; label: string; badge?: string;
  icon: React.ReactNode; dept?: string; color?: string;
}

// ── Railway Signal Dot (replaces generic green dot) ───────────────────────
function SignalDot({ color = 'green' }: { color?: 'green' | 'amber' | 'red' }) {
  const cfg = {
    green:  { ring: 'bg-emerald-400', dot: 'bg-emerald-500', glow: 'rgba(52,211,153,0.6)' },
    amber:  { ring: 'bg-amber-400',   dot: 'bg-amber-500',   glow: 'rgba(251,191,36,0.6)' },
    red:    { ring: 'bg-rose-400',    dot: 'bg-rose-500',    glow: 'rgba(251,113,133,0.6)' },
  }[color];
  return (
    <span className="relative flex h-2.5 w-2.5">
      <span className={`animate-ping absolute inline-flex h-full w-full rounded-full ${cfg.ring} opacity-60`} />
      <span className={`relative inline-flex rounded-full h-2.5 w-2.5 ${cfg.dot}`}
        style={{ boxShadow: `0 0 6px 1px ${cfg.glow}` }} />
    </span>
  );
}

// ── OHE Wire decorative header element ───────────────────────────────────
function OHEWire() {
  return (
    <svg width="100%" height="8" className="absolute top-0 left-0 right-0 opacity-20 pointer-events-none">
      <line x1="0" y1="4" x2="100%" y2="4"
        stroke="url(#oheGrad)" strokeWidth="1" />
      {/* Stagger marks (insulator symbols) */}
      {[10, 25, 40, 55, 70, 85].map(p => (
        <g key={p} transform={`translate(${p}%, 0)`}>
          <rect x={-3} y={1} width={6} height={6} rx={1}
            fill="none" stroke="rgba(56,189,248,0.5)" strokeWidth="1" />
        </g>
      ))}
      <defs>
        <linearGradient id="oheGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="transparent" />
          <stop offset="20%" stopColor="rgba(56,189,248,0.8)" />
          <stop offset="80%" stopColor="rgba(56,189,248,0.8)" />
          <stop offset="100%" stopColor="transparent" />
        </linearGradient>
      </defs>
    </svg>
  );
}


// ── Station display board (flip-dot style clock) ──────────────────────────
function StationClock({ time, date }: { time: string; date: string }) {
  return (
    <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-700/60"
      style={{ background: 'linear-gradient(135deg, #0f172a, #1e293b)', fontFamily: 'monospace' }}>
      {/* Signal indicator */}
      <div className="flex flex-col gap-0.5 mr-1">
        <div className="w-1.5 h-1.5 rounded-full bg-rose-500" style={{ boxShadow: '0 0 4px rgba(239,68,68,0.8)' }} />
        <div className="w-1.5 h-1.5 rounded-full bg-amber-400" style={{ boxShadow: '0 0 4px rgba(251,191,36,0.8)' }} />
        <div className="w-1.5 h-1.5 rounded-full bg-emerald-500" style={{ boxShadow: '0 0 4px rgba(52,211,153,0.8)' }} />
      </div>
      <div>
        <div className="text-[13px] font-bold tracking-widest"
          style={{ color: '#facc15', textShadow: '0 0 8px rgba(250,204,21,0.5)' }}>
          {time}
        </div>
        <div className="text-[8px] text-slate-500 tracking-wider">{date} IST</div>
      </div>
    </div>
  );
}

// ── KPI Card with track-line accent ──────────────────────────────────────
function KpiCard({
  label, value, sub, icon, accentColor, borderColor, km
}: {
  label: string; value: React.ReactNode; sub: string;
  icon: React.ReactNode; accentColor: string; borderColor: string; km: string;
}) {
  return (
    <div className={`glass-panel glass-panel-hover p-5 rounded-2xl relative overflow-hidden border ${borderColor} group`}>
      {/* Top accent line */}
      <div className={`absolute top-0 left-0 right-0 h-0.5 ${accentColor} opacity-70 group-hover:opacity-100 transition-opacity`} />
      {/* Blob */}
      <div className={`absolute -bottom-6 -right-6 w-24 h-24 rounded-full blur-2xl opacity-10 ${accentColor}`} />

      {/* Top row: label + tag badge */}
      <div className="relative flex items-center justify-between mb-3">
        <span className="text-[9px] font-mono font-bold uppercase tracking-widest text-slate-500">{label}</span>
        <span className="text-[8px] font-mono text-slate-600 border border-slate-800 px-1.5 py-0.5 rounded bg-slate-900/60 ml-2 flex-shrink-0">
          {km}
        </span>
      </div>

      {/* Bottom row: value + icon */}
      <div className="relative flex items-end justify-between gap-3">
        <div>
          <h3 className="text-3xl font-black font-mono text-white leading-none">{value}</h3>
          <p className="text-xs text-slate-400 mt-1.5">{sub}</p>
        </div>
        <div className="p-2.5 rounded-xl border border-white/10 bg-white/5 flex-shrink-0">{icon}</div>
      </div>
    </div>
  );
}


// ── Department Card ────────────────────────────────────────────────────────
function DeptCard({
  title, sub, count, safety, critical, high, total, colorName, accentColor, borderColor, icon,
  onClick, systemCode,
}: {
  title: string; sub: string; count: number; safety: number;
  critical: number; high: number; total: number; colorName: string;
  accentColor: string; borderColor: string; icon: React.ReactNode;
  onClick: () => void; systemCode: string;
}) {
  const critPct = total ? (critical / total) * 100 : 0;
  const highPct  = total ? (high  / total) * 100 : 0;
  const signalColor: 'red' | 'amber' | 'green' =
    critical > 5 ? 'red' : critical > 0 ? 'amber' : 'green';

  return (
    <div onClick={onClick}
      className={`glass-panel p-5 rounded-2xl cursor-pointer group relative overflow-hidden border ${borderColor} hover:border-opacity-80 transition-all duration-300`}>
      {/* Top accent */}
      <div className={`absolute top-0 left-0 right-0 h-0.5 ${accentColor} opacity-50 group-hover:opacity-100 transition-opacity`} />
      {/* Signal mast indicator */}
      <div className="absolute top-3 right-3 flex flex-col items-center gap-0.5">
        <div className="w-0.5 h-4 bg-slate-700 mx-auto" />
        <SignalDot color={signalColor} />
      </div>
      {/* System code badge */}
      <div className="absolute bottom-3 right-3 text-[8px] font-mono px-1.5 py-0.5 rounded border border-slate-800 text-slate-600">
        {systemCode}
      </div>

      <div className="flex items-center gap-2.5 mb-3 pr-8">
        <div className={`p-2.5 rounded-xl border border-white/10 bg-white/5 ${colorName} group-hover:scale-110 transition-transform`}>
          {icon}
        </div>
        <div>
          <h3 className="text-xs font-bold text-white group-hover:text-cyan-200 transition-colors leading-tight">{title}</h3>
          <p className="text-[9px] text-slate-600 mt-0.5">{sub}</p>
        </div>
      </div>

      <div className="flex items-baseline gap-2 mb-1">
        <span className="text-3xl font-black font-mono text-white">{count}</span>
        <span className="text-xs text-slate-400">open tasks</span>
        <ChevronRight className={`w-3.5 h-3.5 text-slate-600 group-hover:translate-x-1 transition-all ml-auto`} />
      </div>
      <p className="text-[10px] text-slate-500 mb-3">
        Safety critical: <strong className="text-amber-400 font-mono">{safety}</strong>
      </p>

      <div className="space-y-1.5 pt-2.5 border-t border-slate-800/60">
        <div className="flex items-center gap-2 text-[10px]">
          <div className="w-2 h-2 rounded-full bg-rose-500 flex-shrink-0" style={{ boxShadow: '0 0 4px rgba(239,68,68,0.6)' }} />
          <span className="text-rose-400 w-12 font-medium">Critical</span>
          <div className="flex-1 h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-rose-700 to-rose-400 rounded-full transition-all duration-700"
              style={{ width: `${critPct}%` }} />
          </div>
          <span className="font-mono text-slate-300 w-4 text-right">{critical}</span>
        </div>
        <div className="flex items-center gap-2 text-[10px]">
          <div className="w-2 h-2 rounded-full bg-amber-400 flex-shrink-0" style={{ boxShadow: '0 0 4px rgba(251,191,36,0.6)' }} />
          <span className="text-amber-400 w-12 font-medium">High</span>
          <div className="flex-1 h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-amber-700 to-amber-400 rounded-full transition-all duration-700"
              style={{ width: `${highPct}%` }} />
          </div>
          <span className="font-mono text-slate-300 w-4 text-right">{high}</span>
        </div>
      </div>
    </div>
  );
}

// ── Integration status pill ────────────────────────────────────────────────
function FeedPill({
  label, desc, colorClass, count, active,
}: {
  label: string; desc: string; colorClass: string; count: number | null; active: boolean;
}) {
  return (
    <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3 flex flex-col gap-1.5 group hover:border-slate-600 transition-all relative overflow-hidden">
      {/* Top colored rail */}
      <div className={`absolute top-0 left-0 right-0 h-0.5 ${colorClass} opacity-50 group-hover:opacity-100 transition-opacity`} />
      <div className="flex items-center gap-1.5">
        <SignalDot color={active ? 'green' : 'amber'} />
        <span className={`text-[10px] font-bold font-mono ${colorClass.replace('bg-', 'text-')}`}>{label}</span>
      </div>
      <span className="text-[9px] text-slate-500">{desc}</span>
      {count !== null
        ? <span className="text-lg font-black font-mono text-white">{count}</span>
        : <span className="text-[9px] font-mono text-emerald-400 flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 inline-block animate-pulse" />
            ACTIVE
          </span>
      }
    </div>
  );
}

// ── Running train animation strip ────────────────────────────────────────────
function NavTrainBanner() {
  const [pos, setPos] = useState(-120);
  useEffect(() => {
    let frame: number;
    let last = performance.now();
    const speed = 90;
    const animate = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      setPos(p => {
        const next = p + speed * dt;
        return next > window.innerWidth + 20 ? -120 : next;
      });
      frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <div className="relative w-full overflow-hidden pointer-events-none opacity-20" style={{ height: 22 }}>
      {/* Rail tracks */}
      <div className="absolute top-3 left-0 right-0 h-px bg-gradient-to-r from-transparent via-cyan-500/60 to-transparent" />
      <div className="absolute top-5 left-0 right-0 h-px bg-gradient-to-r from-transparent via-cyan-500/60 to-transparent" />
      {/* Sleepers */}
      {Array.from({ length: 40 }).map((_, i) => (
        <div key={i} className="absolute top-2.5 w-1.5 h-3 bg-slate-700 rounded-sm"
          style={{ left: `${i * 2.5}%` }} />
      ))}
      {/* Train */}
      <svg
        style={{ position: 'absolute', top: 0, left: pos, transition: 'none', width: 110, height: 22 }}
        viewBox="0 0 110 22">
        <line x1={-20} y1={8} x2={-5} y2={8} stroke="rgba(56,189,248,0.6)" strokeWidth={1} />
        <line x1={-18} y1={12} x2={-5} y2={12} stroke="rgba(56,189,248,0.4)" strokeWidth={1} />
        <rect x={0} y={4} width={95} height={13} rx={3}
          fill="#0f172a" stroke="rgba(56,189,248,0.7)" strokeWidth={1} />
        <rect x={68} y={2} width={27} height={15} rx={2}
          fill="#1e293b" stroke="rgba(56,189,248,0.5)" strokeWidth={0.8} />
        <rect x={72} y={4} width={16} height={8} rx={1.5}
          fill="rgba(56,189,248,0.2)" stroke="rgba(56,189,248,0.4)" strokeWidth={0.8} />
        <circle cx={95} cy={11} r={3} fill="rgba(250,204,21,0.9)" />
        <circle cx={95} cy={11} r={5} fill="rgba(250,204,21,0.1)" />
        {[10, 28, 50, 68, 84].map(wx => (
          <circle key={wx} cx={wx} cy={14} r={2.5}
            fill="#334155" stroke="rgba(56,189,248,0.5)" strokeWidth={0.8} />
        ))}
        {/* Pantograph */}
        <polyline points="22,2 22,-4 38,-4 38,2"
          fill="none" stroke="rgba(56,189,248,0.4)" strokeWidth={0.8} />
      </svg>
    </div>
  );
}

// ── Main App ───────────────────────────────────────────────────────────────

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
  const [showUserManagement, setShowUserManagement] = useState(false);

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      setCurrentDate(new Date().toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const s = await getTaskSummary();
      setSummary(s);
    } catch (e) { console.error('Failed to load data:', e); }
    setLoading(false);
  };

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) { hasLoadedDashboardData.current = false; return; }
    if (hasLoadedDashboardData.current) return;
    hasLoadedDashboardData.current = true;
    void loadData();
  }, [authLoading, isAuthenticated]);

  const tabs: TabItem[] = [
    { id: 'dashboard', label: 'Operations Matrix', icon: <Activity className="w-4 h-4" />, color: 'cyan' },
    {
      id: 'tms', label: 'TMS — Track',
      icon: <Wrench className="w-4 h-4 text-cyan-400" />,
      badge: summary?.ENGINEERING ? `${summary.ENGINEERING.total}` : undefined, color: 'cyan',
    },
    {
      id: 'smms', label: 'SMMS — Signals',
      icon: <Radio className="w-4 h-4 text-purple-400" />,
      badge: summary?.S_AND_T ? `${summary.S_AND_T.total}` : undefined, color: 'purple',
    },
    {
      id: 'tdms', label: 'TDMS — Traction',
      icon: <Zap className="w-4 h-4 text-amber-400" />,
      badge: summary?.TRACTION ? `${summary.TRACTION.total}` : undefined, color: 'amber',
    },
    { id: 'coa', label: 'COA — Traffic', icon: <Train className="w-4 h-4 text-emerald-400" />, color: 'emerald' },
    { id: 'planner', label: 'AI Block Optimizer', icon: <Cpu className="w-4 h-4 text-rose-400" />, badge: 'CP-SAT', color: 'rose' },
  ];

  const allowedSystems = user?.allowed_systems || [];
  const visibleTabs = tabs.filter(tab => allowedSystems.includes(tab.id));

  const totalTasks    = summary ? Object.values(summary).reduce((s, d) => s + d.total, 0) : 0;
  const totalCritical = summary ? Object.values(summary).reduce((s, d) => s + (d.by_severity?.CRITICAL || 0), 0) : 0;
  const totalSafety   = summary ? Object.values(summary).reduce((s, d) => s + d.safety_critical, 0) : 0;
  const totalHigh     = summary ? Object.values(summary).reduce((s, d) => s + (d.by_severity?.HIGH || 0), 0) : 0;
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

      {/* ── Navigation Bar ──────────────────────────────────────────────── */}
      <header className="border-b border-white/[0.05] bg-slate-950/95 backdrop-blur-2xl sticky top-0 z-50 shadow-xl shadow-black/30 relative">
        <OHEWire />
        <div className="max-w-[1600px] mx-auto px-5 py-2.5 flex items-center justify-between gap-4">

          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="relative flex-shrink-0">
              <div className="w-14 h-14 rounded-2xl bg-white flex items-center justify-center shadow-lg shadow-white/10 border border-white/80 p-0.5">
                <img src="/RailFlow%20logo%20bg%20rmvd.png" alt="RailFlow" className="w-full h-full object-contain" />
              </div>
              <span className="absolute -bottom-1 -right-1 flex h-2.5 w-2.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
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
              <p className="text-[9px] text-slate-500 font-medium leading-none mt-0.5 hidden sm:block tracking-wide">
                AI Block Planning · Multi-Dept Possessions
              </p>
            </div>
          </div>

          {/* Centre — system status pills */}
          <div className="hidden xl:flex items-center gap-1.5">
            {[
              { label: 'TMS', color: 'text-cyan-400' },
              { label: 'SMMS', color: 'text-purple-400' },
              { label: 'TDMS', color: 'text-amber-400' },
              { label: 'COA', color: 'text-emerald-400' },
              { label: 'OR-Tools', color: 'text-rose-400' },
              { label: 'XGBoost ML', color: 'text-blue-400' },
            ].map(s => (
              <div key={s.label}
                className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-slate-900/60 border border-slate-800 text-[9px] font-mono">
                <SignalDot color="green" />
                <span className={s.color}>{s.label}</span>
              </div>
            ))}
          </div>

          {/* Right */}
          <div className="flex items-center gap-2">
            <StationClock time={currentTime} date={currentDate} />

            {user && (
              <div className="hidden md:flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-slate-900/80 border border-slate-800 text-[11px]">
                <div className="w-6 h-6 rounded-full bg-gradient-to-br from-cyan-500 to-blue-600
                  flex items-center justify-center text-[9px] font-bold text-white flex-shrink-0">
                  {user.display_name.charAt(0)}
                </div>
                <div className="leading-none">
                  <div className="font-semibold text-white">{user.display_name}</div>
                  <div className="text-[9px] text-slate-500 mt-0.5">{user.designation}</div>
                </div>
              </div>
            )}

            <button onClick={loadData} disabled={loading}
              className="px-3 py-1.5 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500
                text-white font-bold rounded-lg text-[11px] flex items-center gap-1.5
                shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50">
              <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{loading ? 'Syncing…' : 'Sync Feed'}</span>
            </button>

            <button onClick={logout}
              className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold text-slate-500
                hover:text-rose-400 hover:bg-rose-500/10 border border-transparent
                hover:border-rose-500/30 transition-all cursor-pointer">
              Exit
            </button>
            {user?.role === 'ADMIN' && (
              <button onClick={() => setShowUserManagement(true)} title="Add platform user"
                className="p-2 rounded-lg text-cyan-400 hover:text-cyan-200 hover:bg-cyan-500/10 border border-cyan-500/20 transition-all cursor-pointer">
                <ShieldPlus className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>

        {/* Animated train strip — sits between top bar and tabs */}
        <NavTrainBanner />

        {/* Tab ribbon */}
        <div className="border-t border-slate-800/40 bg-slate-950/60 mt-4">
          <div className="max-w-[1600px] mx-auto px-5">
            <div className="flex gap-1 overflow-x-auto py-1.5 scrollbar-none">
              {visibleTabs.map(tab => {
                const isActive = activeTab === tab.id;
                const accentMap: Record<string, string> = {
                  cyan: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
                  purple: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
                  amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
                  emerald: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
                  rose: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
                };
                const activeClass = accentMap[tab.color || 'cyan'];
                return (
                  <button key={tab.id} onClick={() => setActiveTab(tab.id)}
                    className={`flex items-center gap-1.5 px-3 py-1.5 text-[11px] font-semibold rounded-lg
                      transition-all cursor-pointer whitespace-nowrap ${
                      isActive
                        ? `${activeClass} border`
                        : 'text-slate-500 hover:text-slate-200 hover:bg-slate-900/60 border border-transparent'
                    }`}>
                    {tab.icon}
                    <span>{tab.label}</span>
                    {tab.badge && (
                      <span className={`text-[9px] font-mono px-1.5 py-0.5 rounded-full ${
                        isActive ? 'bg-white/20 font-bold' : 'bg-slate-800 text-slate-400'
                      }`}>{tab.badge}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </header>

      {showUserManagement && <UserManagementModal onClose={() => setShowUserManagement(false)} />}

      {/* ── Main ──────────────────────────────────────────────────────────── */}
      <main className="flex-1 max-w-[1600px] mx-auto w-full px-5 py-6">

        {/* ── DASHBOARD ─────────────────────────────────────────────────── */}
        {activeTab === 'dashboard' && (
          <div className="space-y-6 animate-in fade-in duration-300">

            {/* Critical Task Alert Banner */}
            {totalCriticalOverdue > 0 && (
              <div className="relative overflow-hidden bg-rose-500/15 border border-rose-500/40 rounded-xl p-4 flex items-center justify-between">
                {/* Blinking signal mast */}
                <div className="absolute left-3 top-0 bottom-0 flex flex-col items-center justify-center gap-1">
                  <div className="w-0.5 h-full bg-slate-800 absolute left-1/2" />
                  <div className="w-3 h-3 rounded-full bg-rose-500 animate-pulse relative z-10"
                    style={{ boxShadow: '0 0 10px rgba(239,68,68,0.8)' }} />
                </div>
                <div className="flex items-center gap-4 pl-8">
                  <div className="p-2 bg-rose-500/20 rounded-full">
                    <AlertOctagon className="w-5 h-5 text-rose-400" />
                  </div>
                  <div>
                    <h3 className="text-white font-bold text-sm">⚠ Critical Overdue Tasks — G&SR Action Required</h3>
                    <p className="text-rose-200/70 text-[11px] mt-0.5">
                      {totalCriticalOverdue} HIGH severity tasks overdue by more than 7 days. Immediate possession needed per G&SR 15.08.
                    </p>
                  </div>
                </div>
                <button onClick={() => setActiveTab('planner')}
                  className="flex-shrink-0 px-4 py-2 bg-rose-500 hover:bg-rose-600 text-white text-xs font-bold rounded-lg shadow-lg shadow-rose-500/20 transition-all cursor-pointer">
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
                <p className="text-xs text-slate-500 mt-0.5 font-mono">
                  Live maintenance intelligence — TMS + SMMS + TDMS integration
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="hidden lg:flex items-center gap-1.5 text-[9px] font-mono text-slate-600 border border-slate-800 px-2 py-1 rounded">
                  <MapPin className="w-3 h-3" />
                  CR / CSMT–PUNE CORRIDOR
                </span>
                <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-[11px] font-mono text-emerald-400">
                  <SignalDot color="green" />
                  All Systems Nominal
                </div>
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
                  accentColor="bg-gradient-to-r from-cyan-500 to-cyan-400"
                  borderColor="border-cyan-500/20"
                  km="KM 0+000"
                />
                <KpiCard
                  label="Critical Defects"
                  value={<span className="text-rose-400">{totalCritical}</span>}
                  sub="Immediate corridor possession needed"
                  icon={<Flame className="w-5 h-5 text-rose-400" />}
                  accentColor="bg-gradient-to-r from-rose-600 to-rose-400"
                  borderColor="border-rose-500/20"
                  km="PRIORITY"
                />
                <KpiCard
                  label="Safety Critical"
                  value={<span className="text-amber-400">{totalSafety}</span>}
                  sub="Direct train safety impact"
                  icon={<ShieldAlert className="w-5 h-5 text-amber-400" />}
                  accentColor="bg-gradient-to-r from-amber-600 to-amber-400"
                  borderColor="border-amber-500/20"
                  km="G&SR 15.08"
                />
                <KpiCard
                  label="High Priority"
                  value={<span className="text-orange-400">{totalHigh}</span>}
                  sub="Schedule within current week"
                  icon={<TrendingUp className="w-5 h-5 text-orange-400" />}
                  accentColor="bg-gradient-to-r from-orange-600 to-orange-400"
                  borderColor="border-orange-500/20"
                  km="THIS WEEK"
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

              {/* Map — 3/5 columns — flex column so map fills all remaining height */}
              <div className="xl:col-span-3 glass-panel rounded-2xl border border-slate-700/40 overflow-hidden flex flex-col">
                <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800/50
                  bg-gradient-to-r from-slate-900/80 to-transparent">
                  <div className="flex items-center gap-2">
                    {/* Mini signal mast */}
                    <div className="flex flex-col items-center gap-0.5">
                      <div className="w-0.5 h-3 bg-slate-700" />
                      <SignalDot color="green" />
                    </div>
                    <span className="text-xs font-bold text-white tracking-tight">
                      Maharashtra Railway Network — Station Urgency Graph
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[9px] font-mono text-emerald-400 flex items-center gap-1">
                      <span className="w-1 h-1 rounded-full bg-emerald-400 animate-pulse" />
                      LIVE
                    </span>
                    <span className="text-[9px] font-mono text-slate-500 px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
                      corridors_maharashtra_with_locals.csv
                    </span>
                  </div>
                </div>
                <div className="flex-1 p-3 min-h-0" style={{ minHeight: 480 }}>
                  <Suspense fallback={
                    <div className="flex items-center justify-center h-full min-h-64 text-slate-500 text-xs font-mono">
                      <div className="flex flex-col items-center gap-2">
                        <div className="w-6 h-6 border border-cyan-400/30 border-t-cyan-400 rounded-full animate-spin" />
                        Loading network…
                      </div>
                    </div>
                  }>
                    <MaharashtraNetworkMap height="100%" onNodeSelect={(_c: string) => {}} />
                  </Suspense>
                </div>
              </div>

              {/* Dept cards — 2/5 */}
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
                    colorName="text-cyan-400"
                    accentColor="bg-cyan-500"
                    borderColor="border-cyan-500/20 hover:border-cyan-400/50"
                    icon={<Wrench className="w-4 h-4" />}
                    onClick={() => setActiveTab('tms')}
                    systemCode="TMS / ENG"
                  />
                  <DeptCard
                    title="SMMS — Signal & Telecom"
                    sub="Interlocking, Point Machines, Axle Counters"
                    count={summary.S_AND_T.total}
                    safety={summary.S_AND_T.safety_critical}
                    critical={summary.S_AND_T.by_severity.CRITICAL || 0}
                    high={summary.S_AND_T.by_severity.HIGH || 0}
                    total={summary.S_AND_T.total}
                    colorName="text-purple-400"
                    accentColor="bg-purple-500"
                    borderColor="border-purple-500/20 hover:border-purple-400/50"
                    icon={<Radio className="w-4 h-4" />}
                    onClick={() => setActiveTab('smms')}
                    systemCode="SMMS / S&T"
                  />
                  <DeptCard
                    title="TDMS — Traction / OHE"
                    sub="25kV Lines, Isolators, Feeders"
                    count={summary.TRACTION.total}
                    safety={summary.TRACTION.safety_critical}
                    critical={summary.TRACTION.by_severity.CRITICAL || 0}
                    high={summary.TRACTION.by_severity.HIGH || 0}
                    total={summary.TRACTION.total}
                    colorName="text-amber-400"
                    accentColor="bg-amber-500"
                    borderColor="border-amber-500/20 hover:border-amber-400/50"
                    icon={<Zap className="w-4 h-4" />}
                    onClick={() => setActiveTab('tdms')}
                    systemCode="TDMS / OHE"
                  />
                  <LiveDelayWidget />
                </div>
              )}
            </div>

            {/* Integration & AI Pipeline Status */}
            <div className="glass-panel rounded-2xl border border-slate-700/40 p-5 relative overflow-hidden">
              {/* OHE wire decoration */}
              <div className="absolute top-0 left-0 right-0 h-0.5 bg-gradient-to-r from-transparent via-cyan-500/20 to-transparent" />

              <div className="flex items-center justify-between mb-4">
                <h3 className="text-xs font-bold text-white uppercase tracking-widest font-mono flex items-center gap-2">
                  <Wifi className="w-4 h-4 text-emerald-400" />
                  Integration & AI Pipeline Status
                </h3>
                <button onClick={() => setActiveTab('planner')}
                  className="text-[11px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1 transition-colors cursor-pointer">
                  Open AI Planner <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
                {[
                  { label: 'TMS Feed',     desc: 'Track defects',   colorClass: 'bg-cyan-500',    count: summary?.ENGINEERING.total ?? 0, active: true },
                  { label: 'SMMS Feed',    desc: 'Signal defects',  colorClass: 'bg-purple-500',  count: summary?.S_AND_T.total ?? 0,    active: true },
                  { label: 'TDMS Feed',    desc: 'OHE defects',     colorClass: 'bg-amber-500',   count: summary?.TRACTION.total ?? 0,   active: true },
                  { label: 'COA Timetable',desc: 'Train slots',     colorClass: 'bg-emerald-500', count: null, active: true },
                  { label: 'CP-SAT Engine',desc: 'OR-Tools v9.10',  colorClass: 'bg-rose-500',    count: null, active: true },
                  { label: 'XGBoost ML',   desc: 'Failure risk AI', colorClass: 'bg-blue-500',    count: null, active: true },
                ].map(item => (
                  <FeedPill key={item.label} {...item} />
                ))}
              </div>
            </div>

          </div>
        )}

        {/* ── DEPT TABS ──────────────────────────────────────────────────── */}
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
