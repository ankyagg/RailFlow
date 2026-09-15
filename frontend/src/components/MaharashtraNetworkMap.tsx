/** Interactive GraphML-backed Maharashtra map with imagery and railway context. */
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { CircleMarker, MapContainer, TileLayer, useMap } from 'react-leaflet';
import { Layers, RefreshCw, X } from 'lucide-react';
import 'leaflet/dist/leaflet.css';
import { getRailwayNetwork } from '../api/client';
import type { UrgencyLevel } from '../types';

type NetworkNode = {
  id: string;
  name: string;
  code: string;
  latitude: number;
  longitude: number;
  osm_id?: string | null;
  task_count: number;
  critical_task_count: number;
  urgency_level: UrgencyLevel;
};
type NetworkEdge = { id: string; source: string; target: string };
type Network = {
  available: boolean;
  source: string;
  node_count: number;
  edge_count: number;
  openrailwaymap_url?: string;
  nodes: NetworkNode[];
  edges: NetworkEdge[];
};

const COLORS: Record<UrgencyLevel, string> = {
  CRITICAL: '#fb4b59',
  HIGH:     '#fb8b24',
  MEDIUM:   '#f5c542',
  LOW:      '#20c5dd',
};

function FitNetwork({ nodes }: { nodes: NetworkNode[] }) {
  const map = useMap();
  useEffect(() => {
    if (nodes.length)
      map.fitBounds(
        nodes.map((n) => [n.latitude, n.longitude]),
        { padding: [28, 28] }
      );
  }, [map, nodes]);
  return null;
}

interface Props {
  height?: string;
  onNodeSelect?: (code: string) => void;
}

export default function MaharashtraNetworkMap({ height = '520px', onNodeSelect }: Props) {
  const [network, setNetwork] = useState<Network | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showRailways, setShowRailways] = useState(true);
  const initialLoad = useRef(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setNetwork(await getRailwayNetwork());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Network topology is unavailable.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!initialLoad.current) {
      initialLoad.current = true;
      void load();
    }
  }, []);

  const byId = useMemo(
    () => new Map(network?.nodes.map((n) => [n.id, n]) ?? []),
    [network]
  );
  const selected = selectedId ? byId.get(selectedId) : undefined;

  // Stats for the corner overlay
  const critical = network?.nodes.filter((n) => n.urgency_level === 'CRITICAL').length ?? 0;
  const taskNodes = network?.nodes.filter((n) => n.task_count > 0).length ?? 0;

  // Single root div with exact pixel height — no flex wrapper, no extra gap
  return (
    <div className="relative rounded-2xl border border-slate-800" style={{ height }}>

      {/* Top-left: network stats overlay */}
      <div className="absolute left-3 top-3 z-[1000] rounded-xl border border-slate-700/80 bg-slate-950/90 px-3.5 py-2.5 text-xs font-mono text-slate-300 shadow-lg leading-relaxed">
        <div className="text-slate-400 font-semibold mb-1 tracking-wide">Maharashtra Railway Network</div>
        <div className="flex items-center gap-2">
          <span className="text-cyan-300 font-bold">{network?.node_count ?? '—'} stations</span>
          <span className="text-slate-600">/</span>
          <span className="text-rose-400 font-bold">{critical} critical</span>
          <span className="text-slate-600">/</span>
          <span className="text-amber-300">{taskNodes} task-affected</span>
        </div>
      </div>

      {/* Top-right: dedicated container toolbar for controls (Fixes Issue 15) */}
      <div className="absolute right-3 top-3 z-[1000] flex items-center gap-1.5 p-1 rounded-xl border border-slate-700/80 bg-slate-950/90 shadow-lg">
        <button
          onClick={() => setShowRailways((v) => !v)}
          className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-mono text-cyan-200 hover:text-white hover:bg-slate-800/80 transition-all"
        >
          <Layers className="w-3.5 h-3.5" />
          {showRailways ? 'Hide Rail' : 'Show Rail'}
        </button>
        <div className="w-px h-4 bg-slate-800" />
        <button
          onClick={() => void load()}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-mono text-slate-300 hover:text-white hover:bg-slate-800/80 transition-all disabled:opacity-40"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {loading && (
        <div className="absolute inset-0 z-[1100] grid place-items-center bg-slate-950/65 text-xs font-mono text-cyan-300">
          Loading network topology&hellip;
        </div>
      )}
      {error && (
        <div className="absolute inset-0 z-[1100] grid place-items-center p-6 text-center text-xs text-rose-300">
          {error}
        </div>
      )}

      <MapContainer
        center={[19.4, 75.7]}
        zoom={7}
        scrollWheelZoom
        className="h-full w-full rounded-2xl"
        aria-label="Interactive Maharashtra railway network map"
      >
        {/* Base: Esri satellite imagery */}
        <TileLayer
          attribution='&copy; <a href="https://www.esri.com/">Esri</a> World Imagery'
          url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        />

        {/* Overlay: OpenRailwayMap */}
        {showRailways && (
          <TileLayer
            attribution='Railway overlay: <a href="https://www.openrailwaymap.org/">OpenRailwayMap</a>, map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
            url="https://{s}.tiles.openrailwaymap.org/standard/{z}/{x}/{y}.png"
            opacity={0.85}
          />
        )}

        {/* Auto-fit bounds when data loads */}
        {network?.nodes.length ? <FitNetwork nodes={network.nodes} /> : null}

        {/* Station nodes — no polyline connectors */}
        {network?.nodes.map((node) => {
          const isSelected = node.id === selectedId;
          const active = node.task_count > 0;
          return (
            <CircleMarker
              key={node.id}
              center={[node.latitude, node.longitude]}
              radius={isSelected ? 9 : active ? 6 : 4}
              pathOptions={{
                color: '#07111d',
                weight: 1.5,
                fillColor: COLORS[node.urgency_level],
                fillOpacity: isSelected ? 1 : active ? 0.95 : 0.75,
              }}
              eventHandlers={{
                click: () => {
                  setSelectedId(node.id);
                  if (node.code) onNodeSelect?.(node.code);
                },
              }}
            />
          );
        })}
      </MapContainer>

      {/* Urgency legend */}
      <div className="absolute bottom-3 left-3 z-[1000] rounded-xl border border-slate-700/80 bg-slate-950/90 p-3 text-xs font-mono text-slate-300 shadow-lg">
        <div className="mb-1.5 text-slate-400 font-semibold tracking-wide">Task Urgency</div>
        <div className="space-y-1">
          {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as UrgencyLevel[]).map((level) => (
            <div className="flex items-center gap-2" key={level}>
              <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[level] }} />
              <span className="text-slate-200">{level}</span>
            </div>
          ))}
        </div>
        <div className="mt-2.5 max-w-48 border-t border-slate-700/80 pt-1.5 text-[11px] text-slate-400">
          Satellite: Esri. Rail: OpenRailwayMap / OSM.
        </div>
      </div>

      {/* Selected station detail panel */}
      {selected && (
        <div className="absolute bottom-3 right-3 z-[1000] w-60 rounded-xl border border-slate-700 bg-slate-950/95 p-3.5 text-xs shadow-2xl">
          <button
            onClick={() => setSelectedId(null)}
            className="absolute right-2 top-2 text-slate-400 hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
          <p className="pr-5 font-bold text-white text-sm">{selected.name}</p>
          <p className="mt-0.5 font-mono text-xs text-cyan-300">
            {selected.code || selected.id}
          </p>
          <p className="mt-2 text-slate-300">
            {selected.task_count} open task{selected.task_count === 1 ? '' : 's'} &middot;{' '}
            <span className="text-rose-300 font-semibold">{selected.critical_task_count} critical/high</span>
          </p>
          <p className="mt-1 text-xs text-slate-400">
            OSM ID: {selected.osm_id || 'not recorded'}
          </p>
        </div>
      )}
    </div>
  );
}
