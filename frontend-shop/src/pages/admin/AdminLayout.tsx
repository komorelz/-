import React, { useState, useEffect } from 'react';
import { Outlet, NavLink } from 'react-router-dom';
import { adminLogout } from '../../api/admin';

const sidebarLinks = [
  { to: '/admin', label: '仪表盘', icon: '📊', end: true },
  { to: '/admin/categories', label: '分类管理', icon: '📁' },
  { to: '/admin/products', label: '商品管理', icon: '🛒' },
  { to: '/admin/orders', label: '订单管理', icon: '📋' },
  { to: '/admin/after-sales', label: '售后审核', icon: '🔧' },
];

const AdminLayout: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    document.body.classList.add('admin-page');
    return () => document.body.classList.remove('admin-page');
  }, []);

  const handleLogout = () => {
    if (!window.confirm('确定退出管理后台？')) return;
    // 直接清 token，整页刷新，彻底绕过 AdminGuard 竞争
    adminLogout();                        // 清 admin_token
    localStorage.removeItem('auth_token'); // 同步清 C 端 token
    window.location.replace('/');
  };

  return (
    <div className={`admin-layout${collapsed ? ' admin-sidebar-collapsed' : ''}`}>
      {/* 侧边栏 */}
      <aside className="admin-sidebar">
        <div className="admin-sidebar-brand">
          <span className="admin-sidebar-logo">🛡️</span>
          {!collapsed && <span className="admin-sidebar-title">管理后台</span>}
        </div>
        <nav className="admin-sidebar-nav">
          {sidebarLinks.map(link => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) =>
                `admin-sidebar-link${isActive ? ' active' : ''}`
              }
              title={link.label}
            >
              <span className="admin-sidebar-link-icon">{link.icon}</span>
              {!collapsed && <span className="admin-sidebar-link-label">{link.label}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="admin-sidebar-footer">
          <button
            className="admin-sidebar-collapse-btn"
            onClick={() => setCollapsed(!collapsed)}
            title={collapsed ? '展开菜单' : '折叠菜单'}
          >
            {collapsed ? '▶' : '◀'}
          </button>
          {!collapsed && (
            <button className="admin-sidebar-logout" onClick={handleLogout}>
              退出登录
            </button>
          )}
        </div>
      </aside>

      {/* 主内容区 */}
      <div className="admin-main">
        <header className="admin-topbar">
          <div className="admin-topbar-left">
            <button
              className="admin-topbar-toggle"
              onClick={() => setCollapsed(!collapsed)}
            >
              ☰
            </button>
            <span className="admin-topbar-breadcrumb">管理后台</span>
          </div>
          <div className="admin-topbar-right">
            <a
              href="#"
              className="admin-topbar-link"
              title="在新标签页打开商城首页"
              onClick={e => {
                e.preventDefault();
                // 把 admin_token 同步到 auth_token，使新标签页能保持登录
                const tok = localStorage.getItem('admin_token');
                if (tok) localStorage.setItem('auth_token', tok);
                window.open('/', '_blank');
              }}
            >
              前往商城 ↗
            </a>
            <button className="admin-topbar-logout" onClick={handleLogout}>
              退出
            </button>
          </div>
        </header>
        <div className="admin-content">
          <Outlet />
        </div>
      </div>
    </div>
  );
};

export default AdminLayout;
