import apiClient from './client';

export function getOrders(params = {}) {
  const query = new URLSearchParams(params).toString();
  return apiClient(`/orders${query ? `?${query}` : ''}`);
}

export function getRegionalAnalytics(months = 24) {
  return apiClient(`/orders/regional?months=${months}`);
}

export function getSegmentAnalytics(months = 24) {
  return apiClient(`/orders/segments?months=${months}`);
}

export function createOrder(orderData) {
  return apiClient('/orders', {
    method: 'POST',
    body: JSON.stringify(orderData),
  });
}
