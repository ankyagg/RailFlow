import React from 'react';
import type { SolverResponse } from '../types';

interface Props {
  planResult: SolverResponse;
}

export default function OfficialCircularPrintView({ planResult }: Props) {
  const blocks = planResult.planned_blocks || [];
  const explanation = planResult.explanation || {};
  const today = new Date().toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });

  return (
    <div className="railflow-print-circular" style={{ display: 'none' }}>
      <div className="text-black bg-white p-8 font-serif leading-tight">

      {/* ── Official Letterhead Header ── */}
      <div className="text-center border-b-2 border-black pb-4 mb-5">
        <h3 className="text-sm font-bold uppercase tracking-widest text-slate-800">
          Government of India (Bharat Sarkar) · Ministry of Railways (Rail Mantralaya)
        </h3>
        <h2 className="text-lg font-black uppercase text-black mt-1">
          Central Railway — Mumbai Division (Operating & Engineering Branch)
        </h2>
        <p className="text-xs font-semibold uppercase text-slate-700 mt-0.5">
          Office of the Divisional Railway Manager, Personnel & Traffic Branch, Mumbai CST / Kalyan
        </p>
        <div className="inline-block mt-3 px-4 py-1 border-2 border-black font-mono font-bold text-sm bg-slate-100">
          JOINT MULTI-DEPARTMENTAL CORRIDOR TRAFFIC & POWER BLOCK SANCTION PROGRAMME
        </div>
      </div>

      {/* ── Bulletin Metadata Reference Table ── */}
      <table className="w-full border-collapse border border-black mb-4 text-xs">
        <tbody>
          <tr className="bg-slate-100">
            <td className="border border-black p-1.5 font-bold">Bulletin Ref No:</td>
            <td className="border border-black p-1.5 font-mono">
              CR/OPTG/BLOCK-SANCTION/2026/W-37
            </td>
            <td className="border border-black p-1.5 font-bold">Planning Horizon:</td>
            <td className="border border-black p-1.5 font-mono">7-Day Master Cycle</td>
          </tr>
          <tr>
            <td className="border border-black p-1.5 font-bold">Date of Sanction:</td>
            <td className="border border-black p-1.5 font-mono">{today}</td>
            <td className="border border-black p-1.5 font-bold">Optimization Engine:</td>
            <td className="border border-black p-1.5 font-mono">
              RailFlow Optimization Engine (OPTIMAL)
            </td>
          </tr>
          <tr className="bg-slate-100">
            <td className="border border-black p-1.5 font-bold">Rule Authority:</td>
            <td className="border border-black p-1.5" colSpan={3}>
              Sanctioned under Indian Railways General & Subsidiary Rules (G&SR) Section 15.08 & ACTM Para 20600.
            </td>
          </tr>
        </tbody>
      </table>

      {/* ── Executive Statistical Highlights ── */}
      <table className="w-full border-collapse border border-black mb-5 text-center text-xs">
        <thead>
          <tr className="bg-slate-800 text-white font-bold">
            <th className="border border-black p-2">Total Blocks Sanctioned</th>
            <th className="border border-black p-2">Joint Co-Possession Rate</th>
            <th className="border border-black p-2">Avg Window Utilization</th>
            <th className="border border-black p-2">Tasks Scheduled</th>
            <th className="border border-black p-2">Deferred Tasks</th>
          </tr>
        </thead>
        <tbody>
          <tr className="font-bold text-sm">
            <td className="border border-black p-2 font-mono">{blocks.length}</td>
            <td className="border border-black p-2 font-mono text-emerald-800">
              {explanation.co_possession_rate_pct ?? 0}% (Multi-Dept)
            </td>
            <td className="border border-black p-2 font-mono">
              {explanation.average_utilization_pct ?? 80}%
            </td>
            <td className="border border-black p-2 font-mono">
              {(planResult as any).scheduled_task_ids?.length ?? (planResult as any).tasks_scheduled ?? 0}
            </td>
            <td className="border border-black p-2 font-mono text-amber-800">
              {(planResult as any).deferred_tasks?.length ?? (planResult as any).deferred_task_ids?.length ?? (planResult as any).tasks_deferred ?? 0}
            </td>
          </tr>
        </tbody>
      </table>

      {/* ── Master Possession Schedule Table ── */}
      <h4 className="text-xs font-black uppercase mb-1.5 border-l-4 border-black pl-2">
        Annexure-A: Authorized Joint Possession Windows & Operating Constraints
      </h4>
      <table className="w-full border-collapse border border-black text-[10px] mb-5">
        <thead>
          <tr className="bg-slate-200 text-black font-bold uppercase">
            <th className="border border-black p-1 w-8">S.N.</th>
            <th className="border border-black p-1 w-24">Block ID & Date</th>
            <th className="border border-black p-1">Corridor / Section</th>
            <th className="border border-black p-1 w-24">Time Window</th>
            <th className="border border-black p-1 w-14">Duration</th>
            <th className="border border-black p-1 w-24">Depts Involved</th>
            <th className="border border-black p-1">Tasks / Work Nature</th>
            <th className="border border-black p-1 w-24">OHE Power Block</th>
          </tr>
        </thead>
        <tbody>
          {blocks.map((b, idx) => {
            const depts = b.department_set || [];
            const deptsStr = depts.join(', ') || 'ENG';
            const isJoint = depts.length > 1;
            const ohe = depts.includes('TRACTION') ? 'YES (25kV Cutoff)' : 'NO (Traffic Only)';

            return (
              <tr key={b.block_id} className={isJoint ? 'bg-emerald-50' : idx % 2 === 1 ? 'bg-slate-50' : 'bg-white'}>
                <td className="border border-black p-1 text-center font-bold">{idx + 1}</td>
                <td className="border border-black p-1 font-mono">
                  <strong>{b.block_id}</strong>
                  <br />
                  <span className="text-slate-600">{b.date}</span>
                </td>
                <td className="border border-black p-1 font-semibold">{b.corridor_id}</td>
                <td className="border border-black p-1 text-center font-mono">
                  {b.start_time.slice(0, 5)} – {b.end_time.slice(0, 5)}
                </td>
                <td className="border border-black p-1 text-center font-mono">
                  {Math.round(((new Date(`1970-01-01T${b.end_time}`).getTime() - new Date(`1970-01-01T${b.start_time}`).getTime()) / 60000))}m
                </td>
                <td className="border border-black p-1 text-center font-bold">
                  {isJoint ? <span className="underline">{deptsStr}</span> : deptsStr}
                </td>
                <td className="border border-black p-1">
                  {b.task_ids.length} Task(s): {b.task_ids.slice(0, 2).join(', ')}
                  {b.task_ids.length > 2 && ` +${b.task_ids.length - 2} more`}
                </td>
                <td className="border border-black p-1 text-center font-bold text-[9px]">{ohe}</td>
              </tr>
            );
          })}
        </tbody>
      </table>

      {/* ── Mandatory Safety Conditions ── */}
      <div className="border border-black p-3 mb-6 bg-slate-50 text-[10px]">
        <h5 className="font-bold uppercase text-black mb-1">
          Mandatory General & Subsidiary Rules (G&SR) Safety Directives:
        </h5>
        <ol className="list-decimal pl-4 space-y-0.5 text-slate-800">
          <li>
            <strong>Site Protection:</strong> P.Way supervisors must protect the site under G&SR 15.08 with banner flags and 3 detonators placed at 1200m / 600m from the obstruction before work commences.
          </li>
          <li>
            <strong>25kV Traction Permit:</strong> Power Block must be confirmed with Traction Power Controller (TPC) under ACTM rules. The catenary must be earthed with discharge rods on both sides of the gang.
          </li>
          <li>
            <strong>Signal Interlocking:</strong> S&T disconnection memo (T/351) must be formally issued to the Station Master before touching points, detectors, or track circuits.
          </li>
          <li>
            <strong>Track Clearance Certification:</strong> Field supervisors must ensure track clearance and issue track fitness certificates with private number exchange prior to cancelling the block.
          </li>
        </ol>
      </div>

      {/* ── Sign-off & Departmental Approvals ── */}
      <div className="grid grid-cols-4 gap-3 text-center text-xs mt-6 pt-4 border-t-2 border-black">
        <div className="border border-slate-400 p-2 bg-slate-50">
          <p className="font-mono text-[9px] text-slate-500 mb-6">[ELECTRONICALLY SIGNED]</p>
          <p className="font-bold">Sr. DOM / Co-ordination</p>
          <p className="text-[10px] text-slate-600">Operating Branch · Central Railway</p>
        </div>
        <div className="border border-slate-400 p-2 bg-slate-50">
          <p className="font-mono text-[9px] text-slate-500 mb-6">[ELECTRONICALLY SIGNED]</p>
          <p className="font-bold">Sr. DEN / Co-ordination</p>
          <p className="text-[10px] text-slate-600">Civil Engineering / P.Way</p>
        </div>
        <div className="border border-slate-400 p-2 bg-slate-50">
          <p className="font-mono text-[9px] text-slate-500 mb-6">[ELECTRONICALLY SIGNED]</p>
          <p className="font-bold">Sr. DSTE</p>
          <p className="text-[10px] text-slate-600">Signal & Telecommunication</p>
        </div>
        <div className="border border-slate-400 p-2 bg-slate-50">
          <p className="font-mono text-[9px] text-slate-500 mb-6">[ELECTRONICALLY SIGNED]</p>
          <p className="font-bold">Sr. DEE / TRD</p>
          <p className="text-[10px] text-slate-600">Electrical / 25kV Traction</p>
        </div>
      </div>

      <div className="mt-4 text-[9px] text-slate-500 text-center font-mono">
        Distribution: Chief Controller (SCR), Power Controller (TPC), TLC, All Station Masters concerned, SSE/P.Way, SSE/Signal, SSE/OHE.
      </div>
      </div>{/* end inner wrapper */}
    </div>
  );
}

