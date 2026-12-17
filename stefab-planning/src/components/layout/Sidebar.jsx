import { NavLink, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  LayoutDashboard, TrendingUp, Factory, Package,
  FileText, Settings, Activity, Upload, LogOut, History
} from 'lucide-react';
import { initials, roleBadge, roleLabel, ROLES } from '../../utils/roles';
import { useAuth } from '../../context/AuthContext';

export default function Sidebar({ isOpen }) {
  const location = useLocation();
  const { user, logout } = useAuth();

  const adminNav = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/demand-forecast', label: 'Demand Forecast', icon: TrendingUp },
    { to: '/production-planning', label: 'Production Planning', icon: Factory, readOnly: true },
    { to: '/inventory-planning', label: 'Inventory Planning', icon: Package, readOnly: true },
    { to: '/ai-insights', label: 'AI Insights', icon: Activity },
    { to: '/reports', label: 'Reports', icon: FileText },
    { to: '/history', label: 'History', icon: History },
    { to: '/system-status', label: 'System Status', icon: Activity },
    { to: '/settings', label: 'Settings', icon: Settings },
  ];

  const productionManagerNav = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/demand-forecast', label: 'Demand Forecast', icon: TrendingUp },
    { to: '/production-planning', label: 'Production Planning', icon: Factory },
    { to: '/inventory-planning', label: 'Inventory Planning', icon: Package },
    { to: '/ai-insights', label: 'AI Insights', icon: Activity },
    { to: '/import', label: 'Data Import', icon: Upload },
    { to: '/history', label: 'History', icon: History },
    { to: '/system-status', label: 'System Status', icon: Activity },
    { to: '/reports', label: 'Reports', icon: FileText },
  ];


  const navItems =
    user?.role === ROLES.ADMIN
      ? adminNav
      : user?.role === ROLES.PRODUCTION_MANAGER
        ? productionManagerNav
        : [];

  return (
    <motion.aside
      initial={{ x: -280 }}
      animate={{ x: isOpen ? 0 : -280 }}
      transition={{ duration: 0.25, ease: 'easeInOut' }}
      className="fixed left-0 top-16 h-[calc(100vh-4rem)] w-64 bg-white border-r border-gray-100 shadow-sm z-30 flex flex-col overflow-y-auto"
    >
      {/* Sidebar header */}
      <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between">
        <p className="text-xs font-semibold text-gray-400 uppercase tracking-widest">Navigation</p>
        {user && (
          <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-navy-50 text-navy-900 border border-navy-100">
            {roleBadge(user.role)}
          </span>
        )}
      </div>

      {/* Nav items */}
      <nav className="flex-1 px-3 py-3 space-y-0.5">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = item.to === '/'
            ? location.pathname === '/'
            : location.pathname.startsWith(item.to);

          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `sidebar-link ${isActive ? 'sidebar-link-active shadow-sm' : 'sidebar-link-inactive'}`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon size={18} className={`flex-shrink-0 ${isActive ? 'text-white' : ''}`} />
                  <span>{item.label}</span>
                  {item.readOnly && (
                    <span className={`ml-auto text-[9px] font-bold tracking-wide ${isActive ? 'text-white/70' : 'text-gray-400'}`}>
                      VIEW
                    </span>
                  )}
                  {isActive && (
                    <motion.div
                      layoutId="activeIndicator"
                      className="ml-auto w-1.5 h-1.5 rounded-full bg-teal-400"
                    />
                  )}
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* User Info & Bottom section */}
      <div className="px-4 py-3 border-t border-gray-100 space-y-2.5">
        {user && (
          <div className="flex items-center justify-between p-2 bg-gray-50 rounded-xl border border-gray-100">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-full gradient-navy flex items-center justify-center flex-shrink-0">
                <span className="text-white text-[10px] font-bold">{initials(user.display_name || user.full_name)}</span>
              </div>
              <div className="truncate">
                <p className="text-xs font-bold text-gray-900 truncate">{user.display_name || user.full_name || user.email}</p>
                <p className="text-[10px] text-gray-500 truncate">{roleLabel(user.role)}</p>
              </div>
            </div>
            <button
              onClick={logout}
              title="Sign Out"
              className="p-1.5 text-gray-400 hover:text-red-600 rounded-lg hover:bg-red-50 transition"
            >
              <LogOut size={15} />
            </button>
          </div>
        )}

        {user && (
          <div className="flex justify-center">
            <span className="text-[10px] uppercase font-bold px-2.5 py-1 rounded-full bg-navy-900 text-white tracking-wider">
              {roleBadge(user.role)}
            </span>
          </div>
        )}

        <div className="flex items-center gap-2 p-2.5 bg-navy-50 rounded-xl">
          <div className="w-2 h-2 rounded-full bg-emerald-500 pulse-dot flex-shrink-0"></div>
          <div>
            <p className="text-xs font-semibold text-navy-900">PostgreSQL + ML Active</p>
            <p className="text-[10px] text-gray-500">Live database · ML forecast</p>
          </div>
        </div>
        <p className="text-center text-[10px] text-gray-400">Stefab Planning v2.0.0 Production</p>
      </div>
    </motion.aside>
  );
}
