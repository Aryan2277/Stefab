import { useEffect, useRef, useState } from 'react';
import BASE_URL from '../api/baseUrl';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { landingPage, validateDisplayName } from '../utils/roles';
import {
  Lock, Mail, User, AlertCircle, ArrowRight, ShieldCheck, Cpu,
  BarChart3, Cog, ShieldCheck as ShieldCheckAlias, Eye, EyeOff,
  Factory, Zap,
} from 'lucide-react';
import laundryDrum from '../assets/laundry-drum.png';

/* ------------------------------------------------------------------ */
/*  Left rail — brand promises, matching the approved mockup           */
/* ------------------------------------------------------------------ */
const FEATURE_RAIL = [
  { icon: BarChart3, title: 'Smarter Planning', desc: ['Forecast demand.', 'Optimize production.'] },
  { icon: Cog, title: 'Higher Efficiency', desc: ['Minimize waste.', 'Maximize output.'] },
  { icon: ShieldCheckAlias, title: 'Built for Growth', desc: ['Powering the future of', 'laundry manufacturing.'] },
];

// Demo identities for the two roles. Clicking a card only fills the name
// and email; the password is typed by the user and the role is still issued
// by the backend from the database record.
const DEMO_ACCOUNTS = [
  { label: 'Admin', email: 'admin@stefab.in', name: 'System Administrator', icon: ShieldCheck },
  { label: 'Production', email: 'production@stefab.in', name: 'Production Manager', icon: Factory },
];

// Retry only the read-only readiness check during a Render cold start.
async function waitForApi(signal) {
  const deadline = Date.now() + 150000;
  while (!signal.aborted && Date.now() < deadline) {
    try {
      const response = await fetch(`${BASE_URL}/ready`, {
        cache: 'no-store',
        signal: AbortSignal.any([signal, AbortSignal.timeout(25000)]),
      });
      if (response.ok && (await response.json()).status === 'ready') return true;
      if (response.status >= 400 && response.status < 500) return false;
    } catch {
      if (signal.aborted) return false;
    }
    await new Promise(resolve => setTimeout(resolve, 4000));
  }
  return false;
}

export default function Login() {
  const pending = useRef(null);
  const [waiting, setWaiting] = useState(false);
  useEffect(() => () => pending.current?.abort(), []);
  const [displayName, setDisplayName] = useState('');
  const [nameError, setNameError] = useState(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const from = location.state?.from?.pathname || '/';

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    if (!email || !password) {
      setError('Please enter both email and password.');
      return;
    }

    if (!displayName.trim()) {
      setNameError('Please enter your name.');
      return;
    }
    const nameValidation = validateDisplayName(displayName);
    if (nameValidation) {
      setNameError(nameValidation);
      return;
    }
    setNameError(null);

    setSubmitting(true);
    setError(null);

    const controller = new AbortController();
    pending.current = controller;
    setWaiting(true);
    const ready = await waitForApi(controller.signal);
    if (controller.signal.aborted) return;
    setWaiting(false);
    if (!ready) {
      setError('The planning server is still unavailable. Please try again shortly. Your password was not sent.');
      setSubmitting(false);
      return;
    }
    const result = await login(email, password, displayName.trim());
    if (result.success) {
      navigate(from !== '/' ? from : landingPage(result.role), { replace: true });
    } else {
      setError(result.error || 'Invalid credentials. Please verify your email and password.');
      setSubmitting(false);
    }
  };

  // Role cards fill the demo name and email only. Passwords never ship in the
  // public bundle, and the role is still derived from the DB by the backend.
  const fillAccount = ({ email: demoEmail, name: demoName }) => {
    setEmail(demoEmail);
    setDisplayName(demoName);
    setError(null);
    setNameError(null);
  };



  return (
    <div className="min-h-screen flex bg-[#0a1a2f] relative overflow-hidden">
      {/* Ambient brand glows on the dark backdrop */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            'radial-gradient(ellipse 60% 50% at 8% 12%, rgba(20,184,166,0.14) 0%, rgba(0,0,0,0) 60%), radial-gradient(ellipse 55% 60% at 95% 80%, rgba(20,184,166,0.10) 0%, rgba(0,0,0,0) 60%)',
        }}
      />
      {/* Diagonal light sweep — echoes the mockup's diagonal beam */}
      <div
        className="absolute inset-0 pointer-events-none opacity-40"
        style={{
          background:
            'linear-gradient(115deg, rgba(45,212,191,0.07) 0%, rgba(0,0,0,0) 38%, rgba(0,0,0,0) 62%, rgba(45,212,191,0.05) 100%)',
        }}
      />

      {/* ================= LEFT — brand rail + form column ================= */}
      <div className="flex-1 flex flex-col lg:flex-row items-center justify-center gap-10 px-6 py-10 sm:px-10 lg:px-14 relative z-10">
        {/* --- Brand rail (desktop only) --- */}
        <div className="hidden xl:flex flex-col h-full pt-8 pb-6 justify-between max-w-[230px] self-stretch">
          <div>
            {/* Logo */}
            <div className="flex items-center gap-3.5">
              <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-teal-500 to-navy-700 flex items-center justify-center shadow-lg shadow-teal-500/25 text-white flex-shrink-0">
                <Cpu size={24} />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-white tracking-tight leading-none">STEFAB</h1>
                <p className="text-[10px] text-teal-400 font-semibold tracking-wider uppercase mt-1.5">
                  Smart Demand &amp; Production Planning
                </p>
              </div>
            </div>

            {/* Feature promises */}
            <div className="mt-16 space-y-9">
              {FEATURE_RAIL.map(({ icon: Icon, title, desc }) => (
                <div key={title} className="flex items-start gap-3.5">
                  <div className="w-10 h-10 rounded-full bg-white/5 border border-teal-400/20 flex items-center justify-center flex-shrink-0">
                    <Icon size={17} className="text-teal-400" />
                  </div>
                  <div>
                    <p className="text-sm font-bold text-white">{title}</p>
                    {desc.map((line) => (
                      <p key={line} className="text-[11px] text-slate-400 mt-0.5 leading-snug">{line}</p>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Handwritten tagline */}
          <div className="mt-12 select-none">
            <p
              className="text-2xl leading-tight text-teal-100/90"
              style={{ fontFamily: "'Segoe Script', 'Brush Script MT', cursive", transform: 'rotate(-4deg)' }}
            >
              Better Planning.<br />Cleaner Tomorrow.
            </p>
            <div className="w-40 h-px mt-3" style={{ background: 'linear-gradient(90deg, rgba(45,212,191,0.6), transparent)' }} />
          </div>
        </div>

        {/* --- Login card --- */}
        <div className="w-full max-w-md">
          {/* Mobile-only logo (rail is hidden on small screens) */}
          <div className="flex xl:hidden items-center justify-center gap-3 mb-8">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-tr from-teal-500 to-navy-700 flex items-center justify-center shadow-lg shadow-teal-500/25 text-white">
              <Cpu size={22} />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white tracking-tight leading-none">STEFAB</h1>
              <p className="text-[9px] text-teal-400 font-semibold tracking-wider uppercase mt-1">
                Smart Demand &amp; Production Planning
              </p>
            </div>
          </div>

          <div className="bg-white py-9 px-7 sm:px-9 shadow-2xl shadow-black/40 rounded-2xl">
            <h2 className="text-3xl font-bold text-navy-900 tracking-tight">Welcome Back</h2>
            <p className="text-sm text-slate-400 mt-1 mb-7">Sign in to your planning portal</p>

            <form className="space-y-4" onSubmit={handleSubmit}>
              {error && (
                <div className="p-3.5 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2.5 text-xs text-red-700">
                  <AlertCircle size={16} className="text-red-600 flex-shrink-0 mt-0.5" />
                  <span>{error}</span>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Your Name</label>
                <div className="relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <User size={16} />
                  </div>
                  <input
                    type="text"
                    value={displayName}
                    onChange={(e) => { setDisplayName(e.target.value); if (nameError) setNameError(null); }}
                    placeholder="Enter your full name"
                    maxLength={50}
                    className={`block w-full pl-10 pr-3.5 py-3 border rounded-xl text-sm placeholder-slate-400 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 text-slate-900 transition ${
                      nameError
                        ? 'border-red-300 focus:ring-red-500/30 focus:border-red-400'
                        : 'border-slate-200 focus:ring-teal-500/30 focus:border-teal-500'
                    }`}
                    required
                  />
                </div>
                {nameError && <p className="text-[11px] text-red-600 mt-1.5 font-medium">{nameError}</p>}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Company Email</label>
                <div className="relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Mail size={16} />
                  </div>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="admin@stefab.in"
                    className="block w-full pl-10 pr-3.5 py-3 border border-slate-200 rounded-xl text-sm placeholder-slate-400 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500 text-slate-900 transition"
                    required
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">Password</label>
                <div className="relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Lock size={16} />
                  </div>
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    className="block w-full pl-10 pr-11 py-3 border border-slate-200 rounded-xl text-sm placeholder-slate-400 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500 text-slate-900 transition"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 pr-3.5 flex items-center text-slate-400 hover:text-slate-600 transition"
                    tabIndex={-1}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              <div className="pt-3">
                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full flex items-center justify-center gap-2 py-3.5 px-4 border border-transparent rounded-xl shadow-lg shadow-teal-500/25 text-sm font-semibold text-white bg-gradient-to-r from-teal-600 to-navy-800 hover:from-teal-500 hover:to-navy-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-teal-500 disabled:opacity-50 transition-all duration-150 cursor-pointer"
                >
                  {submitting ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      <span role="status">{waiting ? 'Connecting to server… This may take a couple of minutes.' : 'Logging In...'}</span>
                    </>
                  ) : (
                    <>
                      <span>Log In</span>
                      <ArrowRight size={15} />
                    </>
                  )}
                </button>
              </div>
            </form>

            {/* Role quick sign-in cards (Admin / Production) */}
            <div className="mt-7 pt-6 border-t border-slate-100">
              <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider text-center mb-3">
                Sign in as
              </p>
              <div className="grid grid-cols-2 gap-2">
                {DEMO_ACCOUNTS.map(({ label, email: demoEmail, name: demoName, icon: Icon }) => (
                  <button
                    key={demoEmail}
                    type="button"
                    onClick={() => fillAccount({ email: demoEmail, name: demoName })}
                    className="flex flex-col items-center gap-1 p-2.5 bg-slate-50 hover:bg-teal-50 border border-slate-200 hover:border-teal-300 rounded-xl text-slate-700 transition"
                  >
                    <Icon size={16} className="text-teal-600" />
                    <span className="text-[11px] font-semibold text-navy-900">{label}</span>
                    <span className="text-[9px] text-slate-500 truncate w-full text-center">{demoEmail}</span>
                  </button>
                ))}
              </div>
              <p className="text-[10px] text-slate-400 text-center mt-2.5">
                Fills the demo name and email. Type the password, then Log In.
              </p>
            </div>

          </div>

          {/* Footer: prototype tag + security note */}
          <div className="mt-6 flex flex-col items-center gap-2.5">
            <div className="flex items-center gap-1.5 px-3 py-1 bg-amber-400/10 border border-amber-400/30 rounded-full">
              <div className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
              <span className="text-[11px] font-semibold text-amber-300">Prototype / Proof of Concept</span>
            </div>
            <p className="text-xs text-slate-500 flex items-center justify-center gap-1.5">
              <ShieldCheck size={13} className="text-teal-500" />
              Enterprise PostgreSQL &amp; JWT Protected API
            </p>
          </div>
        </div>
      </div>

      {/* ================= RIGHT — machine photo panel ================= */}
      <div className="hidden lg:flex lg:w-[46%] xl:w-[44%] relative overflow-hidden bg-[#0d1626]">
        {/* Photo fills the panel; edges darkened so it merges with the backdrop */}
        <img
          src={laundryDrum}
          alt="Industrial washer-extractor mid-cycle with brightly colored fabric"
          className="absolute inset-0 w-full h-full object-cover"
          style={{ filter: 'brightness(0.92)' }}
          draggable="false"
        />
        {/* Left-edge blend into the dark backdrop + legibility gradient */}
        <div
          className="absolute inset-0 pointer-events-none"
          style={{
            background:
              'linear-gradient(to right, #0a1a2f 0%, rgba(10,26,47,0.55) 14%, rgba(10,26,47,0) 38%), linear-gradient(to top, rgba(7,16,30,0.9) 0%, rgba(7,16,30,0.25) 34%, rgba(7,16,30,0) 55%)',
          }}
        />

        {/* Overlay copy block */}
        <div className="absolute inset-x-0 bottom-0 px-10 pb-9">
          <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-teal-400 mb-2">Stefab</p>
          <h2 className="text-3xl xl:text-4xl font-extrabold text-white leading-tight tracking-tight">
            Industrial Laundry
            <br />
            <span className="text-teal-400">Reimagined</span>
          </h2>
          <p className="text-sm text-slate-300 mt-3 leading-relaxed">
            Data-driven planning. Greater efficiency.
            <br />
            A cleaner, brighter future.
          </p>

          {/* Mini feature strip */}
          <div className="flex items-center gap-5 mt-7 pt-5 border-t border-white/10">
            {[
              { icon: Factory, label: ['Heavy-Duty', 'Industrial Laundry'] },
              { icon: ShieldCheck, label: ['Precision', 'Extractor'] },
              { icon: Zap, label: ['Stefanine', 'Series'] },
            ].map(({ icon: Icon, label }) => (
              <div key={label[0]} className="flex items-center gap-2.5">
                <Icon size={20} className="text-teal-400 flex-shrink-0" />
                <p className="text-[11px] text-slate-300 leading-tight">
                  {label[0]}<br />{label[1]}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
