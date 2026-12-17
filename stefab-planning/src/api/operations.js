import apiClient from './client';

export function getProductionDecisions() {
  return apiClient('/production/decisions');
}

export function submitProductionDecision({ machine_id, status, decided_qty }) {
  return apiClient('/production/decisions', {
    method: 'POST',
    body: JSON.stringify({ machine_id, status, decided_qty }),
  });
}

export function createStockRequest({ component_id, quantity }) {
  return apiClient('/inventory/stock-requests', {
    method: 'POST',
    body: JSON.stringify({ component_id, quantity }),
  });
}

export function getStockRequests(componentId = null) {
  const query = componentId ? `?component_id=${componentId}` : '';
  return apiClient(`/inventory/stock-requests${query}`);
}

export function updateComponent(componentId, updates) {
  return apiClient(`/inventory/components/${componentId}`, {
    method: 'PUT',
    body: JSON.stringify(updates),
  });
}

export function getActivityLog({ page = 1, per_page = 25, start_date, end_date, user, action, result, activity_type } = {}) {
  const params = new URLSearchParams({ page, per_page });
  if (start_date) params.append('start_date', start_date);
  if (end_date) params.append('end_date', end_date);
  if (user) params.append('user', user);
  if (action) params.append('action', action);
  if (result) params.append('result', result);
  if (activity_type) params.append('activity_type', activity_type);
  return apiClient(`/history/activity?${params.toString()}`);
}
