import React, { createContext, useContext, useState, useCallback, useEffect, useRef } from 'react';
import type { User } from '../types';
import { apiFetch } from '../api/client';

interface AuthState {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string, nickname?: string) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

const API_BASE = '/api/shop';

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(
    () => localStorage.getItem('auth_token')
  );

  const isAuthenticated = !!token;

  // 用 ref 跟踪当前有效的 token 版本，防止旧 fetch 响应覆盖新 token
  const activeTokenRef = useRef(token);

  // 恢复登录态
  useEffect(() => {
    activeTokenRef.current = token;
    if (!token) {
      setUser(null);
      return;
    }

    const currentToken = token;
    fetch(`${API_BASE}/users/me`, {
      headers: { Authorization: `Bearer ${currentToken}` },
    })
      .then(res => {
        if (res.status === 401) {
          // Token 过期 — 仅当 token 未变时才清除
          if (activeTokenRef.current === currentToken) {
            setToken(null);
            setUser(null);
            localStorage.removeItem('auth_token');
          }
          return null;
        }
        return res.ok ? res.json() : null;
      })
      .then(data => {
        if (activeTokenRef.current !== currentToken) return; // token 已刷新，忽略旧结果
        if (data?.id) setUser(data);
        else if (data !== undefined) {
          setToken(null);
          localStorage.removeItem('auth_token');
        }
      })
      .catch(() => {
        if (activeTokenRef.current === currentToken) {
          setToken(null);
          localStorage.removeItem('auth_token');
        }
      });
  }, [token]);

  // 监听来自 api client 的全局登出事件
  useEffect(() => {
    const handleLogout = () => {
      setToken(null);
      setUser(null);
    };
    window.addEventListener('auth:logout', handleLogout);
    return () => window.removeEventListener('auth:logout', handleLogout);
  }, []);

  const loginFn = useCallback(async (email: string, password: string) => {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '登录失败');
    const loggedUser: User = data.user;
    setToken(data.access_token);
    setUser(loggedUser);
    localStorage.setItem('auth_token', data.access_token);
    // 若是管理员，同步 admin_token 到 localStorage（使 AdminGuard 可以直接通过）
    if (loggedUser.role === 'admin') {
      localStorage.setItem('admin_token', data.access_token);
    }
    return loggedUser;
  }, []);

  const registerFn = useCallback(async (email: string, password: string, nickname?: string) => {
    const regRes = await fetch(`${API_BASE}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, nickname }),
    });
    const regData = await regRes.json();
    if (!regRes.ok) throw new Error(regData.detail || '注册失败');
    // 注册成功后自动登录获取 token
    const loginRes = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const loginData = await loginRes.json();
    if (!loginRes.ok) throw new Error('自动登录失败，请手动登录');
    const loggedUser: User = loginData.user;
    setToken(loginData.access_token);
    setUser(loggedUser);
    localStorage.setItem('auth_token', loginData.access_token);
    if (loggedUser.role === 'admin') {
      localStorage.setItem('admin_token', loginData.access_token);
    }
    return loggedUser;
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    localStorage.removeItem('auth_token');
    localStorage.removeItem('admin_token');
  }, []);

  return (
    <AuthContext.Provider value={{ user, token, isAuthenticated, login: loginFn, register: registerFn, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthState => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
};
