/**
 * 管理后台 API 客户端
 * base: /api/shop/admin
 * 自动注入 Bearer Token，统一错误处理
 */

const ADMIN_BASE = '/api/shop/admin';

function getToken(): string | null {
  return localStorage.getItem('admin_token');
}

function setToken(token: string): void {
  localStorage.setItem('admin_token', token);
}

function clearToken(): void {
  localStorage.removeItem('admin_token');
}

export function getAdminToken(): string | null {
  return getToken();
}

interface AdminApiResponse<T = unknown> {
  ok: boolean;
  status: number;
  data: T;
}

async function adminFetch<T = unknown>(
  path: string,
  options: RequestInit = {},
): Promise<AdminApiResponse<T>> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${ADMIN_BASE}${path}`, { ...options, headers });

  if (res.status === 401) {
    clearToken();
    if (window.location.pathname !== '/admin/login') {
      window.location.href = '/admin/login';
    }
    return { ok: false, status: 401, data: { detail: '登录已过期' } as T };
  }

  let data: T;
  try { data = await res.json(); } catch { data = {} as T; }
  return { ok: res.ok, status: res.status, data };
}

// ━━━ 认证 ━━━

export async function adminLogin(email: string, password: string): Promise<AdminApiResponse> {
  const res = await adminFetch('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  if (res.ok && (res.data as any).access_token) {
    setToken((res.data as any).access_token);
  }
  return res;
}

export function adminLogout(): void {
  clearToken();
}

// ━━━ 仪表盘 ━━━

export function fetchDashboard() {
  return adminFetch<{ data: import('../types/admin').DashboardStats }>('/dashboard');
}

// ━━━ 分类 ━━━

export function fetchCategories() {
  return adminFetch<{ data: import('../types/admin').AdminCategory[] }>('/categories');
}

export function createCategory(name: string, parentId?: number | null) {
  return adminFetch('/categories', {
    method: 'POST',
    body: JSON.stringify({ name, parent_id: parentId ?? null }),
  });
}

export function updateCategory(id: number, name?: string, parentId?: number | null) {
  return adminFetch(`/categories/${id}`, {
    method: 'PUT',
    body: JSON.stringify({ name, parent_id: parentId }),
  });
}

export function deleteCategory(id: number) {
  return adminFetch(`/categories/${id}`, { method: 'DELETE' });
}

// ━━━ 商品 ━━━

export function fetchAllProducts(page = 1, pageSize = 50) {
  return fetch(`/api/shop/products?page=${page}&page_size=${pageSize}`, {
    headers: getToken() ? { Authorization: `Bearer ${getToken()}` } : {},
  }).then(async res => {
    const data = await res.json();
    return { ok: res.ok, status: res.status, data };
  });
}

export function createProduct(form: import('../types/admin').ProductForm) {
  return adminFetch('/products', {
    method: 'POST',
    body: JSON.stringify(form),
  });
}

export function updateProduct(id: number, form: Partial<import('../types/admin').ProductForm>) {
  return adminFetch(`/products/${id}`, {
    method: 'PUT',
    body: JSON.stringify(form),
  });
}

export function toggleProductStatus(id: number, status: 'active' | 'inactive') {
  return adminFetch(`/products/${id}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  });
}

// ━━━ 订单 ━━━

export function fetchAllOrders(page = 1, pageSize = 20, status?: string) {
  let url = `/orders?page=${page}&page_size=${pageSize}`;
  if (status) url += `&status=${status}`;
  return adminFetch<{
    data: import('../types/admin').AdminOrder[];
    page: number;
    size: number;
    total: number;
  }>(url);
}

// ━━━ 售后 ━━━

export function fetchAfterSales(page = 1, pageSize = 20, status?: string) {
  let url = `/after-sales?page=${page}&page_size=${pageSize}`;
  if (status) url += `&status=${status}`;
  return adminFetch<{
    data: import('../types/admin').AdminAfterSale[];
    page: number;
    size: number;
    total: number;
  }>(url);
}

export function auditAfterSale(
  id: number,
  action: 'approve' | 'reject' | 'complete'
) {
  return adminFetch(`/after-sales/${id}`, {
    method: 'PUT',
    body: JSON.stringify({ action }),
  });
}
