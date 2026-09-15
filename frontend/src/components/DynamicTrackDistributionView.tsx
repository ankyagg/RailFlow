/**
 * DynamicTrackDistributionView — SVG Track Topology & Divergence Visualizer
 *
 * Renders the IR Track Topology Graph (nodes, edges, crossovers, station loops)
 * and dynamically shows train path assignments (Normal / TSLW Diverted / Loop Stabled).
 * Connects to GET /api/traffic/corridors/{id}/track-distribution
 *             POST /api/traffic/simulate-delay
 */

import React, { useEffect, useState, useCallback } from 'react';
import {
  Zap, Train, AlertTriangle, Activity, RefreshCw,
  GitBranch, Loader2, Shield, Info,
} from 'lucide-react';
import { getCorridorTrackDistribution, getTasks, simulateTrainDelay } from '../api/client';
import type { PlannedBlock } from '../types';

// ── Types ────────────────────────────────────────────────────────────────────

interface TrackNode {
  node_id: string;
  label: string;
  node_type: string; // STATION | SWITCH | LOOP_ENTRY | BLOCK_BOUNDARY
  station_code: string | null;
  km_mark: number;
  x_rel: number; // 0..1
  y_rel: number; // 0..1
}

interface TrackEdge {
  edge_id: string;
  from_node: string;
  to_node: string;
  track_type: string; // RUNNING_MAIN | CROSSOVER_TURNOUT | STATION_LOOP | SIDING
  direction: string;
  track_name: string;
  length_km: number;
  max_speed_kmh: number;
  turnout_speed_kmh: number;
  is_blocked: boolean;
  traversal_time_minutes: number;
}

interface TrainAssignment {
  train_id: string;
  train_number: string;
  train_name: string;
  direction: string;
  priority_class: string;
  scheduled_entry: string;
  scheduled_exit: string;
  scheduled_track: string;
  actual_track: string;
  action: string; // NORMAL | DIVERTED_TSLW | DIVERTED_NETWORK | HOLD_FOR_BLOCK
  delay_minutes: number;
  simulated_delay: number;
  location: string;
  status_description: string;
  path_edges: string[];
  overlaps_block: boolean;
  decision_reasons?: string[];
  rejected_alternatives?: string[];
}

interface ActiveBlock {
  start_time: string;
  end_time: string;
  duration_minutes: number;
  blocked_track: string;
  blocked_edge_id: string;
  from_station?: string;
  to_station?: string;
}

interface TrackDistributionData {
  corridor_id: string;
  corridor_name: string;
  from_station: string;
  to_station: string;
  number_of_tracks: number;
  is_single_track: boolean;
  length_km: number;
  planning_date: string;
  data_mode?: string;
  network_context?: {
    network_matched: boolean;
    source: string;
    openrailwaymap_url?: string;
    has_physical_bypass?: boolean;
    bypass_station_names?: string[];
    route_station_names?: string[];
    route_nodes?: Array<{ station_id: string; station_name: string; latitude: number; longitude: number }>;
    selected_block?: { from_station: string; to_station: string; has_physical_bypass?: boolean; bypass_station_names?: string[]; bypass_nodes?: Array<{ station_id: string; station_name: string; latitude: number; longitude: number }> };
  };
  recommendations?: Array<{
    train_number: string;
    action: string;
    recommended: boolean;
    expected_delay_minutes: number;
    reasons: string[];
    rejected_alternatives: string[];
    fallback: string;
  }>;
  active_block: ActiveBlock;
  topology: {
    nodes: TrackNode[];
    edges: TrackEdge[];
    is_single_track: boolean;
    number_of_tracks: number;
  };
  train_assignments: TrainAssignment[];
  metrics: {
    total_trains: number;
    diverted_tslw_count: number;
    regulated_loop_count: number;
    avg_delay_minutes: number;
    throughput_efficiency_pct: number;
  };
}

interface MaintenanceRequestSummary {
  task_id: string;
  department: string;
  estimated_work_minutes: number;
  location_description?: string;
  km_chainage?: string;
}

// ── Colour helpers ───────────────────────────────────────────────────────────

const ACTION_COLOURS: Record<string, { bg: string; text: string; border: string; pill: string }> = {
  NORMAL: {
    bg: 'rgba(16,185,129,0.08)',
    text: '#10b981',
    border: 'rgba(16,185,129,0.3)',
    pill: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
  },
  DIVERTED_TSLW: {
    bg: 'rgba(245,158,11,0.08)',
    text: '#f59e0b',
    border: 'rgba(245,158,11,0.3)',
    pill: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
  },
  REGULATED_IN_LOOP: {
    bg: 'rgba(139,92,246,0.08)',
    text: '#8b5cf6',
    border: 'rgba(139,92,246,0.3)',
    pill: 'bg-violet-500/10 text-violet-400 border-violet-500/30',
  },
  RULE_BR02_PROTECTED: {
    bg: 'rgba(99,102,241,0.08)',
    text: '#6366f1',
    border: 'rgba(99,102,241,0.3)',
    pill: 'bg-indigo-500/10 text-indigo-400 border-indigo-500/30',
  },
  DIVERTED_NETWORK: {
    bg: 'rgba(20,184,166,0.08)', text: '#14b8a6', border: 'rgba(20,184,166,0.3)',
    pill: 'bg-teal-500/10 text-teal-300 border-teal-500/30',
  },
  HOLD_FOR_BLOCK: {
    bg: 'rgba(239,68,68,0.08)', text: '#ef4444', border: 'rgba(239,68,68,0.3)',
    pill: 'bg-rose-500/10 text-rose-300 border-rose-500/30',
  },
};

const PRIORITY_COLOURS: Record<string, string> = {
  HIGHEST: 'text-rose-400',
  HIGH: 'text-orange-400',
  MEDIUM: 'text-amber-400',
  LOW: 'text-slate-400',
  LOWEST: 'text-slate-500',
};

// ── SVG Canvas ───────────────────────────────────────────────────────────────

const SVG_W = 900;
const SVG_H_DOUBLE = 240;
const SVG_H_SINGLE = 220;

function interpolateNodePos(nodes: TrackNode[], nodeId: string, w: number, h: number) {
  const n = nodes.find((x) => x.node_id === nodeId);
  if (!n) return { x: w / 2, y: h / 2 };
  return { x: n.x_rel * w, y: n.y_rel * h };
}

function edgeStroke(edge: TrackEdge, activePaths: string[]): string {
  if (edge.is_blocked) return '#ef4444'; // red = possession
  if (activePaths.includes(edge.edge_id)) {
    if (edge.track_type === 'CROSSOVER_TURNOUT') return '#f59e0b'; // amber = TSLW
    if (edge.track_type === 'STATION_LOOP') return '#8b5cf6'; // violet = loop stabling
    return '#06b6d4'; // cyan = active train path
  }
  if (edge.track_type === 'CROSSOVER_TURNOUT') return '#64748b';
  if (edge.track_type === 'STATION_LOOP') return '#4c1d95';
  return '#334155'; // default dark
}

function edgeStrokeWidth(edge: TrackEdge, activePaths: string[]): number {
  if (edge.is_blocked) return 5;
  if (activePaths.includes(edge.edge_id)) return 3.5;
  if (edge.track_type === 'CROSSOVER_TURNOUT') return 2;
  return 3;
}

function edgeDashArray(edge: TrackEdge): string {
  if (edge.is_blocked) return '8 4';
  if (edge.track_type === 'CROSSOVER_TURNOUT') return '4 3';
  if (edge.track_type === 'STATION_LOOP') return '6 4';
  return '';
}

function CorridorOperationalMap({ data }: { data: TrackDistributionData }) {
  const route = data.network_context?.route_nodes || [];
  const fallback = data.topology.nodes.filter(n => n.node_type === 'STATION').map((n, index) => ({ station_id: n.node_id, station_name: n.label, latitude: 20 - index, longitude: 73 + index }));
  const nodes = route.length >= 2 ? route : fallback;
  const selected = data.network_context?.selected_block;
  const blockFromStation = selected?.from_station || data.from_station;
  const blockToStation = selected?.to_station || data.to_station;
  const matchedFromIndex = nodes.findIndex(n => n.station_name === blockFromStation);
  const matchedToIndex = nodes.findIndex(n => n.station_name === blockToStation);
  const hasHoldRecommendation = data.recommendations?.some(r => r.action === 'HOLD_FOR_BLOCK') ?? false;
  const hasMatchedBlock = matchedFromIndex >= 0 && matchedToIndex >= 0 && matchedFromIndex !== matchedToIndex;
  const showActiveBlockedSegment = hasMatchedBlock;
  const segmentStart = hasMatchedBlock ? Math.min(matchedFromIndex, matchedToIndex) : 0;
  const segmentEnd = hasMatchedBlock ? Math.max(matchedFromIndex, matchedToIndex) : 0;
  const lats = nodes.map(n => n.latitude), lngs = nodes.map(n => n.longitude);
  const minLat = Math.min(...lats), maxLat = Math.max(...lats), minLng = Math.min(...lngs), maxLng = Math.max(...lngs);
  const geoPoint = (node: typeof nodes[number]) => ({ x: 56 + ((node.longitude - minLng) / Math.max(.01, maxLng - minLng)) * 888, y: 310 - ((node.latitude - minLat) / Math.max(.01, maxLat - minLat)) * 230 });
  // Keep the corridor order and evidence-backed station list, but use a
  // stable diagram layout so real-world coordinate noise cannot create zigzags.
  const points = nodes.map((node, index) => {
    const progress = index / Math.max(1, nodes.length - 1);
    return {
      x: 70 + progress * 860,
      y: 215 + Math.sin(progress * Math.PI * 1.25) * 30,
    };
  });
  const polyline = (items: typeof points) => items.map(p => `${p.x},${p.y}`).join(' ');
  const bypassNodes = selected?.has_physical_bypass ? (selected.bypass_nodes || []).filter(n => n.latitude && n.longitude) : [];
  const bypass = bypassNodes.map(geoPoint);
  const hasTslwDiversion = data.number_of_tracks >= 2 && (data.metrics.diverted_tslw_count > 0 || data.train_assignments.some(a => a.action === 'DIVERTED_TSLW'));
  const blockedPoints = hasMatchedBlock ? points.slice(segmentStart, segmentEnd + 1) : [];
  const alternatePath = hasTslwDiversion && blockedPoints.length >= 2 ? blockedPoints.map(p => ({ x: p.x, y: Math.min(292, p.y + 42) })) : [];
  const alternateMidpoint = alternatePath[Math.floor(alternatePath.length / 2)];
  const railwayName = data.corridor_id.startsWith('WR-') ? 'Western Railway' : data.corridor_id.startsWith('CR-') ? 'Central Railway' : 'Selected railway corridor';

  return <svg viewBox="0 0 1000 360" className="w-full block bg-[#f7fafc]" aria-label="Corridor operational map">
    <defs><pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M 32 0 L 0 0 0 32" fill="none" stroke="#dbeafe" strokeWidth="1" /></pattern></defs>
    <rect width="1000" height="360" fill="url(#grid)" />
    <text x="32" y="28" fill="#334155" fontSize="11" fontFamily="monospace">{data.from_station} → {data.to_station} · {nodes.length} stations · {railwayName}</text>
    <text x="32" y="46" fill="#64748b" fontSize="10">Blue = scheduled train route   Red = active block   Green = Temporary Line Working diversion</text>
    <polyline points={polyline(points)} fill="none" stroke="#38bdf8" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
    {hasTslwDiversion && alternatePath.length >= 2 && <>
      <line x1={points[segmentStart].x} y1={points[segmentStart].y} x2={alternatePath[0].x} y2={alternatePath[0].y} stroke="#059669" strokeWidth="3" />
      <polyline points={polyline(alternatePath)} fill="none" stroke="#10b981" strokeWidth="5" strokeDasharray="10 7" strokeLinecap="round" strokeLinejoin="round" />
      <line x1={alternatePath[alternatePath.length - 1].x} y1={alternatePath[alternatePath.length - 1].y} x2={points[segmentEnd].x} y2={points[segmentEnd].y} stroke="#059669" strokeWidth="3" />
      <text x={alternateMidpoint?.x || 500} y={(alternateMidpoint?.y || 220) + 17} textAnchor="middle" fill="#047857" fontSize="10" fontWeight="bold">Temporary Line Working around block</text>
    </>}
    {hasHoldRecommendation && <polyline points={polyline(points)} fill="none" stroke="#8b5cf6" strokeWidth="3.5" strokeDasharray="8 10" strokeLinecap="round" strokeLinejoin="round" opacity="0.68" />}
    {showActiveBlockedSegment && segmentEnd > segmentStart && <polyline points={polyline(points.slice(segmentStart, segmentEnd + 1))} fill="none" stroke="#ef4444" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />}
    {bypass.length > 2 && <><polyline points={polyline(bypass)} fill="none" stroke="#10b981" strokeWidth="5" strokeDasharray="10 7" strokeLinecap="round" strokeLinejoin="round" />{bypass.map((p, index) => <g key={`bypass-${index}`}><circle cx={p.x} cy={p.y} r="4" fill="#ecfdf5" stroke="#059669" strokeWidth="2" /></g>)}</>}
    {points.map((p, index) => <g key={nodes[index].station_id}>
      <circle cx={p.x} cy={p.y} r={index === 0 || index === points.length - 1 ? 8 : 5} fill="white" stroke={showActiveBlockedSegment && index >= segmentStart && index <= segmentEnd ? '#ef4444' : '#0369a1'} strokeWidth="3" />
      {(index === 0 || index === points.length - 1 || index === segmentStart || index === segmentEnd || index % 3 === 0) && <text x={p.x} y={p.y + (index % 2 ? 22 : -16)} textAnchor="middle" fill={index >= segmentStart && index <= segmentEnd ? '#991b1b' : '#1e293b'} fontWeight={index === 0 || index === points.length - 1 || index === segmentStart || index === segmentEnd ? 'bold' : 'normal'} fontSize={index === 0 || index === points.length - 1 || index === segmentStart || index === segmentEnd ? 10 : 8}>{nodes[index].station_name}</text>}
    </g>)}
    {showActiveBlockedSegment && segmentEnd > segmentStart && <g><rect x={(points[segmentStart].x + points[segmentEnd].x) / 2 - 72} y="142" width="144" height="42" rx="7" fill="#ef4444" /><text x={(points[segmentStart].x + points[segmentEnd].x) / 2} y="159" textAnchor="middle" fill="white" fontSize="10" fontWeight="bold">BLOCKED SECTION</text><text x={(points[segmentStart].x + points[segmentEnd].x) / 2} y="174" textAnchor="middle" fill="white" fontSize="9">{data.active_block.start_time}–{data.active_block.end_time}</text></g>}
    <g transform="translate(720,58)"><rect width="245" height="50" rx="8" fill={bypass.length > 2 || hasTslwDiversion ? '#ecfdf5' : '#fff7ed'} stroke={bypass.length > 2 || hasTslwDiversion ? '#34d399' : '#fb923c'} /><text x="12" y="20" fill={bypass.length > 2 || hasTslwDiversion ? '#047857' : '#c2410c'} fontWeight="bold" fontSize="10">{bypass.length > 2 ? 'ALTERNATE PATH — CANDIDATE' : hasTslwDiversion ? 'TEMPORARY LINE WORKING' : 'NO VALIDATED ALTERNATE PATH'}</text><text x="12" y="37" fill="#475569" fontSize="9">{bypass.length > 2 || hasTslwDiversion ? 'Path changed around the blocked section' : 'Hold / queue / reschedule until block release'}</text></g>
    <g transform="translate(32,326)"><line x1="0" x2="30" stroke="#38bdf8" strokeWidth="4" /><text x="36" y="4" fill="#475569" fontSize="10">Scheduled train route</text><line x1="175" x2="205" stroke="#ef4444" strokeWidth="5" /><text x="211" y="4" fill="#475569" fontSize="10">Active block</text>{(bypass.length > 2 || hasTslwDiversion) && <><line x1="315" x2="345" stroke="#10b981" strokeWidth="4" strokeDasharray="8 5" /><text x="351" y="4" fill="#475569" fontSize="10">{bypass.length > 2 ? 'Physical bypass candidate' : 'Temporary Line Working'}</text></>}</g>
  </svg>;
}

interface TrackSVGCanvasProps {
  data: TrackDistributionData;
  hoveredTrainIdx: number | null;
}

function TrackSVGCanvas({ data, hoveredTrainIdx }: TrackSVGCanvasProps) {
  const isSingle = data.is_single_track;
  const svgH = isSingle ? SVG_H_SINGLE : SVG_H_DOUBLE;
  const { nodes, edges } = data.topology;

  // Collect active path edges from hovered (or all diverted) trains
  const activePaths: string[] = [];
  if (hoveredTrainIdx !== null) {
    const t = data.train_assignments[hoveredTrainIdx];
    if (t) activePaths.push(...t.path_edges);
  } else {
    // Show all non-normal paths at low opacity
    data.train_assignments.forEach((t) => {
      if (t.action !== 'NORMAL') activePaths.push(...t.path_edges);
    });
  }

  // Build node position map
  const posMap: Record<string, { x: number; y: number }> = {};
  nodes.forEach((n) => {
    posMap[n.node_id] = interpolateNodePos(nodes, n.node_id, SVG_W, svgH);
  });

  // Annotation: block zone
  const blockEdge = edges.find((e) => e.edge_id === data.active_block.blocked_edge_id);
  let blockRect = null;
  if (blockEdge) {
    const fromP = posMap[blockEdge.from_node];
    const toP = posMap[blockEdge.to_node];
    if (fromP && toP) {
      const x1 = Math.min(fromP.x, toP.x) - 6;
      const y1 = Math.min(fromP.y, toP.y) - 14;
      const bw = Math.abs(toP.x - fromP.x) + 12;
      const bh = Math.abs(toP.y - fromP.y) + 28;
      blockRect = { x: x1, y: y1, w: bw, h: bh };
    }
  }

  return (
    <svg
      viewBox={`0 0 ${SVG_W} ${svgH}`}
      width="100%"
      height={svgH}
      className="block rounded-xl overflow-visible"
      style={{ background: '#f8fafc' }}
    >
      {/* Maintenance Block Zone halo */}
      {blockRect && (
        <rect
          x={blockRect.x}
          y={blockRect.y}
          width={blockRect.w}
          height={blockRect.h}
          rx={8}
          fill="rgba(239,68,68,0.08)"
          stroke="rgba(239,68,68,0.35)"
          strokeWidth={1.5}
          strokeDasharray="6 3"
        />
      )}
      {blockRect && (
        <g>
          <text
            x={blockRect.x + blockRect.w / 2}
            y={blockRect.y - 4}
            textAnchor="middle"
            fontSize={9}
            fill="#ef4444"
            fontFamily="monospace"
            fontWeight="bold"
          >
            🔴 MAINTENANCE POSSESSION {data.active_block.start_time}–{data.active_block.end_time}
          </text>
          <text
            x={blockRect.x + blockRect.w / 2}
            y={blockRect.y + blockRect.h / 2 + 4}
            textAnchor="middle"
            fontSize={10}
            fill="#ef4444"
            fontFamily="monospace"
            fontWeight="bold"
            opacity={0.8}
          >
            📍 BLOCK STATION
          </text>
        </g>
      )}

      {/* Alternative Route Label */}
      {!isSingle && activePaths.length > 0 && activePaths.some(p => p.includes('CROSSOVER')) && (
        <text
          x={SVG_W / 2}
          y={svgH - 20}
          textAnchor="middle"
          fontSize={10}
          fill="#f59e0b"
          fontFamily="monospace"
          fontWeight="bold"
          className="animate-pulse"
        >
          ⚡ ALTERNATIVE ROUTE MAPPED (TEMPORARY LINE WORKING)
        </text>
      )}
      {isSingle && activePaths.length > 0 && activePaths.some(p => p.includes('LOOP')) && (
        <text
          x={SVG_W / 2}
          y={svgH - 20}
          textAnchor="middle"
          fontSize={10}
          fill="#c084fc"
          fontFamily="monospace"
          fontWeight="bold"
          className="animate-pulse"
        >
          ⚡ ALTERNATIVE ROUTE MAPPED (LOOP STABLING)
        </text>
      )}

      {/* Edges */}
      {edges.map((edge) => {
        const fromP = posMap[edge.from_node];
        const toP = posMap[edge.to_node];
        if (!fromP || !toP) return null;

        const stroke = edgeStroke(edge, activePaths);
        const sw = edgeStrokeWidth(edge, activePaths);
        const dash = edgeDashArray(edge);

        // Slight curve for crossovers
        const isCross = edge.track_type === 'CROSSOVER_TURNOUT';
        const isLoop = edge.track_type === 'STATION_LOOP';

        let pathD: string;
        if (isCross) {
          const mx = (fromP.x + toP.x) / 2;
          const my = (fromP.y + toP.y) / 2 - 10;
          pathD = `M ${fromP.x} ${fromP.y} Q ${mx} ${my} ${toP.x} ${toP.y}`;
        } else if (isLoop) {
          const cy = Math.min(fromP.y, toP.y) - 25;
          pathD = `M ${fromP.x} ${fromP.y} C ${fromP.x} ${cy} ${toP.x} ${cy} ${toP.x} ${toP.y}`;
        } else {
          pathD = `M ${fromP.x} ${fromP.y} L ${toP.x} ${toP.y}`;
        }

        const isActive = activePaths.includes(edge.edge_id);

        return (
          <g key={edge.edge_id}>
            {/* Glow for active */}
            {isActive && (
              <path
                d={pathD}
                fill="none"
                stroke={stroke}
                strokeWidth={sw + 6}
                strokeOpacity={0.18}
                strokeLinecap="round"
              />
            )}
            <path
              d={pathD}
              fill="none"
              stroke={stroke}
              strokeWidth={sw}
              strokeDasharray={dash || undefined}
              strokeLinecap="round"
              strokeLinejoin="round"
              opacity={isActive ? 1 : 0.55}
            >
              {isActive && (
                <animate
                  attributeName="strokeDashoffset"
                  from="0"
                  to={edge.track_type === 'CROSSOVER_TURNOUT' ? '-14' : '-20'}
                  dur="0.8s"
                  repeatCount="indefinite"
                />
              )}
            </path>

            {/* Track label */}
            {!isCross && !isLoop && (
              <text
                x={(fromP.x + toP.x) / 2}
                y={(fromP.y + toP.y) / 2 - 6}
                textAnchor="middle"
                fontSize={8}
                fill={isActive ? stroke : '#475569'}
                fontFamily="monospace"
              >
                {edge.track_name}
              </text>
            )}
            {isCross && (
              <text
                x={(fromP.x + toP.x) / 2}
                y={(fromP.y + toP.y) / 2 - 16}
                textAnchor="middle"
                fontSize={7.5}
                fill={isActive ? '#f59e0b' : '#64748b'}
                fontFamily="monospace"
                fontWeight="bold"
              >
                {edge.track_name} · 30 km/h
              </text>
            )}
          </g>
        );
      })}

      {/* Nodes */}
      {nodes.map((node) => {
        const p = posMap[node.node_id];
        if (!p) return null;

        const isStation = node.node_type === 'STATION';
        const isSwitch = node.node_type === 'SWITCH';
        const isLoop = node.node_type === 'LOOP_ENTRY';
        const isBlock = node.node_type === 'BLOCK_BOUNDARY';

        let fill = '#ffffff';
        let stroke2 = '#64748b';
        let r = 6;
        if (isStation) { fill = '#ffffff'; stroke2 = '#0284c7'; r = 10; }
        if (isSwitch) { fill = '#fffbeb'; stroke2 = '#d97706'; r = 7; }
        if (isLoop) { fill = '#f5f3ff'; stroke2 = '#7c3aed'; r = 7; }
        if (isBlock) { fill = 'rgba(239,68,68,0.2)'; stroke2 = '#ef4444'; r = 8; }

        return (
          <g key={node.node_id}>
            {isStation && (
              <circle cx={p.x} cy={p.y} r={r + 5} fill={stroke2} fillOpacity={0.08} />
            )}
            <circle
              cx={p.x}
              cy={p.y}
              r={r}
              fill={fill}
              stroke={stroke2}
              strokeWidth={isStation ? 2 : 1.5}
            />
            {isSwitch && (
              // Diamond for switch nodes
              <polygon
                points={`${p.x},${p.y - r - 3} ${p.x + r + 3},${p.y} ${p.x},${p.y + r + 3} ${p.x - r - 3},${p.y}`}
                fill="none"
                stroke="#f59e0b"
                strokeWidth={1}
                opacity={0.6}
              />
            )}
            <text
              x={p.x}
              y={p.y + r + 12}
              textAnchor="middle"
              fontSize={isStation ? 10 : 8}
              fill={isStation ? '#334155' : '#64748b'}
              fontFamily="monospace"
              fontWeight={isStation ? 'bold' : 'normal'}
            >
              {node.label.length > 22 ? node.label.slice(0, 20) + '…' : node.label}
            </text>
            {isBlock && (
              <text
                x={p.x}
                y={p.y - r - 5}
                textAnchor="middle"
                fontSize={8}
                fill="#ef4444"
                fontFamily="monospace"
                fontWeight="bold"
              >
                ⛔
              </text>
            )}
          </g>
        );
      })}

      {/* Legend */}
      <g transform={`translate(10, ${svgH - 30})`}>
        {[
          { color: '#10b981', label: 'Normal', dash: '' },
          { color: '#f59e0b', label: 'Temporary Line Working crossover', dash: '4 2' },
          { color: '#8b5cf6', label: 'Loop Stabling', dash: '6 3' },
          { color: '#ef4444', label: 'Maintenance Block', dash: '8 4' },
        ].map((item, i) => (
          <g key={item.label} transform={`translate(${i * 145}, 0)`}>
            <line x1={0} y1={6} x2={30} y2={6} stroke={item.color} strokeWidth={2.5} strokeDasharray={item.dash || undefined} />
            <text x={35} y={10} fontSize={8.5} fill="#94a3b8" fontFamily="monospace">{item.label}</text>
          </g>
        ))}
      </g>
    </svg>
  );
}

// ── Delay Simulation Widget ──────────────────────────────────────────────────

interface DelayWidgetProps {
  trains: TrainAssignment[];
  onSimulate: (delays: Record<string, number>) => void;
  isSimulating: boolean;
}

function DelaySimulationWidget({ trains, onSimulate, isSimulating }: DelayWidgetProps) {
  const [selectedTrain, setSelectedTrain] = useState('');
  const [delayMin, setDelayMin] = useState(30);
  const [delayMap, setDelayMap] = useState<Record<string, number>>({});

  const handleAdd = () => {
    if (!selectedTrain) return;
    const updated = { ...delayMap, [selectedTrain]: delayMin };
    setDelayMap(updated);
    onSimulate(updated);
  };

  const handleClear = () => {
    setDelayMap({});
    onSimulate({});
  };

  const candidates = trains.filter((t) => t.overlaps_block || t.action !== 'NORMAL').slice(0, 20);
  const allCandidates = trains.slice(0, 40);

  return (
    <div className="glass-panel rounded-xl border border-amber-500/20 p-4 space-y-3">
      <div className="flex items-center gap-2 text-xs font-bold text-amber-400 font-mono">
        <Zap className="w-4 h-4" />
        LIVE DELAY SIMULATION WIDGET
        <span className="text-amber-400/60 font-normal ml-1">— inject delay and watch real-time divergence</span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label className="block text-[10px] font-mono text-slate-400 mb-1 uppercase">Select Train</label>
          <select
            value={selectedTrain}
            onChange={(e) => setSelectedTrain(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5 text-xs text-white font-mono focus:border-amber-500 focus:outline-none"
          >
            <option value="">-- Choose a train --</option>
            {allCandidates.map((t) => (
              <option key={t.train_id} value={t.train_number}>
                #{t.train_number} {t.train_name.slice(0, 30)} [{t.direction}]
              </option>
            ))}
          </select>
        </div>

        <div>
          <div className="flex justify-between items-center mb-1">
            <label className="block text-[10px] font-mono text-slate-400 uppercase">Inject Delay</label>
            <span className="text-xs font-mono font-bold text-amber-400">+{delayMin} min</span>
          </div>
          <input
            type="range"
            min={15}
            max={90}
            step={15}
            value={delayMin}
            onChange={(e) => setDelayMin(Number(e.target.value))}
            className="w-full accent-amber-400 cursor-pointer"
          />
        </div>

        <div className="flex items-end gap-2">
          <button
            onClick={handleAdd}
            disabled={!selectedTrain || isSimulating}
            className="flex-1 px-3 py-2 rounded-lg bg-amber-500/20 border border-amber-500/40 text-amber-300 text-xs font-mono font-bold hover:bg-amber-500/30 disabled:opacity-40 transition-all flex items-center justify-center gap-1.5"
          >
            {isSimulating ? <Loader2 className="w-3 h-3 animate-spin" /> : <Zap className="w-3 h-3" />}
            Apply
          </button>
          {Object.keys(delayMap).length > 0 && (
            <button
              onClick={handleClear}
              className="px-3 py-2 rounded-lg bg-slate-800 border border-slate-700 text-slate-300 text-xs font-mono hover:bg-slate-700 transition-all"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {/* Active delay tags */}
      {Object.keys(delayMap).length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {Object.entries(delayMap).map(([trainNo, mins]) => (
            <span
              key={trainNo}
              className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px] font-mono font-bold flex items-center gap-1"
            >
              #{trainNo} +{mins}m
              <button
                onClick={() => {
                  const updated = { ...delayMap };
                  delete updated[trainNo];
                  setDelayMap(updated);
                  onSimulate(updated);
                }}
                className="text-amber-400/60 hover:text-amber-300 ml-0.5"
              >×</button>
            </span>
          ))}
          <span className="text-[10px] text-amber-400/60 font-mono self-center">
            {candidates.length} affected trains being re-evaluated…
          </span>
        </div>
      )}
    </div>
  );
}

// ── Train Assignment Table ───────────────────────────────────────────────────

interface TrainTableProps {
  assignments: TrainAssignment[];
  onHover: (idx: number | null) => void;
  hoveredIdx: number | null;
}

function TrainAssignmentTable({ assignments, onHover, hoveredIdx }: TrainTableProps) {
  const [filter, setFilter] = useState<'ALL' | 'AFFECTED'>('AFFECTED');
  const displayed = filter === 'AFFECTED'
    ? assignments.filter((t) => t.action !== 'NORMAL')
    : assignments;

  return (
    <div className="glass-panel rounded-2xl border border-white/5 overflow-hidden">
      <div className="px-5 py-4 border-b border-white/5 flex items-center justify-between flex-wrap gap-2">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider font-mono flex items-center gap-2">
          <Activity className="w-4 h-4 text-cyan-400" />
          Dynamic Track & Path Assignment Table
        </h3>
        <div className="flex items-center gap-2">
          <span className="text-[10px] text-slate-400 font-mono">{displayed.length} trains</span>
          <div className="bg-slate-900 p-0.5 rounded-lg border border-slate-800 flex text-[10px] font-mono">
            {(['AFFECTED', 'ALL'] as const).map((f) => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                className={`px-2.5 py-1 rounded-md transition-all ${
                  filter === f
                    ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/30'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {f === 'AFFECTED' ? '⚡ Affected Only' : 'All Trains'}
              </button>
            ))}
          </div>
        </div>
      </div>

      {displayed.length === 0 ? (
        <div className="p-8 text-center text-slate-400 text-xs font-mono space-y-2">
          <Train className="w-8 h-8 mx-auto text-emerald-400 opacity-60" />
          <p className="text-emerald-400 font-bold">All {assignments.length} trains running on their scheduled track.</p>
          <p className="text-slate-500">No diversion or regulation required — maintenance block has zero traffic conflict.</p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[860px]">
            <thead>
              <tr className="border-b border-white/5 bg-slate-900/60 text-[10px] font-mono text-slate-400 uppercase tracking-wider">
                <th className="py-2.5 px-3">Train</th>
                <th className="py-2.5 px-3">Direction</th>
                <th className="py-2.5 px-3">Priority</th>
                <th className="py-2.5 px-3">Scheduled</th>
                <th className="py-2.5 px-3">Actual Track</th>
                <th className="py-2.5 px-3">Action</th>
                <th className="py-2.5 px-3">Total Delay</th>
                <th className="py-2.5 px-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04] text-xs">
              {displayed.map((t) => {
                const realIdx = assignments.indexOf(t);
                const colours = ACTION_COLOURS[t.action] || ACTION_COLOURS['NORMAL'];
                const isHovered = hoveredIdx === realIdx;
                return (
                  <tr
                    key={t.train_id}
                    className={`transition-colors cursor-pointer ${
                      isHovered
                        ? 'bg-cyan-500/5 border-l-2 border-cyan-400'
                        : 'hover:bg-slate-900/40'
                    }`}
                    onMouseEnter={() => onHover(realIdx)}
                    onMouseLeave={() => onHover(null)}
                  >
                    <td className="py-2.5 px-3">
                      <div className="font-mono font-bold text-white">#{t.train_number}</div>
                      <div className="text-[10px] text-slate-400 truncate max-w-[140px]">{t.train_name}</div>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`font-mono font-bold ${t.direction === 'UP' ? 'text-cyan-400' : 'text-violet-400'}`}>
                        {t.direction === 'UP' ? '↑' : '↓'} {t.direction}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`font-mono text-[10px] font-bold ${PRIORITY_COLOURS[t.priority_class] || 'text-slate-400'}`}>
                        {t.priority_class}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-300">
                      {t.scheduled_entry}–{t.scheduled_exit}
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="text-[10px] font-mono text-slate-300 leading-tight">
                        {t.actual_track}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${colours.pill}`}>
                        {t.action === 'NORMAL' && '✓ NORMAL'}
                        {t.action === 'DIVERTED_TSLW' && '⚡ Temporary Line Working'}
                        {t.action === 'REGULATED_IN_LOOP' && '🔄 LOOP'}
                        {t.action === 'RULE_BR02_PROTECTED' && '🛡 BR-02'}
                        {t.action === 'DIVERTED_NETWORK' && '↗ NETWORK'}
                        {t.action === 'HOLD_FOR_BLOCK' && '⏸ HOLD'}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      {t.delay_minutes > 0 ? (
                        <span className={`font-mono font-bold ${t.delay_minutes > 30 ? 'text-rose-400' : 'text-amber-400'}`}>
                          +{t.delay_minutes} min
                        </span>
                      ) : (
                        <span className="text-emerald-400 font-mono">On time</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-[10px] text-slate-400 max-w-[220px] leading-tight">
                      {t.status_description.length > 90
                        ? t.status_description.slice(0, 88) + '…'
                        : t.status_description}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function TrafficDecisionPanel({ data }: { data: TrackDistributionData }) {
  const decisions = data.recommendations || [];
  const network = data.network_context;
  return (
    <section className="rounded-2xl border border-slate-200 bg-slate-50 p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h3 className="text-sm font-bold text-slate-800 font-mono flex items-center gap-2"><Activity className="w-4 h-4 text-cyan-600" />AI Traffic Decision Support</h3>
        </div>
        <span className="text-[10px] font-mono px-2 py-1 rounded border border-amber-300 text-amber-800 bg-amber-50">{data.data_mode || 'SIMULATION'}</span>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        <div className="rounded-xl border border-slate-200 bg-white p-3 text-[11px] font-mono">
          <p className="text-cyan-700 font-bold mb-2">Station-pair evidence</p>
          <p className="text-slate-700">Block: {data.from_station} → {data.to_station}</p>
          <p className="text-slate-600 mt-1">{data.number_of_tracks} track{data.number_of_tracks === 1 ? '' : 's'} from corridor data</p>
          <p className={`mt-2 ${network?.network_matched ? 'text-emerald-700' : 'text-amber-700'}`}>{network?.network_matched ? 'OSM station/edge network matched' : 'No OSM pair match — existing corridor graph retained'}</p>
          {network?.has_physical_bypass && <p className="text-teal-700 mt-1">Path changed: physical alternate route candidate around the blocked section.</p>}
          {network?.openrailwaymap_url && <a href={network.openrailwaymap_url} target="_blank" rel="noreferrer" className="inline-block mt-2 text-cyan-700 hover:text-cyan-900 underline underline-offset-2">Open in OpenRailwayMap (OSM reference)</a>}
        </div>
        <div className="lg:col-span-2 space-y-2">
          {decisions.length === 0 ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800 font-mono">No timetable movement overlaps this possession window.</div> : decisions.slice(0, 3).map((decision) => (
            <div key={decision.train_number} className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <div className="flex flex-wrap justify-between gap-2 text-xs font-mono"><span className="font-bold text-slate-800">Train #{decision.train_number}: {decision.action.replaceAll('_', ' ')}</span><span className={decision.recommended ? 'text-emerald-700' : 'text-rose-700'}>{decision.recommended ? `+${decision.expected_delay_minutes} min candidate` : `+${decision.expected_delay_minutes} min if held`}</span></div>
              <ul className="mt-2 space-y-1 text-[11px] text-slate-700">{decision.reasons.map(reason => <li key={reason}>✓ {reason}</li>)}</ul>
              {decision.rejected_alternatives.length > 0 && <p className="mt-2 text-[10px] text-amber-700">Rejected: {decision.rejected_alternatives.join(' ')}</p>}
              <p className="mt-1 text-[10px] text-slate-600">Fallback: {decision.fallback}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function MapReadingGuide({ data, plannedBlocks, maintenanceRequests }: { data: TrackDistributionData; plannedBlocks: PlannedBlock[]; maintenanceRequests: MaintenanceRequestSummary[] }) {
  const block = data.network_context?.selected_block;
  const blockFrom = block?.from_station || data.active_block.from_station || data.from_station;
  const blockTo = block?.to_station || data.active_block.to_station || data.to_station;
  const hasTemporaryLineWorking = data.number_of_tracks >= 2 && data.metrics.diverted_tslw_count > 0;
  const hasPhysicalBypass = Boolean(block?.has_physical_bypass && block.bypass_station_names?.length);
  const railwayName = data.corridor_id.startsWith('WR-') ? 'Western Railway' : data.corridor_id.startsWith('CR-') ? 'Central Railway' : 'Selected railway corridor';
  const coordinatedBlock = plannedBlocks.find(block => block.corridor_id === data.corridor_id && block.date === data.planning_date && block.department_set.length > 1);
  const departmentGroups = ['ENGINEERING', 'S_AND_T', 'TRACTION'].map(department => ({
    department,
    requests: maintenanceRequests.filter(request => request.department === department),
  }));
  const requestedMinutes = maintenanceRequests.reduce((sum, request) => sum + request.estimated_work_minutes, 0);

  return (
    <div className="mt-5 border-t border-slate-200 pt-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-700">How to read this movement</p>
        <p className="text-[10px] font-mono text-slate-500">{railwayName} only · no Western/Central route mixing</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2">
      <div className="rounded-lg border border-sky-200 bg-sky-50 p-3">
        <p className="text-[10px] font-bold uppercase tracking-wide text-sky-700">1. Blue line</p>
        <p className="mt-1 text-[11px] leading-relaxed text-slate-700">Normal scheduled journey from <strong>{data.from_station}</strong> to <strong>{data.to_station}</strong>.</p>
      </div>
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-3">
        <p className="text-[10px] font-bold uppercase tracking-wide text-rose-700">2. Red section</p>
        <p className="mt-1 text-[11px] leading-relaxed text-slate-700"><strong>{blockFrom} → {blockTo}</strong> is blocked on the <strong>{data.active_block.blocked_track}</strong> from <strong>{data.active_block.start_time} to {data.active_block.end_time}</strong>.</p>
      </div>
      <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3">
        <p className="text-[10px] font-bold uppercase tracking-wide text-emerald-700">3. Green route</p>
        <p className="mt-1 text-[11px] leading-relaxed text-slate-700">{hasTemporaryLineWorking ? <>Path changed: Temporary Line Working around the blocked section.</> : hasPhysicalBypass ? 'Path changed: train uses a physical alternate route around the blocked section.' : 'No alternate running route is currently recommended for the affected trains.'}</p>
      </div>
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
        <p className="text-[10px] font-bold uppercase tracking-wide text-amber-700">4. Decision status</p>
        <p className="mt-1 text-[11px] leading-relaxed text-slate-700">This is a simulated candidate route. The controller must verify signalling, route setting and clearance before approval.</p>
      </div>
      </div>
      <div className="mt-3 rounded-lg border border-indigo-200 bg-indigo-50 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[10px] font-bold uppercase tracking-wide text-indigo-700">Maintenance requests sent to COA</p>
          <span className="text-[10px] font-mono text-indigo-700">{maintenanceRequests.length} request{maintenanceRequests.length === 1 ? '' : 's'} · {requestedMinutes} min raw work</span>
        </div>
        <div className="mt-2 grid grid-cols-1 md:grid-cols-3 gap-2">
          {departmentGroups.map(group => (
            <div key={group.department} className="rounded border border-indigo-100 bg-white px-2.5 py-2 text-[10px] text-slate-700">
              <p className="font-bold text-slate-800">{group.department === 'S_AND_T' ? 'S&T' : group.department === 'ENGINEERING' ? 'Engineering' : 'Traction'}</p>
              <p className="mt-0.5">{group.requests.length ? `${group.requests.length} request${group.requests.length === 1 ? '' : 's'} · ${group.requests.reduce((sum, request) => sum + request.estimated_work_minutes, 0)} min` : 'No request loaded for this corridor'}</p>
            </div>
          ))}
        </div>
        {coordinatedBlock ? (
          <p className="mt-2 text-[11px] text-indigo-900"><strong>COA coordination:</strong> {coordinatedBlock.department_set.join(' + ')} share one {coordinatedBlock.explanation?.window_duration_minutes || Math.round((new Date(coordinatedBlock.end_time).getTime() - new Date(coordinatedBlock.start_time).getTime()) / 60000)}-minute possession window. This is co-possession, not three separate blocks.</p>
        ) : (
          <p className="mt-2 text-[11px] text-amber-800"><strong>No combined approved block is loaded for this corridor/date.</strong> The cards above show requests only; COA must not be read as having merged them.</p>
        )}
      </div>
    </div>
  );
}

// ── Main Component ────────────────────────────────────────────────────────────

interface DynamicTrackDistributionViewProps {
  corridorId: string;
  selectedDate: string;
  plannedBlocks?: PlannedBlock[];
}

export default function DynamicTrackDistributionView({
  corridorId,
  selectedDate,
  plannedBlocks = [],
}: DynamicTrackDistributionViewProps) {
  const [data, setData] = useState<TrackDistributionData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hoveredTrainIdx, setHoveredTrainIdx] = useState<number | null>(null);
  const [isSimulating, setIsSimulating] = useState(false);
  const [maintenanceRequests, setMaintenanceRequests] = useState<MaintenanceRequestSummary[]>([]);

  // Block window customizer
  const [blockStart, setBlockStart] = useState('01:00');
  const [blockEnd, setBlockEnd] = useState('04:30');
  const [blockedTrack, setBlockedTrack] = useState('UP');
  const [blockFromStation, setBlockFromStation] = useState('');
  const [blockToStation, setBlockToStation] = useState('');

  const fetchData = useCallback(
    async (delays?: Record<string, number>) => {
      if (!corridorId) return;
      setLoading(true);
      setError(null);
      try {
        let result: TrackDistributionData;
        if (delays && Object.keys(delays).length > 0) {
          setIsSimulating(true);
          result = await simulateTrainDelay({
            corridor_id: corridorId,
            target_date: selectedDate,
            blocked_track: blockedTrack,
            block_start_time: blockStart,
            block_end_time: blockEnd,
            block_from_station: blockFromStation || undefined,
            block_to_station: blockToStation || undefined,
            simulated_delays: delays,
          });
        } else {
          result = await getCorridorTrackDistribution(corridorId, selectedDate, {
            blocked_track: blockedTrack,
            block_start: blockStart,
            block_end: blockEnd,
            block_from_station: blockFromStation || undefined,
            block_to_station: blockToStation || undefined,
          });
        }
        setData(result);
      } catch (e: any) {
        setError(e?.message || 'Failed to load track distribution data.');
      } finally {
        setLoading(false);
        setIsSimulating(false);
      }
    },
    [corridorId, selectedDate, blockStart, blockEnd, blockedTrack, blockFromStation, blockToStation]
  );

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  useEffect(() => {
    if (!corridorId) return;
    getTasks({ corridor_id: corridorId })
      .then(result => setMaintenanceRequests((result.tasks || []) as MaintenanceRequestSummary[]))
      .catch(() => setMaintenanceRequests([]));
  }, [corridorId]);

  useEffect(() => {
    // A station pair belongs to one selected corridor only.
    setBlockFromStation('');
    setBlockToStation('');
  }, [corridorId]);

  const handleSimulate = useCallback(
    (delays: Record<string, number>) => {
      fetchData(delays);
    },
    [fetchData]
  );

  if (!corridorId) {
    return (
      <div className="p-12 text-center text-slate-400 space-y-2">
        <GitBranch className="w-10 h-10 mx-auto opacity-40 text-cyan-400" />
        <p className="text-sm font-semibold text-white">Select a corridor above to load the Track Topology.</p>
      </div>
    );
  }

  if (loading && !data) {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-3 text-slate-400">
        <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
        <p className="text-sm font-mono">Building Track Topology Graph for {corridorId}…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8 text-center text-rose-400 space-y-2">
        <AlertTriangle className="w-8 h-8 mx-auto" />
        <p className="text-sm font-semibold">{error}</p>
        <button onClick={() => fetchData()} className="px-4 py-2 bg-slate-800 rounded-lg text-xs text-white hover:bg-slate-700 transition-all">
          Retry
        </button>
      </div>
    );
  }

  if (!data) return null;

  const metrics = data.metrics;
  const isSingle = data.is_single_track;
  const trackCount = data.number_of_tracks;
  const corridorStations = data.network_context?.route_station_names?.length
    ? data.network_context.route_station_names
    : [data.from_station, data.to_station];

  return (
    <div className="space-y-5">

      {/* Header Banner */}
      <div className="glass-panel rounded-2xl border border-cyan-500/20 p-5 relative overflow-hidden">
        <div className="absolute -right-10 -top-10 w-48 h-48 bg-cyan-500/8 rounded-full blur-3xl pointer-events-none" />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <GitBranch className="w-4 h-4 text-cyan-400" />
              <h3 className="text-base font-bold text-white font-mono">
                {data.corridor_name}
              </h3>
              <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${
                isSingle
                  ? 'bg-violet-500/10 text-violet-400 border-violet-500/30'
                  : 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30'
              }`}>
                {trackCount === 1 ? '🛤 Single Track' : trackCount >= 4 ? '⚡ Quad Track' : '🛤🛤 Double Track'}
              </span>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-800 text-slate-400 border border-slate-700">
                {data.length_km} km
              </span>
            </div>
            <p className="text-xs text-slate-400 font-mono">
              {isSingle
                ? 'Single-track: Opposing trains regulated in Station Loop Lines (CSR 686m, G&SR Rule 15.08)'
                : 'Double-track: UP Line possession → Temporary Line Working via 1-in-12 crossover turnouts (+7.5m turnout delay)'}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => fetchData()}
              disabled={loading}
              className="px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-xs font-mono text-white hover:bg-slate-700 transition-all flex items-center gap-1.5 disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>
      </div>

      {/* KPI Summary Row */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[
          { label: 'Total Trains', value: metrics.total_trains, color: 'text-cyan-400', icon: '🚂' },
          { label: 'Temporary Line Working', value: metrics.diverted_tslw_count, color: 'text-amber-400', icon: '⚡' },
          { label: 'Loop Regulated', value: metrics.regulated_loop_count, color: 'text-violet-400', icon: '🔄' },
          { label: 'Avg Delay', value: `${metrics.avg_delay_minutes}m`, color: 'text-rose-400', icon: '⏱' },
          { label: 'Throughput', value: `${metrics.throughput_efficiency_pct}%`, color: 'text-emerald-400', icon: '📊' },
        ].map((item) => (
          <div key={item.label} className="glass-panel p-3 rounded-xl border border-white/5 text-center">
            <div className="text-base mb-0.5">{item.icon}</div>
            <div className={`text-xl font-black font-mono ${item.color}`}>{item.value}</div>
            <div className="text-[10px] text-slate-400 font-mono mt-0.5">{item.label}</div>
          </div>
        ))}
      </div>

      <TrafficDecisionPanel data={data} />

      {/* Block Window Customizer */}
      <div className="glass-panel rounded-xl border border-rose-500/20 p-4">
        <div className="flex items-center gap-2 text-xs font-bold text-rose-400 font-mono mb-3">
          <AlertTriangle className="w-3.5 h-3.5" />
          MAINTENANCE POSSESSION WINDOW
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-3">
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1 uppercase">Block From Station</label>
            <select value={blockFromStation} onChange={(e) => setBlockFromStation(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white font-mono focus:border-rose-500 focus:outline-none">
              <option value="">{data.from_station}</option>{corridorStations.map(station => <option key={station} value={station}>{station}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1 uppercase">Block To Station</label>
            <select value={blockToStation} onChange={(e) => setBlockToStation(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white font-mono focus:border-rose-500 focus:outline-none">
              <option value="">{data.to_station}</option>{corridorStations.map(station => <option key={station} value={station}>{station}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1 uppercase">Block Start (HH:MM)</label>
            <input
              type="time"
              value={blockStart}
              onChange={(e) => setBlockStart(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white font-mono focus:border-rose-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1 uppercase">Block End (HH:MM)</label>
            <input
              type="time"
              value={blockEnd}
              onChange={(e) => setBlockEnd(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white font-mono focus:border-rose-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1 uppercase">Blocked Track</label>
            <select
              value={blockedTrack}
              onChange={(e) => setBlockedTrack(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white font-mono focus:border-rose-500 focus:outline-none"
            >
              <option value="UP">UP Line</option>
              <option value="DOWN">DOWN Line</option>
              {isSingle && <option value="SINGLE">Single Line (Both Ways)</option>}
            </select>
          </div>
        </div>
        <div className="mt-3 flex items-center gap-2">
          <button
            onClick={() => fetchData()}
            disabled={loading}
            className="px-4 py-2 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-300 text-xs font-mono font-bold hover:bg-rose-500/25 disabled:opacity-50 transition-all flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Apply Possession Window
          </button>
          <span className="text-[10px] text-slate-400 font-mono">
            Active block: {data.active_block.start_time}–{data.active_block.end_time} ({data.active_block.duration_minutes} min) on {data.active_block.blocked_track}
          </span>
        </div>
      </div>

      {/* SVG Track Canvas */}
      <div className="rounded-2xl border border-slate-300 overflow-hidden bg-white shadow-sm">
        <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider font-mono flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-cyan-400" />
            Corridor Traffic Map — station-level block and diversion view
          </h3>
          <div className="flex items-center gap-2 text-[10px] font-mono text-slate-500">
            <Info className="w-3 h-3 text-cyan-400" />
            Endpoint stations and mapped intermediate stations
          </div>
        </div>
        <div className="p-4 bg-slate-50">
          <CorridorOperationalMap data={data} />
          <MapReadingGuide data={data} plannedBlocks={plannedBlocks} maintenanceRequests={maintenanceRequests} />
        </div>
      </div>

      {/* Delay Simulation Widget */}
      <DelaySimulationWidget
        trains={data.train_assignments}
        onSimulate={handleSimulate}
        isSimulating={isSimulating}
      />

      {/* IR Rules Info Card */}
      <div className="glass-panel rounded-xl border border-indigo-500/20 p-4">
        <div className="flex items-start gap-3">
          <Shield className="w-4 h-4 text-indigo-400 mt-0.5 shrink-0" />
          <div className="text-[11px] text-slate-400 font-mono leading-relaxed space-y-1">
            <p className="text-indigo-300 font-bold mb-1">Indian Railways Operating Rules Applied</p>
            {isSingle ? (
              <>
                <p>• <span className="text-white">Single-track possession</span> — a loop can hold a train, but is not represented as a bypass around the blocked section.</p>
                <p>• <span className="text-white">Decision rule</span> — hold, queue or reschedule unless a separately connected physical bypass is found and validated.</p>
              </>
            ) : (
              <>
                <p>• <span className="text-white">Temporary Line Working (TSLW)</span> — trains use the clear line around the possession when a free simulated clearance interval exists.</p>
                <p>• <span className="text-white">Human check required</span> — route setting, signalling, capacity and operating authority remain with the controller.</p>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Train Assignment Table */}
      <TrainAssignmentTable
        assignments={data.train_assignments}
        onHover={setHoveredTrainIdx}
        hoveredIdx={hoveredTrainIdx}
      />
    </div>
  );
}
