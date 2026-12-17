import { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AreaChart, Area, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, ReferenceLine
} from 'recharts';
import {
  Package, AlertTriangle, TrendingUp, IndianRupee, Cpu,
  RefreshCw, ArrowUpRight, ArrowDownRight, ChevronRight, Brain, Database,
  ClipboardList, PackageSearch
} from 'lucide-react';
import { getDashboardSummary } from '../api/dashboard';
import { getProductionRecommendations, getComponentInventory } from '../api/inventory';
import { getSystemStatus } from '../api/system';
import { useApi } from '../hooks/useApi';
import { useAuth } from '../context/AuthContext';
import { ROLES } from '../utils/roles';
import {
  AnimatedNumber, Sparkline, StatusBadge, CustomTooltip, PageHeader, ProgressBar
} from '../components/ui';

const CARD_VARIANTS = {
  hidden: { opacity: 0, y: 20 },
  visible: (i) => ({
    opacity: 1, y: 0,
    transition: { delay: i * 0.08, duration: 0.4, ease: 'easeOut' }
  }),
};

const CATEGORY_COLORS = [
  '#0F4C81', '#14B8A6', '#F59E0B', '#7C3AED', '#EF4444', '#059669', '#F97316', '#6366F1'
];

export default function Dashboard() {
  const { user } = useAuth();
  const isAdmin = user?.role === ROLES.ADMIN;
  const isProductionManager = user?.role === ROLES.PRODUCTION_MANAGER;

  // Admin-only "System & Data Health" strip — reuses the System Status endpoint.
  const { data: sysStatus } = useApi(
    isAdmin ? getSystemStatus : () => Promise.resolve(null),
    [isAdmin]
  );

  const [data, setData] = useState(null);
  const [recommendations, setRecommendations] = useState([]);
  const [components, setComponents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [appliedFilters, setAppliedFilters] = useState({ start_date: '', end_date: '' });

  const fetchDashboard = useCallback(async (filters = appliedFilters) => {
    setLoading(true);
    setError(null);
    try {
      const params = {};
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;
      const [result, recs, comps] = await Promise.all([
        getDashboardSummary(params),
        getProductionRecommendations().catch(() => []),
        getComponentInventory().catch(() => []),
      ]);
      setData(result);
      setRecommendations(recs || []);
      setComponents(comps || []);
      setLastUpdated(new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }));
    } catch (err) {
      setError(err.message || 'Failed to load dashboard data from database.');
    } finally {
      setLoading(false);
    }
  }, [appliedFilters]);

  useEffect(() => {
    fetchDashboard(appliedFilters);
  }, [fetchDashboard, appliedFilters]);

  const applyDateFilters = () => {
    const next = { start_date: startDate, end_date: endDate };
    setAppliedFilters(next);
  };

  const clearDateFilters = () => {
    setStartDate('');
    setEndDate('');
    setAppliedFilters({ start_date: '', end_date: '' });
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center">
          <Database size={40} className="mx-auto mb-3 text-navy-600 animate-pulse" />
          <p className="text-gray-600 font-medium">Loading live data from PostgreSQL…</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center bg-red-50 border border-red-200 rounded-xl p-8 max-w-md">
          <AlertTriangle size={40} className="mx-auto mb-3 text-red-500" />
          <h3 className="font-bold text-red-700 mb-2">Database Connection Error</h3>
          <p className="text-red-600 text-sm mb-4">{error}</p>
          <button onClick={() => fetchDashboard(appliedFilters)} className="btn-secondary text-sm">
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      </div>
    );
  }

  const { kpiData = {}, categoryData = [], productionHealth = [], chartData = [], comparison = null } = data || {};

  const stockoutModels = productionHealth.filter(h => h.status === 'critical');
  const overstockedModels = productionHealth.filter(h => h.status === 'overstocked');
  const pendingActions = recommendations.filter(r => !r.decision).length;
  const lowStockComponents = components.filter(c => c.reorder_needed);

  const changeLabel = (change, suffix = '') => {
    if (change === null || change === undefined) return suffix || '—';
    const sign = change > 0 ? '+' : '';
    return `${sign}${change}% vs previous period`;
  };

  const kpiCards = isAdmin
    ? [
        {
          label: 'Total Orders in DB',
          value: chartData.reduce((acc, d) => acc + (d.Historical || 0), 0),
          suffix: ' units',
          icon: Package,
          iconBg: 'gradient-navy',
          color: '#0F4C81',
          change: comparison ? changeLabel(comparison.changePct?.total_units) : '+live from DB',
        },
        {
          label: 'Stockout Risk Models',
          value: stockoutModels.length,
          suffix: ' models',
          icon: AlertTriangle,
          iconBg: 'bg-red-500',
          color: '#dc2626',
          change: stockoutModels.map(m => m.machineCode || m.machineName).join(', ') || 'None',
        },
        {
          label: 'Overproduced Models',
          value: overstockedModels.length,
          suffix: ' models',
          icon: TrendingUp,
          iconBg: 'bg-orange-500',
          color: '#ea580c',
          change: overstockedModels.map(m => m.machineCode || m.machineName).join(', ') || 'None',
        },
        {
          label: 'Estimated Cost Savings',
          value: (kpiData.estimatedCostSavings?.value || 0) / 10000000,
          format: 'currency',
          prefix: '₹',
          suffix: ' Cr',
          icon: IndianRupee,
          iconBg: 'bg-emerald-500',
          color: '#059669',
          change: comparison ? changeLabel(comparison.changePct?.total_sales_value) : 'AI-optimised production plan',
        },
      ]
    : [
        {
          label: 'Stockout Risk Models',
          value: stockoutModels.length,
          suffix: ' models',
          icon: AlertTriangle,
          iconBg: 'bg-red-500',
          color: '#dc2626',
          change: stockoutModels.map(m => m.machineCode || m.machineName).join(', ') || 'None',
        },
        {
          label: 'Overproduced Models',
          value: overstockedModels.length,
          suffix: ' models',
          icon: TrendingUp,
          iconBg: 'bg-orange-500',
          color: '#ea580c',
          change: overstockedModels.map(m => m.machineCode || m.machineName).join(', ') || 'None',
        },
        {
          label: 'Pending Production Actions',
          value: pendingActions,
          suffix: ' open',
          icon: ClipboardList,
          iconBg: 'bg-amber-500',
          color: '#d97706',
          change: 'Awaiting Accept or Reject',
        },
        {
          label: 'Low-Stock Components',
          value: lowStockComponents.length,
          suffix: ' items',
          icon: PackageSearch,
          iconBg: 'bg-navy-700',
          color: '#0F4C81',
          change: lowStockComponents.map(c => c.name).slice(0, 3).join(', ') || 'None',
        },
      ];

  const aiInsights = [
    stockoutModels.length
      ? `${stockoutModels.length} model(s) are at stockout risk: ${stockoutModels.map(m => m.machineCode || m.machineName).join(', ')}.`
      : 'No models are at stockout risk right now.',
    overstockedModels.length
      ? `${overstockedModels.length} model(s) are overproduced: ${overstockedModels.map(m => m.machineCode || m.machineName).join(', ')}.`
      : 'No overproduction detected across the current inventory.',
    `${pendingActions} production recommendation(s) are waiting for an Accept or Reject decision.`,
    lowStockComponents.length
      ? `${lowStockComponents.length} component(s) need replenishment: ${lowStockComponents.map(c => c.name).slice(0, 4).join(', ')}.`
      : 'All tracked components are above their reorder point.',
  ];

  // Enrich categoryData with colors
  const enrichedCategoryData = (categoryData || []).map((c, i) => ({
    ...c,
    color: CATEGORY_COLORS[i % CATEGORY_COLORS.length],
  }));

  const activeFilterLabel = appliedFilters.start_date || appliedFilters.end_date
    ? `Date filter: ${appliedFilters.start_date || '…'} to ${appliedFilters.end_date || '…'}`
    : 'Date filter: all time';

  return (
    <div>
      {/* Page Header */}
      <PageHeader
        title={isAdmin ? 'Executive Dashboard' : 'Production Operations Dashboard'}
        subtitle={`${isAdmin ? 'Sales, forecast and system oversight' : 'Shop-floor operations and replenishment'} · ${activeFilterLabel} · Last updated: ${lastUpdated}`}
        icon={isAdmin ? Brain : ClipboardList}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="input text-xs py-1.5 px-2 w-auto"
              aria-label="Start date"
            />
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="input text-xs py-1.5 px-2 w-auto"
              aria-label="End date"
            />
            <button onClick={applyDateFilters} className="btn-secondary text-xs">Apply</button>
            {(appliedFilters.start_date || appliedFilters.end_date) && (
              <button onClick={clearDateFilters} className="btn-secondary text-xs">Clear</button>
            )}
            <button onClick={() => fetchDashboard(appliedFilters)} className="btn-secondary text-xs">
              <RefreshCw size={14} />
              Refresh
            </button>
          </div>
        }
      />

      {comparison && (
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="card p-4 mb-6 bg-gray-50/60">
          <p className="text-xs font-semibold text-gray-700 mb-2">
            Comparison (current vs previous period, same length): {comparison.period.start} to {comparison.period.end} vs {comparison.previousPeriod.start} to {comparison.previousPeriod.end}
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div><span className="text-gray-500">Orders: </span><span className="font-semibold text-gray-900">{comparison.current.order_count}</span> <span className="text-gray-500">(prev {comparison.previous.order_count}, {changeLabel(comparison.changePct?.order_count, 'n/a')})</span></div>
            <div><span className="text-gray-500">Units sold: </span><span className="font-semibold text-gray-900">{comparison.current.total_units}</span> <span className="text-gray-500">(prev {comparison.previous.total_units}, {changeLabel(comparison.changePct?.total_units, 'n/a')})</span></div>
            <div><span className="text-gray-500">Sales value: </span><span className="font-semibold text-gray-900">₹{Number(comparison.current.total_sales_value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}</span> <span className="text-gray-500">(prev ₹{Number(comparison.previous.total_sales_value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}, {changeLabel(comparison.changePct?.total_sales_value, 'n/a')})</span></div>
          </div>
        </motion.div>
      )}

      {/* System & Data Health strip (ADMIN only) */}
      {isAdmin && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="card p-4 mb-6 grid grid-cols-2 md:grid-cols-4 gap-4 bg-gray-50/50"
        >
          {[
            {
              label: 'Last Data Import',
              value: sysStatus?.last_data_sync_time
                ? new Date(sysStatus.last_data_sync_time).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'short' })
                : '—',
            },
            {
              label: 'Database Connection',
              value: sysStatus?.database_status || '—',
              dot: sysStatus?.database_status === 'CONNECTED' ? 'bg-emerald-500' : 'bg-red-500',
            },
            {
              label: 'Last Forecast Run',
              value: sysStatus?.last_model_training_time
                ? new Date(sysStatus.last_model_training_time).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'short' })
                : '—',
            },
            {
              label: 'Errors (Last 24h)',
              value: sysStatus?.error_count_last_24h ?? '—',
              dot: (sysStatus?.error_count_last_24h ?? 0) > 0 ? 'bg-red-500' : 'bg-emerald-500',
            },
          ].map((item) => (
            <div key={item.label} className="flex items-center gap-3">
              <div
                className={`w-9 h-9 rounded-xl flex items-center justify-center bg-white border border-gray-200 ${
                  item.dot ? '' : 'opacity-90'
                }`}
              >
                {item.dot
                  ? <span className={`w-2.5 h-2.5 rounded-full ${item.dot}`} />
                  : <Database size={16} className="text-navy-700" />}
              </div>
              <div className="min-w-0">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-400">{item.label}</p>
                <p className="text-xs font-bold text-gray-900 truncate">{String(item.value)}</p>
              </div>
            </div>
          ))}
        </motion.div>
      )}

      {/* AI Insights (both roles) */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="card p-5 mb-6"
      >
        <div className="flex items-center gap-2 mb-3">
          <div className="w-8 h-8 rounded-lg bg-teal-50 flex items-center justify-center">
            <Brain size={16} className="text-teal-600" />
          </div>
          <div>
            <h2 className="section-title">AI Insights</h2>
            <p className="text-xs text-gray-500">Recommended focus for this week</p>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {aiInsights.map((insight, i) => (
            <div key={i} className="flex items-start gap-2 text-xs text-gray-600 p-2.5 bg-gray-50 rounded-lg">
              <span className="w-1.5 h-1.5 rounded-full bg-teal-500 mt-1.5 flex-shrink-0" />
              {insight}
            </div>
          ))}
        </div>
      </motion.div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        {kpiCards.map((kpi, i) => {
          const Icon = kpi.icon;
          return (
            <motion.div
              key={kpi.label}
              custom={i}
              variants={CARD_VARIANTS}
              initial="hidden"
              animate="visible"
              className="card p-5 card-hover cursor-pointer"
            >
              <div className="flex items-start justify-between mb-3">
                <div className={`w-10 h-10 ${kpi.iconBg} rounded-xl flex items-center justify-center`}>
                  <Icon size={20} className="text-white" />
                </div>
                <span className="text-xs text-emerald-600 font-semibold bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                  Live DB
                </span>
              </div>
              <p className="text-2xl font-bold text-gray-900 mb-1">
                {kpi.format === 'currency'
                  ? <>{kpi.prefix}{Number(kpi.value || 0).toLocaleString('en-IN', { maximumFractionDigits: 1 })}{kpi.suffix}</>
                  : <AnimatedNumber value={typeof kpi.value === 'number' ? kpi.value : 0} suffix={kpi.suffix} />}
              </p>
              <p className="text-xs text-gray-500 font-medium mb-2">{kpi.label}</p>
              <p className="text-xs text-gray-400 truncate" title={String(kpi.change)}>{kpi.change}</p>
            </motion.div>
          );
        })}
      </div>

      {/* Main content grid (Admin executive view) */}
      {isAdmin && (
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5 mb-5">
        {/* Historical Orders Chart */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.35, duration: 0.4 }}
          className="card p-5 xl:col-span-2"
        >
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="section-title">Sales &amp; Forecast Overview</h2>
              <p className="text-xs text-gray-500 mt-0.5">Historical order quantities and forecast demand from the database</p>
            </div>
            <span className="text-xs bg-teal-50 text-teal-700 font-semibold px-2 py-0.5 rounded-full border border-teal-200">
              Live
            </span>
          </div>
          {chartData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-gray-400 text-sm">
              No order data found. Import a CSV to see data here.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                <Tooltip content={<CustomTooltip />} />
                <Bar dataKey="Historical" fill="#0F4C81" radius={[3, 3, 0, 0]} name="Orders" />
                <Bar dataKey="Forecast" fill="#14B8A6" radius={[3, 3, 0, 0]} name="Forecast" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </motion.div>

        {/* Category Distribution */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4, duration: 0.4 }}
          className="card p-5 flex flex-col"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="section-title">Sales by Category</h2>
            <span className="text-xs bg-teal-50 text-teal-700 font-semibold px-2 py-0.5 rounded-full border border-teal-200">
              Live
            </span>
          </div>

          {enrichedCategoryData.length === 0 ? (
            <div className="flex-1 flex items-center justify-center text-gray-400 text-sm">
              No category data. Import orders CSV to populate.
            </div>
          ) : (
            <>
              <ResponsiveContainer width="100%" height={160}>
                <PieChart>
                  <Pie
                    data={enrichedCategoryData}
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={70}
                    paddingAngle={2}
                    dataKey="value"
                  >
                    {enrichedCategoryData.map((entry, index) => (
                      <Cell key={index} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(v, n) => [v + ' units', n]}
                    contentStyle={{ borderRadius: 8, fontSize: 12, border: '1px solid #e2e8f0' }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1 mt-1">
                {enrichedCategoryData.slice(0, 6).map(cat => (
                  <div key={cat.name} className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ backgroundColor: cat.color }} />
                    <span className="text-xs text-gray-600 truncate">{cat.name}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </motion.div>
      </div>
      )}

      {/* Low-stock components (Production Manager) */}
      {isProductionManager && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="card overflow-hidden mb-5"
        >
          <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
            <div>
              <h2 className="section-title">Low-Stock Components</h2>
              <p className="text-xs text-gray-500 mt-0.5">Components at or below their reorder point</p>
            </div>
            <span className="text-xs font-bold text-red-600 bg-red-50 border border-red-200 px-2 py-0.5 rounded-full">
              {lowStockComponents.length} need action
            </span>
          </div>
          {lowStockComponents.length === 0 ? (
            <div className="p-6 text-center text-gray-400 text-sm">All components are above their reorder point.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full data-table">
                <thead>
                  <tr>
                    <th>Component</th>
                    <th>Supplier</th>
                    <th className="text-center">Current Stock</th>
                    <th className="text-center">Days of Supply</th>
                    <th className="text-center">Lead Time</th>
                    <th className="text-center">Suggested Order</th>
                  </tr>
                </thead>
                <tbody>
                  {lowStockComponents.map((c) => {
                    const suggested = Math.max(0, Math.round((((c.lead_time_days || 0) * 1.5) - (c.days_of_supply || 0)) * (c.avg_daily_usage || 0)));
                    return (
                      <tr key={c.id}>
                        <td className="font-semibold text-gray-900">{c.name}</td>
                        <td className="text-gray-500 text-xs">{c.supplier}</td>
                        <td className="text-center font-semibold text-red-600">{c.current_stock} {c.unit}</td>
                        <td className="text-center">{c.days_of_supply}d</td>
                        <td className="text-center text-teal-600">{c.lead_time_days}d</td>
                        <td className="text-center font-bold text-navy-900">{suggested} {c.unit}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </motion.div>
      )}

      {/* Production Health Table */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.5, duration: 0.4 }}
        className="card overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
          <div>
            <h2 className="section-title">Production Health Monitor</h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Live inventory and production status — {productionHealth.length} machine lines
            </p>
          </div>
        </div>
        {productionHealth.length === 0 ? (
          <div className="p-8 text-center text-gray-400 text-sm">
            No inventory data found. Import an inventory CSV to see production health.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full data-table">
              <thead>
                <tr>
                  <th>Machine Model</th>
                  <th>Category</th>
                  <th>Current Stock</th>
                  <th>In Production</th>
                  <th>Coverage</th>
                  <th>Health</th>
                </tr>
              </thead>
              <tbody>
                {productionHealth.map((row, i) => {
                  const total = (row.currentStock || 0) + (row.inProduction || 0);
                  const forecast = row.forecastQ || 50;
                  const coverage = Math.round((total / Math.max(forecast, 1)) * 100);
                  return (
                    <motion.tr
                      key={row.machineId || i}
                      initial={{ opacity: 0, x: -10 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: 0.55 + i * 0.03 }}
                    >
                      <td className="font-semibold text-gray-900">{row.machineCode || row.machineName}</td>
                      <td className="text-gray-500 text-xs">{row.machineCategory || 'Machinery'}</td>
                      <td className="font-medium">{row.currentStock ?? 0}</td>
                      <td className="text-teal-600 font-medium">{row.inProduction ?? 0}</td>
                      <td>
                        <div className="flex items-center gap-2">
                          <div className="w-20 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                coverage < 50 ? 'bg-red-500' : coverage > 120 ? 'bg-orange-500' : 'bg-emerald-500'
                              }`}
                              style={{ width: `${Math.min(coverage, 100)}%` }}
                            />
                          </div>
                          <span className="text-xs text-gray-500">{coverage}%</span>
                        </div>
                      </td>
                      <td>
                        <StatusBadge
                          status={
                            row.status === 'critical' ? 'Critical'
                            : row.status === 'overstocked' ? 'Overstocked'
                            : 'Optimal'
                          }
                        />
                      </td>
                    </motion.tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </motion.div>
    </div>
  );
}
