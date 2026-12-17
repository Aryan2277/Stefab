import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts';
import {
  Factory, X, Clock, Package, Brain, ChevronRight, AlertTriangle,
  RefreshCw, Database, CheckCircle2, XCircle
} from 'lucide-react';
import { getProductionRecommendations } from '../api/inventory';
import { submitProductionDecision } from '../api/operations';
import { PageHeader, ConfidenceBadge } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { ROLES } from '../utils/roles';

const ACTION_COLORS = {
  'Increase Production': { bg: 'bg-emerald-50', text: 'text-emerald-700', border: 'border-emerald-200', dot: 'bg-emerald-500', row: 'border-l-emerald-500' },
  'Maintain': { bg: 'bg-amber-50', text: 'text-amber-700', border: 'border-amber-200', dot: 'bg-amber-500', row: 'border-l-amber-400' },
  'Reduce Production': { bg: 'bg-red-50', text: 'text-red-700', border: 'border-red-200', dot: 'bg-red-500', row: 'border-l-red-500' },
};

const PRIORITY_BADGE = {
  Critical: 'badge-red',
  High: 'bg-orange-50 text-orange-700 inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-full',
  Medium: 'badge-yellow',
  Low: 'badge-green',
};

const READ_ONLY_TOOLTIP = 'Only the Production Manager can perform this action';

function formatWhen(value) {
  if (!value) return '';
  return new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

function DecisionBadge({ decision, compact = false }) {
  const accepted = decision.status === 'ACCEPTED';
  return (
    <span
      className={`inline-flex flex-col rounded-lg border px-2 py-1 ${
        accepted
          ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
          : 'bg-red-50 border-red-200 text-red-700'
      }`}
      title={`${accepted ? 'Accepted' : 'Rejected'} by ${decision.decided_by_name} on ${formatWhen(decision.decided_at)}`}
    >
      <span className="text-[10px] font-bold uppercase tracking-wide flex items-center gap-1">
        {accepted ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
        {accepted ? 'Accepted' : 'Rejected'}
      </span>
      {!compact && (
        <span className="text-[9px] font-medium opacity-80 mt-0.5">
          {decision.decided_by_name} · {formatWhen(decision.decided_at)}
        </span>
      )}
    </span>
  );
}

export default function ProductionPlanning() {
  const { user } = useAuth();
  const canAct = user?.role === ROLES.PRODUCTION_MANAGER;

  const [selectedRow, setSelectedRow] = useState(null);
  const [filterAction, setFilterAction] = useState('All');
  const [rawData, setRawData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [decisionTarget, setDecisionTarget] = useState(null);
  const [decidedQty, setDecidedQty] = useState('');
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [decisionError, setDecisionError] = useState(null);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await getProductionRecommendations();
      setRawData(result || []);
    } catch (err) {
      setError(err.message || 'Failed to load production recommendations.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchData(); }, []);

  // Keep the open side panel synchronised after a decision/refetch.
  useEffect(() => {
    if (!selectedRow) return;
    const updated = rawData.find((row) => row.machine_id === selectedRow.machine_id);
    if (updated && updated !== selectedRow) setSelectedRow(updated);
  }, [rawData]); // eslint-disable-line react-hooks/exhaustive-deps

  const data = rawData;
  const filtered = filterAction === 'All' ? data : data.filter(d => d.action === filterAction);

  const openDecision = (row, mode) => {
    if (!canAct) return;
    setDecisionError(null);
    setDecisionTarget({ row, mode });
    setDecidedQty(mode === 'ACCEPT' ? String(row.recommended_production) : '0');
  };

  const handleDecision = async () => {
    if (!decisionTarget) return;
    const quantity = Number(decidedQty);
    if (!Number.isInteger(quantity) || quantity < 0) {
      setDecisionError('Enter a whole number of units (0 or more).');
      return;
    }

    setDecisionBusy(true);
    setDecisionError(null);
    try {
      await submitProductionDecision({
        machine_id: decisionTarget.row.machine_id,
        status: decisionTarget.mode === 'ACCEPT' ? 'ACCEPTED' : 'REJECTED',
        decided_qty: decisionTarget.mode === 'ACCEPT' ? quantity : 0,
      });
      setDecisionTarget(null);
      await fetchData();
    } catch (err) {
      setDecisionError(err.message || 'Could not save the decision.');
    } finally {
      setDecisionBusy(false);
    }
  };

  const drawerChartData = selectedRow ? [
    { name: 'Current Stock', value: selectedRow.current_stock, fill: '#0F4C81' },
    { name: 'In Production', value: selectedRow.in_production, fill: '#14B8A6' },
    { name: 'Recommended', value: selectedRow.recommended_production, fill: '#059669' },
    { name: 'Forecast Q', value: selectedRow.forecast_demand, fill: '#7c3aed' },
  ] : [];

  const drawerTimeline = selectedRow
    ? `${selectedRow.lead_time_days}-day lead time — schedule production now to cover ${selectedRow.forecast_demand} units of forecast demand.`
    : '';

  return (
    <div className="relative">
      {loading && (
        <div className="flex items-center justify-center min-h-64">
          <div className="text-center">
            <Database size={40} className="mx-auto mb-3 text-navy-600 animate-pulse" />
            <p className="text-gray-600 font-medium">Loading live production data from database…</p>
          </div>
        </div>
      )}
      {error && (
        <div className="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm flex items-center gap-2">
          <AlertTriangle size={16} /> {error}
          <button onClick={fetchData} className="ml-auto btn-secondary text-xs"><RefreshCw size={12}/> Retry</button>
        </div>
      )}
      {!loading && (
        <>
          <PageHeader
            title="Smart Production Planning"
            subtitle={
              canAct
                ? 'Review AI recommendations and record production decisions for the shop floor'
                : 'Read-only view of AI production recommendations and recorded decisions'
            }
            icon={Factory}
            actions={
              <div className="flex gap-2">
                {!canAct && (
                  <span className="px-3 py-1.5 rounded-lg text-xs font-bold bg-amber-50 border border-amber-200 text-amber-700">
                    VIEW ONLY
                  </span>
                )}
                {['All', 'Increase Production', 'Maintain', 'Reduce Production'].map(f => (
                  <button
                    key={f}
                    onClick={() => setFilterAction(f)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 ${
                      filterAction === f
                        ? 'bg-navy-900 text-white'
                        : 'bg-white border border-gray-200 text-gray-600 hover:border-gray-300'
                    }`}
                  >
                    {f === 'All' ? 'All Models' : f}
                  </button>
                ))}
              </div>
            }
          />

          {/* Legend */}
          <div className="flex gap-4 mb-4 flex-wrap">
            {Object.entries(ACTION_COLORS).map(([action, colors]) => (
              <div key={action} className="flex items-center gap-1.5 text-xs text-gray-600">
                <div className={`w-3 h-3 rounded-full ${colors.dot}`} />
                {action}
              </div>
            ))}
          </div>

          {/* Recommendations Table */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
            className="card overflow-hidden mb-5"
          >
            <div className="overflow-x-auto">
              <table className="w-full data-table">
                <thead>
                  <tr>
                    <th>Machine</th>
                    <th className="text-center">Forecast Demand</th>
                    <th className="text-center">Current Stock</th>
                    <th className="text-center">In Production</th>
                    <th className="text-center">Lead Time</th>
                    <th className="text-center">Recommended</th>
                    <th className="text-center">Priority</th>
                    <th>Recommendation</th>
                    <th className="text-center">Decision</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((row, i) => {
                    const colors = ACTION_COLORS[row.action];
                    return (
                      <motion.tr
                        key={row.machine_id}
                        initial={{ opacity: 0, x: -10 }}
                        animate={{ opacity: 1, x: 0 }}
                        transition={{ delay: 0.2 + i * 0.05 }}
                        className={`cursor-pointer border-l-4 ${colors.row} hover:bg-gray-50/70 transition-colors`}
                        onClick={() => setSelectedRow(row)}
                      >
                        <td>
                          <div className="flex items-center gap-2">
                            <div className={`w-2 h-2 rounded-full ${colors.dot}`} />
                            <div>
                              <p className="font-semibold text-gray-900 text-sm">{row.machine_name}</p>
                              <p className="text-xs text-gray-400">{row.category}</p>
                            </div>
                          </div>
                        </td>
                        <td className="text-center font-semibold">{row.forecast_demand} u</td>
                        <td className="text-center">
                          <span className={`font-bold text-sm ${
                            row.current_stock <= 5 ? 'text-red-600' :
                            row.current_stock <= 8 ? 'text-amber-600' : 'text-gray-800'
                          }`}>{row.current_stock}</span>
                        </td>
                        <td className="text-center text-teal-700 font-medium">{row.in_production}</td>
                        <td className="text-center text-gray-600">{row.lead_time_days}d</td>
                        <td className="text-center">
                          <span className="font-bold text-navy-900">{row.recommended_production}</span>
                        </td>
                        <td className="text-center">
                          <span className={`${PRIORITY_BADGE[row.priority]} inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-full`}>
                            {row.priority === 'Critical' && <AlertTriangle size={10} />}
                            {row.priority}
                          </span>
                        </td>
                        <td>
                          <span className={`${colors.bg} ${colors.text} ${colors.border} inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-full border`}>
                            <span className={`w-1.5 h-1.5 rounded-full ${colors.dot}`} />
                            {row.action}
                          </span>
                        </td>
                        <td className="text-center" onClick={(e) => e.stopPropagation()}>
                          {row.decision ? (
                            <DecisionBadge decision={row.decision} compact />
                          ) : (
                            <div className="flex items-center justify-center gap-1.5">
                              <span title={!canAct ? READ_ONLY_TOOLTIP : 'Accept recommendation'}>
                                <button
                                  type="button"
                                  disabled={!canAct}
                                  onClick={() => openDecision(row, 'ACCEPT')}
                                  className={`px-2 py-1 rounded-md text-[10px] font-bold border transition ${
                                    canAct
                                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                                      : 'bg-gray-50 text-gray-400 border-gray-200 cursor-not-allowed'
                                  }`}
                                >
                                  Accept
                                </button>
                              </span>
                              <span title={!canAct ? READ_ONLY_TOOLTIP : 'Reject recommendation'}>
                                <button
                                  type="button"
                                  disabled={!canAct}
                                  onClick={() => openDecision(row, 'REJECT')}
                                  className={`px-2 py-1 rounded-md text-[10px] font-bold border transition ${
                                    canAct
                                      ? 'bg-red-50 text-red-700 border-red-200 hover:bg-red-100'
                                      : 'bg-gray-50 text-gray-400 border-gray-200 cursor-not-allowed'
                                  }`}
                                >
                                  Reject
                                </button>
                              </span>
                            </div>
                          )}
                        </td>
                        <td>
                          <ChevronRight size={16} className="text-gray-400" />
                        </td>
                      </motion.tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </motion.div>

          {/* Summary Cards */}
          <div className="grid grid-cols-3 gap-4">
            {['Increase Production', 'Maintain', 'Reduce Production'].map(action => {
              const count = data.filter(d => d.action === action).length;
              const colors = ACTION_COLORS[action];
              return (
                <motion.div
                  key={action}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.4 }}
                  className={`card p-4 ${colors.bg} border-2 ${colors.border}`}
                >
                  <div className={`w-3 h-3 rounded-full ${colors.dot} mb-2`} />
                  <p className={`text-2xl font-bold ${colors.text}`}>{count}</p>
                  <p className={`text-sm font-medium ${colors.text} opacity-80`}>{action}</p>
                </motion.div>
              );
            })}
          </div>

          {/* Side Drawer */}
          <AnimatePresence>
            {selectedRow && (
              <>
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="fixed inset-0 bg-black/30 z-40"
                  onClick={() => setSelectedRow(null)}
                />
                <motion.div
                  initial={{ x: '100%' }}
                  animate={{ x: 0 }}
                  exit={{ x: '100%' }}
                  transition={{ type: 'spring', damping: 30, stiffness: 300 }}
                  className="fixed right-0 top-0 h-full w-full max-w-md bg-white z-50 shadow-2xl overflow-y-auto"
                >
                  <div className="gradient-navy px-6 py-5 text-white">
                    <div className="flex items-start justify-between">
                      <div>
                        <p className="text-xs font-semibold text-teal-300 uppercase tracking-wider mb-1">Production Recommendation</p>
                        <h3 className="text-xl font-bold">{selectedRow.machine_name}</h3>
                        <p className="text-sm text-white/70 mt-1">{selectedRow.category}</p>
                      </div>
                      <button
                        onClick={() => setSelectedRow(null)}
                        className="p-2 rounded-lg bg-white/10 hover:bg-white/20 transition-colors"
                      >
                        <X size={18} />
                      </button>
                    </div>
                    <div className="flex gap-3 mt-4">
                      <div className={`${ACTION_COLORS[selectedRow.action].bg} ${ACTION_COLORS[selectedRow.action].text} px-3 py-1 rounded-full text-xs font-bold`}>
                        {selectedRow.action}
                      </div>
                      <ConfidenceBadge value={selectedRow.confidence_pct} />
                    </div>
                  </div>

                  <div className="p-6 space-y-5">
                    {selectedRow.decision && (
                      <div className={`p-3 rounded-xl border flex items-center justify-between gap-3 ${
                        selectedRow.decision.status === 'ACCEPTED'
                          ? 'bg-emerald-50 border-emerald-200'
                          : 'bg-red-50 border-red-200'
                      }`}>
                        <div>
                          <p className="text-xs font-bold uppercase tracking-wide">
                            {selectedRow.decision.status === 'ACCEPTED' ? 'Accepted' : 'Rejected'}
                          </p>
                          <p className="text-[11px] text-gray-600 mt-0.5">
                            by {selectedRow.decision.decided_by_name} on {formatWhen(selectedRow.decision.decided_at)}
                          </p>
                        </div>
                        <span className="text-sm font-bold text-gray-900">{selectedRow.decision.decided_qty} u</span>
                      </div>
                    )}

                    <div className="p-4 bg-amber-50 border border-amber-200 rounded-xl">
                      <div className="flex gap-2 items-start">
                        <Brain size={16} className="text-amber-600 flex-shrink-0 mt-0.5" />
                        <div>
                          <p className="text-xs font-bold text-amber-700 uppercase tracking-wide mb-1">AI Reasoning</p>
                          <p className="text-sm text-amber-800 leading-relaxed">{selectedRow.reason}</p>
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      {[
                        { label: 'Forecast Demand', value: `${selectedRow.forecast_demand} units`, color: '#7c3aed' },
                        { label: 'Recommended Qty', value: `${selectedRow.recommended_production} units`, color: '#059669' },
                        { label: 'Current Stock', value: `${selectedRow.current_stock} units`, color: '#0F4C81' },
                        { label: 'Lead Time', value: `${selectedRow.lead_time_days} days`, color: '#14B8A6' },
                      ].map(m => (
                        <div key={m.label} className="p-3 bg-gray-50 rounded-xl border border-gray-100">
                          <p className="text-xs text-gray-500 font-medium mb-1">{m.label}</p>
                          <p className="text-lg font-bold" style={{ color: m.color }}>{m.value}</p>
                        </div>
                      ))}
                    </div>

                    <div>
                      <p className="text-sm font-semibold text-gray-700 mb-3">Production vs. Demand Breakdown</p>
                      <ResponsiveContainer width="100%" height={160}>
                        <BarChart data={drawerChartData} margin={{ top: 0, right: 0, left: -20, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                          <XAxis dataKey="name" tick={{ fontSize: 9, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                          <YAxis tick={{ fontSize: 9, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                          <Tooltip contentStyle={{ borderRadius: 8, fontSize: 12, border: '1px solid #e2e8f0' }} />
                          <Bar dataKey="value" radius={[4, 4, 0, 0]} fill="#0F4C81" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>

                    <div className="p-3 bg-navy-50 rounded-xl border border-navy-100">
                      <div className="flex items-center gap-2 mb-1">
                        <Clock size={14} className="text-navy-900" />
                        <p className="text-xs font-bold text-navy-900">Production Timeline</p>
                      </div>
                      <p className="text-sm text-navy-700 font-medium">{drawerTimeline}</p>
                    </div>

                    <div>
                      <p className="text-sm font-semibold text-gray-700 mb-2">Required Components</p>
                      <div className="space-y-1.5">
                        {selectedRow.required_components.map((comp, i) => (
                          <div key={i} className="flex items-center gap-2 text-sm text-gray-600 p-2 bg-gray-50 rounded-lg">
                            <Package size={13} className="text-teal-500 flex-shrink-0" />
                            {comp}
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="pt-2">
                      {selectedRow.decision ? (
                        <DecisionBadge decision={selectedRow.decision} />
                      ) : (
                        <div className="space-y-2">
                          <div className="flex gap-3">
                            <span title={!canAct ? READ_ONLY_TOOLTIP : 'Accept recommendation'} className="flex-1">
                              <button
                                type="button"
                                disabled={!canAct}
                                onClick={() => openDecision(selectedRow, 'ACCEPT')}
                                className={`btn-primary w-full justify-center text-xs ${!canAct ? 'opacity-40 cursor-not-allowed' : ''}`}
                              >
                                Accept Recommendation
                              </button>
                            </span>
                            <span title={!canAct ? READ_ONLY_TOOLTIP : 'Reject recommendation'}>
                              <button
                                type="button"
                                disabled={!canAct}
                                onClick={() => openDecision(selectedRow, 'REJECT')}
                                className={`btn-secondary text-xs ${!canAct ? 'opacity-40 cursor-not-allowed' : ''}`}
                              >
                                Reject
                              </button>
                            </span>
                          </div>
                          {!canAct && (
                            <p className="text-[11px] text-gray-400">{READ_ONLY_TOOLTIP}.</p>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                </motion.div>
              </>
            )}
          </AnimatePresence>

          {/* Decision confirmation modal */}
          {decisionTarget && (
            <div className="fixed inset-0 bg-black/40 z-[60] flex items-center justify-center p-4" onClick={() => !decisionBusy && setDecisionTarget(null)}>
              <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
                <div className="flex items-start gap-3">
                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${
                    decisionTarget.mode === 'ACCEPT' ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-600'
                  }`}>
                    {decisionTarget.mode === 'ACCEPT' ? <CheckCircle2 size={20} /> : <XCircle size={20} />}
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-gray-900">
                      {decisionTarget.mode === 'ACCEPT' ? 'Accept recommendation' : 'Reject recommendation'}
                    </h3>
                    <p className="text-sm text-gray-500 mt-0.5">
                      {decisionTarget.row.machine_name} ({decisionTarget.row.machine_code})
                    </p>
                  </div>
                </div>

                <div className="mt-5 p-3 bg-gray-50 rounded-xl text-xs text-gray-600 flex justify-between">
                  <span>AI recommended quantity</span>
                  <span className="font-bold text-gray-900">{decisionTarget.row.recommended_production} units</span>
                </div>

                {decisionTarget.mode === 'ACCEPT' && (
                  <label className="block mt-4">
                    <span className="text-xs font-semibold text-gray-700">Quantity to accept</span>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      value={decidedQty}
                      onChange={(e) => setDecidedQty(e.target.value)}
                      className="mt-1.5 w-full border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-navy-900/20"
                      autoFocus
                    />
                  </label>
                )}

                {decisionError && (
                  <p className="mt-3 text-xs text-red-600 bg-red-50 border border-red-200 rounded-lg p-2">
                    {decisionError}
                  </p>
                )}

                <div className="mt-5 flex justify-end gap-2">
                  <button
                    type="button"
                    disabled={decisionBusy}
                    onClick={() => setDecisionTarget(null)}
                    className="btn-secondary text-xs"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={decisionBusy}
                    onClick={handleDecision}
                    className={`text-xs font-semibold text-white rounded-lg px-3 py-2 ${
                      decisionTarget.mode === 'ACCEPT' ? 'bg-emerald-600 hover:bg-emerald-700' : 'bg-red-600 hover:bg-red-700'
                    } disabled:opacity-50`}
                  >
                    {decisionBusy ? 'Saving…' : decisionTarget.mode === 'ACCEPT' ? 'Confirm Accept' : 'Confirm Reject'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
