import React, { useState, useEffect } from 'react';
import { getCandidateWindows, getCorridors, getTrainMovements, recomputeAvailability } from '../api/client';
import type { CorridorSegment } from '../types';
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
  Maximize2,
  SlidersHorizontal,
  Eye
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

export default function CandidateWindowsView() {
  const [corridors, setCorridors] = useState<CorridorSegment[]>([]);
  const [selectedCorridor, setSelectedCorridor] = useState('');
  const [corridorQuery, setCorridorQuery] = useState('');
  const [selectedDate, setSelectedDate] = useState('2026-09-08');
  const [minDuration, setMinDuration] = useState(30);
  const [viewMode, setViewMode] = useState<'SWIMLANES' | 'HEATMAP'>('SWIMLANES');
  const [timeFilter, setTimeFilter] = useState('ALL');

  const [windows, setWindows] = useState<WindowItem[]>([]);
  const [movements, setMovements] = useState<TrainMovementItem[]>([]);
  const [goodsForecasts, setGoodsForecasts] = useState<GoodsForecastItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [totalCount, setTotalCount] = useState(0);

  useEffect(() => {
    getCorridors()
      .then((response) => {
        const loadedCorridors = (response.corridors || []) as CorridorSegment[];
        setCorridors(loadedCorridors);
        if (loadedCorridors.length > 0) {
          setSelectedCorridor(loadedCorridors[0].corridor_id);
          setCorridorQuery(formatCorridorLabel(loadedCorridors[0]));
        }
      })
      .catch((error) => console.error('Failed to load Maharashtra corridors:', error));
  }, []);

  const fetchWindowsAndMovements = async () => {
    if (!selectedCorridor) return;
    setLoading(true);
    try {
      const [winRes, movRes] = await Promise.all([
        getCandidateWindows({
          corridor_id: selectedCorridor,
          target_date: selectedDate,
          min_duration: minDuration,
        }),
        getTrainMovements({
          corridor_id: selectedCorridor,
          service_date: selectedDate,
        }),
      ]);

      setWindows(winRes.windows || []);
      setTotalCount(winRes.count || 0);
      setGoodsForecasts(winRes.goods_forecasts || []);
      setMovements(movRes.movements || []);
    } catch (e) {
      console.error('Failed to fetch windows/movements:', e);
    }
    setLoading(false);
  };

  const handleRecompute = async () => {
    if (!selectedCorridor) return;
    setLoading(true);
    try {
      const res = await recomputeAvailability({
        corridor_id: selectedCorridor,
        target_date: selectedDate,
        min_duration: minDuration,
      });
      setWindows(res.windows || []);
      setTotalCount(res.count || 0);
      setGoodsForecasts(res.goods_forecasts || []);
      // recompute response includes fresh movements too
      if (res.movements) {
        setMovements(res.movements);
      } else {
        // fallback: fetch separately
        const movRes = await getTrainMovements({
          corridor_id: selectedCorridor,
          service_date: selectedDate,
        });
        setMovements(movRes.movements || []);
      }
    } catch (e) {
      console.error('Failed to recompute availability:', e);
      // fallback to normal fetch
      await fetchWindowsAndMovements();
    }
    setLoading(false);
  };

  useEffect(() => {
    fetchWindowsAndMovements();
  }, [selectedCorridor, selectedDate, minDuration]);

  const handleCorridorSearch = (value: string) => {
    setCorridorQuery(value);
    const matchingCorridor = corridors.find(
      (corridor) => value === formatCorridorLabel(corridor) || value === corridor.corridor_id,
    );
    if (matchingCorridor) setSelectedCorridor(matchingCorridor.corridor_id);
  };

  const totalMinutes = windows.reduce((sum, w) => sum + w.duration_minutes, 0);
  const totalHours = (totalMinutes / 60).toFixed(1);
  const maxDuration = windows.length > 0 ? Math.max(...windows.map(w => w.duration_minutes)) : 0;

  // Format time display (HH:MM)
  const formatTime = (isoStr: string) => {
    const d = new Date(isoStr);
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false });
  };

  // Helper for timeline positioning in 0..100%
  const getPositionPercent = (isoStr: string, slotStartHour: number, slotEndHour: number) => {
    const d = new Date(isoStr);
    const mins = d.getHours() * 60 + d.getMinutes();
    const startMins = slotStartHour * 60;
    const totalMins = (slotEndHour - slotStartHour) * 60;

    const pct = ((mins - startMins) / totalMins) * 100;
    return Math.max(0, Math.min(100, pct));
  };

  const selectedSlot = TIME_SLOTS.find(s => s.id === timeFilter) || TIME_SLOTS[0];
  const slotStartHour = selectedSlot.start;
  const slotEndHour = selectedSlot.end;

  // Filter movements by service date & active time slot using useMemo for high-speed rendering
  const { upMovements, downMovements } = React.useMemo(() => {
    const activeDateMovs = movements.filter(m => {
      if (!m.service_date) return true;
      return m.service_date === selectedDate || m.entry_time.startsWith(selectedDate);
    });

    const isVisibleInSlot = (m: TrainMovementItem) => {
      const leftPct = getPositionPercent(m.entry_time, slotStartHour, slotEndHour);
      const endPct = getPositionPercent(m.exit_time, slotStartHour, slotEndHour);
      return (leftPct >= -10 && leftPct <= 110) || (endPct >= -10 && endPct <= 110);
    };

    return {
      upMovements: activeDateMovs.filter(m => m.direction === 'UP' && isVisibleInSlot(m)),
      downMovements: activeDateMovs.filter(m => m.direction === 'DOWN' && isVisibleInSlot(m)),
    };
  }, [movements, selectedDate, slotStartHour, slotEndHour]);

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
            <span className="px-3 py-1.5 rounded-xl bg-purple-500/10 border border-purple-500/30 text-xs font-mono font-bold text-purple-300 flex items-center gap-1.5">
              <TrainIcon className="w-3.5 h-3.5 text-purple-400" />
              {movements.length} COA Trains Active
            </span>
            <button
              onClick={handleRecompute}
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
            Select Indian Railways Corridor
          </label>
          <input
            type="search"
            list="maharashtra-corridors"
            value={corridorQuery}
            onChange={(e) => handleCorridorSearch(e.target.value)}
            placeholder={corridors.length ? 'Search a corridor or station…' : 'Loading corridors…'}
            disabled={!corridors.length}
            className="w-full bg-slate-900/90 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white font-medium focus:border-emerald-500 focus:outline-none"
          />
          <datalist id="maharashtra-corridors">
            {corridors.map((corridor) => (
              <option key={corridor.corridor_id} value={formatCorridorLabel(corridor)} />
            ))}
          </datalist>
          <p className="mt-1 text-[10px] text-slate-500">
            {corridors.length ? `${corridors.length} Maharashtra corridor segments from the COA reference dataset` : 'Loading COA reference dataset…'}
          </p>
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
              Multi-swimlane Gantt matrix separating maintenance blocks, directional train traffic, and freight occupancy.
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
                De-congested Swimlanes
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
                Merged Heatmap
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

        {/* --- DE-CONGESTED SWIMLANES VIEW --- */}
        {viewMode === 'SWIMLANES' ? (
          <div className="space-y-4 pt-2">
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
                {windows.map((w) => {
                  const leftPct = getPositionPercent(w.start_time, slotStartHour, slotEndHour);
                  const endPct = getPositionPercent(w.end_time, slotStartHour, slotEndHour);
                  const widthPct = Math.max(1, endPct - leftPct);

                  if (leftPct < 0 || leftPct > 100) return null;

                  return (
                    <div
                      key={w.window_id}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className="absolute top-1 bottom-1 bg-gradient-to-r from-emerald-500/90 via-teal-400/90 to-emerald-500/90 border border-emerald-300 rounded-lg flex items-center justify-center text-[10px] font-mono font-black text-slate-950 shadow-md shadow-emerald-500/40 cursor-pointer hover:brightness-125 transition-all z-10"
                      title={`POSSESSION WINDOW ${w.window_id}\nInterval: ${formatTime(w.start_time)} - ${formatTime(w.end_time)}\nDuration: ${w.duration_minutes} min\nConflict Score: ${w.train_conflict_cost}`}
                    >
                      <span className="truncate px-1.5">
                        {formatTime(w.start_time)}–{formatTime(w.end_time)} ({w.duration_minutes}m)
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Swimlane 2: UP Line COA Passenger Trains */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-mono font-bold text-purple-400 px-1">
                <span className="flex items-center gap-1.5">
                  <ArrowUpRight className="w-4 h-4 text-purple-400" />
                  UP LINE TRAIN TRAFFIC ({upMovements.length} SERVICES)
                </span>
                <span className="text-[10px] text-slate-500 font-normal">NORTHBOUND / INBOUND TRAINS</span>
              </div>
              <div className="relative h-10 bg-slate-950/80 rounded-xl border border-purple-500/20 p-1 flex items-center overflow-hidden">
                {upMovements.map((m) => {
                  const leftPct = getPositionPercent(m.entry_time, slotStartHour, slotEndHour);
                  const endPct = getPositionPercent(m.exit_time, slotStartHour, slotEndHour);
                  const widthPct = Math.max(0.8, endPct - leftPct);

                  if (leftPct < 0 || leftPct > 100) return null;

                  const isPremium = m.priority_class === 'HIGHEST';
                  const bgColor = isPremium
                    ? 'bg-gradient-to-r from-rose-600/80 to-amber-600/80 border-rose-400/80 text-rose-100'
                    : 'bg-gradient-to-r from-purple-700/70 to-indigo-700/70 border-purple-400/60 text-purple-100';

                  return (
                    <div
                      key={m.movement_id}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className={`absolute top-1 bottom-1 border rounded flex items-center justify-center text-[9px] font-mono font-semibold transition-all cursor-pointer hover:z-20 hover:scale-105 shadow ${bgColor}`}
                      title={`[UP TRAIN] #${m.train_no || ''} ${m.train_name || 'Train'}\nTime: ${formatTime(m.entry_time)} - ${formatTime(m.exit_time)}\nPriority: ${m.priority_class || 'HIGH'}`}
                    >
                      <span className="truncate px-0.5">
                        {m.train_no ? `#${m.train_no}` : 'Train'}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Swimlane 3: DOWN Line COA Passenger Trains */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-mono font-bold text-indigo-400 px-1">
                <span className="flex items-center gap-1.5">
                  <ArrowDownRight className="w-4 h-4 text-indigo-400" />
                  DOWN LINE TRAIN TRAFFIC ({downMovements.length} SERVICES)
                </span>
                <span className="text-[10px] text-slate-500 font-normal">SOUTHBOUND / OUTBOUND TRAINS</span>
              </div>
              <div className="relative h-10 bg-slate-950/80 rounded-xl border border-indigo-500/20 p-1 flex items-center overflow-hidden">
                {downMovements.map((m) => {
                  const leftPct = getPositionPercent(m.entry_time, slotStartHour, slotEndHour);
                  const endPct = getPositionPercent(m.exit_time, slotStartHour, slotEndHour);
                  const widthPct = Math.max(0.8, endPct - leftPct);

                  if (leftPct < 0 || leftPct > 100) return null;

                  const isPremium = m.priority_class === 'HIGHEST';
                  const bgColor = isPremium
                    ? 'bg-gradient-to-r from-rose-600/80 to-amber-600/80 border-rose-400/80 text-rose-100'
                    : 'bg-gradient-to-r from-indigo-700/70 to-blue-700/70 border-indigo-400/60 text-indigo-100';

                  return (
                    <div
                      key={m.movement_id}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className={`absolute top-1 bottom-1 border rounded flex items-center justify-center text-[9px] font-mono font-semibold transition-all cursor-pointer hover:z-20 hover:scale-105 shadow ${bgColor}`}
                      title={`[DOWN TRAIN] #${m.train_no || ''} ${m.train_name || 'Train'}\nTime: ${formatTime(m.entry_time)} - ${formatTime(m.exit_time)}\nPriority: ${m.priority_class || 'HIGH'}`}
                    >
                      <span className="truncate px-0.5">
                        {m.train_no ? `#${m.train_no}` : 'Train'}
                      </span>
                    </div>
                  );
                })}
              </div>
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
                {goodsForecasts.map((g) => {
                  const leftPct = getPositionPercent(g.window_start, slotStartHour, slotEndHour);
                  const endPct = getPositionPercent(g.window_end, slotStartHour, slotEndHour);
                  const widthPct = Math.max(1, endPct - leftPct);

                  if (leftPct < 0 || leftPct > 100) return null;

                  return (
                    <div
                      key={g.forecast_id}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className="absolute top-1 bottom-1 border border-amber-400/90 bg-gradient-to-r from-amber-600/90 via-yellow-600/90 to-amber-600/90 rounded-lg flex items-center justify-center text-[9px] font-mono font-bold text-amber-950 shadow-md cursor-pointer hover:brightness-125 transition-all z-10"
                      title={`[FREIGHT SLOT] Goods Train Occupancy Window\nInterval: ${formatTime(g.window_start)} - ${formatTime(g.window_end)}\nExpected Goods Trains: ${g.expected_goods_trains}`}
                    >
                      <span className="truncate px-1.5 uppercase font-bold tracking-tight">
                        Freight ({formatTime(g.window_start)}–{formatTime(g.window_end)})
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ) : (
          /* --- CLEAN AGGREGATE HEATMAP VIEW --- */
          <div className="space-y-4 pt-2">
            <div className="text-xs font-mono font-bold text-slate-300 flex items-center justify-between">
              <span>CLEAN MERGED CORRIDOR OCCUPANCY VS POSSESSION WINDOWS</span>
              <span className="text-emerald-400">GREEN = MAINTENANCE POSSESSION POSSIBLITY</span>
            </div>
            <div className="relative h-16 bg-slate-950 rounded-xl overflow-hidden border border-slate-800 p-1 flex flex-col justify-center">
              {/* Background Occupied Zone */}
              <div className="absolute inset-1 bg-purple-950/40 rounded flex items-center justify-center">
                <span className="text-[10px] font-mono text-purple-400/40 font-bold uppercase tracking-widest">
                  Busy Corridor Traffic Zone ({movements.length} Trains)
                </span>
              </div>

              {/* Free Possessions overlay in bright emerald */}
              {windows.map((w) => {
                const leftPct = getPositionPercent(w.start_time, slotStartHour, slotEndHour);
                const endPct = getPositionPercent(w.end_time, slotStartHour, slotEndHour);
                const widthPct = Math.max(1, endPct - leftPct);

                if (leftPct < 0 || leftPct > 100) return null;

                return (
                  <div
                    key={w.window_id}
                    style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                    className="absolute top-1 bottom-1 bg-gradient-to-r from-emerald-500/90 via-teal-400/90 to-emerald-500/90 border border-emerald-300 rounded-lg flex items-center justify-center text-[11px] font-mono font-black text-slate-950 shadow-lg shadow-emerald-500/50 cursor-pointer hover:brightness-125 transition-all z-10"
                    title={`POSSESSION WINDOW ${w.window_id}\n${formatTime(w.start_time)} - ${formatTime(w.end_time)} (${w.duration_minutes} min)`}
                  >
                    <span className="truncate px-2">
                      POSSESSION: {formatTime(w.start_time)}–{formatTime(w.end_time)} ({w.duration_minutes}m)
                    </span>
                  </div>
                );
              })}
            </div>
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
                    <td className="py-3 px-4 font-mono font-bold text-white">
                      {w.window_id}
                    </td>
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
    </div>
  );
}
