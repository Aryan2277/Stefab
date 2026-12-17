import apiClient from './client';
import BASE_URL from './baseUrl';

export async function loginUser(email, password, displayName) {
  const response = await fetch(`${BASE_URL}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, display_name: displayName ?? null }),
  });

  if (!response.ok) {
    // A JSON body is a real API answer; anything else means the request never
    // reached the backend (a proxy or hosting 404 page came back instead).
    const rawBody = await response.text();
    let detail = '';
    try {
      detail = JSON.parse(rawBody).detail || '';
    } catch {
      detail = '';
    }
    if (!detail) {
      throw new Error(
        `Could not reach the planning API (status ${response.status}). Please try again in a moment.`
      );
    }
    throw new Error(detail);
  }

  return response.json();
}

export function getMe() {
  return apiClient('/auth/me');
}

export function logoutUser() {
  // Best-effort audit entry; the client discards its tokens regardless.
  return apiClient('/auth/logout', { method: 'POST' }).catch(() => null);
}

export function uploadOrdersFile(file) {
  const formData = new FormData();
  formData.append('file', file);
  return apiClient('/upload/orders', {
    method: 'POST',
    body: formData,
  });
}

export function uploadInventoryFile(file) {
  const formData = new FormData();
  formData.append('file', file);
  return apiClient('/upload/inventory', {
    method: 'POST',
    body: formData,
  });
}

export function getImportHistory(limit = 20) {
  return apiClient(`/upload/history?limit=${limit}`);
}
