import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Clock, AlertTriangle, Radio } from 'lucide-react';
import { BASE } from '../api/client';

interface DelayedTrain {
  train_number: string;
  train_name: string;
  delay_minutes: number;
  station: string;
}

export default function LiveDelayWidget() {
  const [delays, setDelays] = useState<DelayedTrain[]>([]);
  const [loading, setLoading] = useState(true);
  const initialFetchStarted = useRef(false);

  const fetchDelays = useCallback(async () => {
    try {
      const res = await fetch(`${BASE}/trains/live/delays`);
      if (!res.ok) throw new Error('Failed to fetch delays');
      const data = await res.json();
      setDelays(data.delayed || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Avoid Strict Mode's development-only duplicate initial request.
    if (initialFetchStarted.current) return;
    initialFetchStarted.current = true;
    void fetchDelays();
  }, [fetchDelays]);

  if (loading) {
    return (
      <div className="glass-panel rounded-2xl p-4 border border-rose-500/30 animate-pulse">
        <div className="h-6 bg-slate-800 rounded w-1/3 mb-2"></div>
        <div className="h-10 bg-slate-800 rounded w-full"></div>
      </div>
    );
  }

  if (delays.length === 0) {
    return (
      <div className="glass-panel rounded-2xl p-4 border border-emerald-500/30 flex items-center justify-between">
        <div className="flex items-center gap-2 text-emerald-400">
          <Clock className="w-5 h-5" />
          <span className="font-bold text-sm">All trains on time</span>
        </div>
        <div className="flex items-center gap-1 text-[10px] text-emerald-500/70">
          <Radio className="w-3 h-3 animate-pulse" /> Live
        </div>
      </div>
    );
  }

  return (
    <div className="glass-panel rounded-2xl p-4 border border-rose-500/30 relative overflow-hidden">
      <div className="absolute top-0 right-0 w-32 h-32 bg-rose-500/10 blur-3xl rounded-full" />
      <div className="flex items-center justify-between mb-3 relative">
        <div className="flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-400" />
          <h3 className="text-sm font-bold text-white">Live Delays</h3>
        </div>
        <div className="flex items-center gap-1 text-[10px] text-rose-400/70 font-mono">
          <Radio className="w-3 h-3 animate-pulse text-rose-500" /> RAILRADAR
        </div>
      </div>
      <div className="space-y-2 relative">
        {delays.map(train => (
          <div key={train.train_number} className="flex items-center justify-between bg-slate-900/50 p-2 rounded-lg border border-slate-800">
            <div>
              <span className="text-[10px] font-mono text-slate-400">{train.train_number}</span>
              <p className="text-xs font-bold text-slate-200">{train.train_name}</p>
            </div>
            <div className="text-right">
              <span className="text-rose-400 font-bold font-mono text-sm">+{train.delay_minutes}m</span>
              <p className="text-[9px] text-slate-500">at {train.station}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
