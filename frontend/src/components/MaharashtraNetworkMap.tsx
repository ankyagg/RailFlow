/**
 * Maharashtra Railway Network — Complete Station Node Graph
 *
 * All 4 major line clusters:
 *  1. Mumbai Suburban  — BCT → Dadar → Andheri → Borivali → Vasai → Boisar → Dahanu → Virar
 *  2. Konkan Railway   — Panvel → Roha → Khed → Chiplun → Ratnagiri → Kankavali → Kudal → Sawantwadi
 *  3. Marathwada       — Aurangabad → Jalna → Parbhani → Nanded → Mudkhed → Latur Road
 *  4. Southern MH      — Pune → Satara → Karad → Miraj → Kolhapur / Sangli
 *
 * Pure SVG — no tiles, no Leaflet, always crisp.
 */

import React, { useEffect, useRef, useState } from 'react';
import { RefreshCw, X } from 'lucide-react';
import { getCorridors } from '../api/client';
import type { CorridorSegment, UrgencyLevel } from '../types';

// ── Urgency colours ────────────────────────────────────────────────────────
const UC: Record<UrgencyLevel, string> = {
  CRITICAL: '#ef4444',
  HIGH:     '#f97316',
  MEDIUM:   '#eab308',
  LOW:      '#22d3ee',
};

// ── Node definitions: all real Maharashtra hubs ───────────────────────────
// Canvas: 1000 × 620  (viewBox)
// Layout: Mumbai suburbs top-left, Konkan coast going down,
//         Marathwada across the top-right, Southern MH bottom-right
const NODES: Record<string, { x: number; y: number; name: string }> = {
  // ── Mumbai Suburban (Western Railway) ──────────────────────────────────
  BCT:  { x: 138, y: 48,  name: 'Mumbai Central' },
  DDR:  { x: 175, y: 88,  name: 'Dadar' },
  ADH:  { x: 200, y: 130, name: 'Andheri' },
  BDTS: { x: 150, y: 88,  name: 'Bandra T.' },
  BVI:  { x: 218, y: 175, name: 'Borivali' },
  BSR:  { x: 235, y: 222, name: 'Vasai Road' },
  BOR:  { x: 248, y: 265, name: 'Boisar' },
  PLG:  { x: 260, y: 305, name: 'Palghar' },
  DRD:  { x: 268, y: 345, name: 'Dahanu Road' },
  VR:   { x: 220, y: 225, name: 'Virar' },
  // ── Mumbai CSMT / Central Railway ──────────────────────────────────────
  CSMT: { x: 310, y: 48,  name: 'Mumbai CSMT' },
  TNA:  { x: 395, y: 48,  name: 'Thane' },
  KYN:  { x: 490, y: 48,  name: 'Kalyan Jn' },
  KSRA: { x: 590, y: 28,  name: 'Kasara' },
  KJT:  { x: 590, y: 78,  name: 'Karjat' },
  // ── Panvel branch ──────────────────────────────────────────────────────
  PNVL: { x: 410, y: 138, name: 'Panvel' },
  // ── Konkan Railway chain ───────────────────────────────────────────────
  ROHA: { x: 358, y: 198, name: 'Roha' },
  MNI:  { x: 330, y: 260, name: 'Mangaon' },
  KHED: { x: 305, y: 315, name: 'Khed' },
  CHI:  { x: 285, y: 370, name: 'Chiplun' },
  RN:   { x: 265, y: 430, name: 'Ratnagiri' },
  KKW:  { x: 250, y: 490, name: 'Kankavali' },
  KUDL: { x: 238, y: 542, name: 'Kudal' },
  SWV:  { x: 226, y: 590, name: 'Sawantwadi' },
  // ── Mumbai → Pune (Central Railway) ───────────────────────────────────
  LNL:  { x: 570, y: 118, name: 'Lonavla' },
  PUNE: { x: 648, y: 150, name: 'Pune Jn' },
  // ── Southern Maharashtra (Pune–Kolhapur line) ──────────────────────────
  STR:  { x: 668, y: 238, name: 'Satara' },
  KRD:  { x: 672, y: 310, name: 'Karad' },
  MRJ:  { x: 660, y: 395, name: 'Miraj Jn' },
  KOP:  { x: 590, y: 455, name: 'Kolhapur' },
  SLI:  { x: 738, y: 435, name: 'Sangli' },
  // ── Marathwada / Inland ────────────────────────────────────────────────
  AWB:  { x: 768, y: 95,  name: 'Aurangabad' },
  J:    { x: 845, y: 130, name: 'Jalna' },
  PBN:  { x: 868, y: 185, name: 'Parbhani Jn' },
  PAU:  { x: 870, y: 240, name: 'Purna Jn' },
  NED:  { x: 870, y: 300, name: 'Nanded' },
  MUE:  { x: 858, y: 355, name: 'Mudkhed' },
  LTRR: { x: 800, y: 405, name: 'Latur Road' },
  HNL:  { x: 856, y: 435, name: 'Hingoli' },
};

// ── Edges: real corridor connections ──────────────────────────────────────
// [from, to, corridorIdHint]
const EDGES: Array<[string, string, string]> = {
  // Mumbai suburban Western
  BCT:  [['BCT', 'DDR', 'WR-BCT-DDR'], ['DDR', 'ADH', 'WR-ADH-DDR'], ['ADH', 'BVI', 'WR-ADH-BVI'],
         ['BVI', 'BSR', 'WR-BSR-BVI'], ['BSR', 'BOR', 'WR-BOR-BSR'], ['BOR', 'PLG', 'WR-BOR-PLG'],
         ['PLG', 'DRD', 'WR-DRD-PLG'], ['BVI', 'VR',  'WR-BVI-VR'],  ['BSR', 'VR',  'WR-BSR-VR'],
         ['BDTS','BVI', 'WR-BDTS-BVI'], ['ADH', 'BDTS','WR-ADH-BDTS']],
  // Mumbai Central → Thane → Kalyan
  Central: [['CSMT','TNA','COR-CSTM-TNA'],['TNA','KYN','COR-CSTM-TNA'],
             ['KYN', 'KSRA','COR-KYN-KSRA'],['KYN','KJT','COR-KYN-KJT']],
  // Panvel / Konkan
  Konkan: [['KJT','PNVL','CR-KJT-PNVL'],['PNVL','ROHA','CR-PNVL-ROHA'],
           ['ROHA','MNI','KR-MNI-ROHA'],['MNI','KHED','KR-KHED-MNI'],
           ['KHED','CHI','KR-CHI-KHED'],['CHI','RN','KR-CHI-RN'],
           ['RN','KKW','KR-KKW-RN'],['KKW','KUDL','KR-KKW-KUDL'],
           ['KUDL','SWV','KR-KUDL-SWV']],
  // Mumbai–Pune–South
  South: [['KJT','LNL','KJT-LNL'],['LNL','PUNE','PUNE'],
          ['PUNE','STR','MRJ-STR'],['STR','KRD','KRD-STR'],
          ['KRD','MRJ','KRD-MRJ'],['MRJ','KOP','CR-KOP-MRJ'],
          ['MRJ','SLI','CR-MRJ-SLI']],
  // Marathwada
  Marathwada: [['CSMT','AWB','SCR-AWB'],['AWB','J','SCR-AWB-J'],
               ['J','PBN','SCR-J-PBN'],['PBN','PAU','SCR-PAU-PBN'],
               ['PAU','NED','SCR-NED-PAU'],['NED','MUE','SCR-MUE-NED'],
               ['MUE','LTRR','SCR-LTRR'],['PBN','HNL','SCR-HNL-WHM']],
} as unknown as Array<[string, string, string]>;

// flatten edge groups
const FLAT_EDGES: Array<[string, string, string]> = [
  // Mumbai WR suburban
  ['BCT','DDR','WR-BCT-DDR'], ['DDR','ADH','WR-ADH-DDR'], ['ADH','BVI','WR-ADH-BVI'],
  ['BVI','BSR','WR-BSR-BVI'], ['BSR','BOR','WR-BOR-BSR'], ['BOR','PLG','WR-BOR-PLG'],
  ['PLG','DRD','WR-DRD-PLG'], ['BVI','VR','WR-BVI-VR'],   ['BSR','VR','WR-BSR-VR'],
  ['BDTS','BVI','WR-BDTS-BVI'],
  // Mumbai CR suburban
  ['CSMT','TNA','CSTM-TNA'],  ['TNA','KYN','CSTM-TNA'],
  ['KYN','KSRA','KYN-KSRA'],  ['KYN','KJT','KYN-KJT'],
  // Cross — Bandra ↔ CSMT
  ['BCT','CSMT','BCT-CSMT'],
  // Panvel / Konkan
  ['KJT','PNVL','CSMT-KJT'],  ['PNVL','ROHA','PNVL-ROHA'],
  ['ROHA','MNI','MNI-ROHA'],  ['MNI','KHED','KHED-MNI'],
  ['KHED','CHI','CHI-KHED'],  ['CHI','RN','CHI-RN'],
  ['RN','KKW','KKW-RN'],      ['KKW','KUDL','KKW-KUDL'],
  ['KUDL','SWV','KUDL-SWV'],
  // Mumbai → Pune → South
  ['KJT','LNL','KJT-LNL'],    ['LNL','PUNE','PUNE-MRJ'],
  ['PUNE','STR','MRJ-STR'],   ['STR','KRD','KRD-STR'],
  ['KRD','MRJ','KRD-MRJ'],    ['MRJ','KOP','KOP-MRJ'],
  ['MRJ','SLI','MRJ-SLI'],
  // Marathwada
  ['AWB','J','AWB-J'],         ['J','PBN','J-PBN'],
  ['PBN','PAU','PAU-PBN'],     ['PAU','NED','NED-PAU'],
  ['NED','MUE','MUE-NED'],     ['MUE','LTRR','DAB-MUE'],
  ['PBN','HNL','BMF-HNL'],     ['AWB','CSMT','AWB-CSMT'],
];

// ── Pulse hook ────────────────────────────────────────────────────────────
function usePulse() {
  const [t, setT] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setT(v => (v + 1) % 100), 45);
    return () => clearInterval(id);
  }, []);
  return Math.sin(t * 0.063) * 0.5 + 0.5;
}

// ── Component ─────────────────────────────────────────────────────────────
interface Props { height?: string; onNodeSelect?: (code: string) => void; }

export default function MaharashtraNetworkMap({ height = '520px', onNodeSelect }: Props) {
  const [corridors, setCorridors] = useState<CorridorSegment[]>([]);
  const [loading,   setLoading]   = useState(true);
  const [selected,  setSelected]  = useState<string | null>(null);
  const initialLoadStarted = useRef(false);
  const pulse = usePulse();

  const load = async () => {
    setLoading(true);
    try { const d = await getCorridors().catch(() => ({ corridors: [] })); setCorridors((d.corridors as unknown as CorridorSegment[]) || []); }
    finally { setLoading(false); }
  };
  useEffect(() => {
    // React Strict Mode replays mount effects in development. Keep its checks
    // without issuing a second identical corridor request.
    if (initialLoadStarted.current) return;
    initialLoadStarted.current = true;
    void load();
  }, []);

  const nodeUrgency = (code: string): UrgencyLevel => {
    const rel = corridors.filter(c => c.from_code === code || c.to_code === code);
    const order: UrgencyLevel[] = ['CRITICAL','HIGH','MEDIUM','LOW'];
    return rel.length ? rel.reduce<UrgencyLevel>((b,c) => order.indexOf(c.urgency_level) < order.indexOf(b) ? c.urgency_level : b, 'LOW') : 'LOW';
  };
  const nodeTasks = (code: string) =>
    corridors.filter(c => c.from_code === code || c.to_code === code).reduce((s,c) => s+c.task_count, 0);
  const edgeUrgency = (hint: string): UrgencyLevel => {
    const m = corridors.find(c => c.corridor_id.includes(hint) || hint.includes(c.corridor_id.split('-').slice(1).join('-')));
    return m?.urgency_level ?? 'LOW';
  };

  const totalTasks   = corridors.reduce((s,c) => s+c.task_count, 0);
  const critCount    = corridors.filter(c => c.urgency_level==='CRITICAL').length;
  const highCount    = corridors.filter(c => c.urgency_level==='HIGH').length;
  const selNode      = selected ? NODES[selected] : null;
  const selCorridors = selected ? corridors.filter(c => c.from_code===selected||c.to_code===selected) : [];

  const W = 1000, H = 630;

  return (
    <div className="flex flex-col gap-0">
      {/* Stats bar */}
      <div className="flex items-center gap-2 pb-2 flex-wrap">
        {[
          ['Corridors',    corridors.length, 'text-cyan-400'],
          ['Critical',     critCount,        'text-red-400'],
          ['High Urgency', highCount,        'text-orange-400'],
          ['Open Tasks',   totalTasks,       'text-purple-400'],
          ['Stations',     Object.keys(NODES).length, 'text-emerald-400'],
        ].map(([label,val,col]) => (
          <div key={String(label)} className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900/70 border border-slate-800 text-[11px]">
            <span className={`font-mono font-bold ${col}`}>{val}</span>
            <span className="text-slate-500">{label}</span>
          </div>
        ))}
        <div className="flex-1" />
        <button onClick={load} disabled={loading}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900/70 border border-slate-700 text-[11px] text-slate-400 hover:text-white transition-colors cursor-pointer disabled:opacity-40">
          <RefreshCw className={`w-3 h-3 ${loading?'animate-spin':''}`} />Refresh
        </button>
      </div>

      {/* Map */}
      <div className="relative rounded-2xl overflow-hidden border border-slate-800" style={{ height, background:'#080d18' }}>
        {/* Header */}
        <div className="absolute top-3 left-4 z-10 flex items-center gap-2">
          <span className="relative flex h-2 w-2">
            <span className="animate-radar absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"/>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-400"/>
          </span>
          <span className="text-[10px] font-mono text-slate-500 uppercase tracking-widest">
            Maharashtra Railway Network · {Object.keys(NODES).length} Stations
          </span>
        </div>

        {loading && (
          <div className="absolute inset-0 flex items-center justify-center z-20 bg-slate-950/60">
            <div className="flex flex-col items-center gap-2">
              <div className="w-6 h-6 border-2 border-cyan-400/30 border-t-cyan-400 rounded-full animate-spin"/>
              <span className="text-[10px] text-slate-500 font-mono">Loading network…</span>
            </div>
          </div>
        )}

        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-full" onClick={()=>setSelected(null)}>
          <defs>
            <pattern id="mdots" x="0" y="0" width="28" height="28" patternUnits="userSpaceOnUse">
              <circle cx="14" cy="14" r="0.7" fill="rgba(255,255,255,0.035)"/>
            </pattern>
            <filter id="nglow" x="-80%" y="-80%" width="260%" height="260%">
              <feGaussianBlur stdDeviation="3.5" result="blur"/>
              <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
            <filter id="eglow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="2" result="blur"/>
              <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
          </defs>

          <rect width={W} height={H} fill="url(#mdots)"/>
          <text x={W-18} y={H-18} textAnchor="end" fontSize="44" fontWeight="900"
                fontFamily="monospace" letterSpacing="-2" fill="rgba(255,255,255,0.022)">
            MAHARASHTRA
          </text>

          {/* Line region labels */}
          {[
            { x:148, y:20,  label:'WESTERN RAILWAY SUBURBAN', color:'#0e7490' },
            { x:400, y:20,  label:'CENTRAL RAILWAY SUBURBAN', color:'#0e7490' },
            { x:660, y:20,  label:'PUNE / MARATHWADA', color:'#0e7490' },
            { x:148, y:430, label:'KONKAN RAILWAY', color:'#0e7490' },
          ].map(l => (
            <text key={l.label} x={l.x} y={l.y} fontSize="7.5" fontFamily="monospace"
                  fill={l.color} opacity="0.6" letterSpacing="1" fontWeight="700">{l.label}</text>
          ))}

          {/* ── Edges ── */}
          {FLAT_EDGES.map(([from, to, hint], i) => {
            const f = NODES[from], t = NODES[to];
            if (!f || !t) return null;
            const urgency = edgeUrgency(hint);
            const color   = UC[urgency];
            const isSel   = selected === from || selected === to;
            const isBright= urgency==='CRITICAL'||urgency==='HIGH';
            const sw      = isSel ? 2.8 : (urgency==='CRITICAL' ? 2.2 : urgency==='HIGH' ? 1.8 : 1.2);
            return (
              <g key={`e${i}`}>
                {isBright && (
                  <line x1={f.x} y1={f.y} x2={t.x} y2={t.y}
                    stroke={color} strokeWidth={sw+6} strokeOpacity={isSel?0.3:0.1}
                    strokeLinecap="round" filter="url(#eglow)"/>
                )}
                <line x1={f.x} y1={f.y} x2={t.x} y2={t.y}
                  stroke={color} strokeWidth={sw}
                  strokeOpacity={isSel?1:0.55} strokeLinecap="round"
                  style={{transition:'stroke-opacity 0.2s'}}/>
              </g>
            );
          })}

          {/* ── Nodes ── */}
          {Object.entries(NODES).map(([code, pos]) => {
            const urgency = nodeUrgency(code);
            const tasks   = nodeTasks(code);
            const color   = UC[urgency];
            const isSel   = selected === code;
            const isCrit  = urgency==='CRITICAL';
            const r       = tasks>4 ? 8 : tasks>1 ? 7 : 6;
            const pr      = r + 4 + pulse * 5;

            return (
              <g key={code} style={{cursor:'pointer'}}
                 onClick={e=>{e.stopPropagation();setSelected(p=>p===code?null:code);onNodeSelect?.(code);}}>
                {isCrit && (
                  <circle cx={pos.x} cy={pos.y} r={pr} fill="none"
                    stroke={color} strokeWidth="1.2" strokeOpacity={0.45*(1-pulse*0.6)}/>
                )}
                {isSel && (
                  <circle cx={pos.x} cy={pos.y} r={r+6} fill="none"
                    stroke="rgba(255,255,255,0.55)" strokeWidth="1.5"/>
                )}
                {/* Glow halo */}
                <circle cx={pos.x} cy={pos.y} r={r+2}
                  fill={color} fillOpacity={0.13} filter="url(#nglow)"/>
                {/* Body */}
                <circle cx={pos.x} cy={pos.y} r={r} fill={color} fillOpacity={isSel?1:0.88}/>
                {/* Inner dark */}
                <circle cx={pos.x} cy={pos.y} r={r*0.4} fill="rgba(8,13,24,0.85)"/>
                {/* Station name */}
                <text x={pos.x} y={pos.y+r+13} textAnchor="middle"
                  fontSize={isSel?10:9} fontWeight={isSel?'800':'600'}
                  fontFamily="'Inter','Plus Jakarta Sans',sans-serif"
                  fill={isSel?color:'rgba(203,213,225,0.88)'}
                  style={{userSelect:'none',transition:'fill 0.15s'}}>
                  {pos.name}
                </text>
                {/* Task badge */}
                {tasks>0 && (
                  <g>
                    <circle cx={pos.x+r} cy={pos.y-r} r="5.5"
                      fill="#080d18" stroke={color} strokeWidth="1.2"/>
                    <text x={pos.x+r} y={pos.y-r+4} textAnchor="middle"
                      fontSize="6.5" fontWeight="900" fontFamily="monospace" fill={color}>
                      {tasks>9?'9+':tasks}
                    </text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>

        {/* Legend */}
        <div className="absolute bottom-3 left-3 z-10 rounded-xl px-3 py-2.5 flex flex-col gap-1.5"
             style={{background:'rgba(8,13,24,0.88)',border:'1px solid rgba(255,255,255,0.07)'}}>
          <div className="text-[8px] font-mono text-slate-600 uppercase tracking-widest mb-0.5">Urgency</div>
          {(['CRITICAL','HIGH','MEDIUM','LOW'] as UrgencyLevel[]).map(u=>(
            <div key={u} className="flex items-center gap-2">
              <div className="w-2.5 h-2.5 rounded-full" style={{background:UC[u]}}/>
              <span className="text-[9px] font-mono" style={{color:UC[u]}}>{u}</span>
            </div>
          ))}
          <div className="border-t border-slate-800 mt-1 pt-1">
            <div className="text-[8px] font-mono text-slate-700">badge = open task count</div>
          </div>
        </div>

        {/* Selected station panel */}
        {selected && selNode && (
          <div className="absolute bottom-3 right-3 z-20 rounded-xl p-3 w-54 shadow-2xl"
               style={{background:'rgba(8,13,24,0.93)',border:'1px solid rgba(255,255,255,0.08)',minWidth:210}}>
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-1.5">
                <div className="w-2 h-2 rounded-full" style={{background:UC[nodeUrgency(selected)]}}/>
                <span className="text-[9px] font-mono text-slate-500 uppercase tracking-wider">Station</span>
              </div>
              <button onClick={()=>setSelected(null)} className="text-slate-600 hover:text-white cursor-pointer">
                <X className="w-3.5 h-3.5"/>
              </button>
            </div>
            <div className="text-sm font-black text-white font-mono">{selected}</div>
            <div className="text-[10px] text-slate-400 mb-2">{selNode.name}</div>
            <div className="grid grid-cols-2 gap-1.5 mb-2">
              <div className="rounded-lg px-2 py-1.5 border border-slate-800" style={{background:'rgba(255,255,255,0.03)'}}>
                <div className="text-[8px] text-slate-600 uppercase font-mono">Urgency</div>
                <div className="text-[11px] font-bold font-mono mt-0.5" style={{color:UC[nodeUrgency(selected)]}}>
                  {nodeUrgency(selected)}
                </div>
              </div>
              <div className="rounded-lg px-2 py-1.5 border border-slate-800" style={{background:'rgba(255,255,255,0.03)'}}>
                <div className="text-[8px] text-slate-600 uppercase font-mono">Open Tasks</div>
                <div className="text-[11px] font-bold font-mono text-white mt-0.5">{nodeTasks(selected)}</div>
              </div>
            </div>
            {selCorridors.length>0 && (
              <div>
                <div className="text-[8px] font-mono text-slate-600 uppercase mb-1">Connected To</div>
                <div className="space-y-1 max-h-28 overflow-y-auto scrollbar-none">
                  {selCorridors.slice(0,8).map(c=>{
                    const other = c.from_code===selected ? c.to_name : c.from_name;
                    return (
                      <div key={c.corridor_id} className="flex items-center justify-between text-[10px] px-2 py-1 rounded-lg border border-slate-800"
                           style={{background:'rgba(255,255,255,0.02)'}}>
                        <span className="text-slate-300 truncate flex-1 mr-1">→ {other}</span>
                        <span className="font-mono font-bold flex-shrink-0" style={{color:UC[c.urgency_level]}}>
                          {c.task_count>0?`${c.task_count}T`:'✓'}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
