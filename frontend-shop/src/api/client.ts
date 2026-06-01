/**
 * 统一 API 客户端
 * 
 * - 自动注入 Bearer Token
 * - 401 时自动清除登录态并跳转 /login
 * - 统一错误处理
 */

const API_BASE = '/api/shop';

function getToken(): string | null {
  return localStorage.getItem('auth_token');
}

function clearAuth(): void {
  localStorage.removeItem('auth_token');
  // 触发全局登出事件（AuthContext 监听后清除内存状态）
  window.dispatchEvent(new CustomEvent('auth:logout'));
}

export interface ApiResponse<T = unknown> {
  ok: boolean;
  status: number;
  data: T;
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {},
): Promise<ApiResponse<T>> {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
  const token = getToken();

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(url, { ...options, headers });

  // 401 → 清除认证并跳转登录
  if (res.status === 401) {
    clearAuth();
    // 如果不在登录页才跳转
    if (window.location.pathname !== '/login') {
      window.location.href = '/login';
    }
    return { ok: false, status: 401, data: { detail: '登录已过期，请重新登录' } as T };
  }

  let data: T;
  try {
    data = await res.json();
  } catch {
    data = {} as T;
  }

  return { ok: res.ok, status: res.status, data };
}

export default apiFetch;
