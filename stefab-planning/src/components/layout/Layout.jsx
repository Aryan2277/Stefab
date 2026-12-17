import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { motion } from 'framer-motion';
import Navbar from './Navbar';
import Sidebar from './Sidebar';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/roles';

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const { user } = useAuth();
  const isAdmin = user?.role === ROLES.ADMIN;

  // Remount routed pages when the ADMIN branch filter changes so every page
  // refetches with the new ?branch_id (server still enforces the scope).
  const [branchKey, setBranchKey] = useState(
    () => localStorage.getItem('stefab_selected_branch_id') || 'all'
  );

  useEffect(() => {
    const onBranchChange = (event) => {
      setBranchKey(event?.detail?.branchId || 'all');
    };
    window.addEventListener('stefab:branch-change', onBranchChange);
    return () => window.removeEventListener('stefab:branch-change', onBranchChange);
  }, []);

  // A branch filter belongs to an ADMIN session only; never carry it into a PM session.
  useEffect(() => {
    if (user && !isAdmin && localStorage.getItem('stefab_selected_branch_id')) {
      localStorage.removeItem('stefab_selected_branch_id');
      setBranchKey('all');
    }
  }, [user, isAdmin]);

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar onToggleSidebar={() => setSidebarOpen(p => !p)} />
      <Sidebar isOpen={sidebarOpen} />

      {/* Overlay on mobile */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/20 z-20 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <motion.main
        animate={{ marginLeft: sidebarOpen ? 256 : 0 }}
        transition={{ duration: 0.25, ease: 'easeInOut' }}
        className="pt-16 min-h-screen"
      >
        <div key={branchKey} className="p-6 max-w-screen-2xl mx-auto">
          <Outlet />
        </div>
      </motion.main>
    </div>
  );
}
