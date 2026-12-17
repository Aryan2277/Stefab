import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Settings, User, Bell, Globe, Shield, Database, ChevronRight, Save, CheckCircle, Building2, RefreshCw } from 'lucide-react';
import { PageHeader } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { initials, roleLabel } from '../utils/roles';
import { getBranches, createBranch, updateBranch, getBranchUsers, assignUserBranch } from '../api/branches';

function Toggle({ value, onChange }) {
  return (
    <button
      onClick={() => onChange(!value)}
      className={`relative w-10 h-6 rounded-full transition-colors duration-200 ${value ? 'bg-navy-900' : 'bg-gray-300'}`}
    >
      <div className={`absolute top-1 w-4 h-4 bg-white rounded-full shadow transition-transform duration-200 ${value ? 'translate-x-5' : 'translate-x-1'}`} />
    </button>
  );
}

function SettingRow({ label, desc, children }) {
  return (
    <div className="flex items-center justify-between py-4 border-b border-gray-100 last:border-0">
      <div className="flex-1 mr-4">
        <p className="text-sm font-semibold text-gray-900">{label}</p>
        {desc && <p className="text-xs text-gray-500 mt-0.5">{desc}</p>}
      </div>
      <div className="flex-shrink-0">{children}</div>
    </div>
  );
}

export default function SettingsPage() {
  const { user: profileUser } = useAuth();
  const isAdmin = (profileUser?.role || '').toLowerCase() === 'admin';
  const profileName = profileUser?.display_name || profileUser?.full_name || '';

  const tabs = useMemo(() => {
    const base = [
      { id: 'planning', label: 'Planning Config', icon: Database },
      { id: 'profile', label: 'User Profile', icon: User },
      { id: 'notifications', label: 'Notifications', icon: Bell },
      { id: 'regional', label: 'Regional & Currency', icon: Globe },
      { id: 'security', label: 'Security', icon: Shield },
    ];
    if (isAdmin) base.splice(1, 0, { id: 'branches', label: 'Branches & Users', icon: Building2 });
    return base;
  }, [isAdmin]);

  const [activeTab, setActiveTab] = useState('planning');
  const [saved, setSaved] = useState(false);

  const [settings, setSettings] = useState({
    forecastHorizon: '6',
    confidenceLevel: '88',
    currency: 'INR',
    theme: 'light',
    aiModel: 'Prophet',
    autoRun: true,
    seasonalAdjustment: true,
    outlierDetection: true,
    emailAlerts: true,
    stockoutAlerts: true,
    productionAlerts: true,
    weeklyReport: true,
    forecastUpdate: true,
    language: 'English',
    timezone: 'IST (UTC+5:30)',
    dateFormat: 'DD/MM/YYYY',
    twoFactor: false,
    sessionTimeout: '30',
    dataRetention: '24',
  });

  // Branch management state (admin)
  const [branches, setBranches] = useState([]);
  const [branchUsers, setBranchUsers] = useState([]);
  const [branchLoading, setBranchLoading] = useState(false);
  const [branchError, setBranchError] = useState(null);
  const [newBranch, setNewBranch] = useState({ name: '', location: '', code: '', is_active: true });
  const [editingBranchId, setEditingBranchId] = useState(null);
  const [editBranch, setEditBranch] = useState({ name: '', location: '', code: '', is_active: true });
  const [busy, setBusy] = useState(false);

  const update = (key, val) => setSettings(s => ({ ...s, [key]: val }));

  const handleSave = () => {
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  const selectClass = "text-sm border border-gray-200 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-navy-900/20 text-gray-700 min-w-[140px]";
  const inputClass = "text-sm border border-gray-200 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-navy-900/20 text-gray-700 w-full";

  async function loadBranchData() {
    if (!isAdmin) return;
    setBranchLoading(true);
    setBranchError(null);
    try {
      const [b, u] = await Promise.all([getBranches(true), getBranchUsers()]);
      setBranches(Array.isArray(b) ? b : []);
      setBranchUsers(Array.isArray(u) ? u : []);
    } catch (e) {
      setBranchError(e.message || 'Failed to load branch management data.');
    } finally {
      setBranchLoading(false);
    }
  }

  useEffect(() => {
    if (activeTab === 'branches') loadBranchData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, isAdmin]);

  async function onCreateBranch(e) {
    e.preventDefault();
    setBusy(true); setBranchError(null);
    try {
      await createBranch({
        name: newBranch.name.trim(),
        location: newBranch.location.trim(),
        code: newBranch.code.trim().toUpperCase(),
        is_active: !!newBranch.is_active,
      });
      setNewBranch({ name: '', location: '', code: '', is_active: true });
      await loadBranchData();
    } catch (err) {
      setBranchError(err.message || 'Could not create branch.');
    } finally { setBusy(false); }
  }

  function startEditBranch(b) {
    setEditingBranchId(b.id);
    setEditBranch({ name: b.name || '', location: b.location || '', code: b.code || '', is_active: !!b.is_active });
  }

  async function onSaveBranch(id) {
    setBusy(true); setBranchError(null);
    try {
      await updateBranch(id, {
        name: editBranch.name.trim(),
        location: editBranch.location.trim(),
        code: editBranch.code.trim().toUpperCase(),
        is_active: !!editBranch.is_active,
      });
      setEditingBranchId(null);
      await loadBranchData();
    } catch (err) {
      setBranchError(err.message || 'Could not update branch.');
    } finally { setBusy(false); }
  }

  async function onAssignUser(userId, branchIdValue) {
    setBusy(true); setBranchError(null);
    try {
      const branch_id = branchIdValue === '' ? null : Number(branchIdValue);
      await assignUserBranch(userId, branch_id);
      await loadBranchData();
    } catch (err) {
      setBranchError(err.message || 'Could not assign branch.');
    } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="Configure forecast parameters, user preferences, and system options"
        icon={Settings}
        actions={
          <button onClick={handleSave} className={`btn-primary text-xs ${saved ? 'bg-emerald-600 hover:bg-emerald-600' : ''}`}>
            {saved ? <><CheckCircle size={14} /> Saved!</> : <><Save size={14} /> Save Changes</>}
          </button>
        }
      />

      <div className="flex gap-5">
        {/* Sidebar */}
        <div className="w-56 flex-shrink-0">
          <div className="card p-2">
            {tabs.map(tab => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-200 ${
                    activeTab === tab.id
                      ? 'bg-navy-900 text-white'
                      : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
                  }`}
                >
                  <Icon size={16} className="flex-shrink-0" />
                  {tab.label}
                  <ChevronRight size={13} className="ml-auto opacity-60" />
                </button>
              );
            })}
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2 }}
            className="card p-6"
          >
            {activeTab === 'branches' && isAdmin && (
              <>
                <div className="flex items-center justify-between mb-1">
                  <h2 className="section-title">Branches & User Assignment</h2>
                  <button onClick={loadBranchData} className="btn-secondary text-xs" disabled={branchLoading || busy}>
                    <RefreshCw size={13} className={branchLoading ? 'animate-spin' : ''} /> Refresh
                  </button>
                </div>
                <p className="text-xs text-gray-500 mb-4">Manage Mumbai/Delhi/Pune branches and assign users. Branches are deactivated, never deleted. Existing rows were backfilled to the default branch (DEL) by migration.</p>
                {branchError && <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">{branchError}</div>}

                <div className="mb-6">
                  <h3 className="text-sm font-bold text-gray-900 mb-2">Create branch</h3>
                  <form onSubmit={onCreateBranch} className="grid grid-cols-1 md:grid-cols-5 gap-2 items-end">
                    <label className="text-xs text-gray-600">Name<input className={inputClass} value={newBranch.name} onChange={e=>setNewBranch(s=>({...s,name:e.target.value}))} required /></label>
                    <label className="text-xs text-gray-600">Location<input className={inputClass} value={newBranch.location} onChange={e=>setNewBranch(s=>({...s,location:e.target.value}))} required /></label>
                    <label className="text-xs text-gray-600">Code<input className={inputClass} value={newBranch.code} onChange={e=>setNewBranch(s=>({...s,code:e.target.value}))} placeholder="MUM/DEL/PUN" required /></label>
                    <label className="text-xs text-gray-600 flex items-center gap-2 mt-5"><input type="checkbox" checked={newBranch.is_active} onChange={e=>setNewBranch(s=>({...s,is_active:e.target.checked}))} /> Active</label>
                    <button className="btn-primary text-xs" disabled={busy || branchLoading}>Create</button>
                  </form>
                </div>

                <div className="mb-6">
                  <h3 className="text-sm font-bold text-gray-900 mb-2">Branches</h3>
                  {branchLoading ? <p className="text-xs text-gray-500">Loading branches…</p> : (
                    <div className="overflow-x-auto border border-gray-100 rounded-xl">
                      <table className="w-full data-table">
                        <thead><tr><th>Name</th><th>Location</th><th>Code</th><th>Status</th><th></th></tr></thead>
                        <tbody>
                          {branches.map(b => (
                            <tr key={b.id}>
                              {editingBranchId === b.id ? (
                                <>
                                  <td><input className={inputClass} value={editBranch.name} onChange={e=>setEditBranch(s=>({...s,name:e.target.value}))} /></td>
                                  <td><input className={inputClass} value={editBranch.location} onChange={e=>setEditBranch(s=>({...s,location:e.target.value}))} /></td>
                                  <td><input className={inputClass} value={editBranch.code} onChange={e=>setEditBranch(s=>({...s,code:e.target.value}))} /></td>
                                  <td><label className="text-xs flex items-center gap-2"><input type="checkbox" checked={editBranch.is_active} onChange={e=>setEditBranch(s=>({...s,is_active:e.target.checked}))} /> Active</label></td>
                                  <td className="space-x-2"><button className="text-xs text-navy-900 font-semibold" onClick={()=>onSaveBranch(b.id)} disabled={busy}>Save</button><button className="text-xs text-gray-500" onClick={()=>setEditingBranchId(null)}>Cancel</button></td>
                                </>
                              ) : (
                                <>
                                  <td className="font-medium">{b.name}</td>
                                  <td>{b.location}</td>
                                  <td className="font-mono text-xs">{b.code}</td>
                                  <td><span className={`text-xs font-bold px-2 py-0.5 rounded-full ${b.is_active ? 'bg-emerald-50 text-emerald-600' : 'bg-gray-100 text-gray-500'}`}>{b.is_active ? 'Active' : 'Inactive'}</span></td>
                                  <td><button className="text-xs text-navy-900 font-semibold hover:underline" onClick={()=>startEditBranch(b)}>Edit</button></td>
                                </>
                              )}
                            </tr>
                          ))}
                          {branches.length === 0 && <tr><td colSpan={5} className="text-center text-xs text-gray-500 py-4">No branches found. Run migrations and seed/default setup if needed.</td></tr>}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="text-sm font-bold text-gray-900 mb-2">Assign users to branches</h3>
                  <p className="text-xs text-gray-500 mb-2">ADMIN users may have no branch (company-wide). Production/other operational users require a branch.</p>
                  <div className="overflow-x-auto border border-gray-100 rounded-xl">
                    <table className="w-full data-table">
                      <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Branch</th></tr></thead>
                      <tbody>
                        {branchUsers.map(u => (
                          <tr key={u.id}>
                            <td className="font-medium">{u.full_name || u.display_name || '—'}</td>
                            <td className="text-xs text-gray-600">{u.email}</td>
                            <td className="text-xs">{roleLabel(u.role)}</td>
                            <td>
                              <select
                                className={selectClass}
                                value={u.branch_id == null ? '' : String(u.branch_id)}
                                onChange={e => onAssignUser(u.id, e.target.value)}
                                disabled={busy}
                              >
                                <option value="">No branch (company-wide)</option>
                                {branches.filter(b => b.is_active).map(b => (
                                  <option key={b.id} value={String(b.id)}>{b.name} ({b.code})</option>
                                ))}
                              </select>
                            </td>
                          </tr>
                        ))}
                        {branchUsers.length === 0 && <tr><td colSpan={4} className="text-center text-xs text-gray-500 py-4">No users loaded.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            )}

            {activeTab === 'planning' && (
              <>
                <h2 className="section-title mb-1">Planning Configuration</h2>
                <p className="text-xs text-gray-500 mb-5">Configure AI forecasting and production planning parameters</p>
                <SettingRow label="Forecast Horizon" desc="Number of months to forecast into the future">
                  <select value={settings.forecastHorizon} onChange={e => update('forecastHorizon', e.target.value)} className={selectClass}>
                    {['3', '6', '12', '18', '24'].map(v => <option key={v} value={v}>{v} Months</option>)}
                  </select>
                </SettingRow>
                <SettingRow label="Confidence Level" desc="Statistical confidence interval for forecast bounds">
                  <select value={settings.confidenceLevel} onChange={e => update('confidenceLevel', e.target.value)} className={selectClass}>
                    {['80', '85', '88', '90', '95'].map(v => <option key={v} value={v}>{v}%</option>)}
                  </select>
                </SettingRow>
                <SettingRow label="AI Forecast Model" desc="Primary model used for demand prediction">
                  <select value={settings.aiModel} onChange={e => update('aiModel', e.target.value)} className={selectClass}>
                    {['Prophet', 'Holt-Winters', 'Random Forest', 'XGBoost', 'Auto-Select'].map(v => <option key={v}>{v}</option>)}
                  </select>
                </SettingRow>
                <SettingRow label="Auto-Run Forecast" desc="Automatically regenerate forecast when new data is available">
                  <Toggle value={settings.autoRun} onChange={v => update('autoRun', v)} />
                </SettingRow>
                <SettingRow label="Seasonal Adjustment" desc="Apply seasonal decomposition to forecast model">
                  <Toggle value={settings.seasonalAdjustment} onChange={v => update('seasonalAdjustment', v)} />
                </SettingRow>
                <SettingRow label="Outlier Detection" desc="Automatically detect and flag demand outliers">
                  <Toggle value={settings.outlierDetection} onChange={v => update('outlierDetection', v)} />
                </SettingRow>
                <SettingRow label="Data Retention (months)" desc="How long to retain historical planning data">
                  <select value={settings.dataRetention} onChange={e => update('dataRetention', e.target.value)} className={selectClass}>
                    {['12', '24', '36', '48'].map(v => <option key={v} value={v}>{v} months</option>)}
                  </select>
                </SettingRow>
              </>
            )}

            {activeTab === 'profile' && (
              <>
                <h2 className="section-title mb-1">User Profile</h2>
                <p className="text-xs text-gray-500 mb-5">Manage your account details and role</p>
                <div className="flex items-center gap-4 mb-6 p-4 bg-gray-50 rounded-xl">
                  <div className="w-16 h-16 gradient-navy rounded-2xl flex items-center justify-center">
                    <span className="text-white text-xl font-black">{initials(profileName)}</span>
                  </div>
                  <div>
                    <p className="font-bold text-gray-900 text-lg">{profileName || '—'}</p>
                    <p className="text-sm text-gray-500">{roleLabel(profileUser?.role)}</p>
                    <p className="text-xs text-teal-600 font-medium mt-0.5">{profileUser?.email || '—'}</p>
                    {(profileUser?.branch_name || profileUser?.branch_code) && (
                      <p className="text-xs text-gray-500 mt-1">Branch: {profileUser.branch_name}{profileUser.branch_code ? ` (${profileUser.branch_code})` : ''}</p>
                    )}
                  </div>
                </div>
                {[
                  { label: 'Full Name', value: profileName || '—' },
                  { label: 'Email', value: profileUser?.email || '—' },
                  { label: 'Role', value: roleLabel(profileUser?.role) },
                  { label: 'Branch', value: profileUser?.branch_name ? `${profileUser.branch_name} (${profileUser.branch_code || ''})` : 'Company-wide / not assigned' },
                ].map(f => (
                  <SettingRow key={f.label} label={f.label}>
                    <input type="text" defaultValue={f.value} className={`${selectClass} text-right`} readOnly={f.label === 'Branch'} />
                  </SettingRow>
                ))}
              </>
            )}

            {activeTab === 'notifications' && (
              <>
                <h2 className="section-title mb-1">Notification Preferences</h2>
                <p className="text-xs text-gray-500 mb-5">Control which alerts and reports you receive</p>
                <SettingRow label="Email Alerts" desc="Receive all system alerts via email">
                  <Toggle value={settings.emailAlerts} onChange={v => update('emailAlerts', v)} />
                </SettingRow>
                <SettingRow label="Stockout Risk Alerts" desc="Alert when a model reaches critical stock level">
                  <Toggle value={settings.stockoutAlerts} onChange={v => update('stockoutAlerts', v)} />
                </SettingRow>
                <SettingRow label="Production Alerts" desc="Notify when production deviates from plan">
                  <Toggle value={settings.productionAlerts} onChange={v => update('productionAlerts', v)} />
                </SettingRow>
                <SettingRow label="Weekly Report Email" desc="Receive automated weekly production summary">
                  <Toggle value={settings.weeklyReport} onChange={v => update('weeklyReport', v)} />
                </SettingRow>
                <SettingRow label="Forecast Update Notification" desc="Alert when AI model is retrained with new data">
                  <Toggle value={settings.forecastUpdate} onChange={v => update('forecastUpdate', v)} />
                </SettingRow>
              </>
            )}

            {activeTab === 'regional' && (
              <>
                <h2 className="section-title mb-1">Regional & Currency Settings</h2>
                <p className="text-xs text-gray-500 mb-5">Localization and display preferences</p>
                <SettingRow label="Currency" desc="Primary currency for financial calculations">
                  <select value={settings.currency} onChange={e => update('currency', e.target.value)} className={selectClass}>
                    {['INR', 'USD', 'EUR', 'GBP', 'AED'].map(v => <option key={v}>{v}</option>)}
                  </select>
                </SettingRow>
                <SettingRow label="Language" desc="Application display language">
                  <select value={settings.language} onChange={e => update('language', e.target.value)} className={selectClass}>
                    {['English', 'Hindi', 'Tamil', 'Telugu', 'Marathi'].map(v => <option key={v}>{v}</option>)}
                  </select>
                </SettingRow>
                <SettingRow label="Timezone" desc="Timezone for scheduling and timestamps">
                  <select value={settings.timezone} onChange={e => update('timezone', e.target.value)} className={selectClass}>
                    <option>IST (UTC+5:30)</option>
                    <option>UTC</option>
                    <option>GST (UAE)</option>
                  </select>
                </SettingRow>
                <SettingRow label="Date Format" desc="How dates are displayed throughout the application">
                  <select value={settings.dateFormat} onChange={e => update('dateFormat', e.target.value)} className={selectClass}>
                    {['DD/MM/YYYY', 'MM/DD/YYYY', 'YYYY-MM-DD'].map(v => <option key={v}>{v}</option>)}
                  </select>
                </SettingRow>
              </>
            )}

            {activeTab === 'security' && (
              <>
                <h2 className="section-title mb-1">Security Settings</h2>
                <p className="text-xs text-gray-500 mb-5">Manage security and access control</p>
                <SettingRow label="Two-Factor Authentication" desc="Require 2FA for all logins">
                  <Toggle value={settings.twoFactor} onChange={v => update('twoFactor', v)} />
                </SettingRow>
                <SettingRow label="Session Timeout (minutes)" desc="Automatically log out after inactivity">
                  <select value={settings.sessionTimeout} onChange={e => update('sessionTimeout', e.target.value)} className={selectClass}>
                    {['15', '30', '60', '120'].map(v => <option key={v} value={v}>{v} min</option>)}
                  </select>
                </SettingRow>
                <SettingRow label="Access Role" desc="Your system access level">
                  <span className="text-sm font-bold text-navy-900 bg-navy-50 px-3 py-1.5 rounded-lg">{roleLabel(profileUser?.role) || '—'}</span>
                </SettingRow>
                <div className="mt-5 pt-5 border-t border-gray-100">
                  <button className="text-sm text-red-600 hover:text-red-700 font-medium flex items-center gap-2 hover:underline">
                    Change Password
                  </button>
                </div>
              </>
            )}
          </motion.div>
        </div>
      </div>
    </div>
  );
}
