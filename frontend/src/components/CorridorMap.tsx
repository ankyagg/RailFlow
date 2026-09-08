import React, { useEffect, useState, useRef } from 'react';
import 'leaflet/dist/leaflet.css';
import type { CorridorSegment, Station, UrgencyLevel } from '../types';
import { getCorridors, getCorridorStations, getCorridorTrackGeoJSON, getRailRadarStatus } from '../api/client';
import { MapPin, Layers, AlertTriangle, Wrench, Activity, Radio, Zap, Wifi, WifiOff } from 'lucide-react';

// ── Urgency palette ────────────────────────────────────────────────────────
const URGENCY_COLOR: Record<UrgencyLevel, string> = {
  CRITICAL: '#ef4444',
  HIGH:     '#f97316',
  MEDIUM:   '#eab308',
  LOW:      '#22c55e',
};
const URGENCY_WEIGHT_PX: Record<UrgencyLevel, number> = {
  CRITICAL: 5, HIGH: 3.5, MEDIUM: 2.5, LOW: 2,
};
const URGENCY_OPACITY: Record<UrgencyLevel, number> = {
  CRITICAL: 1, HIGH: 0.9, MEDIUM: 0.8, LOW: 0.7,
};

// ── Key trains whose real track geometry covers Maharashtra corridors ───────
// These are fetched from RailRadar to draw actual rail line geometry.
// Each entry: [trainNumber, corridorIds it covers, description]
const TRACK_TRAINS: Array<{ no: string; corridors: string[]; label: string }> = [
  { no: '95401',  corridors: ['COR-KYN-KSRA'], label: 'Kasara Local (KYN–KSRA)' },
  { no: '12071',  corridors: ['COR-KYN-KSRA', 'COR-CSTM-TNA'], label: 'CSMT–Hingoli Shatabdi' },
  { no: '12137',  corridors: ['COR-KYN-KSRA', 'COR-CSTM-TNA'], label: 'Punjab Mail' },
  { no: '99001',  corridors: ['COR-CSTM-TNA', 'COR-KYN-KJT'], label: 'Thane–Panvel Local' },
  { no: '12951',  corridors: ['COR-BRC-ADI', 'COR-NDLS-AGC'], label: 'Mumbai–Delhi Rajdhani' },
  { no: '12123',  corridors: ['COR-KYN-KJT', 'COR-CSMT-KJT'], label: 'Deccan Queen' },
  { no: '11057',  corridors: ['COR-KYN-KSRA'], label: 'Amritsar Express' },
  { no: '18030',  corridors: ['COR-PNVL-ROHA', 'COR-SWV-MAO'], label: 'Shalimar Express' },
  { no: '11015',  corridors: ['COR-CSTM-TNA', 'COR-PUNE-MRJ'], label: 'Karnad Express' },
  { no: '12009',  corridors: ['COR-BRC-ADI'], label: 'Ahmedabad Shatabdi' },
];

const MH_CENTER: [number, number] = [19.0, 75.5];
const MH_ZOOM = 7;

// ── Small reusable atoms ───────────────────────────────────────────────────

function LegendRow({ color, label }: { color: string; label: string }) {
  return (
    <div className="flex items-center gap-1.5">
      <div className="w-5 h-1.5 rounded-full flex-shrink-0" style={{ background: color }} />
      <span className="text-[9px] text-slate-400 font-mono">{label}</span>
    </div>
  );
}

function Pill({
  icon, label, value, color,
}: { icon: React.ReactNode; label: string; value: string | number; color: string }) {
  return (
    <div className={`flex items-center gap-1.5 px-2 py-1 rounded-lg border text-[11px] ${color}`}>
      {icon}
      <span className="font-mono font-bold">{value}</span>
      <span className="text-slate-500">{label}</span>
    </div>
  );
}

// ── Component ──────────────────────────────────────────────────────────────

interface CorridorMapProps {
  height?: string;
  onCorridorSelect?: (corridor: CorridorSegment) => void;
}

export default function CorridorMap({ height = '480px', onCorridorSelect }: CorridorMapProps) {
  const containerRef      = useRef<HTMLDivElement>(null);
  const mapRef            = useRef<any>(null);
  const trackLayerRef     = useRef<any>(null);   // Leaflet LayerGroup for real track lines
  const corridorLayerRef  = useRef<any>(null);   // straight-line fallback / urgency overlay
  const stationLayerRef   = useRef<any>(null);

  const [corridors,  setCorridors]  = useState<CorridorSegment[]>([]);
  const [stations,   setStations]   = useState<Station[]>([]);
  const [loading,    setLoading]    = useState(true);
  const [tracksLoaded, setTracksLoaded] = useState(false);
  const [trackCount, setTrackCount] = useState(0);
  const [apiOnline,  setApiOnline]  = useState<boolean | null>(null);
  const [selected,   setSelected]   = useState<CorridorSegment | null>(null);
  const [showStations, setShowStations] = useState(true);
  const [urgencyFilter, setUrgencyFilter] = useState<UrgencyLevel | 'ALL'>('ALL');
  const [mapReady,   setMapReady]   = useState(false);

  // ── Load corridor + station data ─────────────────────────────────────────
  useEffect(() => {
    Promise.all([
      getCorridors().catch(() => ({ corridors: [] })),
      getCorridorStations().catch(() => ({ stations: [] })),
      getRailRadarStatus().catch(() => ({ api_reachable: false })),
    ]).then(([corData, stData, rrStatus]) => {
      setCorridors((corData.corridors as unknown as CorridorSegment[]) || []);
      setStations(stData.stations || []);
      setApiOnline(rrStatus.api_reachable === true);
      setLoading(false);
    });
  }, []);

  // ── Init Leaflet map ──────────────────────────────────────────────────────
  useEffect(() => {
    if (loading || !containerRef.current || mapRef.current) return;

    import('leaflet').then((L) => {
      delete (L.Icon.Default.prototype as any)._getIconUrl;
      L.Icon.Default.mergeOptions({
        iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
        iconUrl:       'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
        shadowUrl:     'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
      });

      const map = L.map(containerRef.current!, {
        center: MH_CENTER,
        zoom: MH_ZOOM,
        zoomControl: false,
        attributionControl: false,
      });

      // Dark CartoDB tile layer
      L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        maxZoom: 19,
        subdomains: 'abcd',
      }).addTo(map);

      L.control.attribution({ prefix: '© OpenStreetMap © CARTO © RailRadar' }).addTo(map);
      L.control.zoom({ position: 'topright' }).addTo(map);

      // Layer groups
      trackLayerRef.current    = L.layerGroup().addTo(map);
      corridorLayerRef.current = L.layerGroup().addTo(map);
      stationLayerRef.current  = L.layerGroup().addTo(map);

      mapRef.current = map;
      setMapReady(true);
    });

    return () => {
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        setMapReady(false);
      }
    };
  }, [loading]);

  // ── Draw real RailRadar track lines ───────────────────────────────────────
  useEffect(() => {
    if (!mapReady || !apiOnline || corridors.length === 0) return;

    import('leaflet').then(async (L) => {
      const trackLayer = trackLayerRef.current;
      if (!trackLayer) return;
      trackLayer.clearLayers();

      let successCount = 0;

      // For each representative train, fetch its track GeoJSON
      for (const spec of TRACK_TRAINS) {
        try {
          const result = await getCorridorTrackGeoJSON(spec.no);
          const coords: [number, number][] = result?.geojson?.geometry?.coordinates ?? [];
          if (coords.length < 2) continue;

          // Convert [lng, lat] → [lat, lng] for Leaflet
          const latlngs: [number, number][] = coords.map(
            (c: number[]) => [c[1], c[0]] as [number, number]
          );

          // Find max urgency among corridors this train covers
          const relatedUrgencies = corridors
            .filter(c => spec.corridors.includes(c.corridor_id))
            .map(c => c.urgency_level);

          const urgencyOrder: UrgencyLevel[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];
          const bestUrgency: UrgencyLevel = relatedUrgencies.reduce<UrgencyLevel>(
            (best, u) => urgencyOrder.indexOf(u) < urgencyOrder.indexOf(best) ? u : best,
            'LOW'
          );

          const color   = URGENCY_COLOR[bestUrgency];
          const weight  = URGENCY_WEIGHT_PX[bestUrgency];
          const opacity = URGENCY_OPACITY[bestUrgency];

          // Glow outline
          L.polyline(latlngs, {
            color: color,
            weight: weight + 5,
            opacity: 0.15,
            interactive: false,
          }).addTo(trackLayer);

          // Main track line
          const line = L.polyline(latlngs, {
            color,
            weight,
            opacity,
            className: 'corridor-line',
          }).addTo(trackLayer);

          line.bindTooltip(
            `<span style="font-family:monospace;font-size:11px;color:#e2e8f0">
              <strong>${spec.no}</strong> — ${spec.label}
              <br/><span style="color:${color}">● ${bestUrgency} corridor</span>
            </span>`,
            { direction: 'top', offset: [0, -4], className: 'railflow-tooltip' }
          );

          // Click → select related corridor
          line.on('click', () => {
            const related = corridors.find(c => spec.corridors.includes(c.corridor_id));
            if (related) {
              setSelected(related);
              onCorridorSelect?.(related);
            }
          });

          line.on('mouseover', () => line.setStyle({ weight: weight + 2, opacity: 1 }));
          line.on('mouseout',  () => line.setStyle({ weight, opacity }));

          successCount++;
        } catch {
          // Silently skip failed track fetches — fallback lines will cover
        }
      }

      setTrackCount(successCount);
      setTracksLoaded(successCount > 0);
    });
  }, [mapReady, apiOnline, corridors]);

  // ── Draw straight-line corridor overlays (fallback + urgency dots) ────────
  useEffect(() => {
    if (!mapReady) return;

    import('leaflet').then((L) => {
      const corridorLayer = corridorLayerRef.current;
      if (!corridorLayer) return;
      corridorLayer.clearLayers();

      const filtered = corridors.filter(c =>
        c.from_lat && c.from_lng && c.to_lat && c.to_lng &&
        (urgencyFilter === 'ALL' || c.urgency_level === urgencyFilter)
      );

      filtered.forEach(corridor => {
        const color  = URGENCY_COLOR[corridor.urgency_level];
        const weight = URGENCY_WEIGHT_PX[corridor.urgency_level];

        // Only show straight lines if real track wasn't loaded for this corridor
        if (!tracksLoaded) {
          const line = L.polyline(
            [[corridor.from_lat!, corridor.from_lng!], [corridor.to_lat!, corridor.to_lng!]],
            { color, weight, opacity: 0.75, dashArray: '6 4' }
          ).addTo(corridorLayer);

          line.bindPopup(buildPopupHTML(corridor, color));
          line.on('click', () => { setSelected(corridor); onCorridorSelect?.(corridor); });
        }

        // Endpoint dots (always shown for urgency context)
        [[corridor.from_lat!, corridor.from_lng!], [corridor.to_lat!, corridor.to_lng!]].forEach(([lat, lng]) => {
          if (corridor.urgency_level === 'CRITICAL' || corridor.urgency_level === 'HIGH') {
            L.circleMarker([lat, lng], {
              radius: corridor.urgency_level === 'CRITICAL' ? 6 : 4,
              fillColor: color,
              color: '#0a0f1c',
              weight: 1.5,
              opacity: 1,
              fillOpacity: 0.9,
            }).addTo(corridorLayer);
          }
        });
      });
    });
  }, [mapReady, corridors, urgencyFilter, tracksLoaded]);

  // ── Draw station markers ──────────────────────────────────────────────────
  useEffect(() => {
    if (!mapReady) return;

    import('leaflet').then((L) => {
      const stationLayer = stationLayerRef.current;
      if (!stationLayer) return;
      stationLayer.clearLayers();
      if (!showStations) return;

      stations.forEach(stn => {
        const relatedCorridors = corridors.filter(
          c => c.from_code === stn.code || c.to_code === stn.code
        );
        const urgencyOrder: UrgencyLevel[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];
        const topUrgency: UrgencyLevel = relatedCorridors.reduce<UrgencyLevel>(
          (best, c) => urgencyOrder.indexOf(c.urgency_level) < urgencyOrder.indexOf(best) ? c.urgency_level : best,
          'LOW'
        );
        const totalTasks = relatedCorridors.reduce((s, c) => s + c.task_count, 0);
        const color = URGENCY_COLOR[topUrgency];
        const radius = totalTasks > 3 ? 7 : totalTasks > 1 ? 5 : 4;

        const marker = L.circleMarker([stn.lat, stn.lng], {
          radius,
          fillColor: color,
          color: '#0a0f1c',
          weight: 1.5,
          opacity: 1,
          fillOpacity: 0.95,
        }).addTo(stationLayer);

        marker.bindTooltip(
          `<span style="font-family:monospace;font-size:11px;color:#e2e8f0">
            <strong>${stn.code}</strong> — ${stn.name}
            ${totalTasks > 0 ? `<br/><span style="color:${color}">● ${totalTasks} open task${totalTasks > 1 ? 's' : ''}</span>` : ''}
          </span>`,
          { direction: 'top', offset: [0, -5], className: 'railflow-tooltip' }
        );
      });
    });
  }, [mapReady, stations, corridors, showStations]);

  // ── Stats ──────────────────────────────────────────────────────────────────
  const criticalCount = corridors.filter(c => c.urgency_level === 'CRITICAL').length;
  const highCount     = corridors.filter(c => c.urgency_level === 'HIGH').length;
  const totalTasks    = corridors.reduce((s, c) => s + c.task_count, 0);

  return (
    <div className="flex flex-col gap-3">
      {/* ── Stats + controls bar ── */}
      <div className="flex flex-wrap items-center gap-2">
        <Pill icon={<Activity className="w-3 h-3" />}     label="corridors"    value={corridors.length}  color="bg-slate-900/80 border-slate-700/60 text-cyan-400" />
        <Pill icon={<AlertTriangle className="w-3 h-3" />} label="critical"     value={criticalCount}     color="bg-red-950/40 border-red-500/30 text-red-400" />
        <Pill icon={<AlertTriangle className="w-3 h-3" />} label="high"         value={highCount}          color="bg-orange-950/40 border-orange-500/30 text-orange-400" />
        <Pill icon={<Wrench className="w-3 h-3" />}        label="open tasks"   value={totalTasks}         color="bg-purple-950/40 border-purple-500/30 text-purple-400" />
        <Pill icon={<MapPin className="w-3 h-3" />}        label="stations"     value={stations.length}    color="bg-emerald-950/40 border-emerald-500/30 text-emerald-400" />

        {/* RailRadar source badge */}
        <div className={`flex items-center gap-1.5 px-2 py-1 rounded-lg border text-[10px] font-mono ${
          apiOnline === true
            ? 'bg-emerald-950/40 border-emerald-500/30 text-emerald-400'
            : apiOnline === false
              ? 'bg-slate-900/60 border-slate-700 text-slate-500'
              : 'bg-slate-900/60 border-slate-700 text-slate-600'
        }`}>
          {apiOnline === true ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
          {apiOnline === true
            ? `RailRadar · ${trackCount} tracks loaded`
            : apiOnline === false
              ? 'RailRadar offline · CSV fallback'
              : 'Checking RailRadar…'}
        </div>

        <div className="flex-1" />

        {/* Controls */}
        <div className="flex items-center gap-1.5">
          <div className="flex items-center gap-1.5 bg-slate-900/80 border border-slate-700/60 rounded-lg px-2 py-1">
            <Layers className="w-3 h-3 text-slate-400 flex-shrink-0" />
            <select
              value={urgencyFilter}
              onChange={e => setUrgencyFilter(e.target.value as any)}
              className="bg-transparent text-xs text-slate-200 outline-none cursor-pointer"
            >
              <option value="ALL"      className="bg-slate-900">All Urgency</option>
              <option value="CRITICAL" className="bg-slate-900">Critical</option>
              <option value="HIGH"     className="bg-slate-900">High</option>
              <option value="MEDIUM"   className="bg-slate-900">Medium</option>
              <option value="LOW"      className="bg-slate-900">Low</option>
            </select>
          </div>
          <button
            onClick={() => setShowStations(v => !v)}
            className={`flex items-center gap-1 px-2 py-1 rounded-lg border text-xs font-medium transition-all cursor-pointer ${
              showStations
                ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300'
                : 'bg-slate-900/80 border-slate-700/60 text-slate-400'
            }`}
          >
            <MapPin className="w-3 h-3" />
            Stations
          </button>
        </div>
      </div>

      {/* ── Map ── */}
      <div
        className="relative rounded-2xl overflow-hidden border border-slate-700/50"
        style={{ height }}
      >
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-950/80 z-[1000]">
            <div className="flex flex-col items-center gap-3">
              <div className="w-8 h-8 border-2 border-cyan-400/30 border-t-cyan-400 rounded-full animate-spin" />
              <span className="text-xs text-slate-400 font-mono">Loading Maharashtra network…</span>
            </div>
          </div>
        )}

        <div ref={containerRef} className="w-full h-full" />

        {/* Legend overlay */}
        <div className="absolute bottom-3 left-3 z-[1000] glass-panel rounded-xl p-3 space-y-1.5 pointer-events-none">
          <div className="text-[9px] font-mono text-slate-500 uppercase tracking-widest mb-1.5">
            Maintenance Urgency
          </div>
          <LegendRow color={URGENCY_COLOR.CRITICAL} label="CRITICAL — immediate" />
          <LegendRow color={URGENCY_COLOR.HIGH}     label="HIGH — this week" />
          <LegendRow color={URGENCY_COLOR.MEDIUM}   label="MEDIUM — scheduled" />
          <LegendRow color={URGENCY_COLOR.LOW}      label="LOW — routine" />
          <div className="border-t border-slate-700/50 mt-2 pt-2 space-y-0.5">
            {apiOnline
              ? <div className="text-[9px] font-mono text-emerald-500">━ Real track geometry (RailRadar)</div>
              : <div className="text-[9px] font-mono text-slate-500">╌ Straight-line estimate (fallback)</div>
            }
            <div className="text-[9px] font-mono text-slate-500">● Station marker (size = task count)</div>
          </div>
        </div>

        {/* Selected corridor info panel */}
        {selected && (
          <div className="absolute top-3 left-3 z-[1000] glass-panel rounded-xl p-3 w-52">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[9px] font-mono text-slate-500 uppercase tracking-widest">Selected Corridor</span>
              <button onClick={() => setSelected(null)} className="text-slate-500 hover:text-white text-xs cursor-pointer">✕</button>
            </div>
            <div className="text-xs font-bold text-white mb-0.5 truncate">{selected.from_name}</div>
            <div className="text-[10px] text-slate-400 mb-2 truncate">→ {selected.to_name}</div>
            <div className="grid grid-cols-2 gap-1.5 text-[10px]">
              {[
                ['Length',    `${selected.length_km ?? '—'} km`],
                ['Trains/day', selected.total_trains],
                ['Tracks',    selected.number_of_tracks ?? 1],
                ['Open tasks', selected.task_count],
                ['Urgency',    selected.urgency_level],
                ['Zone',       selected.zone || '—'],
              ].map(([k, v]) => (
                <div key={String(k)} className="bg-slate-900/60 rounded px-2 py-1 border border-slate-800">
                  <div className="text-slate-500 text-[8px] uppercase">{k}</div>
                  <div
                    className="font-mono font-bold"
                    style={{ color: k === 'Urgency' ? URGENCY_COLOR[v as UrgencyLevel] : k === 'Tracks' && Number(v) > 1 ? '#22d3ee' : undefined }}
                  >
                    {String(v)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Popup HTML builder ─────────────────────────────────────────────────────
function buildPopupHTML(corridor: CorridorSegment, color: string): string {
  const tracks = corridor.number_of_tracks ?? 1;
  const tracksLabel = tracks === 1 ? 'Single' : tracks === 2 ? 'Double' : `${tracks}-track`;
  return `
    <div style="font-family:monospace;min-width:210px;background:#0d1424;color:#e2e8f0;border-radius:8px;padding:12px;border:1px solid rgba(255,255,255,0.1)">
      <div style="font-size:10px;color:#64748b;margin-bottom:4px;text-transform:uppercase;letter-spacing:0.08em">Corridor</div>
      <div style="font-weight:700;font-size:12px;margin-bottom:8px">${corridor.from_name} → ${corridor.to_name}</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:11px">
        <div><span style="color:#475569">Length: </span><span>${corridor.length_km ?? '—'} km</span></div>
        <div><span style="color:#475569">Trains: </span><span>${corridor.total_trains}/day</span></div>
        <div><span style="color:#475569">Tracks: </span><span style="color:${tracks > 1 ? '#22d3ee' : '#94a3b8'};font-weight:700">${tracksLabel}</span></div>
        <div><span style="color:#475569">Tasks: </span><span style="color:${color};font-weight:700">${corridor.task_count}</span></div>
        <div><span style="color:#475569">Critical: </span><span style="color:#ef4444;font-weight:700">${corridor.critical_task_count}</span></div>
        <div><span style="color:#475569">Zone: </span><span>${corridor.zone || '—'}</span></div>
      </div>
      <div style="margin-top:8px;padding:3px 8px;border-radius:4px;background:${color}22;color:${color};font-weight:700;font-size:10px;display:inline-block">● ${corridor.urgency_level}</div>
    </div>`;
}
