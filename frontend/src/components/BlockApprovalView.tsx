import { useEffect, useState } from 'react';
import { ClipboardCheck, ShieldCheck, Train, AlertTriangle, FileCheck2, FileText } from 'lucide-react';
import { assessBlockApproval, downloadBlockApprovalPdf, getCorridors, recordApprovalDecision } from '../api/client';
import { useAuth } from '../contexts/AuthContext';

const blank = {
  block_id: 'BLK-REQ-001', block_date: '2026-09-08', start_time: '01:00', end_time: '03:00',
  corridor_id: '', track_ids: 'UP LINE', work_type: 'Track maintenance', block_type: 'TRACK',
  departments: 'ENGINEERING', work_purpose: '', detailed_work_description: '',
  protection_requirements: 'Track occupation and controller protection required',
  personnel_equipment_departments: 'P.Way gang', engineering_notes: '',
};

export default function BlockApprovalView() {
  const { user } = useAuth();
  const [form, setForm] = useState(blank);
  const [corridors, setCorridors] = useState<any[]>([]);
  const [assessment, setAssessment] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [decision, setDecision] = useState('APPROVED');
  const [reason, setReason] = useState('');

  useEffect(() => { getCorridors().then(r => { setCorridors(r.corridors || []); setForm(v => ({ ...v, corridor_id: r.corridors?.[0]?.corridor_id || '' })); }).catch(() => setError('Master corridor data is unavailable.')); }, []);
  const update = (key: string, value: string) => setForm(v => ({ ...v, [key]: value }));
  const assess = async () => {
    setBusy(true); setError(''); setAssessment(null);
    try {
      const response = await assessBlockApproval({ ...form, track_ids: form.track_ids.split(',').map(x => x.trim()).filter(Boolean), departments: form.departments.split(',').map(x => x.trim()).filter(Boolean), prepared_by: user?.display_name || 'Requester' });
      setAssessment(response);
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  };
  const saveDecision = async () => {
    if (!assessment || !reason.trim()) { setError('Provide an inspector reason or conditions before recording the decision.'); return; }
    setBusy(true); setError('');
    try { setAssessment(await recordApprovalDecision(assessment.assessment_id, { decision, inspector: user?.display_name || 'Inspector', reason_or_conditions: reason })); }
    catch (e: any) { setError(e.message); } finally { setBusy(false); }
  };

  return <div className="space-y-5 animate-in fade-in duration-300">
    <div className="flex items-start justify-between gap-4">
      <div><h2 className="text-xl font-extrabold text-white flex items-center gap-2"><ClipboardCheck className="w-5 h-5 text-cyan-400" />Block Approval Workflow</h2><p className="text-xs text-slate-500 mt-1">Requester work scope → system traffic assessment → human inspector decision. Affected trains are calculated server-side.</p></div>
      <span className="text-[9px] font-mono px-2 py-1 rounded border border-amber-500/30 text-amber-300 bg-amber-500/10">HUMAN APPROVAL REQUIRED</span>
    </div>
    <div className="grid xl:grid-cols-2 gap-5">
      <section className="glass-panel rounded-2xl p-5 border border-slate-700/60">
        <h3 className="text-sm font-bold text-white mb-4">1. Proposed work and block</h3>
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Block ID" value={form.block_id} onChange={v => update('block_id', v)} />
          <Field label="Block date" type="date" value={form.block_date} onChange={v => update('block_date', v)} />
          <Field label="Start time" type="time" value={form.start_time} onChange={v => update('start_time', v)} />
          <Field label="End time" type="time" value={form.end_time} onChange={v => update('end_time', v)} />
          <label className="sm:col-span-2 text-[10px] font-mono uppercase text-slate-500">Master corridor<select value={form.corridor_id} onChange={e => update('corridor_id', e.target.value)} className="input mt-1">{corridors.map(c => <option key={c.corridor_id} value={c.corridor_id}>{c.corridor_id} · {c.from_name} – {c.to_name} · {c.number_of_tracks} track(s)</option>)}</select></label>
          <Field label="Track(s) occupied (comma-separated)" value={form.track_ids} onChange={v => update('track_ids', v)} />
          <Field label="Departments (comma-separated)" value={form.departments} onChange={v => update('departments', v)} />
          <Field label="Work type" value={form.work_type} onChange={v => update('work_type', v)} />
          <Field label="Block type" value={form.block_type} onChange={v => update('block_type', v)} />
          <Area label="Purpose of block" value={form.work_purpose} onChange={v => update('work_purpose', v)} />
          <Area label="Detailed work description" value={form.detailed_work_description} onChange={v => update('detailed_work_description', v)} />
          <Area label="Protection / isolation" value={form.protection_requirements} onChange={v => update('protection_requirements', v)} />
          <Area label="Personnel / equipment" value={form.personnel_equipment_departments} onChange={v => update('personnel_equipment_departments', v)} />
        </div>
        <button onClick={assess} disabled={busy || !form.corridor_id} className="mt-5 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 text-xs font-bold flex items-center gap-2 disabled:opacity-50"><Train className="w-4 h-4" />{busy ? 'Calculating…' : '2. Calculate affected trains'}</button>
        {error && <p className="mt-3 text-xs text-rose-300 flex gap-1.5"><AlertTriangle className="w-4 h-4 flex-shrink-0" />{error}</p>}
      </section>
      <section className="glass-panel rounded-2xl p-5 border border-slate-700/60">
        <h3 className="text-sm font-bold text-white mb-1">2. Traffic assessment and inspector review</h3>
        {!assessment ? <p className="text-xs text-slate-500 mt-4">Complete the requester inputs and calculate the impact. The system will use the selected master corridor and date-aware timetable movements; train details cannot be entered here.</p> : <>
          <div className="grid grid-cols-3 gap-2 my-4">
            <Metric label="Affected trains" value={assessment.affected_trains.length} /><Metric label="In window" value={assessment.trains_in_window} /><Metric label="Train cost" value={assessment.train_cost.toFixed(1)} />
          </div>
          <div className="rounded-xl border border-amber-500/25 overflow-hidden mb-4"><div className="px-3 py-2 bg-amber-500/10 text-[10px] font-mono text-amber-300 uppercase tracking-widest">Affected trains — cost traceability</div><div className="max-h-64 overflow-y-auto divide-y divide-slate-800">{assessment.affected_trains.length ? assessment.affected_trains.map((t: any) => <div key={t.movement_id} className="p-3 text-[11px] grid grid-cols-[1fr_auto] gap-2"><div><div className="font-semibold text-white">{t.train_no} <span className="font-normal text-slate-400">{t.train_name}</span></div><div className="text-slate-500 font-mono mt-0.5">{t.scheduled_time} · {t.direction} · {t.impact_type} · {t.operational_action}</div></div><div className="font-mono text-amber-300 self-center">{t.cost_contribution.toFixed(1)}</div></div>) : <p className="p-3 text-xs text-slate-500">No cost-contributing movements were identified.</p>}</div></div>
          <p className="text-[10px] text-slate-500 mb-4">Formula: {assessment.train_cost_formula}</p>
          <button
            onClick={async () => {
              try {
                await downloadBlockApprovalPdf(assessment.block_id || form.block_id);
              } catch (e: any) {
                setError(e.message || 'PDF generation failed');
              }
            }}
            disabled={busy || assessment.validation_status !== 'VALID'}
            className="px-3 py-2 rounded-lg border border-cyan-500/40 bg-cyan-500/5 hover:bg-cyan-500/15 text-cyan-300 text-xs font-semibold flex gap-2 items-center transition-all"
          >
            <FileText className="w-4 h-4" />
            Generate formal PDF
          </button>
          <div className="mt-5 pt-4 border-t border-slate-800"><div className="text-[10px] font-mono uppercase tracking-widest text-slate-500 mb-2">3. Inspector decision</div><select value={decision} onChange={e => setDecision(e.target.value)} className="input mb-2"><option value="APPROVED">Approve</option><option value="APPROVED_WITH_CONDITIONS">Approve with conditions</option><option value="RETURNED_FOR_REVISION">Return for revision</option><option value="REJECTED">Reject</option></select><textarea value={reason} onChange={e => setReason(e.target.value)} placeholder="Decision reason or conditions" className="input min-h-16" /><button onClick={saveDecision} disabled={busy} className="mt-2 px-3 py-2 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs font-semibold flex items-center gap-2"><ShieldCheck className="w-4 h-4" />Record decision</button>{assessment.decision && <p className="mt-2 text-xs text-emerald-300 flex gap-1"><FileCheck2 className="w-4 h-4" />{assessment.decision.decision} by {assessment.decision.inspector}</p>}</div>
        </>}
      </section>
    </div>
  </div>;
}

function Field({ label, value, onChange, type = 'text' }: { label: string; value: string; onChange: (value: string) => void; type?: string }) { return <label className="text-[10px] font-mono uppercase text-slate-500">{label}<input type={type} value={value} onChange={e => onChange(e.target.value)} className="input mt-1" /></label>; }
function Area({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) { return <label className="sm:col-span-2 text-[10px] font-mono uppercase text-slate-500">{label}<textarea value={value} onChange={e => onChange(e.target.value)} className="input min-h-16 mt-1" /></label>; }
function Metric({ label, value }: { label: string; value: string | number }) { return <div className="rounded-lg bg-slate-900 border border-slate-800 p-2"><div className="text-[8px] font-mono uppercase text-slate-500">{label}</div><div className="font-mono text-lg font-bold text-white">{value}</div></div>; }
