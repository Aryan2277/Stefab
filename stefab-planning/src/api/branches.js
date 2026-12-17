import apiClient from './client';

export async function getBranches(includeInactive = false) {
  const qs = includeInactive ? '?include_inactive=true' : '';
  return apiClient(`/branches${qs}`);
}

export async function createBranch(payload) {
  return apiClient('/branches', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateBranch(branchId, payload) {
  return apiClient(`/branches/${branchId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function getBranchUsers() {
  return apiClient('/branches/users');
}

export async function assignUserBranch(userId, branchId) {
  return apiClient(`/branches/users/${userId}`, {
    method: 'PUT',
    body: JSON.stringify({ branch_id: branchId }),
  });
}
