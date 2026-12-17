import apiClient from './client';

export function getDashboardSummary(params = {}) {
  const query = new URLSearchParams();
  if (params.start_date) query.set('start_date', params.start_date);
  if (params.end_date) query.set('end_date', params.end_date);
  const qs = query.toString();
  return apiClient(`/dashboard/summary${qs ? `?${qs}` : ''}`);
}

export function getReportSummary(params = {}) {
  const query = new URLSearchParams();
  if (params.start_date) query.set('start_date', params.start_date);
  if (params.end_date) query.set('end_date', params.end_date);
  const qs = query.toString();
  return apiClient(`/dashboard/report-summary${qs ? `?${qs}` : ''}`);
}

export function getDbRowCounts() {
  return apiClient('/dashboard/debug/row-counts');
}
