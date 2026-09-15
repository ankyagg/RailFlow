/** Interactive GraphML-backed Maharashtra map with imagery and railway context. */
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { CircleMarker, MapContainer, Polyline, TileLayer, useMap } from 'react-leaflet';
import { ExternalLink, Layers, RefreshCw, X } from 'lucide-react';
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
  HIGH: '#fb8b24',
  MEDIUM: '#f5c542',
  LOW: '#20c5dd',
};

function FitNetwork({ nodes }: { nodes: NetworkNode[] }) {
  const map = useMap();
  useEffect(() => {
    if (nodes.length)
      map.fitBounds(
        nodes.map((node) => [node.latitude, node.longitude]),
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
    () => new Map(network?.nodes.map((node) => [node.id, node]) ?? []),
    [network]
  );
  const selected = selectedId ? byId.get(selectedId) : undefined;

  const renderedEdges = useMemo(
    () =>
      (network?.edges ?? []).flatMap((edge) => {
        const source = byId.get(edge.source);
        const target = byId.get(edge.target);
        return source && target
          ? [
              {
                edge,
                positions: [
                  [source.latitude, source.longitude],
                  [target.latitude, target.longitude],
                ] as [number, number][],
              },
            ]
          : [];
      }),
    [network, byId]
  );

  const critical = network?.nodes.filter((node) => node.urgency_level === 'CRITICAL').length ?? 0;
  const taskNodes = network?.nodes.filter((node) => node.task_count > 0).length ?? 0;

  return (
    <div className="h-full flex flex-col gap-2">
      {/* Stats bar */}
      <div className="flex flex-wrap items-center gap-2 px-1 text-[10px] font-mono">
        <span className="text-cyan-300">{network?.node_count ?? '\u2014'} stations</span>
        <span className="text-slate-600">/</span>
        <span className="text-cyan-300">{network?.edge_count ?? '\u2014'} links</span>
        <span className="text-slate-600">/</span>
        <span className="text-rose-400">{critical} critical</span>
        <span className="text-slate-600">/</span>
        <span className="text-amber-300">{taskNodes} task-affected</span>
        <span className="flex-1" />
        {network?.openrailwaymap_url && (
          <a
            href={network.openrailwaymap_url}
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-1 text-cyan-300 hover:text-cyan-100"
          >
            <ExternalLink className="w-3 h-3" />
            OpenRailwayMap
          </a>
        )}
        <button
          onClick={() => void load()}
          disabled={loading}
          className="flex items-center gap-1 text-slate-400 hover:text-white disabled:opacity-40"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Map container — no overflow-hidden: that kills Leaflet pointer events */}
      <div
        className="relative rounded-2xl border border-slate-800"
        style={{ height }}
      >
        {/* Corner label */}
        <div className="absolute left-3 top-3 z-[1000] rounded-lg border border-slate-700/80 bg-slate-950/90 px-3 py-2 text-[9px] uppercase tracking-[0.14em] text-slate-300 font-mono shadow-lg">
          Maharashtra &middot; GraphML topology over satellite imagery
        </div>

        {/* Toggle rail overlay button */}
        <button
          onClick={() => setShowRailways((v) => !v)}
          className="absolute right-3 top-3 z-[1000] flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-950/90 px-3 py-2 text-[10px] font-mono text-cyan-200 hover:text-white shadow-lg"
        >
          <Layers className="w-3 h-3" />
          {showRailways ? 'Hide' : 'Show'} rail layer
        </button>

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
          className="h-full w-full"
          aria-label="Interactive Maharashtra railway network map"
        >
          {/* Base: Esri satellite imagery */}
          <TileLayer
            attribution='&copy; <a href="https://www.esri.com/">Esri</a> World Imagery'
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
          />

          {/* Overlay: OpenRailwayMap (OSM-based railway lines) */}
          {showRailways && (
            <TileLayer
              attribution='Railway overlay: <a href="https://www.openrailwaymap.org/">OpenRailwayMap</a>, map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
              url="https://{s}.tiles.openrailwaymap.org/standard/{z}/{x}/{y}.png"
              opacity={0.85}
            />
          )}

          {/* Auto-fit bounds when data loads */}
          {network?.nodes.length ? <FitNetwork nodes={network.nodes} /> : null}

          {/* Corridor edges as polylines */}
          {renderedEdges.map(({ edge, positions }) => (
            <Polyline
              key={edge.id}
              positions={positions}
              pathOptions={{
                color: '#22d3ee',
                weight:
                  selectedId && (edge.source === selectedId || edge.target === selectedId) ? 4 : 2,
                opacity:
                  selectedId && edge.source !== selectedId && edge.target !== selectedId
                    ? 0.25
                    : 0.72,
              }}
            />
          ))}

          {/* Station nodes as circle markers */}
          {network?.nodes.map((node) => {
            const isSelected = node.id === selectedId;
            const active = node.task_count > 0;
            return (
              <CircleMarker
                key={node.id}
                center={[node.latitude, node.longitude]}
                radius={isSelected ? 8 : active ? 5 : 3}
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
        <div className="absolute bottom-3 left-3 z-[1000] rounded-xl border border-slate-700/80 bg-slate-950/90 p-2.5 text-[9px] font-mono text-slate-300 shadow-lg">
          <div className="mb-1 text-slate-500">TASK URGENCY</div>
          {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as UrgencyLevel[]).map((level) => (
            <div className="flex items-center gap-2" key={level}>
              <span className="h-2 w-2 rounded-full" style={{ background: COLORS[level] }} />
              {level}
            </div>
          ))}
          <div className="mt-2 max-w-48 border-t border-slate-700 pt-1 text-slate-500">
            Satellite: Esri. Rail overlay: OpenRailwayMap / OSM. Reference only.
          </div>
        </div>

        {/* Selected station detail panel */}
        {selected && (
          <div className="absolute bottom-3 right-3 z-[1000] w-56 rounded-xl border border-slate-700 bg-slate-950/95 p-3 text-xs shadow-2xl">
            <button
              onClick={() => setSelectedId(null)}
              className="absolute right-2 top-2 text-slate-500 hover:text-white"
            >
              <X className="w-3.5 h-3.5" />
            </button>
            <p className="pr-5 font-bold text-white">{selected.name}</p>
            <p className="mt-0.5 font-mono text-[10px] text-cyan-300">
              {selected.code || selected.id}
            </p>
            <p className="mt-2 text-slate-400">
              {selected.task_count} open task{selected.task_count === 1 ? '' : 's'} &middot;{' '}
              {selected.critical_task_count} critical/high
            </p>
            <p className="mt-1 text-[10px] text-slate-600">
              OSM ID: {selected.osm_id || 'not recorded'}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
