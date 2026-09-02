import React, { useState, useEffect } from 'react';
import { getCandidateWindows } from '../api/client';
import {
  Calendar,
  Clock,
  Compass,
  Filter,
  CheckCircle2,
  AlertTriangle,
  Layers,
  Sparkles,
  BarChart2,
  Train,
  Sliders,
  Maximize2
} from 'lucide-react';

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

const CORRIDORS = [
  { id: 'COR-KYN-KSRA', name: 'Kalyan – Kasara (KM 54–74)', zone: 'Central Railway' },
  { id: 'COR-KYN-KJT', name: 'Kalyan – Karjat (KM 54–82)', zone: 'Central Railway' },
  { id: 'COR-CSTM-TNA', name: 'CSMT – Thane (KM 0–34)', zone: 'Central Railway' },
  { id: 'COR-BRC-ADI', name: 'Vadodara – Ahmedabad (KM 0–100)', zone: 'Western Railway' },
  { id: 'COR-NDLS-AGC', name: 'New Delhi – Agra Cantt (KM 0–188)', zone: 'Northern Railway' },
];

export default function CandidateWindowsView() {
  const [selectedCorridor, setSelectedCorridor] = useState('COR-KYN-KSRA');
  const [selectedDate, setSelectedDate] = useState('2026-09-08');
  const [minDuration, setMinDuration] = useState(60);
  const [windows, setWindows] = useState<WindowItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [totalCount, setTotalCount] = useState(0);

  const fetchWindows = async () => {
    setLoading(true);
    try {
      const res = await getCandidateWindows({
        corridor_id: selectedCorridor,
        target_date: selectedDate,
        min_duration: minDuration,
      });
      setWindows(res.windows || []);
      setTotalCount(res.count || 0);
    } catch (e) {
      console.error('Failed to fetch windows:', e);
    }
    setLoading(false);
  };

  useEffect(() => {
    fetchWindows();
  }, [selectedCorridor, selectedDate, minDuration]);

  const totalMinutes = windows.reduce((sum, w) => sum + w.duration_minutes, 0);
  const totalHours = (totalMinutes / 60).toFixed(1);
  const maxDuration = windows.length > 0 ? Math.max(...windows.map(w => w.duration_minutes)) : 0;

  // Format time display (HH:MM)
  const formatTime = (isoStr: string) => {
    const d = new Date(isoStr);
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false });
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="glass-panel p-6 rounded-2xl border border-white/10 relative overflow-hidden">
        <div className="absolute -right-10 -bottom-10 w-60 h-60 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />
        
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="px-2.5 py-0.5 rounded text-[11px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                PHASE 4 ENGINE
              </span>
              <h2 className="text-xl font-bold text-white tracking-tight flex items-center gap-2">
                Corridor Availability & Candidate Windows Engine
              </h2>
            </div>
            <p className="text-xs text-slate-400">
              Computes operational maintenance possession windows by subtracting scheduled train movements, safety headway buffers, and freight forecast slots from 24h timeline.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={fetchWindows}
              disabled={loading}
              className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs font-semibold text-white hover:bg-slate-800 transition-all flex items-center gap-2"
            >
              <Sparkles className={`w-3.5 h-3.5 text-emerald-400 ${loading ? 'animate-spin' : ''}`} />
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
            Select Pilot Corridor
          </label>
          <select
            value={selectedCorridor}
            onChange={(e) => setSelectedCorridor(e.target.value)}
            className="w-full bg-slate-900/90 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white font-medium focus:border-emerald-500 focus:outline-none"
          >
            {CORRIDORS.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.zone})
              </option>
            ))}
          </select>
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
            {[...Array(7)].map((_, i) => {
              const d = new Date(2026, 8, 8 + i);
              const iso = d.toISOString().split('T')[0];
              return (
                <option key={iso} value={iso}>
                  {iso} ({d.toLocaleDateString('en-US', { weekday: 'short' })})
                </option>
              );
            })}
          </select>
        </div>

        {/* Min Duration Slider */}
        <div>
          <div className="flex justify-between items-center mb-1.5">
            <label className="text-[11px] font-medium text-slate-400 uppercase tracking-wider font-mono">
              Min Window Threshold
            </label>
            <span className="text-xs font-mono font-bold text-emerald-400">{minDuration} min</span>
          </div>
          <input
            type="range"
            min="30"
            max="240"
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
          <div className="text-[10px] text-slate-500 mt-1">Feasible maintenance blocks</div>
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
          <div className="text-[11px] text-slate-400 font-mono">SAFETY HEADWAY BUFFER</div>
          <div className="text-2xl font-black font-mono text-amber-400 mt-1">10 min</div>
          <div className="text-[10px] text-slate-500 mt-1">Padded around passenger trains</div>
        </div>
      </div>

      {/* 24-Hour Visual Corridor Timeline Bar */}
      <div className="glass-panel p-6 rounded-2xl border border-white/5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider font-mono flex items-center gap-2">
            <Clock className="w-4 h-4 text-emerald-400" />
            24-Hour Corridor Occupancy vs Possession Timeline ({selectedDate})
          </h3>
          <div className="flex items-center gap-4 text-xs">
            <span className="flex items-center gap-1.5 text-slate-400">
              <span className="w-3 h-3 rounded bg-emerald-500/80 border border-emerald-400" />
              Available Window
            </span>
            <span className="flex items-center gap-1.5 text-slate-400">
              <span className="w-3 h-3 rounded bg-slate-800 border border-slate-700" />
              Train Occupancy / Buffer
            </span>
          </div>
        </div>

        {/* Interactive Bar */}
        <div className="relative h-12 bg-slate-950 rounded-xl overflow-hidden border border-slate-800 p-1 flex">
          {windows.map((w, idx) => {
            const startD = new Date(w.start_time);
            const endD = new Date(w.end_time);
            const startMins = startD.getHours() * 60 + startD.getMinutes();
            const endMins = endD.getHours() * 60 + endD.getMinutes() || 1440;
            const leftPct = (startMins / 1440) * 100;
            const widthPct = ((endMins - startMins) / 1440) * 100;

            return (
              <div
                key={w.window_id}
                style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                className="absolute top-1 bottom-1 bg-gradient-to-r from-emerald-500/40 via-cyan-500/40 to-emerald-500/40 border border-emerald-400/60 rounded flex items-center justify-center text-[10px] font-mono font-bold text-white hover:border-white transition-all cursor-pointer group shadow-lg"
                title={`${w.window_id}: ${formatTime(w.start_time)} - ${formatTime(w.end_time)} (${w.duration_minutes} min)`}
              >
                <span className="truncate px-1 opacity-90 group-hover:opacity-100">
                  {formatTime(w.start_time)}–{formatTime(w.end_time)}
                </span>
              </div>
            );
          })}
        </div>

        {/* Timeline hour markers */}
        <div className="flex justify-between text-[10px] font-mono text-slate-500 px-1">
          <span>00:00</span>
          <span>04:00</span>
          <span>08:00</span>
          <span>12:00</span>
          <span>16:00</span>
          <span>20:00</span>
          <span>24:00</span>
        </div>
      </div>

      {/* Candidate Windows Detail Table */}
      <div className="glass-panel rounded-2xl border border-white/5 overflow-hidden">
        <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider font-mono flex items-center gap-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            Candidate Maintenance Possession Windows ({windows.length})
          </h3>
        </div>

        {loading ? (
          <div className="p-12 text-center text-slate-400 font-mono text-xs flex items-center justify-center gap-2">
            <Sparkles className="w-4 h-4 animate-spin text-emerald-400" />
            Calculating availability matrix across corridor timetable...
          </div>
        ) : windows.length === 0 ? (
          <div className="p-12 text-center text-slate-400 space-y-2">
            <AlertTriangle className="w-8 h-8 text-amber-400 mx-auto opacity-80" />
            <p className="text-sm font-semibold text-white">No candidate windows meet threshold</p>
            <p className="text-xs text-slate-500">
              Try reducing the minimum duration threshold or selecting a different date.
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
                    <td className="py-3 px-4 font-mono font-bold text-white">
                      {w.window_id}
                    </td>
                    <td className="py-3 px-4 font-mono text-cyan-300">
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
    </div>
  );
}
