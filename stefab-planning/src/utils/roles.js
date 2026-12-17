// Role helpers — labels & permissions derive ONLY from the role in the user's
// DB record (sent by the server), never from anything the client sends.
export const ROLES = {
  ADMIN: 'admin',
  PRODUCTION_MANAGER: 'production_manager',
};

// Human-readable role label (used under the name and as the role badge).
export function roleLabel(role) {
  switch (role) {
    case ROLES.ADMIN:
      return 'Administrator';
    case ROLES.PRODUCTION_MANAGER:
      return 'Production Manager';
    default:
      return role ? role.replace(/_/g, ' ') : 'User';
  }
}

// Badge text shown next to the user (ADMIN / PRODUCTION MANAGER).
export function roleBadge(role) {
  return roleLabel(role).toUpperCase();
}

// Initials avatar, e.g. "Alex Doe" -> "AD".
export function initials(name) {
  if (!name) return '?';
  const clean = String(name).replace(/<[^>]*>/g, '').trim();
  const parts = clean.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '?';
  const first = parts[0][0] || '?';
  const second = parts.length > 1 ? (parts[parts.length - 1][0] || '') : (parts[0][1] || '');
  return (first + second).toUpperCase();
}

// Where each role lands after login.
export function landingPage(role) {
  return role === ROLES.PRODUCTION_MANAGER ? '/production-planning' : '/';
}

// Client-side mirror of the server rule for the login name field
// (display-only; the server validates independently).
export const NAME_PATTERN = /^[A-Za-z]+(?:[ .'-][A-Za-z .'-]*)?$/;
export function validateDisplayName(raw) {
  const name = (raw || '').trim();
  if (name.length < 2) return 'Name must be at least 2 characters.';
  if (name.length > 50) return 'Name must be at most 50 characters.';
  if (!NAME_PATTERN.test(name)) return 'Name may contain only letters, spaces, dots and hyphens.';
  return null;
}
