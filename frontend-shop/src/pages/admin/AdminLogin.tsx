import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { adminLogin } from '../../api/admin';

const AdminLogin: React.FC = () => {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    document.body.classList.add('admin-page');
    return () => document.body.classList.remove('admin-page');
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await adminLogin(email, password);
      if (res.ok) {
        navigate('/admin');
      } else {
        const detail = (res.data as any)?.detail || '登录失败';
        setError(detail);
      }
    } catch {
      setError('网络错误，请稍后重试');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="admin-login-page">
      <div className="admin-login-card">
        <div className="admin-login-header">
          <div className="admin-login-icon">🛡️</div>
          <h1 className="admin-login-title">管理后台</h1>
          <p className="admin-login-subtitle">智能商城 · 管理员登录</p>
        </div>
        <form onSubmit={handleSubmit} className="admin-login-form">
          {error && <div className="message message-error">{error}</div>}
          <div className="form-group">
            <label className="form-label">邮箱</label>
            <input
              type="email"
              className="form-input"
              value={email}
              onChange={e => setEmail(e.target.value)}
              placeholder="admin@example.com"
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label">密码</label>
            <input
              type="password"
              className="form-input"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="输入管理员密码"
              required
            />
          </div>
          <button type="submit" className="btn btn-primary btn-lg admin-login-btn" disabled={loading}>
            {loading ? '登录中...' : '管理员登录'}
          </button>
        </form>
      </div>
    </div>
  );
};

export default AdminLogin;
