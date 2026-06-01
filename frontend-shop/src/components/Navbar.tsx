import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const Navbar: React.FC = () => {
  const { isAuthenticated, user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const handleLogout = (e: React.MouseEvent) => {
    e.preventDefault();
    if (!window.confirm('确定要退出登录吗？')) return;
    // 直接清 localStorage，整页刷新，彻底绕过 React Router 守卫竞争
    localStorage.removeItem('auth_token');
    localStorage.removeItem('admin_token');
    window.location.href = '/';
  };

  return (
    <nav className={`navbar${isAdmin ? ' navbar-admin' : ''}`}>
      <div className="navbar-inner">
        <Link to="/" className="navbar-brand">
          🛒 智能商城
          {isAdmin && <span className="navbar-admin-badge">管理</span>}
        </Link>
        <div className="navbar-links">
          <Link to="/">商品</Link>
          {isAuthenticated ? (
            <>
              {isAdmin && (
                <Link to="/admin" className="navbar-admin-btn">
                  ⚙️ 管理后台
                </Link>
              )}
              {!isAdmin && (
                <>
                  <Link to="/cart">🛒 购物车</Link>
                  <Link to="/orders">📋 我的订单</Link>
                  <Link to="/after-sales">🛡️ 售后记录</Link>
                </>
              )}
              <Link to="/profile" className="navbar-user-link">
                👤 {user?.username || user?.email}
              </Link>
              <a href="#" onClick={handleLogout} className="navbar-logout-link">
                退出
              </a>
            </>
          ) : (
            <>
              <Link to="/login">登录</Link>
              <Link to="/login" className="navbar-admin-entry" onClick={() => {
                sessionStorage.setItem('login_mode', 'admin');
              }}>
                管理
              </Link>
            </>
          )}
        </div>
      </div>
    </nav>
  );
};

export default Navbar;
