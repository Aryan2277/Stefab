import apiClient from './client';

export function getInventoryOverview() {
  return apiClient('/inventory');
}

export function updateInventory(machineId, updateData) {
  return apiClient(`/inventory/${machineId}`, {
    method: 'PUT',
    body: JSON.stringify(updateData),
  });
}

export function getComponentInventory() {
  return apiClient('/inventory/components');
}

export function getProductionRecommendations() {
  return apiClient('/production/recommendations');
}

export function getStockMovements({ itemType, itemId, movementType, startDate, endDate, limit = 100, offset = 0 } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (itemType) params.set('item_type', itemType);
  if (itemId) params.set('item_id', String(itemId));
  if (movementType) params.set('movement_type', movementType);
  if (startDate) params.set('start_date', startDate);
  if (endDate) params.set('end_date', endDate);
  return apiClient(`/inventory/movements?${params.toString()}`);
}

export function transferStock({ item_type, item_id, from_branch_id, to_branch_id, quantity, reason }) {
  return apiClient('/inventory/transfers', {
    method: 'POST',
    body: JSON.stringify({ item_type, item_id, from_branch_id, to_branch_id, quantity, reason }),
  });
}
