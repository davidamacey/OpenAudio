import {
  login as apiLogin,
  logout as apiLogout,
  refreshTokens as apiRefresh,
  getMe,
  getAuthStatus,
  type UserResponse,
  type TokenResponse,
} from "$lib/api/auth";
import { setAuthDisabled } from "$lib/api/client";

const TOKEN_KEY = "auth_token";
const REFRESH_KEY = "auth_refresh_token";
const USER_KEY = "auth_user";

function decodeTokenPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const payload = atob(parts[1].replace(/-/g, "+").replace(/_/g, "/"));
    return JSON.parse(payload);
  } catch {
    return null;
  }
}

function isTokenExpired(token: string): boolean {
  const payload = decodeTokenPayload(token);
  if (!payload || typeof payload.exp !== "number") return true;
  return Date.now() >= payload.exp * 1000;
}

function createAuthStore() {
  let user = $state<UserResponse | null>(null);
  let loading = $state(false);
  let error = $state<string | null>(null);
  let ready = $state(false);
  let authDisabled = $state(false);

  function loadFromStorage(): {
    token: string | null;
    refreshToken: string | null;
    user: UserResponse | null;
  } {
    if (typeof localStorage === "undefined")
      return { token: null, refreshToken: null, user: null };
    const token = localStorage.getItem(TOKEN_KEY);
    const refreshToken = localStorage.getItem(REFRESH_KEY);
    let storedUser: UserResponse | null = null;
    try {
      const raw = localStorage.getItem(USER_KEY);
      if (raw) storedUser = JSON.parse(raw);
    } catch {
      /* ignore */
    }
    return { token, refreshToken, user: storedUser };
  }

  function storeTokens(tokens: TokenResponse, userData: UserResponse) {
    localStorage.setItem(TOKEN_KEY, tokens.access_token);
    if (tokens.refresh_token) {
      localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
    }
    localStorage.setItem(USER_KEY, JSON.stringify(userData));
  }

  function clearStorage() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function init() {
    if (ready || loading) return;
    loading = true;

    try {
      // Check if auth is enabled on the backend
      try {
        const status = await getAuthStatus();
        if (!status.enabled) {
          authDisabled = true;
          setAuthDisabled(true);
          return;
        }
      } catch {
        // If the auth status check fails for any reason, skip auth guards.
        // When auth is truly enabled and the backend is up, this call succeeds.
        // If it fails, either auth isn't configured or the backend is down —
        // in both cases redirecting to /login would be a dead end.
        authDisabled = true;
        setAuthDisabled(true);
        return;
      }

      const stored = loadFromStorage();
      if (!stored.token) {
        return;
      }

      // If access token not expired, try to get user
      if (!isTokenExpired(stored.token)) {
        try {
          user = await getMe();
          localStorage.setItem(USER_KEY, JSON.stringify(user));
          return;
        } catch {
          // Token might be revoked, try refresh
        }
      }

      // Try refresh
      if (stored.refreshToken && !isTokenExpired(stored.refreshToken)) {
        try {
          const tokens = await apiRefresh(stored.refreshToken);
          user = await getMe();
          storeTokens(tokens, user);
          return;
        } catch {
          // Refresh failed
        }
      }

      // All attempts failed
      clearStorage();
      user = null;
    } catch {
      clearStorage();
      user = null;
    } finally {
      ready = true;
      loading = false;
    }
  }

  async function login(email: string, password: string) {
    loading = true;
    error = null;
    try {
      const tokens = await apiLogin(email, password);
      user = await getMe();
      storeTokens(tokens, user);
    } catch (e: unknown) {
      if (e && typeof e === "object" && "status" in e) {
        const apiErr = e as { status: number; message: string };
        if (apiErr.status === 423) {
          error = apiErr.message || "Account temporarily locked";
        } else if (apiErr.status === 401) {
          error = "Invalid email or password";
        } else {
          error = apiErr.message || "Login failed";
        }
      } else if (e instanceof Error) {
        error = e.message;
      } else {
        error = "Login failed";
      }
      throw e;
    } finally {
      loading = false;
    }
  }

  async function logout() {
    await apiLogout();
    clearStorage();
    user = null;
    error = null;
  }

  function clearError() {
    error = null;
  }

  return {
    get user() {
      return user;
    },
    get isAuthenticated() {
      return authDisabled || user !== null;
    },
    get isAdmin() {
      return user?.role === "admin";
    },
    get loading() {
      return loading;
    },
    get error() {
      return error;
    },
    get ready() {
      return ready;
    },
    get authDisabled() {
      return authDisabled;
    },
    init,
    login,
    logout,
    clearError,
  };
}

export const authStore = createAuthStore();
