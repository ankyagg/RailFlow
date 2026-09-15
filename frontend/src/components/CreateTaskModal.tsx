import React, {
  useState, useEffect, useCallback, useRef, useMemo,
} from 'react';
import { createPortal } from 'react-dom';
import { createTask, getCorridors } from '../api/client';
import type { CorridorMeta } from '../api/client';
import { useAuth } from '../contexts/AuthContext';
import {
  X, ChevronRight, ChevronLeft, AlertTriangle, Wrench, Radio, Zap,
  ShieldAlert, HardHat, MapPin, Clock, Users, TriangleAlert, GitBranch,
  CheckCircle2, Circle, CalendarDays, Train, Gauge, Search, ChevronsUpDown,
  Lock,
} from 'lucide-react';

// ─────────────────────────────────────────────────────────────────────────────
// Types
// ─────────────────────────────────────────────────────────────────────────────

interface CreateTaskModalProps {
  isOpen: boolean;
  onClose: () => void;
  onTaskCreated: () => void;
  defaultDepartment: string;
}

type ColorKey = 'cyan' | 'violet' | 'amber';
type FieldErrors = Record<string, string>;

// ─────────────────────────────────────────────────────────────────────────────
// Constants  (no JSX at module level — keeps HMR stable)
// ─────────────────────────────────────────────────────────────────────────────

const FALLBACK_CORRIDORS: CorridorMeta[] = [
  { corridor_id:'WR-BDTS-BVI',  from_name:'Mumbai Bandra', to_name:'Borivali',        from_code:'BDTS', to_code:'BVI',  zone:'WR', division:'Mumbai',    number_of_tracks:4, length_km:18,  is_bidirectional:true, total_trains:40 },
  { corridor_id:'CR-PNVL-ROHA', from_name:'Panvel',        to_name:'Roha',            from_code:'PNVL', to_code:'ROHA', zone:'CR', division:'Mumbai',    number_of_tracks:2, length_km:74,  is_bidirectional:true, total_trains:12 },
  { corridor_id:'KR-KUDL-SWV',  from_name:'Kudal',         to_name:'Sawantwadi Road', from_code:'KUDL', to_code:'SWV',  zone:'KR', division:'Ratnagiri', number_of_tracks:1, length_km:30,  is_bidirectional:true, total_trains:8  },
  { corridor_id:'CR-KRD-STR',   from_name:'Karad',         to_name:'Satara',          from_code:'KRD',  to_code:'STR',  zone:'CR', division:'Pune',      number_of_tracks:2, length_km:55,  is_bidirectional:true, total_trains:10 },
  { corridor_id:'WR-BVI-VR',    from_name:'Borivali',      to_name:'Virar',           from_code:'BVI',  to_code:'VR',   zone:'WR', division:'Mumbai',    number_of_tracks:4, length_km:24,  is_bidirectional:true, total_trains:38 },
];

const ZONE_FULL: Record<string, string> = {
  CR:'Central Railway', WR:'Western Railway', KR:'Konkan Railway',
  NR:'Northern Railway', SR:'Southern Railway', SECR:'South East Central',
  SCR:'South Central', SWR:'South Western', ER:'Eastern Railway',
  ECR:'East Central', NWR:'North Western',
};

const PRESET_DEFECTS: Record<string, string[]> = {
  ENGINEERING: ['Rail Fracture','Track Geometry OMS Peak','Ballast Renewal','Switch/Crossing Renewal','Rail Grinding','Weld Repair (AT/FB)','Bridge Inspection','Level Crossing Repair'],
  S_AND_T:     ['Point Machine Overhaul','Axle Counter Reset/Repair','Track Circuit Maintenance','Signal Head Replacement','Cable Jointing/Repair','Interlocking Relay Testing','LED Signal Conversion'],
  TRACTION:    ['OHE Annual Inspection','Contact Wire Replacement','Cantilever Adjustment','Isolator Replacement','Dropper Renewal','Mast Foundation Repair','Feeder Cable Inspection'],
};

const DEFAULT_CREWS: Record<string, string> = {
  ENGINEERING: 'P.Way Gang',
  S_AND_T:     'S&T Technician',
  TRACTION:    'OHE Lineman',
};

const DEPT_META: Record<string, { label: string; sub: string; blockHint: string }> = {
  ENGINEERING: { label:'Engineering (TMS)',       sub:'Track, Civil & Bridges',     blockHint:'Track possession block — affects physical track occupation.' },
  S_AND_T:     { label:'Signal & Telecom (SMMS)', sub:'Signalling & Interlocking',   blockHint:'Signal block — requires signal disconnection.' },
  TRACTION:    { label:'Traction (TDMS)',          sub:'OHE, 25 kV Electrification', blockHint:'OHE block — requires 25 kV power isolation.' },
};

const DEPT_COLOR: Record<string, ColorKey> = {
  ENGINEERING: 'cyan',
  S_AND_T:     'violet',
  TRACTION:    'amber',
};

const C: Record<ColorKey, { bg:string; text:string; border:string; btn:string; badge:string }> = {
  cyan:   { bg:'bg-cyan-500/15',   text:'text-cyan-300',   border:'border-cyan-500/50',   btn:'bg-cyan-500 hover:bg-cyan-400 text-slate-950',   badge:'bg-cyan-500/10 text-cyan-400 border-cyan-500/30'   },
  violet: { bg:'bg-violet-500/15', text:'text-violet-300', border:'border-violet-500/50', btn:'bg-violet-500 hover:bg-violet-400 text-white',    badge:'bg-violet-500/10 text-violet-400 border-violet-500/30' },
  amber:  { bg:'bg-amber-500/15',  text:'text-amber-300',  border:'border-amber-500/50',  btn:'bg-amber-500 hover:bg-amber-400 text-slate-950',  badge:'bg-amber-500/10 text-amber-400 border-amber-500/30'  },
};

const STEP_LABELS = ['Department','Defect','Location','Block Window','Resources','Risk','Alternatives'];

// Role → department mapping (matches backend UserRole enum)
const ROLE_TO_DEPT: Record<string, string> = {
  ENGINEERING:  'ENGINEERING',
  S_AND_T:      'S_AND_T',
  TRACTION:     'TRACTION',
  COA_TRAFFIC:  'ENGINEERING', // fallback
  ADMIN:        '',            // admin picks manually
};

// ─────────────────────────────────────────────────────────────────────────────
// Pure helpers
// ─────────────────────────────────────────────────────────────────────────────

function tracksForCorridor(n: number): string[] {
  if (n >= 4) return ['UP Line','DOWN Line','3rd Line / Goods','4th Line','All Lines'];
  if (n === 3) return ['UP Line','DOWN Line','3rd Line / Goods','All Lines'];
  if (n === 2) return ['UP Line','DOWN Line','All Lines'];
  return ['Single Line'];
}

function normaliseZone(raw: string): string {
  const map: Record<string,string> = {
    'cr':'CR','central railway':'CR',
    'wr':'WR','western railway':'WR',
    'kr':'KR','konkan railway':'KR',
    'nr':'NR','northern railway':'NR',
    'sr':'SR','southern railway':'SR',
    'secr':'SECR','south east central railway':'SECR',
    'scr':'SCR','south central railway':'SCR',
    'swr':'SWR','south western railway':'SWR',
    'er':'ER','eastern railway':'ER',
    'ecr':'ECR','east central railway':'ECR',
    'nwr':'NWR','north western railway':'NWR',
  };
  return map[raw.toLowerCase().trim()] ?? raw.toUpperCase().trim();
}

// ─────────────────────────────────────────────────────────────────────────────
// Tiny shared UI primitives
// ─────────────────────────────────────────────────────────────────────────────

const BASE = 'w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700/80 text-slate-200 text-xs placeholder-slate-500 focus:outline-none focus:border-cyan-500/60 focus:ring-1 focus:ring-cyan-500/20 transition-colors';

function FL({ children, req }: { children: React.ReactNode; req?: boolean }) {
  return (
    <label className="block mb-1.5 text-[10px] font-mono font-semibold uppercase tracking-widest text-slate-400">
      {children}{req && <span className="text-rose-400 ml-1">*</span>}
    </label>
  );
}

function FE({ msg }: { msg?: string }) {
  return msg ? <p className="mt-1 text-[10px] text-rose-400 font-mono">{msg}</p> : null;
}

function Inp({ err, className='', ...p }: React.InputHTMLAttributes<HTMLInputElement> & { err?: boolean }) {
  return <input {...p} className={`${BASE} ${err ? 'border-rose-500/60' : ''} ${className}`} />;
}

function Sel({ className='', ...p }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...p} className={`${BASE} ${className}`} />;
}

function Txta({ err, className='', ...p }: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { err?: boolean }) {
  return <textarea {...p} className={`${BASE} resize-none leading-relaxed ${err ? 'border-rose-500/60' : ''} ${className}`} />;
}

function SecHdr({ icon, title, subtitle }: { icon: React.ReactNode; title: string; subtitle?: string }) {
  return (
    <div className="flex items-start gap-3 mb-5">
      <div className="p-2 rounded-lg bg-slate-800 border border-slate-700 text-cyan-400 mt-0.5 shrink-0">{icon}</div>
      <div>
        <h4 className="text-sm font-bold text-white tracking-tight">{title}</h4>
        {subtitle && <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Corridor combobox
// ─────────────────────────────────────────────────────────────────────────────

function TrackBadge({ n }: { n: number }) {
  const cls = n >= 4
    ? 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20'
    : n === 1
    ? 'bg-slate-800 text-slate-500 border-slate-700'
    : 'bg-slate-800 text-slate-300 border-slate-700';
  return (
    <span className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border shrink-0 ${cls}`}>
      {n}T
    </span>
  );
}

interface ComboProps {
  corridors: CorridorMeta[];
  value: string;
  onChange: (c: CorridorMeta) => void;
  err?: boolean;
}

function CorridorCombobox({ corridors, value, onChange, err }: ComboProps) {
  const selected = corridors.find(c => c.corridor_id === value) ?? null;
  const [q, setQ] = useState('');
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const filtered = useMemo(() => {
    if (!q.trim()) return corridors;
    const lq = q.toLowerCase();
    return corridors.filter(c =>
      c.corridor_id.toLowerCase().includes(lq) ||
      c.from_name.toLowerCase().includes(lq) ||
      c.to_name.toLowerCase().includes(lq) ||
      c.zone.toLowerCase().includes(lq) ||
      (c.division ?? '').toLowerCase().includes(lq)
    );
  }, [corridors, q]);

  useEffect(() => { setHi(0); }, [q]);

  useEffect(() => {
    if (!listRef.current) return;
    (listRef.current.children[hi] as HTMLElement | undefined)?.scrollIntoView({ block: 'nearest' });
  }, [hi]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (open && containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
        setQ('');
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [open]);

  function pick(cor: CorridorMeta) {
    onChange(cor);
    setOpen(false);
    setQ('');
  }

  function hlText(text: string) {
    if (!q.trim()) return <>{text}</>;
    const i = text.toLowerCase().indexOf(q.toLowerCase());
    if (i === -1) return <>{text}</>;
    return (
      <>
        {text.slice(0, i)}
        <mark className="bg-cyan-500/30 text-cyan-200 not-italic rounded-sm">{text.slice(i, i + q.length)}</mark>
        {text.slice(i + q.length)}
      </>
    );
  }

  const displayValue = open ? q : (selected ? `${selected.corridor_id}  ${selected.from_name} → ${selected.to_name}` : '');

  return (
    <div className="relative" ref={containerRef}>
      <input
        type="text"
        value={displayValue}
        placeholder="Search corridors by name, code or zone…"
        autoComplete="off"
        spellCheck={false}
        readOnly={!open}
        onChange={e => { if (open) setQ(e.target.value); }}
        onFocus={() => { setQ(''); setOpen(true); }}
        onKeyDown={e => {
          if (!open) { if (e.key === 'ArrowDown' || e.key === 'Enter') { e.preventDefault(); setOpen(true); } return; }
          if (e.key === 'ArrowDown')       { e.preventDefault(); setHi(h => Math.min(h + 1, filtered.length - 1)); }
          else if (e.key === 'ArrowUp')    { e.preventDefault(); setHi(h => Math.max(h - 1, 0)); }
          else if (e.key === 'Enter')      { e.preventDefault(); if (filtered[hi]) pick(filtered[hi]); }
          else if (e.key === 'Escape')     { setOpen(false); setQ(''); }
        }}
        className={`${BASE} pr-8 cursor-pointer
          ${open ? 'border-cyan-500/60 ring-1 ring-cyan-500/20' : ''}
          ${err ? 'border-rose-500/60' : ''}`}
      />
      <ChevronsUpDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500 pointer-events-none" />

      {open && (
        <div className="absolute z-[300] top-full mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 shadow-2xl shadow-black/70 overflow-hidden">
          <ul ref={listRef} className="max-h-64 overflow-y-auto divide-y divide-slate-800/40" role="listbox">
            {filtered.length === 0 ? (
              <li className="px-4 py-4 text-xs text-slate-500 text-center">No corridors match "{q}"</li>
            ) : filtered.map((cor, idx) => {
              const isSel = cor.corridor_id === value;
              const isHi  = idx === hi;
              return (
                <li
                  key={cor.corridor_id}
                  role="option"
                  aria-selected={isSel}
                  onMouseEnter={() => setHi(idx)}
                  onMouseDown={e => { e.preventDefault(); pick(cor); }}
                  className={`flex items-center gap-3 px-3 py-2.5 cursor-pointer transition-colors
                    ${isHi ? 'bg-slate-800' : ''}
                    ${isSel && !isHi ? 'bg-cyan-500/5' : ''}`}
                >
                  <div className="w-4 shrink-0 flex items-center justify-center">
                    {isSel && <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-baseline gap-2">
                      <span className="font-mono text-[10px] text-slate-500 shrink-0">{hlText(cor.corridor_id)}</span>
                      <span className={`text-xs font-medium truncate ${isSel ? 'text-cyan-300' : 'text-slate-200'}`}>
                        {hlText(cor.from_name)} → {hlText(cor.to_name)}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className="text-[10px] text-slate-500">{hlText(cor.zone)}</span>
                      {cor.division && <span className="text-[10px] text-slate-600">· {hlText(cor.division)}</span>}
                      {cor.length_km != null && <span className="text-[10px] text-slate-700">· {cor.length_km} km</span>}
                    </div>
                  </div>
                  <TrackBadge n={cor.number_of_tracks} />
                </li>
              );
            })}
          </ul>
          <div className="px-3 py-1.5 border-t border-slate-800 text-[10px] text-slate-600 font-mono">
            {filtered.length} / {corridors.length} corridors
          </div>
        </div>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Main modal
// ─────────────────────────────────────────────────────────────────────────────

export default function CreateTaskModal({ isOpen, onClose, onTaskCreated, defaultDepartment }: CreateTaskModalProps) {
  const { user } = useAuth();

  // Derive department from logged-in user's role — ADMIN is the only one who picks manually
  const isAdmin = user?.role === 'ADMIN';
  const lockedDept = isAdmin ? '' : (ROLE_TO_DEPT[user?.role ?? ''] || defaultDepartment);

  // Non-admin users skip step 1 — department is already known from their role
  // Steps for admin:    1=Department  2=Defect  3=Location  4=BlockWindow  5=Resources  6=Risk  7=Alternatives
  // Steps for non-admin:             1=Defect  2=Location  3=BlockWindow  4=Resources  5=Risk  6=Alternatives
  const TOTAL_STEPS = isAdmin ? 7 : 6;
  // Map visual step number → logical step index (1-based, matching the step renderers)
  const logicalStep = (s: number) => isAdmin ? s : s + 1;

  const [step, setStep]       = useState(1);
  const [touched, setTouched] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError]     = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Step 1 (admin only)
  const [department, setDepartment] = useState(lockedDept || defaultDepartment);

  // Step 2
  const [defectType, setDefectType]   = useState('');
  const [customDefect, setCustomDefect] = useState('');
  const [severity, setSeverity]       = useState('HIGH');
  const [safetyCritical, setSafetyCritical] = useState(false);

  // Step 3
  const initCor = FALLBACK_CORRIDORS[0];
  const [corridors, setCorridors]     = useState<CorridorMeta[]>(FALLBACK_CORRIDORS);
  const [corridorId, setCorridorId]   = useState(initCor.corridor_id);
  const [fromStation, setFromStation] = useState(initCor.from_name);
  const [toStation, setToStation]     = useState(initCor.to_name);
  const [section, setSection]         = useState(`${initCor.from_name} – ${initCor.to_name}`);
  const [zone, setZone]               = useState(initCor.zone);
  const [division, setDivision]       = useState(initCor.division ?? '');
  const [availLines, setAvailLines]   = useState(tracksForCorridor(initCor.number_of_tracks));
  const [line, setLine]               = useState(tracksForCorridor(initCor.number_of_tracks)[0]);
  const [kmChainage, setKmChainage]   = useState('');
  const [showGPS, setShowGPS]         = useState(false);
  const [lat, setLat]                 = useState('');
  const [lng, setLng]                 = useState('');

  // Step 4
  const [reqDate, setReqDate]         = useState('');
  const [startTime, setStartTime]     = useState('01:00');
  const [endTime, setEndTime]         = useState('04:30');

  // Step 5 — isolation defaults from locked dept
  const effectiveDept = lockedDept || department;
  const [duration, setDuration]       = useState(90);
  const [crewCount, setCrewCount]     = useState(6);
  const [trackOcc, setTrackOcc]       = useState(true);
  const [sigDisc, setSigDisc]         = useState(effectiveDept === 'S_AND_T');
  const [pwrIso, setPwrIso]           = useState(effectiveDept === 'TRACTION');

  // Step 6
  const [riskLike, setRiskLike]       = useState('');
  const [riskSev, setRiskSev]         = useState('');
  const [riskMit, setRiskMit]         = useState('');
  const [riskOwner, setRiskOwner]     = useState('');

  // Step 7
  const [altArrange, setAltArrange]   = useState('Train regulation / holding at loops; controller to verify route setting and clearance before the block.');

  // ── Corridor meta application ──────────────────────────────────────────
  const applyCorridor = useCallback((cor: CorridorMeta) => {
    setCorridorId(cor.corridor_id);
    setFromStation(cor.from_name);
    setToStation(cor.to_name);
    setSection(`${cor.from_name} – ${cor.to_name}`);
    setZone(normaliseZone(cor.zone ?? ''));
    setDivision(cor.division ?? '');
    const lines = tracksForCorridor(cor.number_of_tracks ?? 1);
    setAvailLines(lines);
    setLine(lines[0]);
  }, []);

  // Load corridors from API
  useEffect(() => {
    getCorridors().then(res => {
      if (res.corridors?.length > 0) {
        const enriched: CorridorMeta[] = res.corridors.map((c: CorridorMeta) => ({
          ...c,
          zone: normaliseZone(c.zone ?? ''),
          number_of_tracks: c.number_of_tracks ?? 1,
        }));
        setCorridors(enriched);
        const match = enriched.find(c => c.corridor_id === corridorId) ?? enriched[0];
        if (match) applyCorridor(match);
      }
    }).catch(() => {});
  // run once
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Reset on open — non-admin starts at step 1 (which is Defect, logical step 2)
  useEffect(() => {
    if (isOpen) {
      setStep(1);
      setError(null);
      setTouched(false);
      setFieldErrors({});
      setAltArrange('Train regulation / holding at loops; controller to verify route setting and clearance before the block.');
      // Re-sync dept for non-admin in case user changed
      if (!isAdmin && lockedDept) setDepartment(lockedDept);
    }
  }, [isOpen, isAdmin, lockedDept]);

  // ── Derived ───────────────────────────────────────────────────────────
  const plannedMins = (() => {
    if (!startTime || !endTime) return null;
    const [sh, sm] = startTime.split(':').map(Number);
    const [eh, em] = endTime.split(':').map(Number);
    const d = (eh * 60 + em) - (sh * 60 + sm);
    return d > 0 ? d : d + 1440;
  })();

  const locPreview = `${zone} / ${division} Div / ${fromStation || '?'} – ${toStation || '?'} / ${line}${kmChainage ? ` @ KM ${kmChainage}` : ''}`;
  // Always use the locked dept for non-admin, or the selected one for admin
  const activeDept = isAdmin ? department : effectiveDept;
  const ck = DEPT_COLOR[activeDept] ?? ('cyan' as ColorKey);
  const cc = C[ck];

  // ── Validation ────────────────────────────────────────────────────────
  // Validators keyed by LOGICAL step (1=dept, 2=defect, ... 7=alternatives)
  // For non-admin, visual step N maps to logical step N+1
  const validators: Record<number, () => FieldErrors> = {
    1: () => ({}), // dept — always valid (auto-set for non-admin)
    2: () => {
      const e: FieldErrors = {};
      if (!customDefect.trim() && !defectType) e.defect = 'Select or describe the defect.';
      return e;
    },
    3: () => {
      const e: FieldErrors = {};
      if (!corridorId)         e.corridor    = 'Select a target corridor.';
      if (!fromStation.trim()) e.fromStation = 'From station is required.';
      if (!toStation.trim())   e.toStation   = 'To station is required.';
      if (!kmChainage.trim())  e.km          = 'KM / Chainage is required.';
      return e;
    },
    4: () => {
      const e: FieldErrors = {};
      if (!reqDate)    e.date  = 'Block date is required.';
      if (!startTime)  e.start = 'Start time is required.';
      if (!endTime)    e.end   = 'End time is required.';
      if (plannedMins !== null && plannedMins < 15) e.end = 'End must be ≥15 min after start.';
      return e;
    },
    5: () => {
      const e: FieldErrors = {};
      if (duration < 15)  e.duration  = 'Minimum 15 minutes.';
      if (crewCount < 1)  e.crewCount = 'At least 1 person required.';
      return e;
    },
    6: () => {
      const e: FieldErrors = {};
      if (!riskLike)         e.riskLike  = 'Select likelihood.';
      if (!riskSev)          e.riskSev   = 'Select consequence severity.';
      if (!riskMit.trim())   e.riskMit   = 'Mitigation measures required.';
      if (!riskOwner.trim()) e.riskOwner = 'Risk owner required.';
      return e;
    },
    7: () => {
      const e: FieldErrors = {};
      if (!altArrange.trim()) e.alt = 'Alternative arrangements required.';
      return e;
    },
  };

  const tryNext = useCallback(() => {
    setTouched(true);
    const errs = validators[logicalStep(step)]?.() ?? {};
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) { setError('Fill in all required fields before continuing.'); return; }
    setError(null); setTouched(false); setFieldErrors({});
    setStep(s => Math.min(s + 1, TOTAL_STEPS));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, isAdmin, customDefect, defectType, corridorId, fromStation, toStation, kmChainage,
      reqDate, startTime, endTime, plannedMins, duration, crewCount,
      riskLike, riskSev, riskMit, riskOwner, altArrange]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    const errs = validators[7]?.() ?? {};
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) { setError('Fill in all required fields.'); return; }
    setSubmitting(true); setError(null);
    try {
      await createTask({
        department: activeDept,
        defect_type: customDefect.trim() || defectType,
        corridor_id: corridorId,
        severity, safety_critical: safetyCritical,
        estimated_work_minutes: duration,
        operational_impact: severity === 'CRITICAL' ? 95 : severity === 'HIGH' ? 75 : severity === 'MEDIUM' ? 50 : 25,
        track_occupation_required: trackOcc,
        signal_disconnection_required: sigDisc,
        power_isolation_required: pwrIso,
        required_crew_type: DEFAULT_CREWS[activeDept],
        required_crew_count: crewCount,
        zone, division, section, line,
        km_chainage: kmChainage,
        latitude:  lat ? parseFloat(lat) : null,
        longitude: lng ? parseFloat(lng) : null,
        location_description: locPreview,
        from_station: fromStation,
        to_station:   toStation,
        requested_date:   reqDate,
        block_start_time: startTime,
        block_end_time:   endTime,
        risk_likelihood:     riskLike,
        risk_severity_level: riskSev,
        risk_mitigation:     riskMit,
        risk_owner:          riskOwner,
        alternative_arrangements: altArrange,
      });
      onTaskCreated(); onClose();
    } catch (err: any) {
      setError(err.message || 'Submission failed.');
    } finally {
      setSubmitting(false);
    }
  };

  if (!isOpen) return null;

  const progressPct = ((step - 1) / (TOTAL_STEPS - 1)) * 100;
  const isLast      = step === TOTAL_STEPS;

  // ── Step renderers ────────────────────────────────────────────────────

  function Step1() {
    return (
      <div className="space-y-3">
        <SecHdr icon={<HardHat className="w-4 h-4"/>} title="Originating Department"
          subtitle="Determines the source system (TMS / SMMS / TDMS) and default crew type." />
        {(['ENGINEERING','S_AND_T','TRACTION'] as const).map(id => {
          const meta  = DEPT_META[id];
          const dc    = C[DEPT_COLOR[id]];
          const active = department === id;
          return (
            <button key={id} type="button"
              onClick={() => { setDepartment(id); setDefectType(''); setSigDisc(id==='S_AND_T'); setPwrIso(id==='TRACTION'); }}
              className={`w-full p-4 rounded-xl border text-left flex items-center gap-4 transition-all
                ${active ? `${dc.bg} ${dc.border} shadow-md` : 'bg-slate-900 border-slate-700/60 hover:border-slate-600 hover:bg-slate-800/60'}`}
            >
              <div className={`p-2.5 rounded-lg border shrink-0
                ${active ? `${dc.bg} ${dc.border} ${dc.text}` : 'bg-slate-800 border-slate-700 text-slate-400'}`}>
                {id === 'ENGINEERING' && <Wrench className="w-5 h-5"/>}
                {id === 'S_AND_T'     && <Radio  className="w-5 h-5"/>}
                {id === 'TRACTION'    && <Zap    className="w-5 h-5"/>}
              </div>
              <div className="flex-1 min-w-0">
                <p className={`font-bold text-sm ${active ? dc.text : 'text-slate-200'}`}>{meta.label}</p>
                <p className="text-[11px] text-slate-400 mt-0.5">{meta.sub}</p>
              </div>
              <div className={`w-5 h-5 rounded-full border-2 flex items-center justify-center shrink-0
                ${active ? dc.border : 'border-slate-600'}`}>
                {active && <div className="w-2 h-2 rounded-full bg-current" />}
              </div>
            </button>
          );
        })}
      </div>
    );
  }

  function Step2() {
    return (
      <div className="space-y-5">
        <SecHdr icon={<Wrench className="w-4 h-4"/>} title="Defect Description"
          subtitle="Select a preset type or write a custom description, then set severity." />

        <div>
          <FL req>Defect type</FL>
          <div className="flex flex-wrap gap-2 mb-3">
            {(PRESET_DEFECTS[activeDept] ?? []).map(p => {
              const active = defectType === p && !customDefect;
              return (
                <button key={p} type="button"
                  onClick={() => { setDefectType(p); setCustomDefect(''); }}
                  className={`px-3 py-1.5 rounded-lg border text-[11px] font-medium transition-all
                    ${active ? `${cc.bg} ${cc.border} ${cc.text} font-semibold` : 'bg-slate-900 border-slate-700/60 text-slate-400 hover:text-slate-200 hover:border-slate-600'}`}
                >{p}</button>
              );
            })}
          </div>
          <div className="relative my-3">
            <div className="absolute inset-x-0 top-1/2 border-t border-slate-700/60" />
            <div className="relative flex justify-center">
              <span className="px-3 bg-slate-950 text-[10px] font-mono text-slate-500 uppercase tracking-widest">or describe custom defect</span>
            </div>
          </div>
          <Inp type="text" placeholder="e.g. Broken Fishplate at KM 64/12, UP Line…"
            value={customDefect} err={touched && !!fieldErrors.defect}
            onChange={e => { setCustomDefect(e.target.value); if (e.target.value) setDefectType(''); }} />
          <FE msg={touched ? fieldErrors.defect : undefined} />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <FL req>Severity</FL>
            <div className="grid grid-cols-4 gap-1.5">
              {[
                { id:'CRITICAL', cls:'bg-rose-500/20 text-rose-300 border-rose-500/60' },
                { id:'HIGH',     cls:'bg-amber-500/20 text-amber-300 border-amber-500/60' },
                { id:'MEDIUM',   cls:'bg-yellow-500/20 text-yellow-300 border-yellow-500/60' },
                { id:'LOW',      cls:'bg-slate-500/20 text-slate-300 border-slate-500/60' },
              ].map(({ id, cls }) => (
                <button key={id} type="button" onClick={() => setSeverity(id)}
                  className={`py-2 rounded-lg border text-[11px] font-bold transition-all
                    ${severity === id ? cls : 'bg-slate-900 border-slate-700/60 text-slate-500 hover:text-slate-300'}`}
                >{id}</button>
              ))}
            </div>
          </div>
          <div>
            <FL>Safety criticality</FL>
            <button type="button" onClick={() => setSafetyCritical(v => !v)}
              className={`w-full h-[34px] px-3 rounded-lg border flex items-center justify-between text-xs font-semibold transition-all
                ${safetyCritical ? 'bg-rose-500/15 border-rose-500/50 text-rose-300' : 'bg-slate-900 border-slate-700/60 text-slate-400 hover:border-slate-600'}`}
            >
              <span className="flex items-center gap-1.5"><ShieldAlert className="w-3.5 h-3.5 text-rose-400 shrink-0"/>Direct train safety hazard</span>
              <span className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold border
                ${safetyCritical ? 'bg-rose-500/20 border-rose-500/40 text-rose-300' : 'bg-slate-800 border-slate-700 text-slate-500'}`}>
                {safetyCritical ? 'YES' : 'NO'}
              </span>
            </button>
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-700/60 flex items-start gap-3">
          <div className={`p-1.5 rounded-md border shrink-0 mt-0.5 ${cc.bg} ${cc.border}`}>
            {activeDept === 'ENGINEERING' && <Wrench className={`w-4 h-4 ${cc.text}`}/>}
            {activeDept === 'S_AND_T'     && <Radio  className={`w-4 h-4 ${cc.text}`}/>}
            {activeDept === 'TRACTION'    && <Zap    className={`w-4 h-4 ${cc.text}`}/>}
          </div>
          <div>
            <p className="text-[11px] font-semibold text-slate-300">{DEPT_META[activeDept]?.label}</p>
            <p className="text-[11px] text-slate-500 mt-0.5">{DEPT_META[activeDept]?.blockHint}</p>
          </div>
        </div>
      </div>
    );
  }

  function Step3() {
    return (
      <div className="space-y-4">
        <SecHdr icon={<MapPin className="w-4 h-4"/>} title="Railway Location"
          subtitle="Identify the exact location using Zone / Division / Section / KM format." />

        <div>
          <FL req>Target corridor</FL>
          <CorridorCombobox corridors={corridors} value={corridorId} onChange={applyCorridor}
            err={touched && !!fieldErrors.corridor} />
          <FE msg={touched ? fieldErrors.corridor : undefined} />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <FL req>From station</FL>
            <div className="relative">
              <Train className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500 pointer-events-none"/>
              <Inp type="text" value={fromStation} placeholder="e.g. Kalyan" className="pl-8"
                err={touched && !!fieldErrors.fromStation}
                onChange={e => setFromStation(e.target.value)} />
            </div>
            <FE msg={touched ? fieldErrors.fromStation : undefined} />
          </div>
          <div>
            <FL req>To station</FL>
            <div className="relative">
              <Train className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500 pointer-events-none rotate-180"/>
              <Inp type="text" value={toStation} placeholder="e.g. Kasara" className="pl-8"
                err={touched && !!fieldErrors.toStation}
                onChange={e => setToStation(e.target.value)} />
            </div>
            <FE msg={touched ? fieldErrors.toStation : undefined} />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <div>
            <FL>Zone</FL>
            <div className={`${BASE} flex items-center gap-2 cursor-default select-none`}>
              <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${cc.badge}`}>{zone}</span>
              <span className="text-slate-400 text-xs truncate">{ZONE_FULL[zone] ?? zone}</span>
            </div>
          </div>
          <div>
            <FL>Division</FL>
            <div className={`${BASE} flex items-center cursor-default select-none`}>
              <span className="text-slate-200 text-xs">{division || '—'}</span>
            </div>
          </div>
          <div>
            <FL req>Track line</FL>
            <Sel value={line} onChange={e => setLine(e.target.value)}>
              {availLines.map(l => <option key={l} value={l}>{l}</option>)}
            </Sel>
            <p className="mt-1 text-[10px] font-mono text-slate-600">
              {availLines.length - 1} track{availLines.length - 1 !== 1 ? 's' : ''} on corridor
            </p>
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <FL req>KM / Chainage marker</FL>
            <span className="text-[10px] font-mono text-slate-500">e.g. <span className="text-cyan-400">58/14</span></span>
          </div>
          <Inp type="text" value={kmChainage} placeholder="e.g. 58/14 or KM 102/8-12"
            className="font-mono text-cyan-300" err={touched && !!fieldErrors.km}
            onChange={e => setKmChainage(e.target.value)} />
          <FE msg={touched ? fieldErrors.km : undefined} />
        </div>

        <div className="flex items-center gap-3 px-4 py-3 rounded-xl bg-slate-900 border border-slate-700/60">
          <span className="shrink-0 px-2 py-1 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/30 uppercase">Preview</span>
          <span className="font-mono text-xs font-semibold text-slate-200 truncate">{locPreview}</span>
        </div>

        <div>
          <button type="button" onClick={() => setShowGPS(v => !v)}
            className="flex items-center gap-2 text-[11px] font-mono text-slate-400 hover:text-cyan-400 transition-colors">
            <span>{showGPS ? '▼' : '▶'}</span>
            Add optional GPS coordinates
            <span className="px-1.5 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] text-slate-500">Optional</span>
          </button>
          {showGPS && (
            <div className="grid grid-cols-2 gap-3 mt-3 p-4 rounded-xl bg-slate-900 border border-slate-700/60">
              <div><FL>Latitude</FL><Inp type="number" step="any" placeholder="19.1824" value={lat} onChange={e => setLat(e.target.value)} className="font-mono"/></div>
              <div><FL>Longitude</FL><Inp type="number" step="any" placeholder="72.8421" value={lng} onChange={e => setLng(e.target.value)} className="font-mono"/></div>
            </div>
          )}
        </div>
      </div>
    );
  }

  function Step4() {
    return (
      <div className="space-y-5">
        <SecHdr icon={<CalendarDays className="w-4 h-4"/>} title="Requested Block Window"
          subtitle="Preferred date and time window. Planning engine validates against the live timetable after submission." />
        <div>
          <FL req>Preferred block date</FL>
          <Inp type="date" value={reqDate} min={new Date().toISOString().split('T')[0]}
            className="font-mono" err={touched && !!fieldErrors.date}
            onChange={e => setReqDate(e.target.value)} />
          <FE msg={touched ? fieldErrors.date : undefined} />
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <FL req>Block start time</FL>
            <div className="relative">
              <Clock className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500 pointer-events-none"/>
              <Inp type="time" value={startTime} className="pl-8 font-mono" err={touched && !!fieldErrors.start}
                onChange={e => setStartTime(e.target.value)} />
            </div>
            <FE msg={touched ? fieldErrors.start : undefined} />
          </div>
          <div>
            <FL req>Block end time</FL>
            <div className="relative">
              <Clock className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500 pointer-events-none"/>
              <Inp type="time" value={endTime} className="pl-8 font-mono" err={touched && !!fieldErrors.end}
                onChange={e => setEndTime(e.target.value)} />
            </div>
            <FE msg={touched ? fieldErrors.end : undefined} />
          </div>
        </div>
        {startTime && endTime && (
          <div className="grid grid-cols-3 gap-3">
            {[
              { label:'Planned window', val: plannedMins != null ? `${plannedMins} min` : '—', cls:'text-white' },
              { label:'Work duration',  val:`${duration} min`, cls:'text-cyan-300' },
              { label:'Buffer',         val: plannedMins != null ? `${plannedMins - duration} min` : '—',
                cls: plannedMins != null && plannedMins - duration >= 15 ? 'text-emerald-400' : 'text-rose-400' },
            ].map(({ label, val, cls }) => (
              <div key={label} className="px-4 py-3 rounded-xl bg-slate-900 border border-slate-700/60 text-center">
                <p className="text-[10px] font-mono text-slate-500 uppercase tracking-wider mb-1">{label}</p>
                <p className={`text-base font-bold font-mono ${cls}`}>{val}</p>
              </div>
            ))}
          </div>
        )}
        <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-700/40 text-[11px] text-slate-400 leading-relaxed">
          <span className="text-slate-300 font-semibold">Note — </span>
          preferred window only. The optimizer engine may propose an alternative slot based on train conflicts.
        </div>
      </div>
    );
  }

  function Step5() {
    const isoItems = [
      { key:'track',  label:'Track Occupation',     sub:'Block track for physical work access',   ck:'cyan'   as ColorKey, val:trackOcc, set:setTrackOcc },
      { key:'signal', label:'Signal Disconnection',  sub:'Disconnect signalling circuits',         ck:'violet' as ColorKey, val:sigDisc,  set:setSigDisc  },
      { key:'power',  label:'25 kV Power Isolation', sub:'Isolate overhead traction power supply', ck:'amber'  as ColorKey, val:pwrIso,   set:setPwrIso   },
    ];
    return (
      <div className="space-y-5">
        <SecHdr icon={<Users className="w-4 h-4"/>} title="Resources & Isolation"
          subtitle="Specify crew requirements and protection / isolation needed during the block." />
        <div className="grid grid-cols-2 gap-4">
          <div>
            <FL req>Estimated work duration</FL>
            <div className="relative">
              <Inp type="number" min={15} step={15} value={duration} err={touched && !!fieldErrors.duration}
                className="pr-14 font-mono" onChange={e => setDuration(Number(e.target.value))} />
              <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[11px] text-slate-500 font-mono pointer-events-none">mins</span>
            </div>
            <FE msg={touched ? fieldErrors.duration : undefined} />
          </div>
          <div>
            <FL req>Crew gang size</FL>
            <div className="relative">
              <Inp type="number" min={1} max={50} value={crewCount} err={touched && !!fieldErrors.crewCount}
                className="pr-20 font-mono" onChange={e => setCrewCount(Number(e.target.value))} />
              <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[11px] text-slate-500 font-mono pointer-events-none">persons</span>
            </div>
            <FE msg={touched ? fieldErrors.crewCount : undefined} />
          </div>
        </div>
        <div className="flex items-center gap-3 px-4 py-3 rounded-xl bg-slate-900 border border-slate-700/60">
          <Users className="w-4 h-4 text-slate-400 shrink-0"/>
          <div>
            <p className="text-[10px] font-mono text-slate-500 uppercase tracking-wider">Default crew — {activeDept.replace('_AND_', ' & ')}</p>
            <p className="text-xs font-semibold text-slate-200 mt-0.5">{DEFAULT_CREWS[activeDept]}</p>
          </div>
        </div>
        <div>
          <FL req>Possession & isolation requirements</FL>
          <div className="space-y-2">
            {isoItems.map(({ key, label, sub, ck: k, val, set }) => {
              const ic = C[k];
              return (
                <label key={key}
                  className={`flex items-center gap-4 p-3.5 rounded-xl border cursor-pointer transition-all
                    ${val ? `${ic.bg} ${ic.border}` : 'bg-slate-900 border-slate-700/60 hover:border-slate-600'}`}
                >
                  <input type="checkbox" checked={val} onChange={e => set(e.target.checked)} className="sr-only"/>
                  <div className={`w-5 h-5 rounded-md border shrink-0 flex items-center justify-center transition-all
                    ${val ? `${ic.bg} ${ic.border}` : 'bg-slate-800 border-slate-600'}`}>
                    {val && <CheckCircle2 className={`w-3.5 h-3.5 ${ic.text}`}/>}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className={`text-xs font-semibold ${val ? ic.text : 'text-slate-300'}`}>{label}</p>
                    <p className="text-[10px] text-slate-500 mt-0.5">{sub}</p>
                  </div>
                </label>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  function Step6() {
    const matrix = riskLike && riskSev ? (() => {
      const l = ['LOW','MEDIUM','HIGH'].indexOf(riskLike);
      const s = ['MINOR','MODERATE','MAJOR','CATASTROPHIC'].indexOf(riskSev);
      const score = (l + 1) * (s + 1);
      if (score <= 2)  return { label:'LOW RISK',    cls:'bg-emerald-500/10 border-emerald-500/30 text-emerald-400' };
      if (score <= 6)  return { label:'MEDIUM RISK', cls:'bg-amber-500/10 border-amber-500/30 text-amber-400'   };
      return             { label:'HIGH RISK',   cls:'bg-rose-500/10 border-rose-500/30 text-rose-400'     };
    })() : null;

    return (
      <div className="space-y-5">
        <SecHdr icon={<TriangleAlert className="w-4 h-4"/>} title="Operational Risk Assessment"
          subtitle="Mandatory — feeds directly into the approval authority's review." />
        <div className="grid grid-cols-2 gap-4">
          <div>
            <FL req>Risk likelihood</FL>
            <div className="grid grid-cols-3 gap-1.5">
              {[
                { id:'LOW',    cls:'bg-emerald-500/20 text-emerald-300 border-emerald-500/50' },
                { id:'MEDIUM', cls:'bg-amber-500/20 text-amber-300 border-amber-500/50' },
                { id:'HIGH',   cls:'bg-rose-500/20 text-rose-300 border-rose-500/50' },
              ].map(({ id, cls }) => (
                <button key={id} type="button" onClick={() => setRiskLike(id)}
                  className={`py-2 text-center rounded-lg border text-[11px] font-bold transition-all
                    ${riskLike === id ? cls : 'bg-slate-900 border-slate-700/60 text-slate-500 hover:text-slate-300'}`}
                >{id}</button>
              ))}
            </div>
            <FE msg={touched ? fieldErrors.riskLike : undefined} />
          </div>
          <div>
            <FL req>Consequence severity</FL>
            <div className="grid grid-cols-2 gap-1.5">
              {[
                { id:'MINOR',        cls:'bg-slate-500/20 text-slate-300 border-slate-400/50' },
                { id:'MODERATE',     cls:'bg-yellow-500/20 text-yellow-300 border-yellow-500/50' },
                { id:'MAJOR',        cls:'bg-amber-500/20 text-amber-300 border-amber-500/50' },
                { id:'CATASTROPHIC', cls:'bg-rose-500/20 text-rose-300 border-rose-500/50' },
              ].map(({ id, cls }) => (
                <button key={id} type="button" onClick={() => setRiskSev(id)}
                  className={`py-2 text-center rounded-lg border text-[11px] font-bold transition-all
                    ${riskSev === id ? cls : 'bg-slate-900 border-slate-700/60 text-slate-500 hover:text-slate-300'}`}
                >{id}</button>
              ))}
            </div>
            <FE msg={touched ? fieldErrors.riskSev : undefined} />
          </div>
        </div>

        {matrix && (
          <div className={`flex items-center gap-3 px-4 py-3 rounded-xl border ${matrix.cls}`}>
            <Gauge className="w-4 h-4 shrink-0"/>
            <div>
              <p className="text-[10px] font-mono uppercase tracking-wider">Composite risk rating</p>
              <p className="text-sm font-bold mt-0.5">{matrix.label}</p>
            </div>
          </div>
        )}

        <div>
          <FL req>Mitigation measures</FL>
          <Txta rows={3} value={riskMit} err={touched && !!fieldErrors.riskMit}
            placeholder="Describe protective measures, lookout arrangements, PTW procedures, safety briefings…"
            onChange={e => setRiskMit(e.target.value)} />
          <FE msg={touched ? fieldErrors.riskMit : undefined} />
        </div>
        <div>
          <FL req>Risk owner (name / designation)</FL>
          <Inp type="text" value={riskOwner} err={touched && !!fieldErrors.riskOwner}
            placeholder="e.g. SSE/P.Way/KYN – Shri A. Kumar"
            onChange={e => setRiskOwner(e.target.value)} />
          <FE msg={touched ? fieldErrors.riskOwner : undefined} />
        </div>
      </div>
    );
  }

  function Step7() {
    return (
      <div className="space-y-5">
        <SecHdr icon={<GitBranch className="w-4 h-4"/>} title="Alternative Operating Arrangements"
          subtitle="Mandatory for the approval document. Describe how operations will continue during the block." />
        <div>
          <FL req>Alternative arrangements</FL>
          <p className="mb-1.5 text-[10px] text-slate-500">A safe default is pre-filled. Edit it when this department needs a different operating arrangement.</p>
          <Txta rows={5} value={altArrange} err={touched && !!fieldErrors.alt}
            placeholder={'Describe applicable measures, for example:\n• Single-line working on adjacent track\n• Diversion via alternate route\n• Bus / road substitution\n• Platform reassignment\n• Train regulation / holding at loops'}
            onChange={e => setAltArrange(e.target.value)} />
          <FE msg={touched ? fieldErrors.alt : undefined} />
        </div>
        <div className="p-4 rounded-xl bg-slate-900 border border-slate-700/60 space-y-3">
          <p className="text-[10px] font-mono font-semibold text-slate-400 uppercase tracking-widest">Submission summary</p>
          <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-[11px]">
            {[
              ['Department',    DEPT_META[activeDept]?.label ?? activeDept],
              ['Defect',        customDefect.trim() || defectType || '—'],
              ['Severity',      severity + (safetyCritical ? ' · SAFETY CRITICAL' : '')],
              ['Location',      locPreview],
              ['Block window',  reqDate ? `${reqDate}  ${startTime}–${endTime}` : `${startTime}–${endTime}`],
              ['Work duration', `${duration} min`],
              ['Crew',          `${crewCount} × ${DEFAULT_CREWS[activeDept]}`],
              ['Risk',          riskLike && riskSev ? `${riskLike} / ${riskSev}` : '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex gap-2 min-w-0">
                <span className="text-slate-500 shrink-0 w-28">{k}</span>
                <span className="text-slate-200 font-medium truncate">{v}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  const allStepComponents = [Step1, Step2, Step3, Step4, Step5, Step6, Step7];
  const visibleStepComponents = isAdmin ? allStepComponents : allStepComponents.slice(1);
  const StepComponent = visibleStepComponents[step - 1];

  // Step pill labels — admin sees all 7, non-admin sees 6 (no Department)
  const visibleStepLabels = isAdmin
    ? STEP_LABELS
    : STEP_LABELS.slice(1);

  // ── Render ────────────────────────────────────────────────────────────
  return (
    <div className="fixed inset-0 z-50 h-[100dvh] overflow-hidden grid place-items-center p-3 sm:p-4 bg-slate-950/85 backdrop-blur-sm">
      <div className="w-full max-w-xl h-[88dvh] max-h-[calc(100dvh-1.5rem)] min-h-0 flex flex-col rounded-2xl overflow-hidden border border-slate-700/60 bg-slate-950 shadow-2xl shadow-slate-950/80">

        {/* Header */}
        <div className="px-5 pt-4 pb-3 border-b border-slate-800 bg-slate-900/50 shrink-0">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <div className={`p-2.5 rounded-xl border ${cc.bg} ${cc.border}`}>
                <HardHat className={`w-5 h-5 ${cc.text}`}/>
              </div>
              <div>
                <h2 className="text-sm font-bold text-white tracking-tight">Log Field Defect</h2>
                <p className="text-[11px] text-slate-400 mt-0.5">Register maintenance demand into TMS / SMMS / TDMS</p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {/* Locked dept badge for non-admin */}
              {!isAdmin && (
                <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[10px] font-mono font-semibold ${cc.bg} ${cc.border} ${cc.text}`}>
                  <Lock className="w-3 h-3"/>
                  {DEPT_META[activeDept]?.label ?? activeDept}
                </div>
              )}
              <button onClick={onClose} className="p-1.5 rounded-lg text-slate-500 hover:text-white hover:bg-slate-800 transition-colors">
                <X className="w-5 h-5"/>
              </button>
            </div>
          </div>

          {/* Step pills */}
          <div className="flex items-center gap-1 overflow-x-auto scrollbar-none pb-0.5">
            {visibleStepLabels.map((label, i) => {
              const sid     = i + 1;
              const done    = step > sid;
              const current = step === sid;
              return (
                <React.Fragment key={sid}>
                  <button type="button"
                    onClick={() => { if (done) { setError(null); setTouched(false); setFieldErrors({}); setStep(sid); } }}
                    disabled={!done && !current}
                    className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[10px] font-semibold whitespace-nowrap transition-all
                      ${current ? `${cc.bg} ${cc.border} border ${cc.text}`
                        : done   ? 'bg-slate-800 border border-slate-700 text-slate-300 hover:bg-slate-700 cursor-pointer'
                                 : 'text-slate-600 cursor-default'}`}
                  >
                    {done    ? <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0"/>
                     : current ? <div className={`w-2.5 h-2.5 rounded-full border-2 ${cc.border}`}/>
                               : <Circle className="w-3 h-3 text-slate-700 shrink-0"/>}
                    {label}
                  </button>
                  {i < visibleStepLabels.length - 1 && <ChevronRight className={`w-3 h-3 shrink-0 ${done ? 'text-slate-500' : 'text-slate-800'}`}/>}
                </React.Fragment>
              );
            })}
          </div>

          {/* Progress bar */}
          <div className="mt-3 h-0.5 bg-slate-800 rounded-full overflow-hidden">
            <div className={`h-full rounded-full transition-all duration-500
              ${ck === 'violet' ? 'bg-gradient-to-r from-violet-600 to-violet-400'
               : ck === 'amber' ? 'bg-gradient-to-r from-amber-600 to-amber-400'
                                : 'bg-gradient-to-r from-cyan-600 to-cyan-400'}`}
              style={{ width:`${progressPct}%` }}/>
          </div>
        </div>

        {/* Body */}
        <form onSubmit={handleSubmit} className="flex min-h-0 flex-col flex-1 overflow-hidden">
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
            {error && (
              <div className="mb-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 flex items-center gap-2.5 text-xs">
                <AlertTriangle className="w-4 h-4 shrink-0"/><span>{error}</span>
              </div>
            )}
            {StepComponent()}
          </div>

          {/* Footer */}
          <div className="px-5 py-3 border-t border-slate-800 bg-slate-900/40 flex items-center justify-between shrink-0">
            <div className="flex items-center gap-2">
              {step > 1 && (
                <button type="button"
                  onClick={() => { setError(null); setTouched(false); setFieldErrors({}); setStep(s => s - 1); }}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-700 text-slate-300 hover:text-white hover:border-slate-600 text-xs font-semibold transition-colors">
                  <ChevronLeft className="w-4 h-4"/>Back
                </button>
              )}
              <button type="button" onClick={onClose}
                className="px-4 py-2 text-slate-500 hover:text-slate-300 rounded-lg text-xs font-semibold transition-colors">
                Cancel
              </button>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-[11px] font-mono text-slate-600">{step} / {TOTAL_STEPS}</span>
              {!isLast ? (
                <button type="button" onClick={tryNext}
                  className={`flex items-center gap-2 px-5 py-2 rounded-xl text-xs font-bold shadow-lg transition-all ${cc.btn}`}>
                  Continue<ChevronRight className="w-4 h-4"/>
                </button>
              ) : (
                <button type="submit" disabled={submitting}
                  className="flex items-center gap-2 px-6 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold shadow-lg shadow-emerald-500/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed">
                  <CheckCircle2 className="w-4 h-4"/>
                  {submitting ? 'Registering…' : 'Submit to Backlog'}
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
