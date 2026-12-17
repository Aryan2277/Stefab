import { useEffect, useMemo, useState } from 'react';
import { History as HistoryIcon, ClipboardList, ArrowLeft, ArrowRight, Filter, RefreshCw } from 'lucide-react';
import { PageHeader } from '../components/ui';
import { getOrders } from '../api/orders';
import { getMachines } from '../api/machines';
import { getActivityLog } from '../api/operations';

const PAGE_SIZE = 20;

function formatDate(value) {
  if (!value) return '—';
  return new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

function StatusPill({ status }) {
  if (!status) return <span className="text-gray-400">—</span>;
  const normalized = String(status).toLowerCase();
  const style = normalized.includes('success')
    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
    : normalized.includes('reject') || normalized.includes('fail') || normalized.includes('critical')
      ? 'bg-red-50 text-red-700 border-red-200'
      : 'bg-amber-50 text-amber-700 border-amber-200';
  return (
    <span className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${style}`}>
      {status}
    </span>
  );
}

export default function History() {
  const [tab, setTab] = useState('sales');
  const [machines, setMachines] = useState([]);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [machineId, setMachineId] = useState('');
  const [userFilter, setUserFilter] = useState('');
  const [actionFilter, setActionFilter] = useState('');
  const [resultFilter, setResultFilter] = useState('');
  const [page, setPage] = useState(1);
  const [orders, setOrders] = useState({ items: [], total: 0, pages: 1 });
  const [activity, setActivity] = useState({ items: [], total: 0, pages: 1 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    getMachines({ per_page: 100 })
      .then((res) => setMachines(res.items || []))
      .catch(() => setMachines([]));
  }, []);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      if (tab === 'sales') {
        const params = { page, per_page: PAGE_SIZE };
        if (startDate) params.start_date = startDate;
        if (endDate) params.end_date = endDate;
        if (machineId) params.machine_id = machineId;
        setOrders(await getOrders(params));
      } else {
        setActivity(
          await getActivityLog({
            page,
            per_page: PAGE_SIZE,
            start_date: startDate || undefined,
            end_date: endDate || undefined,
            user: userFilter.trim() || undefined,
            action: actionFilter.trim() || undefined,
            result: resultFilter || undefined,
          })
        );
      }
    } catch (err) {
      setError(err.message || 'Failed to load history.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [tab, page]); // eslint-disable-line react-hooks/exhaustive-deps

  const applyFilters = () => {
    setPage(1);
    load();
  };

  const resetFilters = () => {
    setStartDate('');
    setEndDate('');
    setMachineId('');
    setUserFilter('');
    setActionFilter('');
    setResultFilter('');
    setPage(1);
  };

  const rows = tab === 'sales' ? orders : activity;
  const totalPages = Math.max(rows.pages || 1, 1);

  const selectedMachine = useMemo(
    () => machines.find((m) => String(m.id) === String(machineId)),
    [machines, machineId]
  );

  return (
    <div>
      <PageHeader
        title="History"
        subtitle="Read-only sales ledger and every operational action recorded in the system"
        icon={HistoryIcon}
        actions={
          <button onClick={load} className="btn-secondary text-xs">
            <RefreshCw size={14} /> Refresh
          </button>
        }
      />

      <div className="flex border-b border-gray-200 gap-6 mb-5">
        <button
          onClick={() => { setTab('sales'); setPage(1); }}
          className={`pb-3 text-xs font-semibold flex items-center gap-2 border-b-2 transition-colors ${
            tab === 'sales' ? 'border-navy-900 text-navy-900' : 'border-transparent text-gray-500 hover:text-gray-900'
          }`}
        >
          <ClipboardList size={16} /> Sales &amp; Order History
        </button>
        <button
          onClick={() => { setTab('activity'); setPage(1); }}
          className={`pb-3 text-xs font-semibold flex items-center gap-2 border-b-2 transition-colors ${
            tab === 'activity' ? 'border-navy-900 text-navy-900' : 'border-transparent text-gray-500 hover:text-gray-900'
          }`}
        >
          <HistoryIcon size={16} /> Activity Log
        </button>
      </div>

      <div className="card p-4 mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-xs font-semibold text-gray-600">
            From
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="block mt-1 border border-gray-200 rounded-lg px-3 py-2 text-xs" />
          </label>
          <label className="text-xs font-semibold text-gray-600">
            To
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="block mt-1 border border-gray-200 rounded-lg px-3 py-2 text-xs" />
          </label>

          {tab === 'sales' ? (
            <label className="text-xs font-semibold text-gray-600">
              Machine
              <select value={machineId} onChange={(e) => setMachineId(e.target.value)} className="block mt-1 border border-gray-200 rounded-lg px-3 py-2 text-xs min-w-[180px]">
                <option value="">All machines</option>
                {machines.map((machine) => (
                  <option key={machine.id} value={machine.id}>{machine.model_code} — {machine.name}</option>
                ))}
              </select>
            </label>
          ) : (
            <>
              <label className="text-xs font-semibold text-gray-600">
                User
                <input
                  type="text"
                  value={userFilter}
                  onChange={(e) => setUserFilter(e.target.value)}
                  placeholder="Name or email"
                  className="block mt-1 border border-gray-200 rounded-lg px-3 py-2 text-xs min-w-[180px]"
                />
              </label>
              <label className="text-xs font-semibold text-gray-600">
                Action
                <input
                  type="text"
                  value={actionFilter}
                  onChange={(e) => setActionFilter(e.target.value)}
                  placeholder="e.g. LOGIN_FAILED"
                  className="block mt-1 border border-gray-200 rounded-lg px-3 py-2 text-xs min-w-[160px]"
                />
              </label>
              <label className="text-xs font-semibold text-gray-600">
                Result
                <select
                  value={resultFilter}
                  onChange={(e) => setResultFilter(e.target.value)}
                  className="block mt-1 border border-gray-200 rounded-lg px-3 py-2 text-xs min-w-[120px]"
                >
                  <option value="">All</option>
                  <option value="success">Success</option>
                  <option value="failure">Failure</option>
                </select>
              </label>
            </>
          )}

          <button onClick={applyFilters} className="btn-primary text-xs">
            <Filter size={13} /> Apply
          </button>
          <button onClick={resetFilters} className="btn-secondary text-xs">Clear</button>
          {tab === 'sales' && selectedMachine && (
            <span className="text-xs text-gray-500">Showing {selectedMachine.model_code}</span>
          )}
        </div>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-sm text-gray-500">Loading history…</div>
        ) : error ? (
          <div className="p-6 text-sm text-red-600 bg-red-50">{error}</div>
        ) : tab === 'sales' ? (
          <div className="overflow-x-auto">
            <table className="w-full data-table">
              <thead>
                <tr>
                  <th>Order Date</th>
                  <th>Machine</th>
                  <th>Region</th>
                  <th>Segment</th>
                  <th className="text-center">Quantity</th>
                  <th className="text-right">Unit Price (₹)</th>
                  <th className="text-right">Value (₹)</th>
                  <th className="text-center">Status</th>
                </tr>
              </thead>
              <tbody>
                {orders.items?.length ? orders.items.map((order) => (
                  <tr key={order.id}>
                    <td className="text-gray-600">{order.order_date}</td>
                    <td className="font-semibold text-gray-900">{order.machine_code}<span className="block text-xs font-normal text-gray-400">{order.machine_name}</span></td>
                    <td>{order.region_name || '—'}</td>
                    <td>{order.segment_name || '—'}</td>
                    <td className="text-center font-semibold">{order.quantity}</td>
                    <td className="text-right">{Number(order.unit_price_at_sale || 0).toLocaleString('en-IN')}</td>
                    <td className="text-right font-semibold">{Number((order.quantity || 0) * (order.unit_price_at_sale || 0)).toLocaleString('en-IN')}</td>
                    <td className="text-center"><StatusPill status={order.status} /></td>
                  </tr>
                )) : (
                  <tr><td colSpan="8" className="p-8 text-center text-gray-400">No orders match these filters.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full data-table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>User</th>
                  <th>Branch</th>
                  <th>Action</th>
                  <th>Details</th>
                  <th className="text-center">Status</th>
                  <th className="text-center">Result</th>
                </tr>
              </thead>
              <tbody>
                {activity.items?.length ? activity.items.map((item) => (
                  <tr key={item.id}>
                    <td className="text-gray-600 whitespace-nowrap">{formatDate(item.occurred_at)}</td>
                    <td>
                      <span className="font-semibold text-gray-900">{item.user_name || 'System'}</span>
                      <span className="block text-xs text-gray-400">{item.user_email || '—'}</span>
                    </td>
                    <td className="text-xs font-semibold text-gray-600">{item.branch_code || '—'}</td>
                    <td><span className="text-xs font-bold text-navy-900">{item.action}</span></td>
                    <td className="text-gray-600">{item.description}</td>
                    <td className="text-center"><StatusPill status={item.status} /></td>
                    <td className="text-center"><StatusPill status={item.result} /></td>
                  </tr>
                )) : (
                  <tr><td colSpan="7" className="p-8 text-center text-gray-400">No activity matches these filters.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center justify-between p-4 border-t border-gray-100 text-xs text-gray-500">
          <span>{rows.total || 0} records · page {page} of {totalPages}</span>
          <div className="flex gap-2">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1 || loading}
              className="btn-secondary text-xs disabled:opacity-40"
            >
              <ArrowLeft size={13} /> Previous
            </button>
            <button
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages || loading}
              className="btn-secondary text-xs disabled:opacity-40"
            >
              Next <ArrowRight size={13} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
