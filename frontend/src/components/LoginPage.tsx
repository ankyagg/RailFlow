import React, { useState, useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import {
  Train,
  Wrench,
  Radio,
  Zap,
  Shield,
  LogIn,
  Eye,
  EyeOff,
  AlertCircle,
  Sparkles,
  User,
  Lock,
  ChevronRight,
} from 'lucide-react';

// ---------------------------------------------------------------------------
// Role card data for quick login
// ---------------------------------------------------------------------------
interface RoleCard {
  username: string;
  password: string;
  role: string;
  label: string;
  designation: string;
  displayName: string;
  icon: React.ReactNode;
  color: string;
  borderColor: string;
  bgColor: string;
  systems: string[];
}

const ROLE_CARDS: RoleCard[] = [
  {
    username: 'eng_officer',
    password: 'railflow123',
    role: 'ENGINEERING',
    label: 'TMS — Engineering',
    designation: 'Sr. Section Engineer (P.Way)',
    displayName: 'Rajesh Kumar',
    icon: <Wrench className="w-5 h-5" />,
    color: 'text-cyan-400',
    borderColor: 'border-cyan-500/30 hover:border-cyan-400/60',
    bgColor: 'bg-cyan-500/10',
    systems: ['Dashboard', 'TMS'],
  },
  {
    username: 'snt_inspector',
    password: 'railflow123',
    role: 'S_AND_T',
    label: 'SMMS — Signal & Telecom',
    designation: 'Signal Inspector Grade-I',
    displayName: 'Priya Sharma',
    icon: <Radio className="w-5 h-5" />,
    color: 'text-purple-400',
    borderColor: 'border-purple-500/30 hover:border-purple-400/60',
    bgColor: 'bg-purple-500/10',
    systems: ['Dashboard', 'SMMS'],
  },
  {
    username: 'trd_engineer',
    password: 'railflow123',
    role: 'TRACTION',
    label: 'TDMS — Traction / OHE',
    designation: 'Asst. Electrical Engineer (OHE)',
    displayName: 'Amit Patil',
    icon: <Zap className="w-5 h-5" />,
    color: 'text-amber-400',
    borderColor: 'border-amber-500/30 hover:border-amber-400/60',
    bgColor: 'bg-amber-500/10',
    systems: ['Dashboard', 'TDMS'],
  },
  {
    username: 'coa_controller',
    password: 'railflow123',
    role: 'COA_TRAFFIC',
    label: 'COA — Traffic Operations',
    designation: 'Chief Operations Manager',
    displayName: 'Suresh Iyer',
    icon: <Train className="w-5 h-5" />,
    color: 'text-emerald-400',
    borderColor: 'border-emerald-500/30 hover:border-emerald-400/60',
    bgColor: 'bg-emerald-500/10',
    systems: ['Dashboard', 'COA'],
  },
  {
    username: 'admin',
    password: 'admin123',
    role: 'ADMIN',
    label: 'DRM — Admin (All Systems)',
    designation: 'Divisional Railway Manager',
    displayName: 'Dr. Meera Joshi',
    icon: <Shield className="w-5 h-5" />,
    color: 'text-rose-400',
    borderColor: 'border-rose-500/30 hover:border-rose-400/60',
    bgColor: 'bg-rose-500/10',
    systems: ['All Systems'],
  },
];

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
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

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await login(username, password);
    } catch {
      // error handled in context
    }
  };

  const handleQuickLogin = async (card: RoleCard) => {
    try {
      await login(card.username, card.password);
    } catch {
      // error handled in context
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 relative overflow-hidden">
      {/* Animated background grid */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div
          className="absolute inset-0 opacity-[0.03]"
          style={{
            backgroundImage: `
              linear-gradient(rgba(56,189,248,0.3) 1px, transparent 1px),
              linear-gradient(90deg, rgba(56,189,248,0.3) 1px, transparent 1px)
            `,
            backgroundSize: '60px 60px',
          }}
        />
        {/* Animated glow orbs */}
        <div className="absolute top-1/4 left-1/4 w-96 h-96 rounded-full bg-cyan-500/10 blur-3xl animate-pulse" />
        <div className="absolute bottom-1/4 right-1/4 w-80 h-80 rounded-full bg-indigo-500/10 blur-3xl animate-pulse" style={{ animationDelay: '1s' }} />
        <div className="absolute top-1/2 right-1/3 w-64 h-64 rounded-full bg-purple-500/8 blur-3xl animate-pulse" style={{ animationDelay: '2s' }} />
      </div>

      <div className="relative z-10 w-full max-w-5xl">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="flex justify-center mb-4">
            <div className="relative">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-blue-600 via-cyan-500 to-indigo-500 flex items-center justify-center shadow-2xl shadow-cyan-500/30 border border-cyan-300/30">
                <Train className="w-8 h-8 text-slate-950 stroke-[2.5]" />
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

        {/* Mode toggle */}
        <div className="flex justify-center mb-6">
          <div className="inline-flex rounded-xl bg-slate-900/80 border border-slate-800 p-1">
            <button
              onClick={() => setLoginMode('quick')}
              className={`px-4 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                loginMode === 'quick'
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 inline mr-1.5" />
              Quick Role Login
            </button>
            <button
              onClick={() => setLoginMode('form')}
              className={`px-4 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                loginMode === 'form'
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              <Lock className="w-3.5 h-3.5 inline mr-1.5" />
              Manual Login
            </button>
          </div>
        </div>

        {/* Error banner */}
        {error && (
          <div className="max-w-md mx-auto mb-4 px-4 py-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

        {/* Quick Role Login */}
        {loginMode === 'quick' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 animate-in fade-in duration-300">
            {ROLE_CARDS.map((card) => (
              <button
                key={card.username}
                onClick={() => handleQuickLogin(card)}
                disabled={isLoading}
                className={`glass-panel glass-panel-hover p-5 rounded-2xl text-left cursor-pointer transition-all border ${card.borderColor} group disabled:opacity-50 disabled:cursor-wait`}
              >
                <div className={`p-3 rounded-xl ${card.bgColor} ${card.color} w-fit mb-3 group-hover:scale-110 transition-transform`}>
                  {card.icon}
                </div>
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
                    {card.systems.map((s) => (
                      <span
                        key={s}
                        className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold ${card.bgColor} ${card.color}`}
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-3 pt-2 border-t border-slate-800/80 flex items-center justify-end gap-1 text-xs font-semibold opacity-0 group-hover:opacity-100 transition-opacity">
                  <span className={card.color}>Login</span>
                  <ChevronRight className={`w-3.5 h-3.5 ${card.color}`} />
                </div>
              </button>
            ))}
          </div>
        )}

        {/* Manual Login Form */}
        {loginMode === 'form' && (
          <div className="max-w-md mx-auto animate-in fade-in duration-300">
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
                    <input
                      id="login-username"
                      type="text"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="e.g. eng_officer"
                      autoComplete="username"
                      className="w-full pl-10 pr-4 py-3 rounded-xl bg-slate-900/80 border border-slate-800 text-white text-sm placeholder-slate-600 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/20 transition-all"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                    <input
                      id="login-password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      autoComplete="current-password"
                      className="w-full pl-10 pr-12 py-3 rounded-xl bg-slate-900/80 border border-slate-800 text-white text-sm placeholder-slate-600 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/20 transition-all"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300 cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={isLoading || !username || !password}
                  className="w-full py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-cyan-500/20 transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                >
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

              {/* Demo credentials hint */}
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

        {/* Footer */}
        <div className="text-center mt-8">
          <p className="text-[10px] text-slate-600 font-mono">
            RailFlow v0.1.0 • SIH 2026 PS-26027 • Role-Based Access Control
          </p>
        </div>
      </div>
    </div>
  );
}
