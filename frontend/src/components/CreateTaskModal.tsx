import React, { useState, useEffect } from 'react';
import { createTask, getCorridors } from '../api/client';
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
  { id: 'WR-BDTS-BVI', name: 'Mumbai Bandra – Borivali (Western Railway)' },
  { id: 'CR-PNVL-ROHA', name: 'Panvel – Roha (Central Railway)' },
  { id: 'KR-KUDL-SWV', name: 'Kudal – Sawantwadi Road (Konkan Railway)' },
  { id: 'CR-KRD-STR', name: 'Karad – Satara (Central Railway)' },
  { id: 'CR-MRJ-SLI', name: 'Miraj – Sangli (Central Railway)' },
  { id: 'WR-BVI-VR', name: 'Borivali – Virar (Western Railway)' },
  { id: 'CR-PNVL-RN', name: 'Panvel – Ratnagiri (Central Railway)' },
  { id: 'KR-KKW-RN', name: 'Kankavali – Ratnagiri (Konkan Railway)' },
];

const ZONES = ['CR', 'WR', 'KR', 'NR', 'SR', 'SECR', 'SCR', 'SWR', 'ER', 'ECR', 'NWR'];
const DIVISIONS = ['Mumbai', 'Pune', 'Solapur', 'Vadodara', 'Ratnagiri', 'Karwar', 'Delhi', 'Chennai', 'Nagpur', 'Bhopal'];
const LINES = ['UP Line', 'DOWN Line', 'Single Line', '3rd Line / Goods', '4th Line'];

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
  const [availableCorridors, setAvailableCorridors] = useState<Array<{ id: string; name: string }>>(PILOT_CORRIDORS);
  const [corridorId, setCorridorId] = useState(PILOT_CORRIDORS[0].id);

  useEffect(() => {
    getCorridors()
      .then((res) => {
        if (res.corridors && res.corridors.length > 0) {
          const list = res.corridors.map((c: any) => ({
            id: c.corridor_id,
            name: `${c.from_name} – ${c.to_name} (${c.zone || 'IR'})`,
          }));
          setAvailableCorridors(list);
        }
      })
      .catch((err) => console.error('Failed to load corridors in CreateTaskModal:', err));
  }, []);

  // Railway Location Reporting Fields
  const [zone, setZone] = useState('CR');
  const [division, setDivision] = useState('Mumbai');
  const [section, setSection] = useState('Kalyan – Kasara');
  const [line, setLine] = useState('UP Line');
  const [kmChainage, setKmChainage] = useState('58/14');
  const [showGPS, setShowGPS] = useState(false);
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');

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

  const formattedLocationPreview = `${zone} / ${division} Div / ${section} / ${line} @ KM ${kmChainage}`;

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

        // Railway-style location details
        zone,
        division,
        section,
        line,
        km_chainage: kmChainage,
        latitude: latitude ? parseFloat(latitude) : null,
        longitude: longitude ? parseFloat(longitude) : null,
        location_description: formattedLocationPreview,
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

          {/* Railway Location Reporting Section */}
          <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <span className="font-mono text-[11px] uppercase tracking-wider text-cyan-400 font-bold flex items-center gap-1.5">
                <MapPin className="w-3.5 h-3.5 text-cyan-400" />
                Railway Location Reporting (Zone / Div / Line / KM Chainage)
              </span>
              <span className="text-[10px] text-slate-400 font-mono">
                Route Identifier • No GPS required
              </span>
            </div>

            {/* Target Corridor & Section */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="font-semibold text-slate-300 block mb-1 font-mono text-[10px] uppercase">
                  Target Corridor
                </label>
                <select
                  value={corridorId}
                  onChange={(e) => {
                    setCorridorId(e.target.value);
                    const selectedCorr = availableCorridors.find(c => c.id === e.target.value);
                    if (selectedCorr) {
                      const prefix = e.target.value.split('-')[0];
                      if (ZONES.includes(prefix)) setZone(prefix);
                      setSection(selectedCorr.name.split(' (')[0]);
                    }
                  }}
                  className="w-full px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-slate-200 text-xs focus:outline-none focus:border-cyan-500/60"
                >
                  {availableCorridors.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.id} — {c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="font-semibold text-slate-300 block mb-1 font-mono text-[10px] uppercase">
                  Railway Section (From – To)
                </label>
                <input
                  type="text"
                  value={section}
                  onChange={(e) => setSection(e.target.value)}
                  placeholder="e.g. Kalyan – Kasara"
                  className="w-full px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-slate-200 text-xs focus:outline-none focus:border-cyan-500/60"
                />
              </div>
            </div>

            {/* Railway Administrative Hierarchy & Track Info */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="font-semibold text-slate-300 block mb-1 font-mono text-[10px] uppercase">
                  Railway Zone
                </label>
                <select
                  value={zone}
                  onChange={(e) => setZone(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-slate-200 text-xs focus:outline-none focus:border-cyan-500/60 font-mono"
                >
                  {ZONES.map((z) => (
                    <option key={z} value={z}>
                      {z} — {z === 'CR' ? 'Central' : z === 'WR' ? 'Western' : z === 'KR' ? 'Konkan' : z === 'NR' ? 'Northern' : z} Railway
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="font-semibold text-slate-300 block mb-1 font-mono text-[10px] uppercase">
                  Railway Division
                </label>
                <select
                  value={division}
                  onChange={(e) => setDivision(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-slate-200 text-xs focus:outline-none focus:border-cyan-500/60 font-mono"
                >
                  {DIVISIONS.map((d) => (
                    <option key={d} value={d}>
                      {d} Division
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="font-semibold text-slate-300 block mb-1 font-mono text-[10px] uppercase">
                  Track Line
                </label>
                <select
                  value={line}
                  onChange={(e) => setLine(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-slate-200 text-xs focus:outline-none focus:border-cyan-500/60 font-mono"
                >
                  {LINES.map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Route Identifier: KM & Chainage (Telegraph Post Offset) */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="font-semibold text-slate-300 font-mono text-[10px] uppercase">
                  KM / Chainage Marker (Telegraph Post Offset)
                </label>
                <span className="text-[10px] text-slate-400 font-mono">
                  Format: KM/TP e.g. <span className="text-cyan-400">12/4</span> or <span className="text-cyan-400">58/14</span>
                </span>
              </div>
              <input
                type="text"
                value={kmChainage}
                onChange={(e) => setKmChainage(e.target.value)}
                placeholder="e.g. 58/14 or KM 102/8-12"
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-cyan-300 font-mono text-xs focus:outline-none focus:border-cyan-500/60"
              />
            </div>

            {/* Live Location Preview Badge */}
            <div className="p-2.5 rounded-lg bg-slate-950/80 border border-cyan-500/20 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/30">
                  RAILWAY LOCATION PREVIEW
                </span>
                <span className="font-mono text-xs font-semibold text-slate-200">
                  {formattedLocationPreview}
                </span>
              </div>
            </div>

            {/* Optional GPS Collapsible Toggle */}
            <div className="pt-1">
              <button
                type="button"
                onClick={() => setShowGPS(!showGPS)}
                className="text-[11px] text-slate-400 hover:text-cyan-400 font-mono flex items-center gap-1.5 transition-colors"
              >
                <span>{showGPS ? '▼ Hide Optional GPS Coordinates' : '▶ Add Optional GPS Coordinates (Lat / Lng)'}</span>
                <span className="text-[9px] px-1.5 py-0.2 rounded bg-slate-800 text-slate-400">Optional</span>
              </button>

              {showGPS && (
                <div className="grid grid-cols-2 gap-3 mt-2 p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div>
                    <label className="text-[10px] font-mono text-slate-400 block mb-1">Latitude (Optional)</label>
                    <input
                      type="number"
                      step="any"
                      placeholder="e.g. 19.1824"
                      value={latitude}
                      onChange={(e) => setLatitude(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-200 font-mono text-xs focus:outline-none focus:border-cyan-500/60"
                    />
                  </div>
                  <div>
                    <label className="text-[10px] font-mono text-slate-400 block mb-1">Longitude (Optional)</label>
                    <input
                      type="number"
                      step="any"
                      placeholder="e.g. 72.8421"
                      value={longitude}
                      onChange={(e) => setLongitude(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-200 font-mono text-xs focus:outline-none focus:border-cyan-500/60"
                    />
                  </div>
                </div>
              )}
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
