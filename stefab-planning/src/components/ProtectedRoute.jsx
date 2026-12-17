import { Navigate, useLocation } from 'react-router-dom';
import { useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { landingPage } from '../utils/roles';
import { ShieldAlert, Lock } from 'lucide-react';

export function ProtectedRoute({ children, allowedRoles = null }) {
  const { isAuthenticated, user, loading, hasRole } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="text-center">
          <div className="w-10 h-10 border-3 border-navy-900 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-xs text-gray-500 font-medium">Verifying credentials...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles && !hasRole(allowedRoles)) {
    return <NoAccessRedirect user={user} />;
  }

  return children;
}

// Renders a short "no access" message, then redirects to the user's landing page.
function NoAccessRedirect({ user }) {
  useEffect(() => {
    if (!user) return;
    const timer = setTimeout(() => {
      window.location.replace(landingPage(user.role));
    }, 1600);
    return () => clearTimeout(timer);
  }, [user]);

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-gray-50">
      <div className="card p-8 max-w-md text-center">
        <div className="w-12 h-12 bg-amber-50 border border-amber-200 rounded-2xl flex items-center justify-center mx-auto mb-4 text-amber-600">
          <Lock size={22} />
        </div>
        <h2 className="text-base font-bold text-gray-900 mb-1">You don't have access to that page</h2>
        <p className="text-xs text-gray-500 mb-4 leading-relaxed">
          Your role ({user?.role ? String(user.role).replace(/_/g, ' ') : 'unknown'}) does not include this module. Taking you back…
        </p>
      </div>
    </div>
  );
}

export default ProtectedRoute;
