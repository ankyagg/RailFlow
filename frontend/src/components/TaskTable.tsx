import React, { useEffect, useState, useMemo } from 'react';
import { getTasks, getTask } from '../api/client';
import type { MaintenanceTask, PriorityResult } from '../types';
import { 
  Search, 
  Filter, 
  AlertTriangle, 
  ShieldAlert, 
  Clock, 
  Wrench, 
  Zap, 
  Radio, 
  Calendar, 
  ArrowUpRight, 
  X, 
  CheckCircle2,
  Sliders,
  ChevronRight,
  TrendingUp,
  Activity,
  Layers,
  PlusCircle,
  MapPin
} from 'lucide-react';
import CreateTaskModal from './CreateTaskModal';

interface TaskTableProps {
  department: string;
  departmentLabel: string;
  departmentColor: 'cyan' | 'purple' | 'amber';
}

export default function TaskTable({ department, departmentLabel, departmentColor }: TaskTableProps) {
  const [tasks, setTasks] = useState<MaintenanceTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedSeverity, setSelectedSeverity] = useState<string>('ALL');
  const [safetyOnly, setSafetyOnly] = useState(false);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedTask, setSelectedTask] = useState<{
    task: MaintenanceTask;
    priority: PriorityResult;
  } | null>(null);

  const fetchTasks = () => {
    setLoading(true);
    getTasks({ department, scored: true })
      .then((data) => {
        setTasks(data.tasks || []);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  };

  useEffect(() => {
    fetchTasks();
  }, [department]);

  const handleTaskClick = async (taskId: string) => {
    try {
      const data = await getTask(taskId);
      setSelectedTask(data);
    } catch (e) {
      console.error(e);
    }
  };

  const filteredTasks = useMemo(() => {
    return tasks.filter((task) => {
      const matchesSearch = 
        task.defect_type.toLowerCase().includes(searchQuery.toLowerCase()) ||
        task.task_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        task.asset_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        task.corridor_id.toLowerCase().includes(searchQuery.toLowerCase());
      
      const matchesSeverity = selectedSeverity === 'ALL' || task.severity === selectedSeverity;
      const matchesSafety = !safetyOnly || task.safety_critical;

      return matchesSearch && matchesSeverity && matchesSafety;
    });
  }, [tasks, searchQuery, selectedSeverity, safetyOnly]);

  const getPriorityColor = (score: number | null) => {
    if (score === null) return { text: 'text-slate-400', bg: 'bg-slate-700', border: 'border-slate-600', ring: 'ring-slate-500/20' };
    if (score >= 75) return { text: 'text-rose-400', bg: 'bg-rose-500/20', border: 'border-rose-500/40', ring: 'ring-rose-500/30' };
    if (score >= 55) return { text: 'text-amber-400', bg: 'bg-amber-500/20', border: 'border-amber-500/40', ring: 'ring-amber-500/30' };
    if (score >= 35) return { text: 'text-sky-400', bg: 'bg-sky-500/20', border: 'border-sky-500/40', ring: 'ring-sky-500/30' };
    return { text: 'text-emerald-400', bg: 'bg-emerald-500/20', border: 'border-emerald-500/40', ring: 'ring-emerald-500/30' };
  };

  const getSeverityBadge = (severity: string) => {
    switch (severity) {
      case 'CRITICAL':
        return 'bg-red-600 text-white border-red-500';
      case 'HIGH':
        return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
      case 'MEDIUM':
        return 'bg-yellow-500/15 text-yellow-300 border-yellow-500/30';
      case 'LOW':
        return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
      default:
        return 'bg-slate-500/15 text-slate-300 border-slate-500/30';
    }
  };

  const colorThemes = {
    cyan: { border: 'border-cyan-500/30', glow: 'from-cyan-500/10', tag: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20' },
    purple: { border: 'border-purple-500/30', glow: 'from-purple-500/10', tag: 'bg-purple-500/10 text-purple-400 border-purple-500/20' },
    amber: { border: 'border-amber-500/30', glow: 'from-amber-500/10', tag: 'bg-amber-500/10 text-amber-400 border-amber-500/20' },
  };

  return (
    <div className="space-y-6">
      {/* Header & Controls bar */}
      <div className="glass-panel p-5 rounded-2xl flex flex-col md:flex-row gap-4 items-stretch md:items-center justify-between border border-slate-200 bg-white">
        <div className="flex items-center gap-3">
          <div className={`p-2.5 rounded-xl ${colorThemes[departmentColor].tag}`}>
            {department === 'ENGINEERING' && <Wrench className="w-5 h-5" />}
            {department === 'S_AND_T' && <Radio className="w-5 h-5" />}
            {department === 'TRACTION' && <Zap className="w-5 h-5" />}
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900 tracking-tight">{departmentLabel}</h2>
            <p className="text-xs text-slate-500">
              {filteredTasks.length} active maintenance demand records indexed
            </p>
          </div>
        </div>

        {/* Filter Toolbar */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Search Input */}
          <div className="relative min-w-[220px]">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              placeholder="Search defects, tasks, assets..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-xs bg-white border border-slate-300 rounded-lg text-slate-700 placeholder-slate-500 focus:outline-none focus:border-red-400 focus:ring-1 focus:ring-red-100 transition-all"
            />
          </div>

          {/* Severity selector */}
          <div className="flex items-center bg-slate-100 border border-slate-300 rounded-lg p-0.5 text-xs">
            {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM'].map((sev) => (
              <button
                key={sev}
                onClick={() => setSelectedSeverity(sev)}
                className={`px-2.5 py-1 rounded-md transition-all font-medium ${
                  selectedSeverity === sev
                    ? 'bg-red-600 text-white hover:text-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {sev}
              </button>
            ))}
          </div>

          {/* Safety only toggle */}
          <button
            onClick={() => setSafetyOnly(!safetyOnly)}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition-all ${
              safetyOnly
                ? 'bg-red-600 text-white border-red-500 shadow-sm hover:bg-red-700 hover:text-white'
                : 'bg-white text-slate-700 border-slate-300 hover:text-slate-900'
            }`}
          >
            <ShieldAlert className="w-3.5 h-3.5 text-rose-400" />
            Safety Critical
          </button>

          {/* Report Defect Action */}
          <button
            onClick={() => setIsModalOpen(true)}
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-gradient-to-r from-red-700 to-red-600 hover:from-red-600 hover:to-red-500 !text-white hover:!text-white font-bold text-xs shadow-md shadow-red-900/20 transition-all cursor-pointer [&_*]:!text-white"
          >
            <PlusCircle className="w-4 h-4 !text-white" />
            Report Defect
          </button>
        </div>
      </div>

      {/* Main Table Area */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start lg:items-stretch">
        {/* Table Container */}
        <div className={`${selectedTask ? 'lg:col-span-7' : 'lg:col-span-12'} min-w-0 transition-all duration-300 lg:max-h-[calc(100dvh-220px)] lg:overflow-y-auto lg:overscroll-contain`}>
          <div className="glass-panel rounded-2xl overflow-hidden border border-slate-200 shadow-sm">
            {loading ? (
              <div className="py-20 flex flex-col items-center justify-center text-slate-500 gap-3">
                <div className="w-8 h-8 border-2 border-red-200 border-t-red-600 rounded-full animate-spin" />
                <p className="text-xs uppercase tracking-wider font-mono">Querying canonical database...</p>
              </div>
            ) : filteredTasks.length === 0 ? (
              <div className="py-20 text-center text-slate-500">
                <AlertTriangle className="w-8 h-8 mx-auto mb-2 text-amber-400/60" />
                <p className="text-sm font-medium text-slate-700">No tasks match your filters</p>
                <p className="text-xs text-slate-500 mt-1">Try resetting the search or severity criteria</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[920px] text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-mono uppercase tracking-wider text-slate-600">
                      <th className="py-3.5 px-4 font-semibold">Priority</th>
                      <th className="py-3.5 px-4 font-semibold">Task / Asset</th>
                      <th className="py-3.5 px-4 font-semibold">Defect Description</th>
                      <th className="py-3.5 px-4 font-semibold">Severity</th>
                      <th className="py-3.5 px-4 font-semibold">Corridor</th>
                      <th className="py-3.5 px-4 font-semibold">Est. Block</th>
                      <th className="py-3.5 px-4 font-semibold text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/50 text-xs">
                    {filteredTasks.map((task) => {
                      const pStyle = getPriorityColor(task.priority_score);
                      const isSelected = selectedTask?.task.task_id === task.task_id;
                      return (
                        <tr
                          key={task.task_id}
                          onClick={() => handleTaskClick(task.task_id)}
                          className={`cursor-pointer group transition-colors duration-150 ${
                            isSelected
                              ? 'bg-red-50'
                              : 'hover:bg-slate-50'
                          }`}
                        >
                          {/* Priority Gauge */}
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <div className="flex items-center gap-2.5">
                              <span className={`font-mono font-bold text-xs px-2 py-0.5 rounded-md border ${pStyle.bg} ${pStyle.text} ${pStyle.border}`}>
                                {task.priority_score ? task.priority_score.toFixed(1) : '—'}
                              </span>
                              <div className="w-12 h-1.5 bg-slate-200 rounded-full overflow-hidden hidden sm:block">
                                <div
                                  className="h-full rounded-full transition-all duration-500"
                                  style={{
                                    width: `${task.priority_score || 0}%`,
                                    backgroundColor:
                                      (task.priority_score || 0) >= 75
                                        ? '#f43f5e'
                                        : (task.priority_score || 0) >= 55
                                        ? '#f59e0b'
                                        : '#06b6d4',
                                  }}
                                />
                              </div>
                            </div>
                          </td>

                          {/* Task ID / Asset ID */}
                          <td className="py-3.5 px-4">
                            <div className="font-mono font-semibold text-slate-800 group-hover:text-red-700 transition-colors">
                              {task.task_id}
                            </div>
                            <div className="font-mono text-[10px] text-slate-500 mt-0.5">
                              {task.asset_id}
                            </div>
                          </td>

                          {/* Defect */}
                          <td className="py-3.5 px-4 max-w-[220px]">
                            <div className="font-medium text-slate-700 truncate flex items-center gap-1.5">
                              {task.safety_critical && (
                                <span className="inline-block w-2 h-2 rounded-full bg-rose-500 shadow-sm shadow-rose-500 animate-pulse flex-shrink-0" title="Safety Critical" />
                              )}
                              <span className="truncate">{task.defect_type}</span>
                            </div>
                            <div className="text-[11px] text-slate-500 flex items-center gap-2 mt-0.5">
                              <span>{task.required_crew_type}</span>
                              {task.overdue_days > 0 && (
                                <span className="text-rose-400 font-semibold font-mono">
                                  +{task.overdue_days}d overdue
                                </span>
                              )}
                            </div>
                          </td>

                          {/* Severity */}
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border ${getSeverityBadge(task.severity)}`}>
                              {task.severity}
                            </span>
                            {task.failure_risk != null && (
                              <div className="mt-1.5">
                                <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-purple-500/10 text-purple-400 border border-purple-500/30" title="XGBoost Failure Prediction Score">
                                  AI Risk: {task.failure_risk}%
                                </span>
                              </div>
                            )}
                          </td>

                          {/* Corridor & Railway Location */}
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            <div className="font-mono text-[11px] !text-white font-semibold bg-red-600 px-2 py-0.5 rounded border border-red-500 w-fit">
                              {task.corridor_id}
                            </div>
                            <div className="font-mono text-[10px] text-slate-500 mt-1 flex items-center gap-1">
                              <MapPin className="w-3 h-3 text-cyan-400 flex-shrink-0" />
                              <span className="truncate max-w-[140px]">
                                {task.km_chainage ? `${task.line ? task.line + ' ' : ''}KM ${task.km_chainage}` : (task.location_description || 'KM Offset')}
                              </span>
                            </div>
                          </td>

                          {/* Duration */}
                          <td className="py-3.5 px-4 whitespace-nowrap text-slate-300 font-mono">
                            <div className="flex items-center gap-1.5">
                              <Clock className="w-3.5 h-3.5 text-slate-400" />
                              <span>{task.estimated_work_minutes} min</span>
                            </div>
                            <div className="text-[10px] text-slate-500">
                              +{task.setup_minutes + task.clearance_minutes}m buffer
                            </div>
                          </td>

                          {/* Details action */}
                          <td className="py-3.5 px-4 text-right">
                            <button
                              className={`p-1.5 rounded-lg border transition-all ${
                                isSelected 
                                  ? 'bg-red-600 text-white border-red-500' 
                                  : 'bg-slate-100 text-slate-600 border-slate-300 hover:text-slate-900 hover:bg-slate-200'
                              }`}
                            >
                              <ChevronRight className="w-4 h-4" />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Task Deep-Inspection Panel */}
        {selectedTask && (
          <div className="lg:col-span-5 min-w-0 sticky top-6 max-h-[calc(100dvh-220px)] overflow-y-auto overscroll-contain animate-in fade-in slide-in-from-right-4 duration-200">
            <div className="glass-panel min-w-0 p-6 rounded-2xl border border-cyan-500/30 shadow-2xl relative overflow-hidden">
              <div className="absolute top-0 right-0 w-48 h-48 bg-gradient-to-bl from-cyan-500/10 via-transparent to-transparent rounded-bl-full pointer-events-none" />

              {/* Drawer Header */}
              <div className="flex items-start justify-between gap-3 pb-4 border-b border-slate-800/80 mb-5">
                <div className="min-w-0">
                  <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold border mb-2 ${getSeverityBadge(selectedTask.task.severity)}`}>
                    {selectedTask.task.severity} DEFECT
                  </span>
                  <h3 className="text-base font-bold text-white tracking-tight">
                    {selectedTask.task.defect_type}
                  </h3>
                  <p className="font-mono text-xs text-cyan-400 mt-0.5 break-words">
                    {selectedTask.task.task_id} • Source: {selectedTask.task.source_system} ({selectedTask.task.source_record_id})
                  </p>
                </div>
                <button
                  onClick={() => setSelectedTask(null)}
                  className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800/80 transition-all"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* Priority Engine Mathematical Breakdown */}
              <div className="mb-6 p-4 rounded-xl bg-slate-900/90 border border-slate-800">
                  <div className="flex items-start justify-between gap-3 mb-3">
                  <div className="min-w-0 flex items-center gap-2">
                    <Activity className="w-4 h-4 text-cyan-400" />
                    <span className="text-xs font-semibold text-slate-200 uppercase tracking-wider font-mono">
                      Priority Engine Score
                    </span>
                  </div>
                  <span className="shrink-0 text-2xl font-black font-mono text-cyan-400">
                    {selectedTask.priority.priority_score.toFixed(1)}
                    <span className="text-xs font-normal text-slate-500 ml-1">/ 100</span>
                  </span>
                </div>

                {/* Score Formula Visualizer */}
                <div className="space-y-2 text-xs">
                  {Object.entries(selectedTask.priority.factors).map(([name, item]) => {
                    const factorColors: Record<string, string> = {
                      safety_criticality: 'bg-rose-500',
                      asset_criticality: 'bg-indigo-500',
                      urgency: 'bg-amber-500',
                      failure_risk: 'bg-purple-500',
                      operational_impact: 'bg-cyan-500',
                    };

                    return (
                      <div key={name} className="space-y-1">
                        <div className="flex flex-wrap justify-between items-center gap-x-3 gap-y-0.5 text-[11px]">
                          <span className="text-slate-400 capitalize">{name.replace(/_/g, ' ')}</span>
                          <span className="font-mono text-slate-300 text-right">
                            {item.raw} × {item.weight} = <strong className="text-white">{item.contribution.toFixed(1)}</strong>
                          </span>
                        </div>
                        <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full ${factorColors[name] || 'bg-cyan-500'}`}
                            style={{ width: `${item.raw}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Operational & Possession Requirements */}
              <div className="space-y-4 text-xs">
                <h4 className="font-semibold text-slate-300 uppercase tracking-wider font-mono flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-cyan-400" />
                  Corridor Possession Constraints
                </h4>

                {/* Railway Location Details */}
                <div className="p-3.5 rounded-xl bg-slate-900/90 border border-slate-800 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-cyan-400 font-bold flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5 text-cyan-400" />
                      Railway Location Identification
                    </span>
                    <span className="text-[10px] text-slate-500 font-mono">No GPS Required</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div className="p-2 rounded bg-slate-950/60 border border-slate-800">
                      <span className="text-slate-400 text-[9px] uppercase font-mono block">Zone / Division</span>
                      <span className="font-mono font-semibold text-slate-200">
                        {selectedTask.task.zone || 'CR'} / {selectedTask.task.division || 'Mumbai'} Div
                      </span>
                    </div>
                    <div className="p-2 rounded bg-slate-950/60 border border-slate-800">
                      <span className="text-slate-400 text-[9px] uppercase font-mono block">Line & KM Chainage</span>
                      <span className="font-mono font-semibold text-cyan-300">
                        {selectedTask.task.line || 'UP Line'} @ KM {selectedTask.task.km_chainage || '58/14'}
                      </span>
                    </div>
                  </div>
                  <div className="p-2 rounded bg-slate-950/60 border border-slate-800 font-mono text-[11px] text-slate-300 flex items-center justify-between">
                    <span className="text-slate-400 text-[9px] uppercase">Location Summary:</span>
                    <span className="font-semibold text-slate-200 truncate ml-2">
                      {selectedTask.task.location_description || `${selectedTask.task.zone || 'CR'} / ${selectedTask.task.corridor_id}`}
                    </span>
                  </div>
                  {selectedTask.task.latitude && selectedTask.task.longitude && (
                    <div className="text-[10px] font-mono text-slate-400 pt-0.5 flex items-center gap-1">
                      <span>GPS Coordinates: {selectedTask.task.latitude.toFixed(4)}, {selectedTask.task.longitude.toFixed(4)}</span>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
                    <span className="text-slate-400 text-[10px] uppercase block font-mono">Block Required</span>
                    <span className="font-semibold text-slate-200">{selectedTask.task.required_block_type} Possession</span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
                    <span className="text-slate-400 text-[10px] uppercase block font-mono">Target Corridor</span>
                    <span className="font-mono font-semibold text-cyan-400">{selectedTask.task.corridor_id}</span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
                    <span className="text-slate-400 text-[10px] uppercase block font-mono">Total Window</span>
                    <span className="font-mono font-semibold text-slate-200">
                      {selectedTask.task.estimated_work_minutes + selectedTask.task.setup_minutes + selectedTask.task.clearance_minutes} mins
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
                    <span className="text-slate-400 text-[10px] uppercase block font-mono">Crew Assigned</span>
                    <span className="font-semibold text-slate-200">
                      {selectedTask.task.required_crew_type} ({selectedTask.task.required_crew_count} personnel)
                    </span>
                  </div>
                </div>

                {/* Safety Isolation Switches */}
                <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 space-y-2">
                  <span className="text-slate-400 text-[10px] uppercase font-mono block">Safety Protocol Checks</span>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-300">Track Occupation (P.Way):</span>
                    <span className="font-mono font-semibold text-emerald-400">
                      {selectedTask.task.track_occupation_required ? 'YES (Full Block)' : 'NO'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-300">Signal Disconnection (S&T):</span>
                    <span className={`font-mono font-semibold ${selectedTask.task.signal_disconnection_required ? 'text-amber-400' : 'text-slate-500'}`}>
                      {selectedTask.task.signal_disconnection_required ? 'YES (Memo Issued)' : 'NO'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-300">25kV Power Isolation (OHE):</span>
                    <span className={`font-mono font-semibold ${selectedTask.task.power_isolation_required ? 'text-rose-400' : 'text-slate-500'}`}>
                      {selectedTask.task.power_isolation_required ? 'YES (Permit to Work)' : 'NO'}
                    </span>
                  </div>
                </div>

                {/* Action footer */}
                <div className="pt-2">
                  <button
                    onClick={() => alert(`Simulating optimizer candidate window placement for task ${selectedTask.task.task_id} on ${selectedTask.task.corridor_id}...`)}
                    className="w-full py-2.5 px-4 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white font-semibold rounded-xl text-xs flex items-center justify-center gap-2 shadow-lg shadow-cyan-900/30 transition-all cursor-pointer"
                  >
                    <TrendingUp className="w-4 h-4" />
                    Simulate Block Candidate Placement
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      <CreateTaskModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onTaskCreated={fetchTasks}
        defaultDepartment={department}
      />
    </div>
  );
}
