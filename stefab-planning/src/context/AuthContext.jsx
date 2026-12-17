import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { loginUser, getMe, logoutUser } from '../api/auth';

const AuthContext = createContext(null);

const SESSION_KEYS = [
  'stefab_access_token',
  'stefab_refresh_token',
  'stefab_user',
];

function clearStoredSession() {
  // Remove only this application's keys, plus any session-scoped UI state.
  SESSION_KEYS.forEach((key) => localStorage.removeItem(key));
  Object.keys(localStorage)
    .filter((key) => key.startsWith('stefab_'))
    .forEach((key) => localStorage.removeItem(key));
  sessionStorage.clear();
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(() => localStorage.getItem('stefab_access_token'));
  const [loading, setLoading] = useState(true);

  // Always re-derive identity and role from the backend on every app load.
  // The localStorage user snapshot is deliberately never trusted.
  useEffect(() => {
    let cancelled = false;

    async function verifySession() {
      const storedToken = localStorage.getItem('stefab_access_token');
      if (!storedToken) {
        if (!cancelled) {
          setUser(null);
          setToken(null);
          setLoading(false);
        }
        return;
      }

      try {
        const profile = await getMe();
        if (!cancelled) {
          setUser(profile);
          setToken(storedToken);
        }
      } catch (err) {
        console.warn('Session verification failed:', err);
        clearStoredSession();
        if (!cancelled) {
          setUser(null);
          setToken(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    verifySession();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email, password, displayName) => {
    setLoading(true);
    try {
      const data = await loginUser(email, password, displayName);
      localStorage.setItem('stefab_access_token', data.access_token);
      localStorage.setItem('stefab_refresh_token', data.refresh_token);

      // The login response is only a transport for the tokens. The authoritative
      // name and role come back from /auth/me, which validates the DB user.
      const profile = await getMe();
      setUser(profile);
      setToken(data.access_token);
      return { success: true, role: profile.role };
    } catch (err) {
      clearStoredSession();
      setUser(null);
      setToken(null);
      return { success: false, error: err.message || 'Login failed' };
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    // Record the logout while the token is still attached, then clear locally.
    logoutUser();
    // Full navigation to /login clears component state, in-flight requests and
    // any browser memory cache. There is no React Query client in this app.
    clearStoredSession();
    setUser(null);
    setToken(null);
    window.location.replace('/login');
  }, []);

  const hasRole = useCallback(
    (roles) => {
      if (!user) return false;
      if (!roles || roles.length === 0) return true;
      return roles.includes(user.role);
    },
    [user]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(user && token),
        role: user?.role || null,
        loading,
        login,
        logout,
        hasRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
