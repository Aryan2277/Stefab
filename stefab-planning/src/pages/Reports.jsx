import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { FileText, Download, Share2, Printer, CheckCircle, TrendingUp, Package, IndianRupee, Database, AlertTriangle } from 'lucide-react';
import { PageHeader, ProgressBar } from '../components/ui';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer, PieChart, Pie, Cell
} from 'recharts';
import { getReportSummary } from '../api/dashboard';
import { getRegionalAnalytics } from '../api/orders';
import { getComponentInventory, getProductionRecommendations } from '../api/inventory';
import { getForecastSummary } from '../api/forecast';

const REPORT_SECTIONS = [
  { id: 'executive', label: 'Executive Summary', icon: CheckCircle },
  { id: 'forecast', label: 'Forecast Summary', icon: TrendingUp },
  { id: 'regional', label: 'Demand by Region', icon: TrendingUp },
  { id: 'production', label: 'Production Plan', icon: Package },
  { id: 'inventory', label: 'Inventory Recommendations', icon: Package },
  { id: 'savings', label: 'Estimated Savings', icon: IndianRupee },
];

// Reorder qty for a component — same live logic as the Inventory Planning page
function suggestedPurchase(comp) {
  const safeDays = (comp.leadTimeDays ?? comp.lead_time_days ?? 0) * 1.5;
  const daysOfSupply = comp.daysOfSupply ?? comp.days_of_supply ?? 0;
  const avgDaily = comp.avgDailyUsage ?? comp.avg_daily_usage ?? 0;
  const gapDays = Math.max(0, safeDays - daysOfSupply);
  return Math.max(0, Math.round(gapDays * avgDaily));
}

export default function Reports() {
  const [summary, setSummary] = useState(null);        // shared dashboard/report summary
  const [regional, setRegional] = useState([]);        // orders/regional
  const [components, setComponents] = useState([]);    // inventory/components
  const [recommendations, setRecommendations] = useState([]); // production/recommendations
  const [forecast, setForecast] = useState([]);        // forecast/summary
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [appliedFilters, setAppliedFilters] = useState({ start_date: '', end_date: '' });

  const fetchReport = async (filters = appliedFilters) => {
    setLoading(true);
    setError(null);
    try {
      const params = {};
      if (filters.start_date) params.start_date = filters.start_date;
      if (filters.end_date) params.end_date = filters.end_date;
      const [dash, reg, comps, recs, fc] = await Promise.all([
        getReportSummary(params),
        getRegionalAnalytics(24),
        getComponentInventory().catch(() => []),
        getProductionRecommendations().catch(() => []),
        getForecastSummary().catch(() => []),
      ]);
      setSummary(dash);
      setRegional(reg || []);
      setComponents(comps || []);
      setRecommendations(recs || []);
      setForecast(fc || []);
    } catch (err) {
      setError(err.message || 'Failed to load report data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReport(appliedFilters);
  }, [appliedFilters]);

  const handlePrint = () => window.print();

  const applyDateFilters = () => setAppliedFilters({ start_date: startDate, end_date: endDate });
  const clearDateFilters = () => { setStartDate(''); setEndDate(''); setAppliedFilters({ start_date: '', end_date: '' }); };

  const productionHealth = summary?.productionHealth || [];
  const stockoutModels = productionHealth.filter(h => h.status === 'critical').length;
  const overproducedModels = productionHealth.filter(h => h.status === 'overstocked').length;

  const totalForecastUnits = forecast.reduce((s, f) => s + (f.forecast_total || 0), 0);
  const forecastRevenue = forecast.reduce((s, f) => s + ((f.forecast_total || 0) * (f.unit_price || 0)), 0);
  const totalRegionRevenue = regional.reduce((s, r) => s + (r.revenue || 0), 0);

  const topMachines = [...forecast].sort((a, b) => (b.forecast_total || 0) - (a.forecast_total || 0)).slice(0, 5);

  const inc = recommendations.filter(r => r.action === 'Increase Production');
  const maint = recommendations.filter(r => r.action === 'Maintain');
  const red = recommendations.filter(r => r.action === 'Reduce Production');
  const totalRecUnits = recommendations.reduce((s, r) => s + (r.recommended_production || 0), 0);

  const reorderComps = components
    .filter(c => c.reorder_needed)
    .map(c => ({
      name: `${c.name} (${c.supplier})`,
      qty: suggestedPurchase(c),
      value: suggestedPurchase(c) * (c.unit_cost ?? c.unitCost ?? 0),
      urgent: (c.status || '').toLowerCase().includes('critical'),
      unit: c.unit,
    }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 6);

  const monthCols = forecast[0]?.months?.map(m => m.month) || ['M1', 'M2', 'M3'];
  const forecastBarData = forecast.map(f => {
    const row = { name: f.model_code, total: f.forecast_total };
    (f.months || []).forEach((m, i) => { row[monthCols[i]] = m.predicted_qty; });
    return row;
  });

  const categoryPie = (summary?.categoryData || []).map((c, i) => ({
    ...c,
    color: ['#0F4C81', '#14B8A6', '#F59E0B', '#7C3AED', '#EF4444', '#059669', '#F97316'][i % 7],
  }));

  const reportPeriod = (appliedFilters.start_date || appliedFilters.end_date)
    ? `${appliedFilters.start_date || '…'} to ${appliedFilters.end_date || '…'}`
    : (monthCols.length >= 2 ? `${monthCols[0]} – ${monthCols[monthCols.length - 1]}` : 'Current quarter');
  const generatedOn = new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
  const comparison = summary?.comparison;

  const changeLabel = (change) => {
    if (change === null || change === undefined) return 'n/a';
    const sign = change > 0 ? '+' : '';
    return `${sign}${change}%`;
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center">
          <Database size={40} className="mx-auto mb-3 text-navy-600 animate-pulse" />
          <p className="text-gray-600 font-medium">Compiling live report from PostgreSQL…</p>
        </div>
      </div>
    );
  }

  if (error && !summary) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center bg-red-50 border border-red-200 rounded-xl p-8 max-w-md">
          <AlertTriangle size={40} className="mx-auto mb-3 text-red-500" />
          <h3 className="font-bold text-red-700 mb-2">Failed to load report data</h3>
          <p className="text-red-600 text-sm mb-4">{error}</p>
          <button onClick={() => fetchReport(appliedFilters)} className="btn-secondary text-sm">Retry</button>
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Reports"
        subtitle={`Live executive and operational reports (shared metrics with Dashboard) · Period: ${reportPeriod}`}
        icon={FileText}
        actions={
          <div className="flex flex-wrap gap-2">
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="input text-xs py-1.5 px-2 w-auto" aria-label="Start date" />
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="input text-xs py-1.5 px-2 w-auto" aria-label="End date" />
            <button onClick={applyDateFilters} className="btn-secondary text-xs">Apply</button>
            {(appliedFilters.start_date || appliedFilters.end_date) && <button onClick={clearDateFilters} className="btn-secondary text-xs">Clear</button>}
            <button onClick={handlePrint} className="btn-secondary text-xs">
              <Printer size={14} />
              Print
            </button>
            <button className="btn-secondary text-xs">
              <Share2 size={14} />
              Share
            </button>
            <button className="btn-teal text-xs">
              <Download size={14} />
              Download PDF
            </button>
          </div>
        }
      />

      {comparison && (
        <div className="card p-4 mb-5 bg-gray-50/60">
          <p className="text-xs font-semibold text-gray-700 mb-1">
            Period comparison: {comparison.period.start}–{comparison.period.end} vs {comparison.previousPeriod.start}–{comparison.previousPeriod.end}
          </p>
          <p className="text-xs text-gray-600">
            Orders {comparison.current.order_count} (prev {comparison.previous.order_count}, {changeLabel(comparison.changePct?.order_count)}) ·
            Units {comparison.current.total_units} (prev {comparison.previous.total_units}, {changeLabel(comparison.changePct?.total_units)}) ·
            Sales ₹{Number(comparison.current.total_sales_value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })} (prev ₹{Number(comparison.previous.total_sales_value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}, {changeLabel(comparison.changePct?.total_sales_value)})
          </p>
        </div>
      )}

      {/* Report Navigation */}
      <div className="flex gap-2 mb-5 flex-wrap">
        {REPORT_SECTIONS.map((s) => (
          <a key={s.id} href={`#${s.id}`} className="btn-secondary text-xs">
            {s.label}
          </a>
        ))}
      </div>

      <div className="space-y-5">
        {/* Executive Summary */}
        <motion.section
          id="executive"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="card p-6"
        >
          <div className="flex items-center justify-between mb-5">
            <div>
              <h2 className="text-xl font-bold text-gray-900">Executive Summary</h2>
              <p className="text-sm text-gray-500 mt-0.5">Stefab Smart Demand & Production Planning System</p>
            </div>
            <div className="text-right">
              <p className="text-xs text-gray-500">Report Period</p>
              <p className="font-bold text-navy-900">{reportPeriod}</p>
              <p className="text-xs text-gray-400">Generated: {generatedOn} · Live DB</p>
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-5">
            {[
              { label: 'Forecast Units (Next 3M)', value: totalForecastUnits.toLocaleString('en-IN'), unit: 'units', color: '#0F4C81', bg: 'bg-navy-50' },
              { label: 'Forecast Revenue Projection', value: `₹${(forecastRevenue / 10000000).toFixed(1)} Cr`, unit: '', color: '#059669', bg: 'bg-emerald-50' },
              { label: 'Orders (selected period)', value: String(summary?.kpiData?.totalOrders?.value ?? '—'), unit: comparison ? `(${changeLabel(comparison.changePct?.order_count)} vs prev)` : '', color: '#14B8A6', bg: 'bg-teal-50' },
              { label: 'Sales Value (period)', value: `₹${(((summary?.kpiData?.totalSalesValue?.value || 0) / 10000000)).toFixed(2)} Cr`, unit: comparison ? `(${changeLabel(comparison.changePct?.total_sales_value)} vs prev)` : '', color: '#7c3aed', bg: 'bg-purple-50' },
            ].map(m => (
              <div key={m.label} className={`${m.bg} rounded-xl p-4`}>
                <p className="text-2xl font-black mb-0.5" style={{ color: m.color }}>{m.value}</p>
                <p className="text-xs font-semibold text-gray-600">{m.label}</p>
                {m.unit && <p className="text-xs text-gray-400">{m.unit}</p>}
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <p className="text-sm font-semibold text-gray-700 mb-2">Top Models by Forecast Volume</p>
              {topMachines.length === 0 && <p className="text-sm text-gray-400">Run model forecasts to populate.</p>}
              {topMachines.map((m, i) => (
                <div key={m.machine_id} className="flex items-center gap-3 py-2 border-b border-gray-100 last:border-0">
                  <span className="text-xs font-bold text-gray-400 w-5">#{i + 1}</span>
                  <div className="w-2 h-2 rounded-full" style={{ backgroundColor: m.color }} />
                  <span className="text-sm font-medium text-gray-800 flex-1">{m.machine_name}</span>
                  <span className="text-xs text-gray-500">{m.forecast_total} units</span>
                </div>
              ))}
            </div>
            <div>
              <p className="text-sm font-semibold text-gray-700 mb-2">Live Alerts</p>
              <div className="space-y-2">
                <div className="flex items-center gap-2 p-2 bg-red-50 rounded-lg text-sm text-red-700">
                  <div className="w-2 h-2 rounded-full bg-red-500" />
                  {stockoutModels} model{stockoutModels === 1 ? '' : 's'} at stockout risk
                </div>
                <div className="flex items-center gap-2 p-2 bg-amber-50 rounded-lg text-sm text-amber-700">
                  <div className="w-2 h-2 rounded-full bg-amber-500" />
                  {reorderComps.length} components need reordering
                </div>
                <div className="flex items-center gap-2 p-2 bg-blue-50 rounded-lg text-sm text-blue-700">
                  <div className="w-2 h-2 rounded-full bg-blue-500" />
                  {recommendations.length} production recommendations generated
                </div>
              </div>
            </div>
          </div>
        </motion.section>

        {/* Forecast Summary */}
        <motion.section
          id="forecast"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.15 }}
          className="card p-6"
        >
          <h2 className="text-lg font-bold text-gray-900 mb-4">Forecast Summary — {reportPeriod}</h2>
          {forecastBarData.length === 0 ? (
            <p className="text-sm text-gray-400 py-8 text-center">No persisted forecasts yet — open the Demand Forecast page to run the Prophet models.</p>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={forecastBarData} margin={{ top: 0, right: 10, left: -10, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} angle={-30} textAnchor="end" />
                <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={{ borderRadius: 8, fontSize: 12, border: '1px solid #e2e8f0' }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {monthCols.map((mth, i) => (
                  <Bar key={mth} dataKey={mth} fill={['#0F4C81', '#14B8A6', '#7c3aed'][i % 3]} radius={[3, 3, 0, 0]} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          )}
        </motion.section>

        {/* Demand by Region */}
        <motion.section
          id="regional"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="card p-6"
        >
          <h2 className="text-lg font-bold text-gray-900 mb-4">Demand by Region</h2>
          <div className="overflow-x-auto">
            <table className="w-full data-table">
              <thead>
                <tr>
                  <th>Region</th>
                  <th>Market Share</th>
                  <th>Total Units (24M)</th>
                  <th>Q3 Forecast</th>
                  <th>YoY Growth</th>
                  <th>Revenue (₹)</th>
                  <th>Top Segment</th>
                </tr>
              </thead>
              <tbody>
                {regional.length === 0 || regional.every(r => !r.total_units) ? (
                  <tr>
                    <td colSpan={7} className="text-center text-sm text-gray-400 py-8">
                      No regional demand recorded yet — no orders exist for this scope, so market share,
                      growth and top segment are not shown.
                    </td>
                  </tr>
                ) : regional.map(r => (
                  <tr key={r.region_id}>
                    <td className="font-semibold text-gray-900">{r.region}</td>
                    <td>
                      <div className="flex items-center gap-2">
                        <ProgressBar value={r.weight * 100} max={100} color="#0F4C81" className="w-20" />
                        <span className="text-xs">{Math.round(r.weight * 100)}%</span>
                      </div>
                    </td>
                    <td className="font-semibold">{r.total_units}</td>
                    <td className="text-teal-600 font-medium">{r.forecast_demand}</td>
                    <td className="text-emerald-600 font-semibold">+{r.growth_pct}%</td>
                    <td>₹{(r.revenue / 10000000).toFixed(2)} Cr</td>
                    <td className="text-gray-500 text-xs">{r.total_units ? r.top_segment : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </motion.section>

        {/* Production Plan */}
        <motion.section
          id="production"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.25 }}
          className="card p-6"
        >
          <h2 className="text-lg font-bold text-gray-900 mb-4">Production Plan — Next Quarter</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
            {[
              { label: 'Models to Ramp Up', value: inc.length, color: '#059669' },
              { label: 'Models to Maintain', value: maint.length, color: '#d97706' },
              { label: 'Total Recommended Units', value: totalRecUnits.toLocaleString('en-IN'), color: '#0F4C81' },
            ].map(m => (
              <div key={m.label} className="text-center p-4 bg-gray-50 rounded-xl">
                <p className="text-3xl font-black mb-1" style={{ color: m.color }}>{m.value}</p>
                <p className="text-sm text-gray-600">{m.label}</p>
              </div>
            ))}
          </div>
          {inc.length > 0 && (
            <div className="p-4 bg-navy-50 border border-navy-200 rounded-xl text-sm text-navy-800">
              <strong>Priority Start Recommendations:</strong>{' '}
              {inc.slice(0, 4).map(r => `${r.machine_name} (${r.priority}, +${r.recommended_production} units)`).join(' · ')}.
              {red.length > 0 && ` Reduce output for ${red.map(r => r.machine_name).join(', ')}.`}
            </div>
          )}
        </motion.section>

        {/* Inventory Recommendations */}
        <motion.section
          id="inventory"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
          className="card p-6"
        >
          <h2 className="text-lg font-bold text-gray-900 mb-4">Inventory Recommendations</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <p className="text-sm font-semibold text-gray-700 mb-3">Components to Order (Live)</p>
              {reorderComps.length === 0 ? (
                <p className="text-sm text-gray-400">No components currently need reordering.</p>
              ) : reorderComps.map(item => (
                <div key={item.name} className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0">
                  <div className="flex items-center gap-2">
                    <div className={`w-2 h-2 rounded-full ${item.urgent ? 'bg-red-500' : 'bg-amber-500'}`} />
                    <span className="text-sm text-gray-800">{item.name}</span>
                  </div>
                  <div className="text-right">
                    <span className="text-xs font-bold text-navy-900">₹{((item.value) / 100000).toFixed(1)}L</span>
                    <span className="text-xs text-gray-400 ml-2">({item.qty} {item.unit})</span>
                  </div>
                </div>
              ))}
            </div>
            <div className="flex justify-center">
              {categoryPie.length === 0 ? (
                <p className="text-sm text-gray-400 self-center">No category data.</p>
              ) : (
                <ResponsiveContainer width={200} height={200}>
                  <PieChart>
                    <Pie data={categoryPie} cx="50%" cy="50%" outerRadius={80} dataKey="value" paddingAngle={2}>
                      {categoryPie.map((e, i) => <Cell key={i} fill={e.color} />)}
                    </Pie>
                    <Tooltip formatter={(v) => [`${v} units`, '']} contentStyle={{ borderRadius: 8, fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </motion.section>

        {/* Estimated Savings */}
        <motion.section
          id="savings"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.35 }}
          className="card p-6 bg-gradient-to-br from-emerald-50 to-teal-50 border border-emerald-200"
        >
          <h2 className="text-lg font-bold text-gray-900 mb-4">Estimated Savings & Efficiency — Live</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
            {[
              { label: 'Realised Revenue (24M)', value: `₹${(totalRegionRevenue / 10000000).toFixed(1)} Cr`, desc: 'Across all regions', color: '#0F4C81' },
              { label: 'Estimated Cost Savings', value: `₹${((summary?.kpiData?.estimatedCostSavings?.value || 0) / 10000000).toFixed(1)} Cr`, desc: '≈10% of period sales value (shared metric)', color: '#059669' },
              { label: 'Stockout-Risk Models', value: stockoutModels, desc: 'Coverage below 50%', color: '#dc2626' },
              { label: 'Overproduced Models', value: overproducedModels, desc: 'Coverage above 120%', color: '#ea580c' },
            ].map(m => (
              <div key={m.label} className="bg-white rounded-xl p-4 border border-emerald-100 shadow-sm">
                <p className="text-2xl font-black mb-1" style={{ color: m.color }}>{m.value}</p>
                <p className="text-sm font-semibold text-gray-900 mb-0.5">{m.label}</p>
                <p className="text-xs text-gray-500">{m.desc}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-center justify-between p-4 bg-white rounded-xl border border-emerald-200">
            <div>
              <p className="text-sm text-gray-600">Total Identified Savings (selected period)</p>
              <p className="text-3xl font-black text-emerald-600">₹{((summary?.kpiData?.estimatedCostSavings?.value || 0) / 10000000).toFixed(1)} Cr</p>
            </div>
            <div className="text-right">
              <p className="text-sm text-gray-600">Live from DB</p>
              <p className="text-lg font-bold text-emerald-600">Shared with Dashboard</p>
            </div>
          </div>
        </motion.section>
      </div>
    </div>
  );
}
