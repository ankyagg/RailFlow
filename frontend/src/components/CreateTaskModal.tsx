import React, { useState } from 'react';
import { createTask } from '../api/client';
import {
  X,
  PlusCircle,
  AlertTriangle,
  Clock,
  Wrench,
  Radio,
  Zap,
  ShieldAlert,
  CheckCircle2,
  HardHat,
  MapPin,
  Layers
} from 'lucide-react';

interface CreateTaskModalProps {
  isOpen: boolean;
  onClose: () => void;
  onTaskCreated: () => void;
  defaultDepartment: string;
}

const PILOT_CORRIDORS = [
  { id: 'COR-KYN-KSRA', name: 'Kalyan – Kasara (Central Railway)' },
  { id: 'COR-KYN-KJT', name: 'Kalyan – Karjat (Central Railway)' },
  { id: 'COR-CSTM-TNA', name: 'CSMT – Thane (Central Railway)' },
  { id: 'COR-BRC-ADI', name: 'Vadodara – Ahmedabad (Western Railway)' },
  { id: 'COR-NDLS-AGC', name: 'New Delhi – Agra Cantt (Northern Railway)' },
];

const PRESET_DEFECTS: Record<string, string[]> = {
  ENGINEERING: [
    'Rail Fracture',
    'Track Geometry OMS Peak',
    'Ballast Renewal',
    'Switch/Crossing Renewal',
    'Rail Grinding',
    'Weld Repair (AT/FB)',
    'Bridge Inspection',
    'Level Crossing Repair',
  ],
  S_AND_T: [
    'Point Machine Overhaul',
    'Axle Counter Reset/Repair',
    'Track Circuit Maintenance',
    'Signal Head Replacement',
    'Cable Jointing/Repair',
    'Interlocking Relay Testing',
    'LED Signal Conversion',
  ],
  TRACTION: [
    'OHE Annual Inspection',
    'Contact Wire Replacement',
    'Cantilever Adjustment',
    'Isolator Replacement',
    'Dropper Renewal',
    'Mast Foundation Repair',
    'Feeder Cable Inspection',
  ],
};

const DEFAULT_CREWS: Record<string, string> = {
  ENGINEERING: 'P.Way Gang',
  S_AND_T: 'S&T Technician',
  TRACTION: 'OHE Lineman',
};

export default function CreateTaskModal({
  isOpen,
  onClose,
  onTaskCreated,
  defaultDepartment,
}: CreateTaskModalProps) {
  const [department, setDepartment] = useState<string>(defaultDepartment);
  const [defectType, setDefectType] = useState('');
  const [customDefect, setCustomDefect] = useState('');
  const [corridorId, setCorridorId] = useState(PILOT_CORRIDORS[0].id);
  const [locationDesc, setLocationDesc] = useState('KM 58/14 UP Line');
  const [severity, setSeverity] = useState('HIGH');
  const [safetyCritical, setSafetyCritical] = useState(false);
  const [durationMinutes, setDurationMinutes] = useState(90);
  const [trackOccupation, setTrackOccupation] = useState(true);
  const [signalDisconnection, setSignalDisconnection] = useState(defaultDepartment === 'S_AND_T');
  const [powerIsolation, setPowerIsolation] = useState(defaultDepartment === 'TRACTION');
  const [crewCount, setCrewCount] = useState(6);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const finalDefect = customDefect.trim() || defectType;
    if (!finalDefect) {
      setError('Please select or specify a defect description');
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      await createTask({
        department,
        defect_type: finalDefect,
        corridor_id: corridorId,
        severity,
        safety_critical: safetyCritical,
        estimated_work_minutes: Number(durationMinutes),
        operational_impact: severity === 'CRITICAL' ? 95 : severity === 'HIGH' ? 75 : 50,
        track_occupation_required: trackOccupation,
        signal_disconnection_required: signalDisconnection,
        power_isolation_required: powerIsolation,
        required_crew_type: DEFAULT_CREWS[department],
        required_crew_count: Number(crewCount),
        location_description: locationDesc,
      });

      onTaskCreated();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to submit defect');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md animate-in fade-in duration-150">
      <div className="glass-panel w-full max-w-2xl rounded-2xl border border-cyan-500/40 shadow-2xl shadow-cyan-950/50 overflow-hidden flex flex-col max-h-[90vh]">
        {/* Modal Header */}
        <div className="p-5 border-b border-slate-800 flex items-center justify-between bg-slate-900/90">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <HardHat className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white tracking-tight">
                Log Field Defect / Demand Submission
              </h3>
              <p className="text-xs text-slate-400">
                Register a new maintenance demand directly into TMS, SMMS, or TDMS
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Form */}
        <form onSubmit={handleSubmit} className="p-6 overflow-y-auto space-y-5 text-xs text-slate-200">
          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Department Selector */}
          <div>
            <label className="font-semibold text-slate-300 block mb-2 font-mono uppercase text-[11px]">
              Originating Department
            </label>
            <div className="grid grid-cols-3 gap-2.5">
              {[
                { id: 'ENGINEERING', label: 'TMS (Track & Civil)', icon: <Wrench className="w-4 h-4 text-cyan-400" /> },
                { id: 'S_AND_T', label: 'SMMS (Signals & Telecom)', icon: <Radio className="w-4 h-4 text-purple-400" /> },
                { id: 'TRACTION', label: 'TDMS (Traction & OHE)', icon: <Zap className="w-4 h-4 text-amber-400" /> },
              ].map((d) => (
                <button
                  type="button"
                  key={d.id}
                  onClick={() => {
                    setDepartment(d.id);
                    setDefectType('');
                    setSignalDisconnection(d.id === 'S_AND_T');
                    setPowerIsolation(d.id === 'TRACTION');
                  }}
                  className={`p-3 rounded-xl border text-left flex items-center gap-2 font-medium transition-all ${
                    department === d.id
                      ? 'bg-cyan-500/15 border-cyan-500/50 text-white shadow-sm shadow-cyan-900/30'
                      : 'bg-slate-900/60 border-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {d.icon}
                  <span className="truncate">{d.label}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Defect Quick Pick & Custom description */}
          <div className="space-y-2">
            <label className="font-semibold text-slate-300 block font-mono uppercase text-[11px]">
              Defect Description
            </label>
            <div className="flex flex-wrap gap-1.5 mb-2">
              {(PRESET_DEFECTS[department] || []).map((preset) => (
                <button
                  type="button"
                  key={preset}
                  onClick={() => {
                    setDefectType(preset);
                    setCustomDefect('');
                  }}
                  className={`px-2.5 py-1 rounded-lg border text-[11px] transition-all font-medium ${
                    defectType === preset && !customDefect
                      ? 'bg-cyan-500 text-slate-950 border-cyan-400 font-bold'
                      : 'bg-slate-900/80 border-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {preset}
                </button>
              ))}
            </div>
            <input
              type="text"
              placeholder="Or write custom defect details (e.g. Broken Fishplate KM 64/12)..."
              value={customDefect}
              onChange={(e) => setCustomDefect(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/60 focus:ring-1 focus:ring-cyan-500/30"
            />
          </div>

          {/* Corridor & Location Details */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="font-semibold text-slate-300 block mb-1.5 font-mono uppercase text-[11px]">
                Target Corridor
              </label>
              <select
                value={corridorId}
                onChange={(e) => setCorridorId(e.target.value)}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-200 focus:outline-none focus:border-cyan-500/60"
              >
                {PILOT_CORRIDORS.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id} — {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="font-semibold text-slate-300 block mb-1.5 font-mono uppercase text-[11px]">
                Chainage / Location Detail
              </label>
              <div className="relative">
                <MapPin className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={locationDesc}
                  onChange={(e) => setLocationDesc(e.target.value)}
                  placeholder="e.g. KM 58/14 - KM 58/20 UP Line"
                  className="w-full pl-9 pr-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-200 focus:outline-none focus:border-cyan-500/60"
                />
              </div>
            </div>
          </div>

          {/* Severity & Safety Impact */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-1">
            <div>
              <label className="font-semibold text-slate-300 block mb-1.5 font-mono uppercase text-[11px]">
                Defect Severity
              </label>
              <div className="grid grid-cols-4 gap-1.5">
                {['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((sev) => (
                  <button
                    type="button"
                    key={sev}
                    onClick={() => setSeverity(sev)}
                    className={`py-2 text-center rounded-lg border text-[11px] font-semibold transition-all ${
                      severity === sev
                        ? sev === 'CRITICAL'
                          ? 'bg-rose-500/20 text-rose-300 border-rose-500/50 shadow-sm'
                          : sev === 'HIGH'
                          ? 'bg-amber-500/20 text-amber-300 border-amber-500/50 shadow-sm'
                          : 'bg-cyan-500/20 text-cyan-300 border-cyan-500/50 shadow-sm'
                        : 'bg-slate-900/60 border-slate-800 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {sev}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="font-semibold text-slate-300 block mb-1.5 font-mono uppercase text-[11px]">
                Safety Criticality
              </label>
              <button
                type="button"
                onClick={() => setSafetyCritical(!safetyCritical)}
                className={`w-full p-2 rounded-lg border flex items-center justify-between transition-all ${
                  safetyCritical
                    ? 'bg-rose-500/20 border-rose-500/50 text-rose-300 font-semibold'
                    : 'bg-slate-900/60 border-slate-800 text-slate-400 hover:text-slate-300'
                }`}
              >
                <span className="flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-rose-400" />
                  Direct Train Safety Hazard
                </span>
                <span className="font-mono">{safetyCritical ? 'YES' : 'NO'}</span>
              </button>
            </div>
          </div>

          {/* Possession Duration & Resources */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="font-semibold text-slate-300 block mb-1.5 font-mono uppercase text-[11px]">
                Estimated Duration (Minutes)
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  min="15"
                  step="15"
                  value={durationMinutes}
                  onChange={(e) => setDurationMinutes(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-200 font-mono focus:outline-none focus:border-cyan-500/60"
                />
                <span className="text-slate-400 text-xs font-mono">mins</span>
              </div>
            </div>

            <div>
              <label className="font-semibold text-slate-300 block mb-1.5 font-mono uppercase text-[11px]">
                Required Crew Gang Size
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  min="1"
                  max="50"
                  value={crewCount}
                  onChange={(e) => setCrewCount(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-200 font-mono focus:outline-none focus:border-cyan-500/60"
                />
                <span className="text-slate-400 text-xs font-mono">personnel</span>
              </div>
            </div>
          </div>

          {/* Safety Isolation Checks */}
          <div className="p-3.5 rounded-xl bg-slate-900/90 border border-slate-800 space-y-2.5">
            <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400 block font-semibold">
              Possession & Isolation Requirements
            </span>
            <div className="grid grid-cols-3 gap-2 text-[11px]">
              <label className="flex items-center gap-2 cursor-pointer p-2 rounded-lg bg-slate-800/40 hover:bg-slate-800/70 border border-slate-800">
                <input
                  type="checkbox"
                  checked={trackOccupation}
                  onChange={(e) => setTrackOccupation(e.target.checked)}
                  className="rounded border-slate-700 text-cyan-500 focus:ring-0"
                />
                <span>Track Occupation</span>
              </label>

              <label className="flex items-center gap-2 cursor-pointer p-2 rounded-lg bg-slate-800/40 hover:bg-slate-800/70 border border-slate-800">
                <input
                  type="checkbox"
                  checked={signalDisconnection}
                  onChange={(e) => setSignalDisconnection(e.target.checked)}
                  className="rounded border-slate-700 text-purple-500 focus:ring-0"
                />
                <span>Signal Disconnect</span>
              </label>

              <label className="flex items-center gap-2 cursor-pointer p-2 rounded-lg bg-slate-800/40 hover:bg-slate-800/70 border border-slate-800">
                <input
                  type="checkbox"
                  checked={powerIsolation}
                  onChange={(e) => setPowerIsolation(e.target.checked)}
                  className="rounded border-slate-700 text-amber-500 focus:ring-0"
                />
                <span>25kV Power Isolation</span>
              </label>
            </div>
          </div>

          {/* Submit Footer */}
          <div className="pt-2 flex items-center justify-end gap-3 border-t border-slate-800">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-slate-400 hover:text-white rounded-lg text-xs font-semibold transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold rounded-xl text-xs flex items-center gap-2 shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50"
            >
              <PlusCircle className="w-4 h-4" />
              {submitting ? 'Registering...' : 'Register Demand to Backlog'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
