import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Package, Truck, AlertTriangle, Database, RefreshCw, Pencil, Plus, X, History, ArrowLeftRight } from 'lucide-react';
import { getInventoryOverview, getComponentInventory, getStockMovements, transferStock } from '../api/inventory';
import { createStockRequest, updateComponent } from '../api/operations';
import { getBranches } from '../api/branches';
import { useAuth } from '../context/AuthContext';
import { ROLES } from '../utils/roles';
import { spareParts_AXS15 } from '../data/mockData';
import { PageHeader, ProgressBar } from '../components/ui';

function iconFor(name) {
  const n = (name || '').toLowerCase();
  if (n.includes('motor')) return '⚡';
  if (n.includes('steel')) return '🔩';
  if (n.includes('bearing')) return '⚙️';
  if (n.includes('panel') || n.includes('control')) return '🔌';
  if (n.includes('pump')) return '📟';
  if (n.includes('drum') || n.includes('cylinder')) return '🥁';
  if (n.includes('belt')) return '🔧';
  return '🔩';
}

function riskFromStatus(status) {
  const s = (status || '').toLowerCase();
  if (s.includes('critical')) return 'Critical';
  if (s.includes('reorder')) return 'Low';
  return 'Healthy';
}

function suggestedPurchase(comp) {
  const safeDays = comp.lead_time_days * 1.5;
  const gapDays = Math.max(0, safeDays - comp.days_of_supply);
  return Math.max(0, Math.round(gapDays * comp.avg_daily_usage));
}

export default function InventoryPlanning() {
  const { user } = useAuth();
  const canAct = user?.role === ROLES.PRODUCTION_MANAGER;
  const READ_ONLY_TOOLTIP = 'Only the Production Manager can perform this action';
  const [activeTab, setActiveTab] = useState('components');
  const [selectedComp, setSelectedComp] = useState(null);
  const [inventoryData, setInventoryData] = useState([]);
  const [componentData, setComponentData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [stockTarget, setStockTarget] = useState(null);
  const [stockQty, setStockQty] = useState('');
  const [stockBusy, setStockBusy] = useState(false);
  const [stockError, setStockError] = useState(null);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState({ supplier: '', lead_time_days: '', current_stock: '' });
  const [editBusy, setEditBusy] = useState(false);
  const [editError, setEditError] = useState(null);
  const [movements, setMovements] = useState([]);
  const [movementsBusy, setMovementsBusy] = useState(false);
  const [movementsError, setMovementsError] = useState(null);
  const [movementFilter, setMovementFilter] = useState('');
  const [branches, setBranches] = useState([]);
  const [transferForm, setTransferForm] = useState({ item_type: 'machine', item_id: '', from_branch_id: '', to_branch_id: '', quantity: '', reason: '' });
  const [transferBusy, setTransferBusy] = useState(false);
  const [transferError, setTransferError] = useState(null);
  const [transferNotice, setTransferNotice] = useState(null);
  const canTransfer = user?.role === ROLES.ADMIN;

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [invResult, compResult] = await Promise.all([
        getInventoryOverview(),
        getComponentInventory().catch(() => []),
      ]);
      setInventoryData(invResult || []);
      setComponentData(compResult || []);
    } catch (err) {
      setError(err.message || 'Failed to load inventory data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchData(); }, []);

  const fetchMovements = async (filter = '') => {
    setMovementsBusy(true);
    setMovementsError(null);
    try {
      const rows = await getStockMovements({ movementType: filter || undefined, limit: 200 });
      setMovements(rows || []);
    } catch (err) {
      setMovementsError(err.message || 'Failed to load stock movements.');
    } finally {
      setMovementsBusy(false);
    }
  };

  useEffect(() => {
    if (activeTab !== 'movements') return;
    fetchMovements(movementFilter);
    if (canTransfer && branches.length === 0) {
      getBranches().then((rows) => setBranches(rows || [])).catch(() => setBranches([]));
    }
  }, [activeTab]); // eslint-disable-line react-hooks/exhaustive-deps

  const submitTransfer = async () => {
    const quantity = Number(transferForm.quantity);
    if (!transferForm.item_id) {
      setTransferError('Select the machine or component to transfer.');
      return;
    }
    if (!transferForm.from_branch_id || !transferForm.to_branch_id) {
      setTransferError('Select both source and destination branches.');
      return;
    }
    if (transferForm.from_branch_id === transferForm.to_branch_id) {
      setTransferError('Source and destination branches must differ.');
      return;
    }
    if (!Number.isInteger(quantity) || quantity < 1) {
      setTransferError('Enter a whole number of units, 1 or more.');
      return;
    }
    setTransferBusy(true);
    setTransferError(null);
    setTransferNotice(null);
    try {
      const result = await transferStock({
        item_type: transferForm.item_type,
        item_id: Number(transferForm.item_id),
        from_branch_id: Number(transferForm.from_branch_id),
        to_branch_id: Number(transferForm.to_branch_id),
        quantity,
        reason: transferForm.reason.trim() || undefined,
      });
      setTransferNotice(result.message);
      setTransferForm((f) => ({ ...f, quantity: '', reason: '' }));
      await Promise.all([fetchMovements(movementFilter), fetchData()]);
    } catch (err) {
      setTransferError(err.message || 'Could not complete the transfer.');
    } finally {
      setTransferBusy(false);
    }
  };

  useEffect(() => {
    if (!selectedComp) return;
    const updated = componentData.find((c) => c.id === selectedComp.id);
    if (updated && updated !== selectedComp) setSelectedComp(updated);
  }, [componentData]); // eslint-disable-line react-hooks/exhaustive-deps

  const openStock = (comp, mode) => {
    if (!canAct) return;
    setSelectedComp(comp);
    setStockTarget({ comp, mode });
    const suggested = suggestedPurchase(comp);
    setStockQty(String(suggested > 0 ? suggested : mode === 'Reorder' ? 10 : 5));
    setStockError(null);
  };

  const submitStock = async () => {
    if (!stockTarget) return;
    const quantity = Number(stockQty);
    if (!Number.isInteger(quantity) || quantity < 1) {
      setStockError('Enter a whole number of units, 1 or more.');
      return;
    }
    setStockBusy(true);
    setStockError(null);
    try {
      await createStockRequest({ component_id: stockTarget.comp.id, quantity });
      setStockTarget(null);
      await fetchData();
    } catch (err) {
      setStockError(err.message || 'Could not save the stock request.');
    } finally {
      setStockBusy(false);
    }
  };

  const openEdit = (comp) => {
    if (!canAct) return;
    setSelectedComp(comp);
    setEditForm({
      supplier: comp.supplier || '',
      lead_time_days: String(comp.lead_time_days ?? ''),
      current_stock: String(comp.current_stock ?? ''),
    });
    setEditError(null);
    setEditing(true);
  };

  const submitEdit = async () => {
    if (!selectedComp) return;
    const lead = Number(editForm.lead_time_days);
    const stock = Number(editForm.current_stock);
    if (!editForm.supplier.trim()) {
      setEditError('Supplier is required.');
      return;
    }
    if (!Number.isInteger(lead) || lead < 1) {
      setEditError('Lead time must be a whole number of days, 1 or more.');
      return;
    }
    if (!Number.isInteger(stock) || stock < 0) {
      setEditError('Current stock must be a whole number, 0 or more.');
      return;
    }
    setEditBusy(true);
    setEditError(null);
    try {
      await updateComponent(selectedComp.id, {
        supplier: editForm.supplier.trim(),
        lead_time_days: lead,
        current_stock: stock,
      });
      setEditing(false);
      await fetchData();
    } catch (err) {
      setEditError(err.message || 'Could not save the component changes.');
    } finally {
      setEditBusy(false);
    }
  };

  // Derive supplier overview from live component inventory data
  const supplierData = [];
  {
    const bySupplier = {};
    componentData.forEach((c) => {
      if (!bySupplier[c.supplier]) bySupplier[c.supplier] = [];
      bySupplier[c.supplier].push(c);
    });
    Object.entries(bySupplier).forEach(([supplier, comps]) => {
      const leadTime = Math.max(...comps.map((c) => c.lead_time_days));
      const minSupply = Math.min(...comps.map((c) => c.days_of_supply));
      const reorderCount = comps.filter((c) => c.reorder_needed).length;
      supplierData.push({
        supplier,
        component: comps.map((c) => c.name).join(', '),
        leadTime,
        reliability: Math.max(85, Math.round(100 - reorderCount * 4)),
        lastDelivery: `${minSupply.toFixed(1)}d of supply left`,
      });
    });
  }

  return (
    <div>
      {loading && (
        <div className="flex items-center justify-center min-h-64">
          <div className="text-center">
            <Database size={40} className="mx-auto mb-3 text-navy-600 animate-pulse" />
            <p className="text-gray-600 font-medium">Loading live inventory data from PostgreSQL…</p>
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
        title="Inventory Planning"
        subtitle={`Live inventory status · ${inventoryData.length} machine lines from PostgreSQL`}
        icon={Package}
        actions={
          <div className="flex gap-2">
            {['components', 'suppliers', 'spare-parts', 'movements'].map(tab => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize transition-all duration-200 ${
                  activeTab === tab
                    ? 'bg-navy-900 text-white'
                    : 'bg-white border border-gray-200 text-gray-600 hover:bg-gray-50'
                }`}
              >
                {tab === 'spare-parts' ? 'AXS15 Spare Parts' : tab === 'movements' ? 'Stock Movements' : tab.charAt(0).toUpperCase() + tab.slice(1)}
              </button>
            ))}
          </div>
        }
      />

      {activeTab === 'components' && (
        <>
          {/* Component Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
            {componentData.map((comp, i) => {
              const risk = riskFromStatus(comp.status);
              const safeDays = comp.lead_time_days * 1.5;
              const supplyPct = Math.min(100, Math.round((comp.days_of_supply / Math.max(safeDays, 0.1)) * 100));
              return (
                <motion.div
                  key={comp.id}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.07 }}
                  className={`card p-5 card-hover cursor-pointer transition-all ${
                    selectedComp?.id === comp.id ? 'ring-2 ring-navy-900 shadow-card-hover' : ''
                  }`}
                  onClick={() => setSelectedComp(selectedComp?.id === comp.id ? null : comp)}
                >
                  <div className="flex items-start justify-between mb-3">
                    <div className="text-2xl">{iconFor(comp.name)}</div>
                    <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${
                      risk === 'Critical' ? 'bg-red-50 text-red-600' :
                      risk === 'Low' ? 'bg-amber-50 text-amber-600' :
                      'bg-emerald-50 text-emerald-600'
                    }`}>{risk}</span>
                  </div>
                  <h3 className="font-bold text-gray-900 text-sm mb-3 leading-tight">{comp.name}</h3>

                  <div className="space-y-2 mb-3">
                    <div className="flex justify-between text-xs">
                      <span className="text-gray-500">Current Stock</span>
                      <span className="font-semibold text-gray-900">{comp.current_stock} {comp.unit}</span>
                    </div>
                    <ProgressBar
                      value={comp.days_of_supply}
                      max={safeDays}
                      color={risk === 'Critical' ? '#dc2626' : risk === 'Low' ? '#d97706' : '#059669'}
                    />
                    <div className="flex justify-between text-xs text-gray-400">
                      <span>Days of Supply: {comp.days_of_supply}d</span>
                      <span>{supplyPct}% of safe buffer</span>
                    </div>
                  </div>

                  <div className="border-t border-gray-100 pt-3 space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="text-gray-500">Avg Daily Usage</span>
                      <span className="font-medium text-gray-700">{comp.avg_daily_usage} {comp.unit}/day</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-gray-500">Lead Time</span>
                      <span className="font-medium text-teal-600">{comp.lead_time_days} days</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-gray-500">Supplier</span>
                      <span className="font-bold text-navy-900 truncate max-w-[120px]">{comp.supplier}</span>
                    </div>
                  </div>
                </motion.div>
              );
            })}
          </div>

          {/* Selected component detail */}
          {selectedComp && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="card p-6 mb-5"
            >
              <div className="flex items-start justify-between mb-4">
                <div>
                  <h3 className="text-lg font-bold text-gray-900">{selectedComp.name} — Detailed View</h3>
                  <p className="text-sm text-gray-500 mt-0.5">Supplier: {selectedComp.supplier} · Lead Time: {selectedComp.lead_time_days} days</p>
                </div>
                <div className="flex items-center gap-2">
                  <span title={!canAct ? READ_ONLY_TOOLTIP : 'Edit supplier, lead time or stock'}>
                    <button
                      type="button"
                      disabled={!canAct}
                      onClick={() => openEdit(selectedComp)}
                      className={`btn-secondary text-xs ${!canAct ? 'opacity-40 cursor-not-allowed' : ''}`}
                    >
                      <Pencil size={12} /> Edit
                    </button>
                  </span>
                  <button
                    onClick={() => { setSelectedComp(null); setEditing(false); }}
                    className="text-xs text-gray-400 hover:text-gray-700"
                  >✕ Close</button>
                </div>
              </div>

              {selectedComp.stock_request_status && (
                <div className="mb-4 p-3 rounded-xl border border-amber-200 bg-amber-50 text-xs text-amber-800 flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="font-bold uppercase tracking-wide">{selectedComp.stock_request_status}</span>
                  <span>· {selectedComp.stock_request_quantity} {selectedComp.unit} requested</span>
                  <span>by {selectedComp.stock_requested_by_name || 'Production Manager'}</span>
                  <span>on {selectedComp.stock_requested_at ? new Date(selectedComp.stock_requested_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '—'}</span>
                </div>
              )}

              {editing && selectedComp && (
                <div className="mb-4 p-4 rounded-xl border border-gray-200 bg-gray-50">
                  <div className="flex items-center justify-between mb-3">
                    <h4 className="text-sm font-bold text-gray-900">Edit component details</h4>
                    <button onClick={() => setEditing(false)} className="text-gray-400 hover:text-gray-700"><X size={14} /></button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <label className="text-xs font-semibold text-gray-600">
                      Supplier
                      <input
                        value={editForm.supplier}
                        onChange={(e) => setEditForm((f) => ({ ...f, supplier: e.target.value }))}
                        className="mt-1 w-full border border-gray-200 rounded-lg px-3 py-2 text-xs"
                      />
                    </label>
                    <label className="text-xs font-semibold text-gray-600">
                      Lead time (days)
                      <input
                        type="number"
                        min="1"
                        step="1"
                        value={editForm.lead_time_days}
                        onChange={(e) => setEditForm((f) => ({ ...f, lead_time_days: e.target.value }))}
                        className="mt-1 w-full border border-gray-200 rounded-lg px-3 py-2 text-xs"
                      />
                    </label>
                    <label className="text-xs font-semibold text-gray-600">
                      Current stock ({selectedComp.unit})
                      <input
                        type="number"
                        min="0"
                        step="1"
                        value={editForm.current_stock}
                        onChange={(e) => setEditForm((f) => ({ ...f, current_stock: e.target.value }))}
                        className="mt-1 w-full border border-gray-200 rounded-lg px-3 py-2 text-xs"
                      />
                    </label>
                  </div>
                  {editError && <p className="mt-2 text-xs text-red-600">{editError}</p>}
                  <div className="mt-3 flex justify-end gap-2">
                    <button onClick={() => setEditing(false)} className="btn-secondary text-xs" disabled={editBusy}>Cancel</button>
                    <button onClick={submitEdit} className="btn-primary text-xs" disabled={editBusy}>
                      {editBusy ? 'Saving…' : 'Save changes'}
                    </button>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {[
                  { label: 'Current Stock', value: `${selectedComp.current_stock} ${selectedComp.unit}`, color: '#0F4C81' },
                  { label: 'Days of Supply', value: `${selectedComp.days_of_supply} days`, color: '#7c3aed' },
                  { label: 'Suggested Purchase', value: `${suggestedPurchase(selectedComp)} ${selectedComp.unit}`, color: '#059669' },
                  { label: 'Unit Cost', value: `₹${selectedComp.unit_cost.toLocaleString('en-IN')}`, color: '#ea580c' },
                ].map(m => (
                  <div key={m.label} className="p-4 bg-gray-50 rounded-xl border border-gray-100 text-center">
                    <p className="text-xl font-bold mb-1" style={{ color: m.color }}>{m.value}</p>
                    <p className="text-xs text-gray-500">{m.label}</p>
                  </div>
                ))}
              </div>
              <div className="mt-4 p-3 bg-navy-50 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <AlertTriangle size={15} className="text-navy-900" />
                  <p className="text-sm font-semibold text-navy-900">
                    Estimated Purchase Value: ₹{(suggestedPurchase(selectedComp) * selectedComp.unit_cost).toLocaleString('en-IN')}
                  </p>
                </div>
                <div className="flex gap-2">
                  <span title={!canAct ? READ_ONLY_TOOLTIP : 'Request additional stock'}>
                    <button
                      type="button"
                      disabled={!canAct}
                      onClick={() => openStock(selectedComp, 'Increase Stock')}
                      className={`btn-primary text-xs ${!canAct ? 'opacity-40 cursor-not-allowed' : ''}`}
                    >
                      <Plus size={12} /> Increase Stock
                    </button>
                  </span>
                  <span title={!canAct ? READ_ONLY_TOOLTIP : 'Reorder this component'}>
                    <button
                      type="button"
                      disabled={!canAct}
                      onClick={() => openStock(selectedComp, 'Reorder')}
                      className={`btn-secondary text-xs ${!canAct ? 'opacity-40 cursor-not-allowed' : ''}`}
                    >
                      <Truck size={12} /> Reorder
                    </button>
                  </span>
                </div>
              </div>
            </motion.div>
          )}

          {/* Component Inventory Summary */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.5 }}
            className="card overflow-hidden"
          >
            <div className="px-5 py-4 border-b border-gray-100">
              <h2 className="section-title">Component Inventory Summary</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full data-table">
                <thead>
                  <tr>
                    <th>Component</th>
                    <th>Supplier</th>
                    <th className="text-center">Current Stock</th>
                    <th className="text-center">Avg Daily Usage</th>
                    <th className="text-center">Days of Supply</th>
                    <th className="text-center">Lead Time</th>
                    <th className="text-center">Unit Cost (₹)</th>
                    <th className="text-center">Status</th>
                    <th className="text-center">Stock Request</th>
                    <th className="text-center">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {componentData.map((comp, i) => {
                    const risk = riskFromStatus(comp.status);
                    return (
                      <tr key={comp.id} className="cursor-pointer hover:bg-gray-50" onClick={() => setSelectedComp(comp)}>
                        <td>
                          <div className="flex items-center gap-2">
                            <span>{iconFor(comp.name)}</span>
                            <span className="font-medium text-gray-900">{comp.name}</span>
                          </div>
                        </td>
                        <td className="text-gray-500 text-xs">{comp.supplier}</td>
                        <td className="text-center font-semibold">{comp.current_stock}</td>
                        <td className="text-center text-gray-600">{comp.avg_daily_usage}</td>
                        <td className="text-center text-gray-500">{comp.days_of_supply}d</td>
                        <td className="text-center text-teal-600 font-medium">{comp.lead_time_days}d</td>
                        <td className="text-center text-xs">₹{comp.unit_cost.toLocaleString('en-IN')}</td>
                        <td className="text-center">
                          <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${
                            risk === 'Critical' ? 'bg-red-50 text-red-600' :
                            risk === 'Low' ? 'bg-amber-50 text-amber-600' :
                            'bg-emerald-50 text-emerald-600'
                          }`}>{risk}</span>
                        </td>
                        <td className="text-center">
                          {comp.stock_request_status ? (
                            <span className="inline-flex flex-col text-[10px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2 py-1">
                              {comp.stock_request_status} · {comp.stock_request_quantity} {comp.unit}
                              <span className="font-normal text-amber-600">{comp.stock_requested_by_name}</span>
                            </span>
                          ) : (
                            <span className="text-gray-300">—</span>
                          )}
                        </td>
                        <td className="text-center" onClick={(e) => e.stopPropagation()}>
                          <div className="flex items-center justify-center gap-1.5">
                            <span title={!canAct ? READ_ONLY_TOOLTIP : 'Request additional stock'}>
                              <button
                                type="button"
                                disabled={!canAct}
                                onClick={() => openStock(comp, 'Increase Stock')}
                                className={`px-2 py-1 rounded-md text-[10px] font-bold border ${
                                  canAct ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100' : 'bg-gray-50 text-gray-400 border-gray-200 cursor-not-allowed'
                                }`}
                              >
                                + Stock
                              </button>
                            </span>
                            <span title={!canAct ? READ_ONLY_TOOLTIP : 'Reorder this component'}>
                              <button
                                type="button"
                                disabled={!canAct}
                                onClick={() => openStock(comp, 'Reorder')}
                                className={`px-2 py-1 rounded-md text-[10px] font-bold border ${
                                  canAct ? 'bg-navy-50 text-navy-800 border-navy-200 hover:bg-navy-100' : 'bg-gray-50 text-gray-400 border-gray-200 cursor-not-allowed'
                                }`}
                              >
                                Reorder
                              </button>
                            </span>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </motion.div>
        </>
      )}

      {activeTab === 'suppliers' && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
        >
          {supplierData.map((s, i) => (
            <motion.div
              key={s.supplier}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.1 }}
              className="card p-5 card-hover"
            >
              <div className="flex items-start justify-between mb-3">
                <div className="w-10 h-10 gradient-navy rounded-xl flex items-center justify-center">
                  <Truck size={18} className="text-white" />
                </div>
                <span className={`text-xs font-bold px-2 py-1 rounded-full ${
                  s.reliability >= 97 ? 'bg-emerald-50 text-emerald-600' :
                  s.reliability >= 95 ? 'bg-blue-50 text-blue-600' : 'bg-amber-50 text-amber-600'
                }`}>{s.reliability}% reliable</span>
              </div>
              <h3 className="font-bold text-gray-900 text-base mb-1">{s.supplier}</h3>
              <p className="text-xs text-gray-500 mb-4">{s.component}</p>
              <div className="space-y-2">
                <div className="flex justify-between text-sm">
                  <span className="text-gray-500">Lead Time</span>
                  <span className="font-bold text-navy-900">{s.leadTime} days</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-gray-500">Reliability</span>
                  <span className="font-medium text-gray-700">{s.reliability}%</span>
                </div>
                <ProgressBar value={s.reliability} max={100} color={s.reliability >= 97 ? '#059669' : '#d97706'} />
                <div className="flex justify-between text-xs text-gray-400 pt-1">
                  <span>Lowest stock buffer</span>
                  <span>{s.lastDelivery}</span>
                </div>
              </div>
            </motion.div>
          ))}
        </motion.div>
      )}

      {activeTab === 'spare-parts' && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="card overflow-hidden"
        >
          <div className="px-5 py-4 border-b border-gray-100">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="section-title">AXS15 / AXI Series — Spare Parts Price List</h2>
                <p className="text-xs text-gray-500 mt-0.5">W.E.F. 01-03-2022 · All prices in INR · GST 18% applicable</p>
              </div>
              <div className="text-right">
                <p className="text-xs text-gray-500">Total Parts Listed</p>
                <p className="text-xl font-bold text-navy-900">{spareParts_AXS15.length}</p>
              </div>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full data-table">
              <thead>
                <tr>
                  <th>Sl.</th>
                  <th>Description</th>
                  <th>Part Code</th>
                  <th className="text-center">Qty</th>
                  <th className="text-right">Rate (₹)</th>
                  <th className="text-right">Total (₹)</th>
                  <th className="text-center">GST %</th>
                  <th className="text-right">Total w/ GST (₹)</th>
                </tr>
              </thead>
              <tbody>
                {spareParts_AXS15.map((part) => {
                  const total = part.qty * part.rate;
                  const gstAmt = total * part.gst / 100;
                  return (
                    <tr key={part.sl}>
                      <td className="text-gray-400 text-xs w-8">{part.sl}</td>
                      <td className="font-medium text-gray-900">{part.description}</td>
                      <td className="text-xs text-gray-500 font-mono">{part.partCode}</td>
                      <td className="text-center text-gray-700">{part.qty}</td>
                      <td className="text-right font-medium text-gray-900">{part.rate.toLocaleString('en-IN')}</td>
                      <td className="text-right font-semibold text-gray-900">{total.toLocaleString('en-IN')}</td>
                      <td className="text-center text-amber-600 text-xs">{part.gst}%</td>
                      <td className="text-right font-bold text-navy-900">{(total + gstAmt).toLocaleString('en-IN')}</td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="bg-navy-50">
                  <td colSpan={4} className="px-4 py-3 font-bold text-navy-900 text-sm">TOTAL</td>
                  <td className="text-right px-4 py-3 font-bold text-navy-900">
                    ₹{spareParts_AXS15.reduce((s, p) => s + p.qty * p.rate, 0).toLocaleString('en-IN')}
                  </td>
                  <td className="text-right px-4 py-3 font-bold text-navy-900">
                    ₹{spareParts_AXS15.reduce((s, p) => s + p.qty * p.rate, 0).toLocaleString('en-IN')}
                  </td>
                  <td />
                  <td className="text-right px-4 py-3 font-bold text-navy-900 text-sm">
                    ₹{(spareParts_AXS15.reduce((s, p) => s + p.qty * p.rate, 0) * 1.18).toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </motion.div>
      )}

      {activeTab === 'movements' && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="card overflow-hidden"
        >
          <div className="px-5 py-4 border-b border-gray-100 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="section-title flex items-center gap-2"><History size={16} /> Stock Movements</h2>
              <p className="text-xs text-gray-500 mt-0.5">
                Append-only ledger of every stock change in your scope. Transfers write two linked rows and never pass through an in-transit state.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={movementFilter}
                onChange={(e) => { setMovementFilter(e.target.value); fetchMovements(e.target.value); }}
                className="border border-gray-200 rounded-lg px-2 py-1.5 text-xs text-gray-700"
              >
                <option value="">All movement types</option>
                <option value="adjustment">Adjustment</option>
                <option value="import">Import</option>
                <option value="transfer_out">Transfer out</option>
                <option value="transfer_in">Transfer in</option>
              </select>
              <button onClick={() => fetchMovements(movementFilter)} disabled={movementsBusy} className="btn-secondary text-xs">
                <RefreshCw size={12} className={movementsBusy ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>
          </div>

          {movementsError && (
            <div className="mx-5 mt-4 p-3 bg-red-50 border border-red-200 rounded-xl text-red-700 text-xs">{movementsError}</div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full data-table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Branch</th>
                  <th>Item</th>
                  <th>Type</th>
                  <th className="text-center">Change</th>
                  <th className="text-center">Before → After</th>
                  <th>Reason / Reference</th>
                  <th>By</th>
                </tr>
              </thead>
              <tbody>
                {movements.length === 0 && !movementsBusy && (
                  <tr>
                    <td colSpan={8} className="text-center text-sm text-gray-500 py-10">
                      No stock movements recorded for this scope yet.
                    </td>
                  </tr>
                )}
                {movements.map((m) => (
                  <tr key={m.id}>
                    <td className="text-xs text-gray-500 whitespace-nowrap">
                      {new Date(m.occurred_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}
                    </td>
                    <td className="text-xs font-semibold text-navy-900">{m.branch_code || m.branch_id}</td>
                    <td className="text-xs text-gray-800">
                      <span className="text-gray-400 uppercase tracking-wide text-[10px] mr-1">{m.item_type}</span>
                      {m.item_name}
                    </td>
                    <td className="text-xs capitalize text-gray-600">{m.movement_type.replace('_', ' ')}</td>
                    <td className={`text-center text-xs font-bold ${m.quantity_delta > 0 ? 'text-emerald-600' : m.quantity_delta < 0 ? 'text-red-600' : 'text-gray-500'}`}>
                      {m.quantity_delta > 0 ? '+' : ''}{m.quantity_delta}
                    </td>
                    <td className="text-center text-xs text-gray-600">{m.quantity_before} → {m.quantity_after}</td>
                    <td className="text-xs text-gray-600 max-w-[240px] truncate" title={m.reason || m.reference_type || ''}>
                      {m.reason || (m.reference_type ? m.reference_type.replace('_', ' ') : '—')}
                      {m.related_branch_code ? ` · ${m.related_branch_code}` : ''}
                    </td>
                    <td className="text-xs text-gray-600">{m.performed_by_name || m.performed_by_email || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {canTransfer && (
            <div className="border-t border-gray-100 px-5 py-4 bg-gray-50">
              <h3 className="text-sm font-bold text-gray-900 flex items-center gap-2 mb-1">
                <ArrowLeftRight size={14} /> Transfer stock between branches (ADMIN)
              </h3>
              <p className="text-xs text-gray-500 mb-3">
                Both sides are written in one transaction; the source must have enough stock.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
                <label className="text-xs font-semibold text-gray-600">
                  Item type
                  <select
                    value={transferForm.item_type}
                    onChange={(e) => setTransferForm((f) => ({ ...f, item_type: e.target.value, item_id: '' }))}
                    className="mt-1 w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs"
                  >
                    <option value="machine">Machine</option>
                    <option value="component">Component</option>
                  </select>
                </label>
                <label className="text-xs font-semibold text-gray-600 md:col-span-2">
                  Item
                  <select
                    value={transferForm.item_id}
                    onChange={(e) => setTransferForm((f) => ({ ...f, item_id: e.target.value }))}
                    className="mt-1 w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs"
                  >
                    <option value="">Select…</option>
                    {(transferForm.item_type === 'machine' ? inventoryData : componentData).map((item) => (
                      <option key={item.id} value={item.machine_id ?? item.id}>
                        {item.machine_code ? `${item.machine_code} — ${item.machine_name}` : item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-semibold text-gray-600">
                  From
                  <select
                    value={transferForm.from_branch_id}
                    onChange={(e) => setTransferForm((f) => ({ ...f, from_branch_id: e.target.value }))}
                    className="mt-1 w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs"
                  >
                    <option value="">Select…</option>
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-semibold text-gray-600">
                  To
                  <select
                    value={transferForm.to_branch_id}
                    onChange={(e) => setTransferForm((f) => ({ ...f, to_branch_id: e.target.value }))}
                    className="mt-1 w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs"
                  >
                    <option value="">Select…</option>
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-semibold text-gray-600">
                  Quantity
                  <input
                    type="number"
                    min="1"
                    step="1"
                    value={transferForm.quantity}
                    onChange={(e) => setTransferForm((f) => ({ ...f, quantity: e.target.value }))}
                    className="mt-1 w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs"
                  />
                </label>
                <label className="text-xs font-semibold text-gray-600 md:col-span-4">
                  Reason (optional)
                  <input
                    value={transferForm.reason}
                    onChange={(e) => setTransferForm((f) => ({ ...f, reason: e.target.value }))}
                    className="mt-1 w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs"
                    placeholder="e.g. Delhi stock-out cover"
                  />
                </label>
                <div className="md:col-span-2 flex items-end">
                  <button onClick={submitTransfer} disabled={transferBusy} className="btn-primary text-xs w-full justify-center">
                    {transferBusy ? 'Transferring…' : 'Transfer'}
                  </button>
                </div>
              </div>
              {transferError && <p className="mt-2 text-xs text-red-600">{transferError}</p>}
              {transferNotice && <p className="mt-2 text-xs text-emerald-600">{transferNotice}</p>}
            </div>
          )}
        </motion.div>
      )}
        </>
      )}

      {stockTarget && (
        <div className="fixed inset-0 bg-black/40 z-[60] flex items-center justify-center p-4" onClick={() => !stockBusy && setStockTarget(null)}>
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-gray-900">{stockTarget.mode}</h3>
                <p className="text-sm text-gray-500 mt-0.5">{stockTarget.comp.name}</p>
              </div>
              <button onClick={() => setStockTarget(null)} disabled={stockBusy} className="text-gray-400 hover:text-gray-700"><X size={18} /></button>
            </div>
            <div className="mt-4 p-3 bg-gray-50 rounded-xl text-xs text-gray-600 flex justify-between">
              <span>Current stock</span>
              <span className="font-bold text-gray-900">{stockTarget.comp.current_stock} {stockTarget.comp.unit}</span>
            </div>
            <div className="mt-2 p-3 bg-teal-50 rounded-xl text-xs text-teal-700 flex justify-between">
              <span>Suggested quantity</span>
              <span className="font-bold">{suggestedPurchase(stockTarget.comp)} {stockTarget.comp.unit}</span>
            </div>
            <label className="block mt-4">
              <span className="text-xs font-semibold text-gray-700">Quantity to request</span>
              <input
                type="number"
                min="1"
                step="1"
                value={stockQty}
                onChange={(e) => setStockQty(e.target.value)}
                className="mt-1.5 w-full border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-navy-900/20"
                autoFocus
              />
            </label>
            {stockError && <p className="mt-3 text-xs text-red-600 bg-red-50 border border-red-200 rounded-lg p-2">{stockError}</p>}
            <div className="mt-5 flex justify-end gap-2">
              <button onClick={() => setStockTarget(null)} disabled={stockBusy} className="btn-secondary text-xs">Cancel</button>
              <button onClick={submitStock} disabled={stockBusy} className="btn-primary text-xs">
                {stockBusy ? 'Saving…' : 'Confirm request'}
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}