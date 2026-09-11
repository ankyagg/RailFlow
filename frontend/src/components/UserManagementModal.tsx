import React, { useState } from 'react';
import { AlertCircle, Check, Eye, EyeOff, ShieldPlus, X } from 'lucide-react';
import { createUser } from '../api/client';

interface UserManagementModalProps {
  onClose: () => void;
}

const roles = [
  ['ENGINEERING', 'P.Way / Engineering Officer'],
  ['S_AND_T', 'Signal & Telecom Inspector'],
  ['TRACTION', 'OHE / Traction Distribution Engineer'],
  ['COA_TRAFFIC', 'Chief Operations Controller'],
  ['ADMIN', 'Divisional Railway Manager (Admin)'],
] as const;

export default function UserManagementModal({ onClose }: UserManagementModalProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [designation, setDesignation] = useState('');
  const [role, setRole] = useState('ENGINEERING');
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const payload = { username, password, role, display_name: displayName, designation };
      const user = await createUser(payload);
      setCreated(user.username);
      setUsername(''); setPassword(''); setDisplayName(''); setDesignation('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create user.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-slate-950/85 backdrop-blur-sm" onClick={onClose}>
      <form onSubmit={submit} onClick={event => event.stopPropagation()}
        className="w-full max-w-lg rounded-2xl border border-cyan-500/25 bg-slate-950 shadow-2xl shadow-black/50 overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2">
            <ShieldPlus className="w-5 h-5 text-cyan-400" />
            <div><h2 className="text-sm font-bold text-white">Add platform user</h2><p className="text-[10px] text-slate-500">Stored securely in the users table</p></div>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 text-slate-500 hover:text-white rounded-lg hover:bg-slate-800"><X className="w-4 h-4" /></button>
        </div>
        <div className="p-5 space-y-4">
          {error && <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"><AlertCircle className="w-4 h-4" />{error}</div>}
          {created && <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-300"><Check className="w-4 h-4" />User {created} created successfully.</div>}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="text-[10px] text-slate-400">Username<input required minLength={3} maxLength={64} pattern="[A-Za-z0-9_.-]+" value={username} onChange={event => setUsername(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white outline-none focus:border-cyan-400" /></label>
            <label className="text-[10px] text-slate-400">Display name<input required minLength={2} value={displayName} onChange={event => setDisplayName(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white outline-none focus:border-cyan-400" /></label>
            <label className="text-[10px] text-slate-400">Designation<input value={designation} onChange={event => setDesignation(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white outline-none focus:border-cyan-400" /></label>
            <label className="text-[10px] text-slate-400">Role<select value={role} onChange={event => setRole(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white outline-none focus:border-cyan-400">{roles.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label className="text-[10px] text-slate-400 sm:col-span-2">Password (minimum 8 characters)<span className="relative block mt-1"><input required minLength={8} maxLength={128} type={showPassword ? 'text' : 'password'} value={password} onChange={event => setPassword(event.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 pr-10 text-xs text-white outline-none focus:border-cyan-400" /><button type="button" onClick={() => setShowPassword(value => !value)} className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white">{showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}</button></span></label>
          </div>
          <div className="flex justify-end gap-2 pt-2"><button type="button" onClick={onClose} className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-400 hover:text-white">Cancel</button><button disabled={busy} className="rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-bold text-slate-950 disabled:opacity-50">{busy ? 'Creating…' : 'Create user'}</button></div>
        </div>
      </form>
    </div>
  );
}