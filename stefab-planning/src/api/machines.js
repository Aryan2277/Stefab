import apiClient from './client';

export function getMachines(params = {}) {
  const query = new URLSearchParams(params).toString();
  return apiClient(`/machines${query ? `?${query}` : ''}`);
}

export function getMachineDetail(machineId) {
  return apiClient(`/machines/${machineId}`);
}

export function getCategories() {
  return apiClient('/machines/categories');
}
