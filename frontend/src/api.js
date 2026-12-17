const API_URL = (import.meta.env.VITE_API_URL || "/api/v1").replace(/\/+$/, "");
const ACCESS_KEY = "fintrack_access_token";
const REFRESH_KEY = "fintrack_refresh_token";
export const UNAUTHORIZED_EVENT = "fintrack:unauthorized";
let sessionVersion = 0;
let pendingRefresh;

export const getAccessToken = () => sessionStorage.getItem(ACCESS_KEY);

function storeTokens(tokens) {
  sessionStorage.setItem(ACCESS_KEY, tokens.access_token);
  sessionStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

export function setTokens(tokens) {
  sessionVersion++;
  storeTokens(tokens);
}

function clearSession() {
  sessionVersion++;
  sessionStorage.removeItem(ACCESS_KEY);
  sessionStorage.removeItem(REFRESH_KEY);
  window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
}

async function refreshSession(version) {
  if (pendingRefresh?.version === version) return pendingRefresh.promise;
  const promise = (async () => {
    const token = sessionStorage.getItem(REFRESH_KEY);
    if (!token) return false;
    const tokens = await request("/auth/refresh", {
      method: "POST", body: JSON.stringify({ refresh_token: token }),
    }, false);
    if (sessionVersion !== version || sessionStorage.getItem(REFRESH_KEY) !== token) return false;
    storeTokens(tokens);
    return true;
  })().finally(() => {
    if (pendingRefresh?.promise === promise) pendingRefresh = undefined;
  });
  pendingRefresh = { version, promise };
  return promise;
}

async function request(path, options = {}, authenticated = true, retried = false) {
  const version = sessionVersion;
  const token = authenticated ? getAccessToken() : null;
  let response;
  try {
    response = await fetch(API_URL + path, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new Error("Не удалось подключиться к API. Проверьте, запущен ли бэкенд на порту 8000.");
  }

  if (authenticated && response.status === 401 && version === sessionVersion && token === getAccessToken()) {
    if (!retried) {
      try {
        if (await refreshSession(version)) return request(path, options, true, true);
      } catch (error) {
        if (error.status !== 401) throw error;
      }
    }
    if (version === sessionVersion && token === getAccessToken()) clearSession();
  } else if (authenticated && response.status === 401 && !retried && version === sessionVersion && getAccessToken()) {
    return request(path, options, true, true);
  }

  if (response.status === 204) return null;

  const text = await response.text();
  let data = null;
  if (text) {
    try { data = JSON.parse(text); }
    catch { data = { detail: text }; }
  }

  if (!response.ok) {
    let message = data && data.detail;
    if (Array.isArray(message)) message = message.map((item) => item.msg || String(item)).join("; ");
    if (message && typeof message === "object") message = message.message || JSON.stringify(message);
    throw Object.assign(new Error(message || "Ошибка API: " + response.status), { status: response.status });
  }
  return data;
}

function queryString(filters = {}) {
  const params = new URLSearchParams();
  for (const key of ["type", "category_id", "search", "limit", "offset"]) {
    if (filters[key] !== undefined && filters[key] !== null && String(filters[key]).trim() !== "") {
      params.set(key, String(filters[key]).trim());
    }
  }
  if (filters.date_from) params.set("date_from", new Date(filters.date_from + "T00:00:00").toISOString());
  if (filters.date_to) params.set("date_to", new Date(filters.date_to + "T23:59:59").toISOString());
  const result = params.toString();
  return result ? "?" + result : "";
}

export const api = {
  getCategories: () => request("/categories"),
  createCategory: (payload) => request("/categories", { method: "POST", body: JSON.stringify(payload) }),
  updateCategory: (id, payload) => request("/categories/" + encodeURIComponent(id), { method: "PUT", body: JSON.stringify(payload) }),
  deleteCategory: (id) => request("/categories/" + encodeURIComponent(id), { method: "DELETE" }),
  getTransactions: (filters) => request("/transactions" + queryString(filters)),
  createTransaction: (payload) => request("/transactions", { method: "POST", body: JSON.stringify(payload) }),
  updateTransaction: (id, payload) => request("/transactions/" + encodeURIComponent(id), { method: "PUT", body: JSON.stringify(payload) }),
  deleteTransaction: (id) => request("/transactions/" + encodeURIComponent(id), { method: "DELETE" }),
  getStatistics: () => request("/statistics/summary"),
};

export const authApi = {
  register: (payload) => request("/auth/register", { method: "POST", body: JSON.stringify(payload) }, false),
  login: (payload) => request("/auth/login", { method: "POST", body: JSON.stringify(payload) }, false),
  logout: clearSession,
};
