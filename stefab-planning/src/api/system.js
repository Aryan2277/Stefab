import apiClient from './client';

export function getHealthStatus() {
  return apiClient('/health');
}

export function getSystemStatus() {
  return apiClient('/system/status');
}

export function getErrorLogs(page = 1, perPage = 25, level = null) {
  const params = new URLSearchParams({ page, per_page: perPage });
  if (level) params.append('level', level);
  return apiClient(`/system/errors?${params.toString()}`);
}
