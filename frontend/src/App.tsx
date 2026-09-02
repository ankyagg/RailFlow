import React, { useState, useEffect } from 'react';
import './App.css';
import { generateData, getTaskSummary } from './api/client';
import type { DepartmentSummary } from './types';
import TaskTable from './components/TaskTable';
import CandidateWindowsView from './components/CandidateWindowsView';
import PlannerView from './components/PlannerView';
import LoginPage from './components/LoginPage';
import { useAuth } from './contexts/AuthContext';
import {
  Train,
  Wrench,
  Radio,
  Zap,
  Calendar,
  Cpu,
  RefreshCw,
  Activity,
  Layers,
  ShieldAlert,
  AlertOctagon,
  ArrowUpRight,
  Sparkles,
  CheckCircle2,
  Clock,
  Compass,
  FileSpreadsheet,
  Gauge,
  Sliders
} from 'lucide-react';

type Tab = 'dashboard' | 'tms' | 'smms' | 'tdms' | 'coa' | 'planner';

interface TabItem {
  id: Tab;
  label: string;
  badge?: string;
  icon: React.ReactNode;
  dept?: string;
}

function App() {
  const { user, isAuthenticated, isLoading: authLoading, logout } = useAuth();
  const [activeTab, setActiveTab] = useState<Tab>('dashboard');
  const [dataLoaded, setDataLoaded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [summary, setSummary] = useState<Record<string, DepartmentSummary> | null>(null);
  const [currentTime, setCurrentTime] = useState(new Date().toLocaleTimeString('en-IN', { hour12: false }));

  // Live IST Clock
  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date().toLocaleTimeString('en-IN', { hour12: false }));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      await generateData();
      setDataLoaded(true);
      const s = await getTaskSummary();
      setSummary(s);
    } catch (e) {
      console.error('Failed to generate data:', e);
    }
    setLoading(false);
  };

  useEffect(() => {
    loadData();
  }, []);

  const tabs: TabItem[] = [
    { id: 'dashboard', label: 'Operations Matrix', icon: <Activity className="w-4 h-4" /> },
    { 
      id: 'tms', 
      label: 'TMS (Track)', 
      icon: <Wrench className="w-4 h-4 text-cyan-400" />, 
      badge: summary?.ENGINEERING ? `${summary.ENGINEERING.total}` : undefined,
      dept: 'ENGINEERING' 
    },
    { 
      id: 'smms', 
      label: 'SMMS (Signals)', 
      icon: <Radio className="w-4 h-4 text-purple-400" />, 
      badge: summary?.S_AND_T ? `${summary.S_AND_T.total}` : undefined,
      dept: 'S_AND_T' 
    },
    { 
      id: 'tdms', 
      label: 'TDMS (Traction/OHE)', 
      icon: <Zap className="w-4 h-4 text-amber-400" />, 
      badge: summary?.TRACTION ? `${summary.TRACTION.total}` : undefined,
      dept: 'TRACTION' 
    },
    { id: 'coa', label: 'COA Traffic', icon: <Train className="w-4 h-4 text-emerald-400" /> },
    { id: 'planner', label: 'CP-SAT Block Optimizer', icon: <Cpu className="w-4 h-4 text-rose-400" />, badge: 'OR-Tools' },
  ];

  // Filter tabs based on user's allowed systems
  const allowedSystems = user?.allowed_systems || [];
  const visibleTabs = tabs.filter((tab) => allowedSystems.includes(tab.id));

  const totalTasks = summary ? Object.values(summary).reduce((s, d) => s + d.total, 0) : 0;
  const totalCritical = summary ? Object.values(summary).reduce((s, d) => s + (d.by_severity?.CRITICAL || 0), 0) : 0;
  const totalSafety = summary ? Object.values(summary).reduce((s, d) => s + d.safety_critical, 0) : 0;

  // Gate: show login page if not authenticated
  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="w-8 h-8 border-2 border-cyan-400/30 border-t-cyan-400 rounded-full animate-spin" />
      </div>
    );
  }
  if (!isAuthenticated) {
    return <LoginPage />;
  }

  return (
    <div className="min-h-screen flex flex-col selection:bg-cyan-500 selection:text-slate-900">
      {/* High-Tech Top Navigation Bar */}
      <header className="border-b border-white/10 bg-slate-950/80 backdrop-blur-xl sticky top-0 z-50">
        <div className="max-w-[1536px] mx-auto px-6 py-3.5 flex flex-col md:flex-row md:items-center justify-between gap-4">
          
          {/* Logo & Platform identity */}
          <div className="flex items-center gap-3.5">
            <div className="relative">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 via-cyan-500 to-indigo-500 flex items-center justify-center shadow-lg shadow-cyan-500/25 border border-cyan-300/30">
                <Train className="w-5 h-5 text-slate-950 stroke-[2.5]" />
              </div>
              <span className="absolute -bottom-1 -right-1 flex h-3 w-3">
                <span className="animate-radar absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500 border-2 border-slate-950"></span>
              </span>
            </div>

            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-extrabold tracking-tight text-white flex items-center gap-1.5">
                  Rail<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 to-blue-400">Flow</span>
                </h1>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/30">
                  SIH 26027
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono text-slate-400 bg-slate-900 border border-slate-800 hidden sm:inline-block">
                  CENTRAL DIVISION • KALYAN CONTROL
                </span>
              </div>
              <p className="text-[11px] text-slate-400 font-medium">
                Autonomous Block Scheduling & Multi-Department Possessions Matrix
              </p>
            </div>
          </div>

          {/* Right Status Controls */}
          <div className="flex items-center gap-3">
            {/* Live IST clock */}
            <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-900/90 border border-slate-800 text-xs font-mono text-slate-300">
              <Clock className="w-3.5 h-3.5 text-cyan-400" />
              <span>{currentTime} IST</span>
              <span className="text-slate-600">|</span>
              <span className="text-emerald-400 font-semibold flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                SOLVER ONLINE
              </span>
            </div>

            {/* Logged-in user info */}
            {user && (
              <div className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-900/90 border border-slate-800 text-xs">
                <div className="w-6 h-6 rounded-full bg-gradient-to-tr from-cyan-500 to-blue-500 flex items-center justify-center text-[10px] font-bold text-slate-950">
                  {user.display_name.charAt(0)}
                </div>
                <div className="leading-tight">
                  <div className="font-semibold text-white text-[11px]">{user.display_name}</div>
                  <div className="text-[9px] text-slate-500 font-mono">{user.designation}</div>
                </div>
              </div>
            )}

            {/* Regenerate Feed Button */}
            <button
              onClick={loadData}
              disabled={loading}
              className="px-3.5 py-1.5 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold rounded-lg text-xs flex items-center gap-2 shadow-md shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              {loading ? 'Ingesting Feed...' : 'Sync Demands Feed'}
            </button>

            {/* Logout */}
            <button
              onClick={logout}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 border border-transparent hover:border-rose-500/30 transition-all cursor-pointer"
            >
              Logout
            </button>
          </div>
        </div>

        {/* Tab Navigation Ribbon */}
        <div className="border-t border-slate-800/80 bg-slate-950/50">
          <div className="max-w-[1536px] mx-auto px-6">
            <div className="flex gap-2 overflow-x-auto py-2 scrollbar-none">
              {visibleTabs.map((tab) => {
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={`flex items-center gap-2 px-3.5 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer whitespace-nowrap ${
                      isActive
                        ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 shadow-sm shadow-cyan-500/10'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900/60 border border-transparent'
                    }`}
                  >
                    {tab.icon}
                    <span>{tab.label}</span>
                    {tab.badge && (
                      <span
                        className={`text-[10px] font-mono px-1.5 py-0.2 rounded-full ${
                          isActive
                            ? 'bg-cyan-400 text-slate-950 font-bold'
                            : 'bg-slate-800 text-slate-400'
                        }`}
                      >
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

      {/* Main Container */}
      <main className="flex-1 max-w-[1536px] mx-auto w-full px-6 py-8">
        {/* Operations Matrix / Dashboard */}
        {activeTab === 'dashboard' && summary && (
          <div className="space-y-8 animate-in fade-in duration-300">
            {/* Top KPI Banner */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="glass-panel glass-panel-hover p-5 rounded-2xl relative overflow-hidden">
                <div className="flex justify-between items-start">
                  <div>
                    <span className="text-[11px] font-mono font-semibold uppercase tracking-wider text-slate-400 block mb-1">
                      Integrated Demands
                    </span>
                    <h3 className="text-3xl font-black text-white font-mono">{totalTasks}</h3>
                    <p className="text-xs text-slate-400 mt-1">Across 3 infrastructure departments</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                    <Layers className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
                  <span>TMS: 20 • SMMS: 15 • TDMS: 15</span>
                  <span className="text-cyan-400 font-mono">100% indexed</span>
                </div>
              </div>

              <div className="glass-panel glass-panel-hover p-5 rounded-2xl relative overflow-hidden border-rose-500/20">
                <div className="flex justify-between items-start">
                  <div>
                    <span className="text-[11px] font-mono font-semibold uppercase tracking-wider text-rose-400 block mb-1">
                      Critical Defects
                    </span>
                    <h3 className="text-3xl font-black text-rose-400 font-mono">{totalCritical}</h3>
                    <p className="text-xs text-slate-400 mt-1">Requires emergency corridor possession</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-rose-500/10 text-rose-400 border border-rose-500/20">
                    <AlertOctagon className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
                  <span className="text-rose-400 font-semibold font-mono">High Urgency Escalate</span>
                  <span className="text-slate-500 font-mono">Priority &gt; 75.0</span>
                </div>
              </div>

              <div className="glass-panel glass-panel-hover p-5 rounded-2xl relative overflow-hidden border-amber-500/20">
                <div className="flex justify-between items-start">
                  <div>
                    <span className="text-[11px] font-mono font-semibold uppercase tracking-wider text-amber-400 block mb-1">
                      Safety Critical Assets
                    </span>
                    <h3 className="text-3xl font-black text-amber-400 font-mono">{totalSafety}</h3>
                    <p className="text-xs text-slate-400 mt-1">Direct train movement safety impact</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-amber-500/10 text-amber-400 border border-amber-500/20">
                    <ShieldAlert className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
                  <span className="text-amber-400 font-medium">38% of total backlog</span>
                  <span className="text-slate-500 font-mono">BR-01 Safety Rule</span>
                </div>
              </div>

              <div className="glass-panel glass-panel-hover p-5 rounded-2xl relative overflow-hidden border-indigo-500/20">
                <div className="flex justify-between items-start">
                  <div>
                    <span className="text-[11px] font-mono font-semibold uppercase tracking-wider text-indigo-400 block mb-1">
                      Monitored Corridors
                    </span>
                    <h3 className="text-3xl font-black text-indigo-300 font-mono">5 Sections</h3>
                    <p className="text-xs text-slate-400 mt-1">478 KM pilot network coverage</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                    <Compass className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
                  <span className="text-indigo-400 font-mono">KYN-KSRA • BRC-ADI</span>
                  <span className="text-emerald-400 font-mono">Active</span>
                </div>
              </div>
            </div>

            {/* Department Portals Strip */}
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-white tracking-tight flex items-center gap-2">
                    <Sliders className="w-4 h-4 text-cyan-400" />
                    Departmental Maintenance Feeds
                  </h2>
                  <p className="text-xs text-slate-400">
                    Click any department to inspect backlog, assets, and priority engine breakdowns
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* Engineering Card */}
                <div 
                  onClick={() => setActiveTab('tms')}
                  className="glass-panel glass-panel-hover p-6 rounded-2xl cursor-pointer border-t-2 border-t-cyan-500 group relative"
                >
                  <div className="flex justify-between items-start mb-4">
                    <div className="flex items-center gap-3">
                      <div className="p-3 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 group-hover:bg-cyan-500 group-hover:text-slate-950 transition-all">
                        <Wrench className="w-5 h-5" />
                      </div>
                      <div>
                        <h3 className="text-base font-bold text-white group-hover:text-cyan-400 transition-colors">
                          TMS — Engineering / P.Way
                        </h3>
                        <p className="text-xs text-slate-400">Tracks, Rails, Switches & Civil</p>
                      </div>
                    </div>
                    <ArrowUpRight className="w-4 h-4 text-slate-500 group-hover:text-cyan-400 transition-colors" />
                  </div>

                  <div className="mb-4">
                    <div className="flex items-baseline gap-2">
                      <span className="text-3xl font-black font-mono text-white">
                        {summary.ENGINEERING.total}
                      </span>
                      <span className="text-xs text-slate-400">tasks awaiting block</span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">
                      Safety Critical: <strong className="text-amber-400 font-mono">{summary.ENGINEERING.safety_critical}</strong>
                    </p>
                  </div>

                  {/* Severity Bars */}
                  <div className="space-y-2 pt-3 border-t border-slate-800/80 text-xs">
                    <div className="flex justify-between items-center text-[11px]">
                      <span className="text-rose-400 font-medium">Critical</span>
                      <span className="font-mono text-slate-300">{summary.ENGINEERING.by_severity.CRITICAL}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-rose-500 rounded-full" style={{ width: `${(summary.ENGINEERING.by_severity.CRITICAL / summary.ENGINEERING.total) * 100}%` }} />
                    </div>

                    <div className="flex justify-between items-center text-[11px]">
                      <span className="text-amber-400 font-medium">High</span>
                      <span className="font-mono text-slate-300">{summary.ENGINEERING.by_severity.HIGH}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-500 rounded-full" style={{ width: `${(summary.ENGINEERING.by_severity.HIGH / summary.ENGINEERING.total) * 100}%` }} />
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-800/80 text-right">
                    <span className="text-xs font-semibold text-cyan-400 group-hover:underline flex items-center justify-end gap-1">
                      Open P.Way Backlog <ArrowUpRight className="w-3.5 h-3.5" />
                    </span>
                  </div>
                </div>

                {/* S&T Card */}
                <div 
                  onClick={() => setActiveTab('smms')}
                  className="glass-panel glass-panel-hover p-6 rounded-2xl cursor-pointer border-t-2 border-t-purple-500 group relative"
                >
                  <div className="flex justify-between items-start mb-4">
                    <div className="flex items-center gap-3">
                      <div className="p-3 rounded-xl bg-purple-500/10 text-purple-400 border border-purple-500/20 group-hover:bg-purple-500 group-hover:text-slate-950 transition-all">
                        <Radio className="w-5 h-5" />
                      </div>
                      <div>
                        <h3 className="text-base font-bold text-white group-hover:text-purple-400 transition-colors">
                          SMMS — Signal & Telecom
                        </h3>
                        <p className="text-xs text-slate-400">Interlocking, Point Machines, Axles</p>
                      </div>
                    </div>
                    <ArrowUpRight className="w-4 h-4 text-slate-500 group-hover:text-purple-400 transition-colors" />
                  </div>

                  <div className="mb-4">
                    <div className="flex items-baseline gap-2">
                      <span className="text-3xl font-black font-mono text-white">
                        {summary.S_AND_T.total}
                      </span>
                      <span className="text-xs text-slate-400">tasks awaiting block</span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">
                      Safety Critical: <strong className="text-amber-400 font-mono">{summary.S_AND_T.safety_critical}</strong>
                    </p>
                  </div>

                  {/* Severity Bars */}
                  <div className="space-y-2 pt-3 border-t border-slate-800/80 text-xs">
                    <div className="flex justify-between items-center text-[11px]">
                      <span className="text-rose-400 font-medium">Critical</span>
                      <span className="font-mono text-slate-300">{summary.S_AND_T.by_severity.CRITICAL}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-rose-500 rounded-full" style={{ width: `${(summary.S_AND_T.by_severity.CRITICAL / summary.S_AND_T.total) * 100}%` }} />
                    </div>

                    <div className="flex justify-between items-center text-[11px]">
                      <span className="text-amber-400 font-medium">High</span>
                      <span className="font-mono text-slate-300">{summary.S_AND_T.by_severity.HIGH}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-500 rounded-full" style={{ width: `${(summary.S_AND_T.by_severity.HIGH / summary.S_AND_T.total) * 100}%` }} />
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-800/80 text-right">
                    <span className="text-xs font-semibold text-purple-400 group-hover:underline flex items-center justify-end gap-1">
                      Open S&T Backlog <ArrowUpRight className="w-3.5 h-3.5" />
                    </span>
                  </div>
                </div>

                {/* Traction Card */}
                <div 
                  onClick={() => setActiveTab('tdms')}
                  className="glass-panel glass-panel-hover p-6 rounded-2xl cursor-pointer border-t-2 border-t-amber-500 group relative"
                >
                  <div className="flex justify-between items-start mb-4">
                    <div className="flex items-center gap-3">
                      <div className="p-3 rounded-xl bg-amber-500/10 text-amber-400 border border-amber-500/20 group-hover:bg-amber-500 group-hover:text-slate-950 transition-all">
                        <Zap className="w-5 h-5" />
                      </div>
                      <div>
                        <h3 className="text-base font-bold text-white group-hover:text-amber-400 transition-colors">
                          TDMS — Traction / OHE
                        </h3>
                        <p className="text-xs text-slate-400">25kV Lines, Isolators & Feeders</p>
                      </div>
                    </div>
                    <ArrowUpRight className="w-4 h-4 text-slate-500 group-hover:text-amber-400 transition-colors" />
                  </div>

                  <div className="mb-4">
                    <div className="flex items-baseline gap-2">
                      <span className="text-3xl font-black font-mono text-white">
                        {summary.TRACTION.total}
                      </span>
                      <span className="text-xs text-slate-400">tasks awaiting block</span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">
                      Safety Critical: <strong className="text-amber-400 font-mono">{summary.TRACTION.safety_critical}</strong>
                    </p>
                  </div>

                  {/* Severity Bars */}
                  <div className="space-y-2 pt-3 border-t border-slate-800/80 text-xs">
                    <div className="flex justify-between items-center text-[11px]">
                      <span className="text-rose-400 font-medium">Critical</span>
                      <span className="font-mono text-slate-300">{summary.TRACTION.by_severity.CRITICAL}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-rose-500 rounded-full" style={{ width: `${(summary.TRACTION.by_severity.CRITICAL / summary.TRACTION.total) * 100}%` }} />
                    </div>

                    <div className="flex justify-between items-center text-[11px]">
                      <span className="text-amber-400 font-medium">High</span>
                      <span className="font-mono text-slate-300">{summary.TRACTION.by_severity.HIGH}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-500 rounded-full" style={{ width: `${(summary.TRACTION.by_severity.HIGH / summary.TRACTION.total) * 100}%` }} />
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-800/80 text-right">
                    <span className="text-xs font-semibold text-amber-400 group-hover:underline flex items-center justify-end gap-1">
                      Open OHE Backlog <ArrowUpRight className="w-3.5 h-3.5" />
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Bottom Pilot Corridors Status Strip */}
            <div className="glass-panel p-6 rounded-2xl border border-white/5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-white uppercase tracking-wider font-mono flex items-center gap-2">
                    <Compass className="w-4 h-4 text-cyan-400" />
                    Pilot Corridor Possessions Scope
                  </h3>
                  <p className="text-xs text-slate-400">
                    Indian Railways Western & Central Railway pilot corridor sectors
                  </p>
                </div>
                <span className="text-xs font-mono px-2.5 py-1 rounded bg-slate-900 text-slate-300 border border-slate-800">
                  5 ACTIVE CORRIDORS
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-5 gap-3 text-xs">
                {[
                  { id: 'COR-KYN-KSRA', name: 'Kalyan – Kasara', zone: 'Central Railway', km: 'KM 54–74' },
                  { id: 'COR-KYN-KJT', name: 'Kalyan – Karjat', zone: 'Central Railway', km: 'KM 54–82' },
                  { id: 'COR-CSTM-TNA', name: 'CSMT – Thane Suburban', zone: 'Central Railway', km: 'KM 0–34' },
                  { id: 'COR-BRC-ADI', name: 'Vadodara – Ahmedabad', zone: 'Western Railway', km: 'KM 0–100' },
                  { id: 'COR-NDLS-AGC', name: 'New Delhi – Agra Cantt', zone: 'Northern Railway', km: 'KM 0–188' },
                ].map((cor) => (
                  <div key={cor.id} className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 hover:border-cyan-500/40 transition-colors">
                    <div className="font-mono font-bold text-white truncate">{cor.id}</div>
                    <div className="text-cyan-400 font-medium truncate mt-0.5">{cor.name}</div>
                    <div className="text-[10px] text-slate-400 mt-1 flex justify-between">
                      <span>{cor.zone}</span>
                      <span className="font-mono">{cor.km}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Dedicated Department Tabs */}
        {activeTab === 'tms' && (
          <TaskTable 
            department="ENGINEERING" 
            departmentLabel="Track Management System (TMS) — P.Way & Civil"
            departmentColor="cyan"
          />
        )}

        {activeTab === 'smms' && (
          <TaskTable 
            department="S_AND_T" 
            departmentLabel="Signal Maintenance & Management System (SMMS) — S&T"
            departmentColor="purple"
          />
        )}

        {activeTab === 'tdms' && (
          <TaskTable 
            department="TRACTION" 
            departmentLabel="Traction Distribution Management System (TDMS) — Electrical OHE"
            departmentColor="amber"
          />
        )}

        {/* COA Traffic & Availability Engine Screen */}
        {activeTab === 'coa' && <CandidateWindowsView />}

        {/* Master Planner Screen */}
        {activeTab === 'planner' && <PlannerView />}
      </main>
    </div>
  );
}

export default App;
