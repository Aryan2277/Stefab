import { Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import Layout from './components/layout/Layout';
import { landingPage } from './utils/roles';

// Core Planning Pages
import Dashboard from './pages/Dashboard';
import DemandForecast from './pages/DemandForecast';
import ProductionPlanning from './pages/ProductionPlanning';
import InventoryPlanning from './pages/InventoryPlanning';
import AIInsights from './pages/AIInsights';
import Reports from './pages/Reports';
import Settings from './pages/Settings';

// Production Management, History & Auth Pages
import Login from './pages/Login';
import DataImport from './pages/DataImport';
import SystemStatus from './pages/SystemStatus';
import History from './pages/History';

function DefaultRedirect() {
  const { user } = useAuth();
  return <Navigate to={landingPage(user?.role)} replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Public Authentication Route */}
        <Route path="/login" element={<Login />} />

        {/* Protected Application Routes */}
        <Route
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route path="/" element={<Dashboard />} />
          <Route path="/demand-forecast" element={<DemandForecast />} />
          <Route path="/production-planning" element={<ProductionPlanning />} />
          <Route path="/inventory-planning" element={<InventoryPlanning />} />
          <Route path="/ai-insights" element={<AIInsights />} />
          <Route path="/reports" element={<Reports />} />

          {/* Admin oversight routes */}
          <Route
            path="/history"
            element={
              <ProtectedRoute allowedRoles={['admin', 'production_manager']}>
                <History />
              </ProtectedRoute>
            }
          />
          <Route
            path="/settings"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <Settings />
              </ProtectedRoute>
            }
          />
          <Route
            path="/system-status"
            element={
              <ProtectedRoute allowedRoles={['admin', 'production_manager']}>
                <SystemStatus />
              </ProtectedRoute>
            }
          />

          {/* Operations route: Production Manager only */}
          <Route
            path="/import"
            element={
              <ProtectedRoute allowedRoles={['production_manager']}>
                <DataImport />
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<DefaultRedirect />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
