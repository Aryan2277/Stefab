import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Activity, TrendingUp, AlertTriangle, Package, MapPin, IndianRupee, Clock, Database, RefreshCw } from 'lucide-react';
import { PageHeader, ConfidenceBadge } from '../components/ui';
import { getInventoryOverview, getComponentInventory } from '../api/inventory';
import { getRegionalAnalytics, getSegmentAnalytics } from '../api/orders';
import { getForecastSummary } from '../api/forecast';

const ICON_MAP = {
  'trending-up': TrendingUp,
  'map-pin': MapPin,
  'alert-triangle': AlertTriangle,
  'package': Package,
  'briefcase': Activity,
  'indian-rupee': IndianRupee,
  'clock': Clock,
};

const GRADIENT_MAP = {
  navy: 'from-navy-900 to-blue-700',
  teal: 'from-teal-500 to-teal-700',
  red: 'from-red-500 to-red-700',
  purple: 'from-purple-600 to-purple-800',
  orange: 'from-orange-500 to-orange-700',
  green: 'from-emerald-500 to-emerald-700',
};

const IMPACT_BADGE = {
  Critical: 'bg-red-100 text-red-700 border-red-200',
  High: 'bg-orange-100 text-orange-700 border-orange-200',
  Medium: 'bg-amber-100 text-amber-700 border-amber-200',
  Low: 'bg-emerald-100 text-emerald-700 border-emerald-200',
};

const cr = (v) => `₹${((v || 0) / 10000000).toFixed(1)} Cr`;

function buildInsights({ inventory, components, regional, segments, forecast }) {
  const insights = [];
  const now = new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });

  // 1. Component shortages
  const shortages = components.filter(c => c.reorder_needed);
  if (shortages.length > 0) {
    const worst = [...shortages].sort((a, b) => a.days_of_supply - b.days_of_supply).slice(0, 3);
    insights.push({
      icon: 'package', color: 'orange', impact: shortages.some(c => c.status.toLowerCase().includes('critical')) ? 'High' : 'Medium',
      category: 'Inventory', confidence: 100,
      title: `${shortages.length} components are below their safe-stock buffer`,
      body: `${worst.map(c => `${c.name} (${c.days_of_supply}d of supply left)`).join('; ')}. Place purchase orders to cover the ${worst[0].lead_time_days}-day supplier lead time.`,
      timestamp: `Live · ${now}`,
    });
  }

  // 2. Machine stockout risk
  const risky = inventory.filter(i => i.status === 'Critical' || i.status === 'Low');
  if (risky.length > 0) {
    const critical = risky.filter(i => i.status === 'Critical');
    insights.push({
      icon: 'alert-triangle', color: 'red', impact: critical.length ? 'Critical' : 'High',
      category: 'Inventory', confidence: 100,
      title: `${risky.length} machine models at stockout or low-stock risk`,
      body: `${risky.map(i => `${i.machine_code} (${i.coverage_pct}% coverage)`).join(', ')}. ${critical.length ? `${critical.length} model${critical.length > 1 ? 's' : ''} below 50% coverage — start production runs.` : 'Stock levels will fall below forecast demand without intervention.'}`,
      timestamp: `Live · ${now}`,
    });
  }

  // 3. Overstocked models
  const over = inventory.filter(i => i.status === 'Healthy' && i.coverage_pct > 120);
  if (over.length > 0) {
    insights.push({
      icon: 'trending-up', color: 'green', impact: 'Low',
      category: 'Production', confidence: 100,
      title: `${over.length} model${over.length > 1 ? 's are' : ' is'} overstocked above 120% coverage`,
      body: `${over.map(i => `${i.machine_code} at ${i.coverage_pct}% coverage with ${i.current_stock} units`).join('; ')}. Reallocate assembly capacity to higher-demand models.`,
      timestamp: `Live · ${now}`,
    });
  }

  // 4. Top region by revenue
  if (regional.length > 0) {
    const top = [...regional].sort((a, b) => b.revenue - a.revenue)[0];
    insights.push({
      icon: 'map-pin', color: 'navy', impact: 'Medium',
      category: 'Regional', confidence: 100,
      title: `${top.region} leads regional revenue at ${cr(top.revenue)}`,
      body: `${top.region} contributed ${top.total_units.toLocaleString('en-IN')} units across ${top.total_orders} orders (+${top.growth_pct}% YoY). Top vertical: ${top.top_segment}. Q3 forecast: ${top.forecast_demand} units.`,
      timestamp: `Live · ${now}`,
    });
    // 5. Fastest growing region
    const fastest = [...regional].sort((a, b) => b.growth_pct - a.growth_pct)[0];
    if (fastest.growth_pct > 10) {
      insights.push({
        icon: 'briefcase', color: 'teal', impact: 'Medium',
        category: 'Regional', confidence: 100,
        title: `${fastest.region} is growing fastest at +${fastest.growth_pct}% YoY`,
        body: `While ${cr(fastest.revenue)} in revenue this year, ${fastest.region}'s demand is expanding fastest — plan safety stock and regional inventory ahead of demand.`,
        timestamp: `Live · ${now}`,
      });
    }
  }

  // 6. Fastest growing customer segment
  if (segments.length > 0) {
    const top = [...segments].sort((a, b) => b.growth_pct - a.growth_pct)[0];
    insights.push({
      icon: 'briefcase', color: 'purple', impact: 'Medium',
      category: 'Customer Segments', confidence: 100,
      title: `${top.name} is the fastest-growing segment at +${top.growth_pct}% YoY`,
      body: `${top.name} ordered ${top.total_units.toLocaleString('en-IN')} units worth ${cr(top.revenue)} over 24 months. Focus sales and production allocation here for maximum growth.`,
      timestamp: `Live · ${now}`,
    });
  }

  // 7. Demand forecast momentum
  if (forecast.length > 0) {
    const up = forecast.filter(f => f.trend_pct != null && f.trend_pct >= 10);
    const down = forecast.filter(f => f.trend_pct != null && f.trend_pct <= -10);
    const avgConf = Math.round(forecast.reduce((s, f) => s + f.confidence_pct, 0) / forecast.length);
    if (up.length > 0 || down.length > 0) {
      insights.push({
        icon: 'trending-up', color: down.length > up.length ? 'red' : 'green', impact: down.length > up.length ? 'High' : 'Medium',
        category: 'Forecast', confidence: avgConf,
        title: down.length > up.length
          ? `${down.length} models show falling forecast demand`
          : `${up.length} models show rising forecast demand`,
        body: up.length > 0 ? `Forecast growth leaders: ${up.map(f => `${f.model_code} (+${f.trend_pct}%)`).join(', ')}.` : `Declining: ${down.map(f => `${f.model_code} (${f.trend_pct}%)`).join(', ')}. Align production plans accordingly.`,
        timestamp: `Live · ${now}`,
      });
    }
    insights.push({
      icon: 'clock', color: 'navy', impact: 'Low',
      category: 'Forecast Model', confidence: avgConf,
      title: `Forecasts refreshed for ${forecast.length} models (avg confidence ${avgConf}%)`,
      body: `Latest generation persisted to the forecast table: ${forecast[0]?.months?.[0]?.month} through ${forecast[0]?.months?.[forecast[0].months.length - 1]?.month}.`,
      timestamp: `Live · ${now}`,
    });
  }

  // 8. Financial: estimated savings
  const totalRevenue = regional.reduce((s, r) => s + r.revenue, 0);
  if (totalRevenue > 0) {
    insights.push({
      icon: 'indian-rupee', color: 'green', impact: 'Medium',
      category: 'Finance', confidence: 100,
      title: `Estimated planning savings of ${cr(totalRevenue * 0.1)}`,
      body: `Roughly 10% of the ${cr(totalRevenue)} order pipeline can be captured through better demand alignment — reduced overproduction, bulk procurement, and inventory optimisation.`,
      timestamp: `Live · ${now}`,
    });
  }

  return insights;
}

export default function AIInsights() {
  const [insights, setInsights] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [inv, comps, regional, segments, forecast] = await Promise.all([
        getInventoryOverview().catch(() => []),
        getComponentInventory().catch(() => []),
        getRegionalAnalytics(24).catch(() => []),
        getSegmentAnalytics(24).catch(() => []),
        getForecastSummary().catch(() => []),
      ]);
      setInsights(buildInsights({ inventory: inv || [], components: comps || [], regional: regional || [], segments: segments || [], forecast: forecast || [] }));
    } catch (err) {
      setError(err.message || 'Failed to generate insights.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchData(); }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center">
          <Database size={40} className="mx-auto mb-3 text-navy-600 animate-pulse" />
          <p className="text-gray-600 font-medium">Generating insights from live database data…</p>
        </div>
      </div>
    );
  }

  if (error && insights.length === 0) {
    return (
      <div className="flex items-center justify-center min-h-64">
        <div className="text-center bg-red-50 border border-red-200 rounded-xl p-8 max-w-md">
          <AlertTriangle size={40} className="mx-auto mb-3 text-red-500" />
          <h3 className="font-bold text-red-700 mb-2">Failed to generate insights</h3>
          <p className="text-red-600 text-sm mb-4">{error}</p>
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="AI Insights"
        subtitle="Live insights computed from inventory, demand, and forecast data in the database"
        icon={Activity}
        actions={
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5 px-3 py-1.5 bg-teal-50 border border-teal-200 rounded-lg">
              <div className="w-2 h-2 rounded-full bg-teal-500 animate-pulse" />
              <span className="text-xs font-semibold text-teal-700">Live DB · ML engine</span>
            </div>
            <button onClick={fetchData} className="btn-secondary text-xs"><RefreshCw size={12} /> Refresh</button>
          </div>
        }
      />

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {[
          { label: 'Total Insights', value: insights.length, color: '#0F4C81', bg: 'bg-navy-50' },
          { label: 'Critical Alerts', value: insights.filter(i => i.impact === 'Critical').length, color: '#dc2626', bg: 'bg-red-50' },
          { label: 'High Impact', value: insights.filter(i => i.impact === 'High').length, color: '#ea580c', bg: 'bg-orange-50' },
          { label: 'Avg Confidence', value: `${Math.round(insights.reduce((s, i) => s + i.confidence, 0) / Math.max(insights.length, 1))}%`, color: '#059669', bg: 'bg-emerald-50' },
        ].map((stat, i) => (
          <motion.div
            key={stat.label}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.07 }}
            className={`card p-4 ${stat.bg}`}
          >
            <p className="text-2xl font-black mb-1" style={{ color: stat.color }}>{stat.value}</p>
            <p className="text-xs font-semibold text-gray-600">{stat.label}</p>
          </motion.div>
        ))}
      </div>

      {/* Insight Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {insights.map((insight, i) => {
          const Icon = ICON_MAP[insight.icon] || Activity;
          const gradient = GRADIENT_MAP[insight.color] || GRADIENT_MAP.navy;
          return (
            <motion.div
              key={`${insight.category}-${i}`}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.08 }}
              whileHover={{ y: -3, transition: { duration: 0.2 } }}
              className="card card-hover overflow-hidden cursor-pointer"
            >
              <div className={`bg-gradient-to-r ${gradient} px-5 py-4 text-white`}>
                <div className="flex items-start justify-between">
                  <div className="w-9 h-9 bg-white/15 rounded-xl flex items-center justify-center flex-shrink-0">
                    <Icon size={18} />
                  </div>
                  <div className="flex flex-col items-end gap-1.5">
                    <span className={`text-xs font-bold px-2 py-0.5 rounded-full border ${IMPACT_BADGE[insight.impact]}`}>
                      {insight.impact} Impact
                    </span>
                    <span className="text-xs bg-white/15 text-white px-2 py-0.5 rounded-full">{insight.category}</span>
                  </div>
                </div>
                <h3 className="font-bold text-sm mt-3 leading-snug">{insight.title}</h3>
              </div>

              <div className="px-5 py-4">
                <p className="text-sm text-gray-600 leading-relaxed mb-4">{insight.body}</p>
                <div className="flex items-center justify-between">
                  <ConfidenceBadge value={insight.confidence} />
                  <span className="text-xs text-gray-400">{insight.timestamp}</span>
                </div>
              </div>
            </motion.div>
          );
        })}
      </div>

      {/* AI Model Info */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6 }}
        className="mt-6 card p-5 bg-gradient-to-r from-navy-50 to-teal-50 border border-navy-100"
      >
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 gradient-navy rounded-xl flex items-center justify-center">
            <Activity size={20} className="text-white" />
          </div>
          <div>
            <p className="font-bold text-navy-900">Insights computed live from the database</p>
            <p className="text-xs text-gray-500 mt-0.5">
              Inventory snapshots, regional &amp; segment demand, and persisted forecast results — refreshed every load
            </p>
          </div>
        </div>
      </motion.div>
    </div>
  );
}