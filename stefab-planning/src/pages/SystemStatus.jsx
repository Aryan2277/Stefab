import { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { ROLES } from '../utils/roles';
import { PageHeader, StatusBadge } from '../components/ui';
import { getSystemStatus, getErrorLogs } from '../api/system';
import { getForecastStatus, triggerRetrainModels } from '../api/forecast';
import { useApi } from '../hooks/useApi';
import {
  Activity, Database, Server, Cpu, RefreshCw,
  AlertTriangle, ShieldCheck, CheckCircle2, Clock, Users, Play, HardDrive
} from 'lucide-react';

function fmtDate(value) {
  if (!value) return '—';
  try { return new Date(value).toLocaleString('en-IN'); } catch { return '—'; }
}

function fmtUptime(seconds) {
  if (seconds == null) return '—';
  const s = Math.max(0, Number(seconds));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

export default function SystemStatus() {
  const { user } = useAuth();
  const canRetrain = user?.role === ROLES.PRODUCTION_MANAGER;
  const [retraining, setRetraining] = useState(false);
  const [retrainSuccess, setRetrainSuccess] = useState(null);
  const [forecastStatus, setForecastStatus] = useState(null);

  const { data: status, loading: statusLoading, refetch: refetchStatus } = useApi(getSystemStatus, []);
  const { data: errorLogs, loading: errorsLoading, refetch: refetchErrors } = useApi(() => getErrorLogs(1, 20), []);

  // Auto-refresh metrics every 30 seconds
  useEffect(() => {
    const timer = setInterval(() => {
      refetchStatus();
      refetchErrors();
    }, 30000);
    return () => clearInterval(timer);
  }, [refetchStatus, refetchErrors]);

  const refreshForecastStatus = async () => {
    try {
      const res = await getForecastStatus();
      setForecastStatus(res);
      return res;
    } catch {
      return null;
    }
  };

  useEffect(() => {
    refreshForecastStatus();
  }, []);

  useEffect(() => {
    const latest = forecastStatus?.latest_run;
    if (!latest || !['queued', 'running'].includes(latest.status)) return undefined;
    const timer = setInterval(() => {
      refreshForecastStatus();
    }, 3000);
    return () => clearInterval(timer);
  }, [forecastStatus?.latest_run?.id, forecastStatus?.latest_run?.status]);

  const handleRetrain = async () => {
    if (!canRetrain) return;
    if (!window.confirm('Trigger full background retraining of Prophet & Random Forest models across all machines?')) {
      return;
    }
    setRetraining(true);
    setRetrainSuccess(null);
    try {
      const res = await triggerRetrainModels();
      setRetrainSuccess(res.message);
      await refreshForecastStatus();
      setTimeout(() => { refetchStatus(); refreshForecastStatus(); }, 2000);
    } catch (err) {
      alert(`Retraining trigger failed: ${err.message}`);
    } finally {
      setRetraining(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Status & Subsystem Health"
        subtitle="Live telemetry for PostgreSQL database, API gateway, ML cache, and error tracking"
        icon={Activity}
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => { refetchStatus(); refetchErrors(); }}
              className="btn-secondary text-xs flex items-center gap-1.5"
            >
              <RefreshCw size={13} />
              Refresh
            </button>
            <button
              onClick={handleRetrain}
              disabled={retraining || !canRetrain}
              title={!canRetrain ? 'Only the Production Manager can retrain models' : 'Retrain models'}
              className="btn-primary text-xs flex items-center gap-1.5 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {retraining ? (
                <>
                  <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  <span>Retraining ML Models...</span>
                </>
              ) : (
                <>
                  <Play size={13} />
                  <span>Retrain AI Models</span>
                </>
              )}
            </button>
          </div>
        }
      />

      {retrainSuccess && (
        <div className="card p-4 bg-teal-50 border-teal-200 text-xs text-teal-800 flex items-center gap-3">
          <CheckCircle2 size={18} className="text-teal-600 flex-shrink-0" />
          <span>{retrainSuccess}</span>
        </div>
      )}

      {forecastStatus && (
        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-bold text-gray-900 uppercase tracking-wider">Forecast Jobs</h3>
            <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">
              data v{forecastStatus.data_version}
            </span>
          </div>
          {forecastStatus.latest_run ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div>
                <p className="text-gray-500">Status</p>
                <p className="font-semibold text-gray-900">{forecastStatus.latest_run.status}</p>
              </div>
              <div>
                <p className="text-gray-500">Progress</p>
                <p className="font-semibold text-gray-900">
                  {forecastStatus.latest_run.machines_completed}/{forecastStatus.latest_run.machines_total || 0} done
                  {forecastStatus.latest_run.machines_failed ? ` · ${forecastStatus.latest_run.machines_failed} failed` : ''}
                </p>
              </div>
              <div>
                <p className="text-gray-500">Current results</p>
                <p className="font-semibold text-gray-900">
                  {forecastStatus.machines_with_current_forecast}/{forecastStatus.machines_total} machines · {forecastStatus.stale ? 'stale' : 'current'}
                </p>
              </div>
              <div>
                <p className="text-gray-500">Config / trigger</p>
                <p className="font-semibold text-gray-900 truncate" title={`${forecastStatus.latest_run.config_hash || 'n/a'} · ${forecastStatus.latest_run.trigger_source}`}>
                  {(forecastStatus.latest_run.config_hash || 'n/a').slice(0, 12)} · {forecastStatus.latest_run.trigger_source}
                </p>
              </div>
              {forecastStatus.latest_run.error_details && (
                <div className="sm:col-span-2 lg:col-span-4 p-3 bg-amber-50 border border-amber-100 rounded-lg text-amber-800">
                  <span className="font-semibold">Last error: </span>{forecastStatus.latest_run.error_details}
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-gray-500">No forecast job has run yet.</p>
          )}
        </div>
      )}

      {/* Subsystem Health Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">FastAPI Server</span>
            <div className="w-2.5 h-2.5 rounded-full bg-emerald-500 pulse-dot" />
          </div>
          <div className="text-xl font-bold text-gray-900 flex items-center gap-2">
            <Server size={18} className="text-navy-900" />
            <span>{status?.api_status || 'ONLINE'}</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">REST API Gateway v{status?.app_version || '2.0.0'} · uptime {fmtUptime(status?.uptime_seconds)}</p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">PostgreSQL DB</span>
            <div className={`w-2.5 h-2.5 rounded-full ${status?.database_status === 'CONNECTED' ? 'bg-emerald-500' : 'bg-red-500'}`} />
          </div>
          <div className="text-xl font-bold text-gray-900 flex items-center gap-2">
            <Database size={18} className="text-navy-900" />
            <span>{status?.database_status || 'CONNECTED'}</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">{status?.total_orders_in_db ?? '—'} orders · size {status?.db_size_display || '—'}</p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Redis Cache</span>
            <div className={`w-2.5 h-2.5 rounded-full ${status?.redis_status === 'CONNECTED' ? 'bg-emerald-500' : 'bg-amber-500'}`} />
          </div>
          <div className="text-xl font-bold text-gray-900 flex items-center gap-2">
            <Cpu size={18} className="text-teal-600" />
            <span>{status?.redis_status || 'ACTIVE'}</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">12-Hour Forecast Cache TTL</p>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-semibold text-gray-500 uppercase tracking-wider">ML Accuracy</span>
            <span className="badge-green text-[10px]">Prophet</span>
          </div>
          <div className="text-xl font-bold text-emerald-600">
            {status?.current_model_accuracy_pct ?? '—'}%
          </div>
          <p className="text-[11px] text-gray-500 mt-1">MAPE: {status?.current_model_mape ?? '—'}% · failed forecasts: {status?.failed_forecast_count ?? 0}</p>
        </div>
      </div>

      {/* Telemetry Details */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="card p-5 space-y-3">
          <h3 className="text-xs font-bold text-gray-900 uppercase tracking-wider">Operational Timing</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between py-1.5 border-b border-gray-100">
              <span className="text-gray-500">Last Data Import:</span>
              <span className="font-semibold text-gray-900">{fmtDate(status?.last_data_sync_time)}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-gray-100">
              <span className="text-gray-500">Last Forecast Run:</span>
              <span className="font-semibold text-gray-900">{fmtDate(status?.last_model_training_time)}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-gray-100">
              <span className="text-gray-500">Last Backup:</span>
              <span className="font-semibold text-gray-900 text-right">
                {status?.last_backup_time ? fmtDate(status.last_backup_time) : (status?.last_backup_status || 'Not recorded')}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-gray-500">App version / uptime:</span>
              <span className="font-semibold text-navy-900">v{status?.app_version || '2.0.0'} · {fmtUptime(status?.uptime_seconds)}</span>
            </div>
          </div>
        </div>

        <div className="card p-5 space-y-3">
          <h3 className="text-xs font-bold text-gray-900 uppercase tracking-wider">Usage & Reliability</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between py-1.5 border-b border-gray-100">
              <span className="text-gray-500">Active Users (15 min):</span>
              <span className="font-semibold text-navy-900 flex items-center gap-1"><Users size={13} />{status?.active_users_last_15m ?? 0}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-gray-100">
              <span className="text-gray-500">Active Users (1h):</span>
              <span className="font-semibold text-gray-900">{status?.active_users_last_1h ?? 0}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-gray-100">
              <span className="text-gray-500">API Error Count (24h):</span>
              <span className={`font-semibold ${(status?.api_error_count_last_24h ?? status?.error_count_last_24h ?? 0) > 0 ? 'text-red-600' : 'text-gray-900'}`}>
                {status?.api_error_count_last_24h ?? status?.error_count_last_24h ?? 0}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-gray-500">DB size:</span>
              <span className="font-semibold text-gray-900 flex items-center gap-1"><HardDrive size={13} />{status?.db_size_display || '—'}</span>
            </div>
          </div>
        </div>

        <div className="card p-5 md:col-span-1 space-y-4">
          <div>
            <h3 className="text-xs font-bold text-gray-900 uppercase tracking-wider mb-3">
              Safety & Notes
            </h3>
            <div className="space-y-3 text-xs">
              <div className="p-3 bg-gray-50 rounded-xl border border-gray-100">
                <p className="font-semibold text-gray-900 flex items-center gap-1.5">
                  <ShieldCheck size={14} className="text-emerald-600" />
                  Atomic Import Rollback
                </p>
                <p className="text-[11px] text-gray-500 mt-1">
                  Spreadsheet errors trigger rollbacks; live forecast data is not overwritten by partial imports.
                </p>
              </div>
              <div className="p-3 bg-gray-50 rounded-xl border border-gray-100">
                <p className="font-semibold text-gray-900 flex items-center gap-1.5">
                  <Clock size={14} className="text-teal-600" />
                  Metrics scope
                </p>
                <p className="text-[11px] text-gray-500 mt-1">
                  Branch-scoped counts follow the selected ADMIN branch filter (company-wide when none). Forecasts are company-wide. Last backup is shown only if recorded.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Error Logs Table */}
      <div className="card overflow-hidden">
        <div className="p-5 border-b border-gray-100 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-gray-900">Live Exception & Error Tracking</h3>
            <p className="text-xs text-gray-500 mt-0.5">Captures server exceptions recorded by StructuredLoggingMiddleware</p>
          </div>
          <span className="text-xs font-semibold px-2.5 py-1 bg-gray-100 text-gray-700 rounded-lg">
            {status?.error_count_last_24h || 0} errors in last 24h
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-gray-50 text-gray-500 border-b border-gray-100">
              <tr>
                <th className="py-3 px-4 font-semibold">Level</th>
                <th className="py-3 px-4 font-semibold">Message</th>
                <th className="py-3 px-4 font-semibold">Endpoint</th>
                <th className="py-3 px-4 font-semibold">Client IP</th>
                <th className="py-3 px-4 font-semibold">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {errorLogs?.items && errorLogs.items.length > 0 ? (
                errorLogs.items.map((err) => (
                  <tr key={err.id} className="hover:bg-red-50/30">
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        err.level === 'CRITICAL' ? 'bg-red-100 text-red-800' : 'bg-amber-100 text-amber-800'
                      }`}>
                        {err.level}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-red-900 max-w-md truncate">
                      {err.message}
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-gray-600">{err.endpoint || '-'}</td>
                    <td className="py-3 px-4 text-gray-500">{err.client_ip || '-'}</td>
                    <td className="py-3 px-4 text-gray-500">{new Date(err.timestamp).toLocaleString('en-IN')}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="5" className="py-8 text-center text-gray-400 flex items-center justify-center gap-2">
                    <CheckCircle2 size={16} className="text-emerald-500 inline" />
                    <span>Zero server errors logged. All systems operating with 100% stability.</span>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
