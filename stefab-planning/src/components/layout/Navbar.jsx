import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Menu, Bell, Search, ChevronDown, User, Settings, LogOut, Building2 } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '../../context/AuthContext';
import { initials, roleLabel, ROLES } from '../../utils/roles';
import { getBranches } from '../../api/branches';

export default function Navbar({ onToggleSidebar }) {
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [branches, setBranches] = useState([]);
  const [selectedBranch, setSelectedBranch] = useState(
    () => localStorage.getItem('stefab_selected_branch_id') || 'all'
  );
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user?.role === ROLES.ADMIN;
  const isPM = user?.role === ROLES.PRODUCTION_MANAGER;

  const userName = user?.display_name || user?.full_name || '';
  const userEmail = user?.email || '';
  const roleLabelText = roleLabel(user?.role);
  const pmBranchLabel = user?.branch_name
    ? `${user.branch_name}${user.branch_code ? ` (${user.branch_code})` : ''}`
    : 'No branch assigned';

  useEffect(() => {
    let mounted = true;
    async function load() {
      if (!isAdmin) return;
      try {
        const data = await getBranches(false);
        if (mounted) setBranches(Array.isArray(data) ? data : []);
      } catch {
        if (mounted) setBranches([]);
      }
    }
    load();
    return () => { mounted = false; };
  }, [isAdmin]);

  const onBranchChange = (value) => {
    setSelectedBranch(value);
    if (value === 'all') localStorage.removeItem('stefab_selected_branch_id');
    else localStorage.setItem('stefab_selected_branch_id', value);
    window.dispatchEvent(new CustomEvent('stefab:branch-change', { detail: { branchId: value } }));
  };

  const notifications = [
    { id: 1, type: 'alert', text: 'D80 Dryer stock at critical level (5 units)', time: '2 min ago', color: 'red' },
    { id: 2, type: 'info', text: 'Q3 forecast generation complete', time: '15 min ago', color: 'blue' },
    { id: 3, type: 'warning', text: 'AXE20 stockout risk detected', time: '1 hr ago', color: 'amber' },
    { id: 4, type: 'success', text: 'Production plan approved by manager', time: '2 hr ago', color: 'green' },
  ];

  return (
    <header className="fixed top-0 left-0 right-0 h-16 bg-white border-b border-gray-100 z-40 flex items-center px-4 gap-4 shadow-nav">
      {/* Logo + Toggle */}
      <div className="flex items-center gap-3 flex-shrink-0">
        <button
          onClick={onToggleSidebar}
          className="p-2 rounded-lg hover:bg-gray-100 text-gray-600 transition-colors"
          aria-label="Toggle sidebar"
        >
          <Menu size={20} />
        </button>

        {/* Logo */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 gradient-navy rounded-lg flex items-center justify-center flex-shrink-0">
            <span className="text-white font-black text-xs tracking-tight">STE</span>
          </div>
          <div className="hidden sm:block">
            <div className="flex items-baseline gap-2">
              <span className="font-bold text-navy-900 text-base leading-none">STEFAB</span>
              <span className="text-[10px] font-semibold text-teal-500 uppercase tracking-widest leading-none">
                Smart Planning
              </span>
            </div>
            <p className="text-[10px] text-gray-400 font-medium mt-0.5 leading-none">
              Demand & Production Planning System
            </p>
          </div>
        </div>
      </div>

      {/* Branch context */}
      {isAdmin && (
        <div className="hidden md:flex items-center gap-2 flex-shrink-0">
          <Building2 size={14} className="text-gray-400" />
          <select
            value={selectedBranch}
            onChange={(e) => onBranchChange(e.target.value)}
            className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 focus:outline-none focus:ring-2 focus:ring-navy-900/20"
            title="Branch filter (company-wide by default)"
          >
            <option value="all">All branches</option>
            {branches.map((b) => (
              <option key={b.id} value={String(b.id)}>
                {b.name} ({b.code})
              </option>
            ))}
          </select>
        </div>
      )}
      {isPM && (
        <div className="hidden md:flex items-center gap-1.5 px-3 py-1 bg-navy-50 border border-navy-100 rounded-full flex-shrink-0">
          <Building2 size={12} className="text-navy-700" />
          <span className="text-xs font-semibold text-navy-800">{pmBranchLabel}</span>
        </div>
      )}

      {/* Prototype badge */}
      <div className="hidden lg:flex items-center gap-1.5 px-3 py-1 bg-amber-50 border border-amber-200 rounded-full flex-shrink-0">
        <div className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse"></div>
        <span className="text-xs font-semibold text-amber-700">Prototype / Proof of Concept</span>
      </div>

      <div className="flex-1" />

      {/* Right actions */}
      <div className="flex items-center gap-1">
        {/* Notifications */}
        <div className="relative">
          <button
            onClick={() => { setShowNotifications(!showNotifications); setShowUserMenu(false); }}
            className="relative p-2 rounded-lg hover:bg-gray-100 text-gray-600 transition-colors"
            aria-label="Notifications"
          >
            <Bell size={20} />
            <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-red-500 border border-white"></span>
          </button>

          <AnimatePresence>
            {showNotifications && (
              <motion.div
                initial={{ opacity: 0, y: 8, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.96 }}
                transition={{ duration: 0.15 }}
                className="absolute right-0 top-12 w-80 bg-white border border-gray-100 rounded-xl shadow-xl z-50"
              >
                <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between">
                  <p className="font-semibold text-gray-900 text-sm">Notifications</p>
                  <span className="text-xs bg-red-100 text-red-600 font-medium px-2 py-0.5 rounded-full">4 new</span>
                </div>
                <div className="max-h-72 overflow-y-auto">
                  {notifications.map(n => (
                    <div key={n.id} className="flex gap-3 px-4 py-3 hover:bg-gray-50 cursor-pointer border-b border-gray-50 last:border-0">
                      <div className={`w-2 h-2 rounded-full mt-1.5 flex-shrink-0 ${
                        n.color === 'red' ? 'bg-red-500' :
                        n.color === 'amber' ? 'bg-amber-500' :
                        n.color === 'green' ? 'bg-emerald-500' : 'bg-blue-500'
                      }`} />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-gray-700 leading-snug">{n.text}</p>
                        <p className="text-xs text-gray-400 mt-0.5">{n.time}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* User */}
        <div className="relative ml-1">
          <button
            onClick={() => { setShowUserMenu(!showUserMenu); setShowNotifications(false); }}
            className="flex items-center gap-2 px-2 py-1.5 rounded-lg hover:bg-gray-100 transition-colors"
          >
            <div className="w-7 h-7 rounded-full gradient-navy flex items-center justify-center flex-shrink-0">
              <span className="text-white text-xs font-bold">{initials(userName)}</span>
            </div>
            <div className="hidden md:block text-left">
              <p className="text-xs font-semibold text-gray-900 leading-none">{userName}</p>
              <p className="text-xs text-gray-500 leading-none mt-0.5">{roleLabelText}</p>
            </div>
            <ChevronDown size={14} className="text-gray-400 hidden md:block" />
          </button>

          <AnimatePresence>
            {showUserMenu && (
              <motion.div
                initial={{ opacity: 0, y: 8, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.96 }}
                transition={{ duration: 0.15 }}
                className="absolute right-0 top-12 w-56 bg-white border border-gray-100 rounded-xl shadow-xl z-50"
              >
                <div className="px-4 py-3 border-b border-gray-100">
                  <p className="font-semibold text-gray-900 text-sm">{userName}</p>
                  <p className="text-xs text-gray-500">{userEmail}</p>
                </div>
                <div className="py-1">
                  <button className="flex items-center gap-3 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 w-full transition-colors">
                    <User size={15} className="text-gray-400" />
                    My Profile
                  </button>
                  {isAdmin && (
                    <button
                      onClick={() => { setShowUserMenu(false); navigate('/settings'); }}
                      className="flex items-center gap-3 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 w-full transition-colors"
                    >
                      <Settings size={15} className="text-gray-400" />
                      Settings
                    </button>
                  )}
                  <div className="border-t border-gray-100 mt-1 pt-1">
                    <button onClick={logout} className="flex items-center gap-3 px-4 py-2 text-sm text-red-600 hover:bg-red-50 w-full transition-colors">
                      <LogOut size={15} />
                      Sign Out
                    </button>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </header>
  );
}
