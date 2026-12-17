import { useState, useRef } from 'react';
import { PageHeader, SectionHeader } from '../components/ui';
import { uploadOrdersFile, uploadInventoryFile, getImportHistory } from '../api/auth';
import BASE_URL from '../api/baseUrl';
import { useApi } from '../hooks/useApi';
import {
  Upload, FileSpreadsheet, Download, CheckCircle2,
  AlertCircle, Clock, Database, ArrowUpRight, FileCheck, Layers
} from 'lucide-react';

export default function DataImport() {
  // The Production Manager owns both import tabs; Admin never sees this page.
  const [activeTab, setActiveTab] = useState('orders'); // 'orders' or 'inventory'
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const fileInputRef = useRef(null);

  const { data: history, refetch: refetchHistory } = useApi(getImportHistory, []);

  const handleFileChange = (e) => {
    const selected = e.target.files[0];
    if (selected) {
      setFile(selected);
      setResult(null);
      setError(null);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    const dropped = e.dataTransfer.files[0];
    if (dropped) {
      setFile(dropped);
      setResult(null);
      setError(null);
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    setResult(null);

    try {
      let res;
      if (activeTab === 'orders') {
        res = await uploadOrdersFile(file);
      } else {
        res = await uploadInventoryFile(file);
      }
      setResult(res);
      refetchHistory();
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (err) {
      setError(err.message || 'Import failed. Please check file format.');
    } finally {
      setUploading(false);
    }
  };

  const handleDownloadTemplate = (type) => {
    window.open(`${BASE_URL}/upload/template/${type}`, '_blank');
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Import & Ingestion Pipeline"
        subtitle="Import company historical sales records and inventory levels directly into PostgreSQL"
        icon={Upload}
        actions={
          <div className="flex gap-2">
            <button
              onClick={() => handleDownloadTemplate(activeTab)}
              className="btn-secondary text-xs flex items-center gap-1.5"
            >
              <Download size={14} />
              Download {activeTab === 'orders' ? 'Orders' : 'Inventory'} Template (.CSV)
            </button>
          </div>
        }
      />

      {/* Mode selection tabs */}
      <div className="flex border-b border-gray-200 gap-6">
        <button
          onClick={() => { setActiveTab('orders'); setFile(null); setResult(null); setError(null); }}
          className={`pb-3 text-xs font-semibold flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'orders'
              ? 'border-navy-900 text-navy-900'
              : 'border-transparent text-gray-500 hover:text-gray-900'
          }`}
        >
          <FileSpreadsheet size={16} />
          Sales Orders History Import
        </button>
        <button
          onClick={() => { setActiveTab('inventory'); setFile(null); setResult(null); setError(null); }}
          className={`pb-3 text-xs font-semibold flex items-center gap-2 border-b-2 transition-colors ${
            activeTab === 'inventory'
              ? 'border-navy-900 text-navy-900'
              : 'border-transparent text-gray-500 hover:text-gray-900'
          }`}
        >
          <Layers size={16} />
          Inventory Snapshots Import
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Upload Zone (2 cols) */}
        <div className="lg:col-span-2 space-y-4">
          <div className="card p-6">
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-all duration-200 ${
                file
                  ? 'border-teal-500 bg-teal-50/20'
                  : 'border-gray-200 hover:border-navy-900 hover:bg-gray-50/50'
              }`}
            >
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileChange}
                accept=".csv, .xlsx, .xls"
                className="hidden"
              />

              <div className="w-14 h-14 bg-navy-50 rounded-2xl flex items-center justify-center mx-auto mb-3 text-navy-900">
                <Upload size={24} />
              </div>

              {file ? (
                <div>
                  <p className="text-sm font-bold text-gray-900">{file.name}</p>
                  <p className="text-xs text-gray-500 mt-1">
                    {(file.size / 1024).toFixed(1)} KB · Ready to validate and import
                  </p>
                </div>
              ) : (
                <div>
                  <p className="text-sm font-semibold text-gray-900">
                    Click to browse or drag and drop spreadsheet
                  </p>
                  <p className="text-xs text-gray-500 mt-1">
                    Accepts .CSV and Excel (.XLSX) files up to 25MB
                  </p>
                </div>
              )}
            </div>

            {file && (
              <div className="mt-4 flex items-center justify-between gap-4 pt-4 border-t border-gray-100">
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); setFile(null); }}
                  className="text-xs text-gray-500 hover:text-red-600 transition"
                >
                  Clear selection
                </button>
                <button
                  onClick={handleUpload}
                  disabled={uploading}
                  className="btn-primary text-xs flex items-center gap-2"
                >
                  {uploading ? (
                    <>
                      <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      <span>Validating & Ingesting...</span>
                    </>
                  ) : (
                    <>
                      <Database size={14} />
                      <span>Validate & Commit to Database</span>
                    </>
                  )}
                </button>
              </div>
            )}
          </div>

          {/* Feedback states */}
          {error && (
            <div className="card p-4 bg-red-50 border-red-200 text-xs text-red-700 flex items-start gap-3">
              <AlertCircle size={18} className="text-red-600 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Validation Error</p>
                <p className="mt-0.5">{error}</p>
              </div>
            </div>
          )}

          {result && (
            <div className={`card p-5 border ${result.status === 'success' ? 'bg-emerald-50/40 border-emerald-200' : 'bg-amber-50/40 border-amber-200'}`}>
              <div className="flex items-start gap-3">
                <CheckCircle2 size={20} className={result.status === 'success' ? 'text-emerald-600' : 'text-amber-600'} />
                <div className="flex-1">
                  <h3 className="text-sm font-bold text-gray-900">{result.message}</h3>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-3 text-xs">
                    <div className="p-2.5 bg-white rounded-xl border border-gray-100">
                      <span className="text-gray-500">Rows Imported:</span>
                      <span className="font-bold text-emerald-600 ml-1.5">{result.rows_imported}</span>
                    </div>
                    <div className="p-2.5 bg-white rounded-xl border border-gray-100">
                      <span className="text-gray-500">Rows Rejected:</span>
                      <span className="font-bold text-amber-600 ml-1.5">{result.rows_rejected}</span>
                    </div>
                    <div className="p-2.5 bg-white rounded-xl border border-gray-100">
                      <span className="text-gray-500">Status:</span>
                      <span className="font-bold text-navy-900 ml-1.5 uppercase">{result.status}</span>
                    </div>
                  </div>

                  {result.errors && result.errors.length > 0 && (
                    <div className="mt-3 p-3 bg-white rounded-xl border border-amber-200 text-[11px] text-amber-800 space-y-1">
                      <p className="font-bold">Skipped Row Details:</p>
                      {result.errors.map((e, idx) => (
                        <p key={idx} className="font-mono">{e}</p>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Instructions & Template Info (1 col) */}
        <div className="space-y-4">
          <div className="card p-5">
            <h3 className="text-xs font-bold text-gray-900 uppercase tracking-wider mb-3">
              Schema Requirements
            </h3>
            <p className="text-xs text-gray-600 mb-3 leading-relaxed">
              Ensure your spreadsheet matches the required column headers. Unmatched machine codes will be rejected.
            </p>

            {activeTab === 'orders' ? (
              <div className="space-y-2 text-xs">
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">machine_code:</span> AXS15, D50, TW300...
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">region_name:</span> North India, South India...
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">segment_name:</span> Hotels, Hospitals...
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">order_date:</span> YYYY-MM-DD
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">quantity:</span> Integer &gt; 0
                </div>
              </div>
            ) : (
              <div className="space-y-2 text-xs">
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">machine_code:</span> AXS15, AXE20...
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">current_stock:</span> Finished units on floor
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">in_production:</span> WIP units on assembly
                </div>
                <div className="p-2 bg-gray-50 rounded-lg font-mono text-[11px]">
                  <span className="font-bold text-navy-900">safety_stock:</span> Minimum buffer units
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Import History Table */}
      <div className="card overflow-hidden">
        <div className="p-5 border-b border-gray-100 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-gray-900">Data Import Audit Trail</h3>              <p className="text-xs text-gray-500 mt-0.5">
                Historical log of past batch file ingestions
              </p>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-gray-50 text-gray-500 border-b border-gray-100">
              <tr>
                <th className="py-3 px-4 font-semibold">Filename</th>
                <th className="py-3 px-4 font-semibold">Type</th>
                <th className="py-3 px-4 font-semibold">Imported</th>
                <th className="py-3 px-4 font-semibold">Rejected</th>
                <th className="py-3 px-4 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold">Timestamp</th>
                <th className="py-3 px-4 font-semibold">User</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {history && history.length > 0 ? (
                history.map((h) => (
                  <tr key={h.id} className="hover:bg-gray-50/50">
                    <td className="py-3 px-4 font-medium text-gray-900 flex items-center gap-2">
                      <FileCheck size={14} className="text-teal-600" />
                      {h.filename}
                    </td>
                    <td className="py-3 px-4 uppercase text-gray-500 text-[10px] font-semibold">{h.import_type}</td>
                    <td className="py-3 px-4 text-emerald-600 font-semibold">{h.rows_imported}</td>
                    <td className="py-3 px-4 text-amber-600 font-semibold">{h.rows_rejected}</td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        h.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
                      }`}>
                        {h.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-gray-500">
                      {new Date(h.imported_at).toLocaleString('en-IN')}
                    </td>
                    <td className="py-3 px-4 text-gray-500">{h.user_full_name ? `${h.user_full_name} (${h.user_email || '—'})` : (h.user_email || 'System')}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="7" className="py-8 text-center text-gray-400">
                    No files have been imported yet. Use the upload zone above to import company records.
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
