import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { adminLogin } from '../api/admin';

type LoginMode = 'user' | 'admin';

const Login: React.FC = () => {
  const { isAuthenticated, user, login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<LoginMode>(() => {
    // 如果从首页 "管理" 入口进入，自动切到管理员模式
    if (sessionStorage.getItem('login_mode') === 'admin') {
      sessionStorage.removeItem('login_mode');
      return 'admin';
    }
    return 'user';
  });
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState(mode === 'admin' ? 'admin@example.com' : '');
  const [password, setPassword] = useState('');
  const [nickname, setNickname] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // ✅ 用 useEffect 替代渲染期早退：等 React state batch 完成后再跳转
  //    避免 handleSubmit navigate 与 AdminGuard localStorage 读之间的时序竞争
  useEffect(() => {
    if (isAuthenticated && user) {
      const target = user.role === 'admin' ? '/admin' : '/';
      navigate(target, { replace: true });
    }
    // 只在 isAuthenticated 从 false → true 时触发（已登录用户访问 /login 时自动跳转）
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated, user?.id]);

  // 切换登录模式时重置表单
  const switchMode = (newMode: LoginMode) => {
    setMode(newMode);
    setIsRegister(false);
    setError('');
    if (newMode === 'admin') {
      setEmail('admin@example.com');
      setPassword('');
      setNickname('');
    } else {
      setEmail('');
      setPassword('');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password.trim()) {
      setError('请填写邮箱和密码');
      return;
    }
    if (password.trim().length < 6) {
      setError('密码长度不能少于 6 位');
      return;
    }
    setLoading(true);
    setError('');
    try {
      if (mode === 'admin') {
        // ━━ 管理员登录 ━━
        const res = await adminLogin(email.trim(), password.trim());
        if (res.ok) {
          navigate('/admin');
        } else {
          const detail = (res.data as any)?.detail || '登录失败，请检查账号权限';
          setError(detail);
        }
      } else {
        // ━━ 用户登录/注册 ━━
        let loggedUser;
        if (isRegister) {
          loggedUser = await register(email.trim(), password.trim(), nickname.trim() || undefined);
        } else {
          loggedUser = await login(email.trim(), password.trim());
        }
        // 管理员通过 C 端登录 → 跳管理后台
        navigate(loggedUser.role === 'admin' ? '/admin' : '/');
      }
    } catch (err: any) {
      setError(err.message || '操作失败');
    } finally {
      setLoading(false);
    }
  };

  const isAdminMode = mode === 'admin';

  return (
    <div className={`login-page${isAdminMode ? ' login-page-admin' : ''}`} style={{ maxWidth: 420, margin: '20px auto' }}>
      {/* 登录模式切换 */}
      <div className="login-mode-tabs">
        <button
          className={`login-mode-tab${!isAdminMode ? ' active' : ''}`}
          onClick={() => switchMode('user')}
        >
          👤 用户登录
        </button>
        <button
          className={`login-mode-tab${isAdminMode ? ' active' : ''}`}
          onClick={() => switchMode('admin')}
        >
          🛡️ 管理员登录
        </button>
      </div>

      <div className="login-hero">
        <span className="login-hero-icon">
          {isAdminMode ? '🛡️' : isRegister ? '🎉' : '👋'}
        </span>
        <h1 className="login-hero-title">
          {isAdminMode ? '管理后台' : isRegister ? '创建账号' : '欢迎回来'}
        </h1>
        <p className="login-hero-subtitle">
          {isAdminMode
            ? '智能商城 · 管理员专属入口'
            : isRegister
            ? '注册智能商城，开启购物之旅'
            : '登录您的智能商城账户'}
        </p>
      </div>

      {error && <div className="message message-error">{error}</div>}

      <form onSubmit={handleSubmit}>
        {!isAdminMode && isRegister && (
          <div className="form-group">
            <label className="form-label">昵称</label>
            <input
              className="form-input"
              type="text"
              placeholder="给自己取个名字（可选）"
              value={nickname}
              onChange={e => setNickname(e.target.value)}
              autoComplete="nickname"
            />
          </div>
        )}
        <div className="form-group">
          <label className="form-label">邮箱</label>
          <input
            className="form-input"
            type="email"
            placeholder={isAdminMode ? '管理员邮箱' : '请输入邮箱地址'}
            value={email}
            onChange={e => setEmail(e.target.value)}
            autoComplete="email"
            autoFocus
          />
        </div>
        <div className="form-group">
          <label className="form-label">密码</label>
          <input
            className="form-input"
            type="password"
            placeholder={isAdminMode ? '输入管理员密码' : isRegister ? '至少 6 位密码' : '请输入密码'}
            value={password}
            onChange={e => setPassword(e.target.value)}
            autoComplete={isRegister && !isAdminMode ? 'new-password' : 'current-password'}
          />
        </div>
        <button
          type="submit"
          className={`btn btn-lg${isAdminMode ? ' btn-admin' : ' btn-primary'}`}
          style={{ width: '100%', marginTop: 8 }}
          disabled={loading}
        >
          {loading
            ? '处理中...'
            : isAdminMode
            ? '管理员登录'
            : isRegister
            ? '创建账号'
            : '登录'}
        </button>
      </form>

      {/* 用户模式：注册/登录切换 */}
      {!isAdminMode && (
        <div className="login-switch">
          {isRegister ? '已有账号？' : '还没有账号？'}
          <a
            onClick={e => { e.preventDefault(); setIsRegister(!isRegister); setError(''); }}
          >
            {isRegister ? '立即登录' : '免费注册'}
          </a>
        </div>
      )}

      {/* 管理员模式：提示信息 */}
      {isAdminMode && (
        <div className="login-admin-notice">
          <div className="login-admin-notice-icon">🔐</div>
          <p>仅具有管理员权限的账号可登录后台。</p>
          <p className="login-admin-notice-hint">
            如无管理员账号，请切换到「用户登录」使用普通账号。
          </p>
        </div>
      )}

      {/* 互跳入口 */}
      <div className="login-cross-entry">
        {isAdminMode ? (
          <a onClick={e => { e.preventDefault(); switchMode('user'); }}>
            ← 返回用户登录
          </a>
        ) : (
          <a onClick={e => { e.preventDefault(); switchMode('admin'); }}>
            管理员入口 →
          </a>
        )}
      </div>
    </div>
  );
};

export default Login;
