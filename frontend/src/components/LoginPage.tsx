import React, { useState, useEffect, useRef } from 'react';
import { useAuth } from '../contexts/AuthContext';
import {
  Train, Wrench, Radio, Zap, Shield,
  LogIn, Eye, EyeOff, AlertCircle, Sparkles, User, Lock, ChevronRight, ShieldPlus,
} from 'lucide-react';
import UserManagementModal from './UserManagementModal';

// ─── Role card data ────────────────────────────────────────────────────────
interface RoleCard {
  username: string; password: string; role: string;
  label: string; designation: string; displayName: string;
  icon: React.ReactNode; color: string; borderColor: string;
  bgColor: string; gradient: string; systems: string[];
  accentHex: string;
}

const ROLE_CARDS: RoleCard[] = [
  {
    username: 'eng_officer', password: 'railflow123', role: 'ENGINEERING',
    label: 'Engineering', designation: 'Sr. Section Engineer (P.Way)',
    displayName: 'Rajesh Kumar', icon: <Wrench className="w-5 h-5" />,
    color: 'text-cyan-400', borderColor: 'border-cyan-500/40 hover:border-cyan-300/70',
    bgColor: 'bg-cyan-500/10', gradient: 'from-cyan-600/20 to-cyan-900/10',
    systems: ['Dashboard', 'TMS'], accentHex: '#22d3ee',
  },
  {
    username: 'snt_inspector', password: 'railflow123', role: 'S_AND_T',
    label: 'Signal & Telecom', designation: 'Signal Inspector Grade-I',
    displayName: 'Priya Sharma', icon: <Radio className="w-5 h-5" />,
    color: 'text-purple-400', borderColor: 'border-purple-500/40 hover:border-purple-300/70',
    bgColor: 'bg-purple-500/10', gradient: 'from-purple-600/20 to-purple-900/10',
    systems: ['Dashboard', 'SMMS'], accentHex: '#c084fc',
  },
  {
    username: 'trd_engineer', password: 'railflow123', role: 'TRACTION',
    label: 'Traction / OHE', designation: 'Asst. Electrical Engineer (OHE)',
    displayName: 'Amit Patil', icon: <Zap className="w-5 h-5" />,
    color: 'text-amber-400', borderColor: 'border-amber-500/40 hover:border-amber-300/70',
    bgColor: 'bg-amber-500/10', gradient: 'from-amber-600/20 to-amber-900/10',
    systems: ['Dashboard', 'TDMS'], accentHex: '#fbbf24',
  },
  {
    username: 'coa_controller', password: 'railflow123', role: 'COA_TRAFFIC',
    label: 'Traffic Operations', designation: 'Chief Operations Manager',
    displayName: 'Suresh Iyer', icon: <Train className="w-5 h-5" />,
    color: 'text-emerald-400', borderColor: 'border-emerald-500/40 hover:border-emerald-300/70',
    bgColor: 'bg-emerald-500/10', gradient: 'from-emerald-600/20 to-emerald-900/10',
    systems: ['Dashboard', 'COA'], accentHex: '#34d399',
  },
  {
    username: 'admin', password: 'admin123', role: 'ADMIN',
    label: 'DRM — All Systems', designation: 'Divisional Railway Manager',
    displayName: 'Dr. Meera Joshi', icon: <Shield className="w-5 h-5" />,
    color: 'text-rose-400', borderColor: 'border-rose-500/40 hover:border-rose-300/70',
    bgColor: 'bg-rose-500/10', gradient: 'from-rose-600/20 to-rose-900/10',
    systems: ['All Systems'], accentHex: '#fb7185',
  },
];

// ─── Animated train track SVG ──────────────────────────────────────────────
function TrainTrack({ progress }: { progress: number }) {
  const trackW = 600;
  const trainX = -80 + (trackW + 120) * progress;

  return (
    <div className="relative w-full overflow-hidden" style={{ height: 56 }}>
      {/* Track rails */}
      <svg width="100%" height="56" viewBox={`0 0 ${trackW} 56`} preserveAspectRatio="none">
        {/* Sleepers */}
        {Array.from({ length: 24 }).map((_, i) => (
          <rect key={i} x={i * 26} y={30} width={14} height={6}
            rx={1} fill="rgba(100,116,139,0.5)" />
        ))}
        {/* Top rail */}
        <rect x={0} y={28} width={trackW} height={3} rx={1}
          fill="url(#railGrad)" />
        {/* Bottom rail */}
        <rect x={0} y={38} width={trackW} height={3} rx={1}
          fill="url(#railGrad)" />
        <defs>
          <linearGradient id="railGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="rgba(56,189,248,0.0)" />
            <stop offset="20%" stopColor="rgba(56,189,248,0.9)" />
            <stop offset="80%" stopColor="rgba(56,189,248,0.9)" />
            <stop offset="100%" stopColor="rgba(56,189,248,0.0)" />
          </linearGradient>
        </defs>

        {/* Locomotive */}
        <g transform={`translate(${trainX}, 8)`}>
          {/* Speed lines behind */}
          {[0, 6, 12].map(dy => (
            <line key={dy} x1={-30} y1={10 + dy} x2={-5} y2={10 + dy}
              stroke="rgba(56,189,248,0.4)" strokeWidth={1.5}
              strokeLinecap="round" />
          ))}
          {/* Body */}
          <rect x={0} y={4} width={72} height={22} rx={4}
            fill="#0f172a" stroke="rgba(56,189,248,0.8)" strokeWidth={1.5} />
          {/* Cab */}
          <rect x={48} y={0} width={24} height={26} rx={3}
            fill="#1e293b" stroke="rgba(56,189,248,0.6)" strokeWidth={1} />
          {/* Window */}
          <rect x={52} y={4} width={14} height={10} rx={2}
            fill="rgba(56,189,248,0.25)" stroke="rgba(56,189,248,0.5)" strokeWidth={1} />
          {/* Headlight glow */}
          <circle cx={72} cy={13} r={5} fill="rgba(250,204,21,0.9)" />
          <circle cx={72} cy={13} r={9} fill="rgba(250,204,21,0.15)" />
          {/* Wheels */}
          {[10, 28, 46, 62].map(wx => (
            <circle key={wx} cx={wx} cy={27} r={4}
              fill="#334155" stroke="rgba(56,189,248,0.6)" strokeWidth={1.5} />
          ))}
          {/* Pantograph */}
          <line x1={20} y1={4} x2={20} y2={-10}
            stroke="rgba(56,189,248,0.6)" strokeWidth={1.5} />
          <line x1={20} y1={-10} x2={40} y2={-10}
            stroke="rgba(56,189,248,0.6)" strokeWidth={1.5} />
          <line x1={40} y1={-10} x2={40} y2={4}
            stroke="rgba(56,189,248,0.6)" strokeWidth={1.5} />
        </g>
      </svg>

      {/* Glowing rail sheen */}
      <div className="absolute bottom-0 left-0 right-0 h-px"
        style={{ background: 'linear-gradient(90deg, transparent, rgba(56,189,248,0.4), transparent)' }} />
    </div>
  );
}

// ─── Signal light component ────────────────────────────────────────────────
function SignalLight({ active }: { active: boolean }) {
  return (
    <div className="flex flex-col items-center gap-1 mr-4">
      <div className={`w-3 h-3 rounded-full border transition-all duration-700 ${active ? 'bg-red-500 border-red-300 shadow-[0_0_8px_2px_rgba(239,68,68,0.6)]' : 'bg-red-900/40 border-red-900/40'}`} />
      <div className={`w-3 h-3 rounded-full border transition-all duration-700 ${active ? 'bg-amber-400 border-amber-200 shadow-[0_0_8px_2px_rgba(251,191,36,0.6)]' : 'bg-amber-900/40 border-amber-900/40'}`} style={{ transitionDelay: '0.2s' }} />
      <div className={`w-3 h-3 rounded-full border transition-all duration-700 ${active ? 'bg-emerald-400 border-emerald-200 shadow-[0_0_8px_2px_rgba(52,211,153,0.6)]' : 'bg-emerald-900/40 border-emerald-900/40'}`} style={{ transitionDelay: '0.4s' }} />
    </div>
  );
}

// ─── Main component ────────────────────────────────────────────────────────
export default function LoginPage() {
  const { login, error, isLoading } = useAuth();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [shake, setShake] = useState(false);
  const [loginMode, setLoginMode] = useState<'form' | 'quick'>('quick');
  const [currentTime, setCurrentTime] = useState(
    new Date().toLocaleTimeString('en-IN', { hour12: false })
  );
  const [showUserManagement, setShowUserManagement] = useState(false);
  const [authenticatingUser, setAuthenticatingUser] = useState<string | null>(null);

  // Intro animation state
  const [phase, setPhase] = useState<'loading' | 'ready'>('ready');
  const [trainProgress, setTrainProgress] = useState(1);
  const [visibleCards, setVisibleCards] = useState<number[]>([0, 1, 2, 3, 4]);
  const [loadingText, setLoadingText] = useState('All systems operational ✓');
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number | null>(null);
  const TRAIN_DURATION = 1000; // ms

  // Live clock
  useEffect(() => {
    const t = setInterval(
      () => setCurrentTime(new Date().toLocaleTimeString('en-IN', { hour12: false })),
      1000
    );
    return () => clearInterval(t);
  }, []);

  // Shake on error
  useEffect(() => {
    if (error) {
      setShake(true);
      const t = setTimeout(() => setShake(false), 600);
      return () => clearTimeout(t);
    }
  }, [error]);

  // Train animation on mount (runs as visual polish without delaying card interaction)
  useEffect(() => {
    setTrainProgress(0);
    const animate = (ts: number) => {
      if (!startRef.current) startRef.current = ts;
      const elapsed = ts - startRef.current;
      const p = Math.min(elapsed / TRAIN_DURATION, 1);
      const eased = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
      setTrainProgress(eased);
      if (p < 1) {
        rafRef.current = requestAnimationFrame(animate);
      } else {
        setPhase('ready');
        setLoadingText('All systems operational ✓');
      }
    };
    rafRef.current = requestAnimationFrame(animate);
    return () => { if (rafRef.current) cancelAnimationFrame(rafRef.current); };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try { await login(username, password); } catch { /* handled */ }
  };

  const handleQuickLogin = async (card: RoleCard) => {
    setAuthenticatingUser(card.username);
    try {
      await login(card.username, card.password);
    } catch {
      /* handled */
    } finally {
      setAuthenticatingUser(null);
    }
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center p-4 relative overflow-hidden"
      style={{ background: 'radial-gradient(ellipse 80% 60% at 50% 0%, rgba(14,27,57,0.9) 0%, #020617 100%)' }}>

      {/* ── Background ── */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        {/* Grid */}
        <div className="absolute inset-0 opacity-[0.03]"
          style={{
            backgroundImage: `linear-gradient(rgba(56,189,248,0.3) 1px, transparent 1px),
              linear-gradient(90deg, rgba(56,189,248,0.3) 1px, transparent 1px)`,
            backgroundSize: '60px 60px',
          }} />
        {/* Glow orbs */}
        <div className="absolute top-1/4 left-1/4 w-96 h-96 rounded-full bg-cyan-500/10 blur-3xl animate-pulse" />
        <div className="absolute bottom-1/4 right-1/4 w-80 h-80 rounded-full bg-indigo-500/8 blur-3xl animate-pulse" style={{ animationDelay: '1s' }} />
        <div className="absolute top-3/4 left-1/2 w-64 h-64 rounded-full bg-blue-500/6 blur-3xl animate-pulse" style={{ animationDelay: '2s' }} />
        {/* Horizontal scan line */}
        <div className="absolute left-0 right-0 h-px bg-gradient-to-r from-transparent via-cyan-500/20 to-transparent animate-pulse" style={{ top: '40%' }} />
      </div>

      <div className="relative z-10 w-full max-w-5xl">

        {/* ── Header ── */}
        <div className="text-center mb-6">
          <div className="flex justify-center mb-4">
            <div className="relative">
              <div className="w-28 h-28 rounded-3xl bg-white flex items-center justify-center shadow-2xl shadow-white/10 border border-white/80 p-1.5">
                <img src="/RailFlow%20logo%20bg%20rmvd.png" alt="RailFlow" className="w-full h-full object-contain" />
              </div>
              <span className="absolute -bottom-1 -right-1 flex h-4 w-4">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-4 w-4 bg-emerald-500 border-2 border-slate-950" />
              </span>
            </div>
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white">
            Rail<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 to-blue-400">Flow</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1 font-medium">
            AI-Powered Automatic Block Planning • Indian Railways
          </p>
          <div className="flex items-center justify-center gap-3 mt-3">
            <span className="px-2.5 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/30">
              SIH 26027
            </span>
            <span className="px-2.5 py-0.5 rounded text-[10px] font-mono text-slate-400 bg-slate-900 border border-slate-800">
              {currentTime} IST
            </span>
          </div>
        </div>

        {/* ── Animated train track & loading strip ── */}
        <div className="mb-6 px-2">
          <div className="flex items-center">
            <SignalLight active={phase === 'ready'} />
            <div className="flex-1">
              <TrainTrack progress={trainProgress} />
              {/* Loading status bar */}
              <div className="mt-1 flex items-center justify-between">
                <span className="text-[10px] font-mono text-slate-500 truncate max-w-xs">
                  {loadingText}
                </span>
                <span className="text-[10px] font-mono text-cyan-500 ml-2 shrink-0">
                  {phase === 'ready'
                    ? 'READY'
                    : `${Math.round(trainProgress * 100)}%`}
                </span>
              </div>
              {/* Progress bar */}
              <div className="mt-1 h-0.5 bg-slate-800 rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-100"
                  style={{
                    width: phase === 'ready' ? '100%' : `${Math.round(trainProgress * 100)}%`,
                    background: 'linear-gradient(90deg, #0891b2, #38bdf8)',
                    boxShadow: '0 0 8px rgba(56,189,248,0.6)',
                  }} />
              </div>
            </div>
            <SignalLight active={phase === 'ready'} />
          </div>
        </div>

        {/* ── Mode toggle ── */}
        <div className="flex justify-center mb-6">
          <div className="inline-flex rounded-xl bg-slate-900/80 border border-slate-800 p-1">
            <button onClick={() => setLoginMode('quick')}
              className={`px-4 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                loginMode === 'quick'
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}>
              <Sparkles className="w-3.5 h-3.5 inline mr-1.5" />
              Quick Role Login
            </button>
            <button onClick={() => setLoginMode('form')}
              className={`px-4 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                loginMode === 'form'
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}>
              <Lock className="w-3.5 h-3.5 inline mr-1.5" />
              Manual Login
            </button>
          </div>
        </div>

        <div className="flex justify-center -mt-2 mb-5">
          <button type="button" onClick={() => setShowUserManagement(true)}
            className="flex items-center gap-1.5 rounded-lg border border-slate-800 px-3 py-1.5 text-[10px] font-semibold text-slate-500 hover:border-cyan-500/40 hover:text-cyan-300 transition-colors">
            <ShieldPlus className="w-3.5 h-3.5" /> Create account
          </button>
        </div>

        {/* Error banner */}
        {error && (
          <div className="max-w-md mx-auto mb-4 px-4 py-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

        {/* ── Quick Role Login — staggered card reveal ── */}
        {loginMode === 'quick' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {ROLE_CARDS.map((card, i) => {
              const visible = visibleCards.includes(i);
              return (
                <div
                  key={card.username}
                  style={{
                    opacity: visible ? 1 : 0,
                    transform: visible ? 'translateY(0) scale(1)' : 'translateY(32px) scale(0.92)',
                    transition: 'opacity 0.45s cubic-bezier(0.16,1,0.3,1), transform 0.45s cubic-bezier(0.16,1,0.3,1)',
                  }}>
                  <button
                    onClick={() => handleQuickLogin(card)}
                    disabled={isLoading || !visible}
                    className={`w-full glass-panel p-5 rounded-2xl text-left cursor-pointer transition-all border ${card.borderColor} ${
                      authenticatingUser === card.username ? 'ring-2 ring-cyan-400/60 shadow-lg shadow-cyan-500/20' : ''
                    } group disabled:opacity-60 disabled:cursor-wait relative overflow-hidden`}
                    style={{ background: `linear-gradient(135deg, ${card.accentHex}08, rgba(15,23,42,0.8))` }}>

                    {/* Subtle corner glow */}
                    <div className="absolute top-0 right-0 w-20 h-20 rounded-full blur-2xl pointer-events-none transition-opacity opacity-0 group-hover:opacity-100"
                      style={{ background: `${card.accentHex}20` }} />

                    {/* Sequence badge */}
                    <div className="absolute top-2 right-2 text-[9px] font-mono text-slate-700">
                      {String(i + 1).padStart(2, '0')}
                    </div>

                    {/* Icon */}
                    <div className={`p-3 rounded-xl ${card.bgColor} ${card.color} w-fit mb-3 group-hover:scale-110 transition-transform`}>
                      {card.icon}
                    </div>

                    {/* Label */}
                    <h3 className={`text-sm font-bold text-white group-hover:${card.color} transition-colors mb-0.5`}>
                      {card.label}
                    </h3>
                    <p className="text-[11px] text-slate-400 mb-3">{card.designation}</p>

                    <div className="space-y-1.5 pt-3 border-t border-slate-800/80">
                      <div className="flex items-center gap-1.5 text-[10px] text-slate-500">
                        <User className="w-3 h-3" />
                        <span className="font-mono">{card.displayName}</span>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {card.systems.map(s => (
                          <span key={s}
                            className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold ${card.bgColor} ${card.color}`}>
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="mt-3 pt-2 border-t border-slate-800/80 flex items-center justify-between">
                      {/* Mini track indicator */}
                      <div className="flex items-center gap-0.5">
                        {[...Array(3)].map((_, d) => (
                          <div key={d} className="w-4 h-0.5 rounded-full bg-slate-800 overflow-hidden">
                            <div className={`h-full rounded-full ${card.bgColor} ${
                              authenticatingUser === card.username ? 'opacity-100 animate-pulse' : 'opacity-0 group-hover:opacity-100'
                            } transition-opacity`}
                              style={{ transitionDelay: `${d * 60}ms` }} />
                          </div>
                        ))}
                      </div>
                      {authenticatingUser === card.username ? (
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-cyan-300">
                          <div className="w-3 h-3 border-2 border-cyan-400/30 border-t-cyan-400 rounded-full animate-spin" />
                          <span>Signing in…</span>
                        </div>
                      ) : (
                        <div className="flex items-center gap-1 text-xs font-semibold opacity-0 group-hover:opacity-100 transition-opacity">
                          <span className={card.color}>Enter</span>
                          <ChevronRight className={`w-3.5 h-3.5 ${card.color}`} />
                        </div>
                      )}
                    </div>
                  </button>
                </div>
              );
            })}
          </div>
        )}

        {/* ── Manual Login Form ── */}
        {loginMode === 'form' && (
          <div className="max-w-md mx-auto" style={{ animation: 'fadeSlideUp 0.4s cubic-bezier(0.16,1,0.3,1)' }}>
            <div className={`glass-panel p-8 rounded-2xl border border-white/10 ${shake ? 'animate-shake' : ''}`}>
              <div className="text-center mb-6">
                <div className="w-12 h-12 rounded-xl bg-slate-800 border border-slate-700 flex items-center justify-center mx-auto mb-3">
                  <LogIn className="w-5 h-5 text-cyan-400" />
                </div>
                <h2 className="text-lg font-bold text-white">Sign In to RailFlow</h2>
                <p className="text-xs text-slate-400 mt-1">Enter your department credentials</p>
              </div>

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                    Username
                  </label>
                  <div className="relative">
                    <User className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                    <input id="login-username" type="text" value={username}
                      onChange={e => setUsername(e.target.value)}
                      placeholder="e.g. eng_officer" autoComplete="username"
                      className="w-full pl-10 pr-4 py-3 rounded-xl bg-slate-900/80 border border-slate-800 text-white text-sm placeholder-slate-600 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/20 transition-all" />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                    <input id="login-password" type={showPassword ? 'text' : 'password'}
                      value={password} onChange={e => setPassword(e.target.value)}
                      placeholder="••••••••" autoComplete="current-password"
                      className="w-full pl-10 pr-12 py-3 rounded-xl bg-slate-900/80 border border-slate-800 text-white text-sm placeholder-slate-600 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/20 transition-all" />
                    <button type="button" onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300 cursor-pointer">
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <button type="submit"
                  disabled={isLoading || !username || !password}
                  className="w-full py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed">
                  {isLoading ? (
                    <>
                      <div className="w-4 h-4 border-2 border-slate-950/30 border-t-slate-950 rounded-full animate-spin" />
                      Authenticating...
                    </>
                  ) : (
                    <>
                      <LogIn className="w-4 h-4" />
                      Sign In
                    </>
                  )}
                </button>
              </form>

              <div className="mt-6 pt-4 border-t border-slate-800/80">
                <p className="text-[10px] text-slate-500 text-center mb-2 uppercase tracking-wider font-semibold">
                  Demo Credentials
                </p>
                <div className="grid grid-cols-2 gap-1.5 text-[10px] font-mono text-slate-500">
                  <div>eng_officer / railflow123</div>
                  <div>snt_inspector / railflow123</div>
                  <div>trd_engineer / railflow123</div>
                  <div>coa_controller / railflow123</div>
                  <div className="col-span-2 text-center text-slate-400">admin / admin123</div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ── Footer ── */}
        <div className="text-center mt-8">
          <p className="text-[10px] text-slate-600 font-mono">
            RailFlow v0.1.0 • SIH 2026 PS-26027 • Role-Based Access Control
          </p>
        </div>
      </div>

      {showUserManagement && <UserManagementModal onClose={() => setShowUserManagement(false)} />}

      <style>{`
        @keyframes fadeSlideUp {
          from { opacity: 0; transform: translateY(20px); }
          to   { opacity: 1; transform: translateY(0); }
        }
      `}</style>
    </div>
  );
}
