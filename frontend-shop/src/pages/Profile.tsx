import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../api/client';

const Profile: React.FC = () => {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'info' | 'password'>('info');

  // ━━ 地址编辑 ━━
  const [address, setAddress] = useState(user?.address || '');
  const [addrSaving, setAddrSaving] = useState(false);
  const [addrMsg, setAddrMsg] = useState('');

  // ━━ 密码修改 ━━
  const [oldPassword, setOldPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [pwdSaving, setPwdSaving] = useState(false);
  const [pwdMsg, setPwdMsg] = useState('');

  if (!isAuthenticated) {
    navigate('/login');
    return null;
  }

  const handleSaveAddress = async () => {
    setAddrMsg('');
    setAddrSaving(true);
    try {
      const res = await apiFetch<{ message?: string; detail?: string }>('/users/me/address', {
        method: 'PUT',
        body: JSON.stringify({ address: address.trim() }),
      });
      if (res.ok) {
        setAddrMsg('✅ 收货地址已更新');
      } else {
        const err = res.data as Record<string, string>;
        setAddrMsg(err.message || err.detail || '保存失败');
      }
    } catch {
      setAddrMsg('网络错误');
    } finally {
      setAddrSaving(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdMsg('');

    if (newPassword.length < 6) {
      setPwdMsg('新密码至少 6 位');
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwdMsg('两次输入的新密码不一致');
      return;
    }

    setPwdSaving(true);
    try {
      const res = await apiFetch<{ message?: string; detail?: string }>('/users/me/password', {
        method: 'PUT',
        body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
      });
      if (res.ok) {
        setPwdMsg('✅ 密码修改成功，请重新登录');
        setOldPassword('');
        setNewPassword('');
        setConfirmPassword('');
        setTimeout(() => {
          logout();
          navigate('/login');
        }, 1500);
      } else {
        const err = res.data as Record<string, string>;
        setPwdMsg(err.message || err.detail || '密码修改失败');
      }
    } catch {
      setPwdMsg('网络错误');
    } finally {
      setPwdSaving(false);
    }
  };

  return (
    <div className="profile-page">
      <h1 className="page-title">个人中心</h1>

      {/* ━━ 标签页切换 ━━ */}
      <div className="profile-tabs">
        <button
          className={`profile-tab ${activeTab === 'info' ? 'active' : ''}`}
          onClick={() => { setActiveTab('info'); setAddrMsg(''); }}
        >
          个人资料
        </button>
        <button
          className={`profile-tab ${activeTab === 'password' ? 'active' : ''}`}
          onClick={() => { setActiveTab('password'); setPwdMsg(''); }}
        >
          修改密码
        </button>
      </div>

      {/* ━━ 个人资料 Tab ━━ */}
      {activeTab === 'info' && (
        <div className="profile-section">
          <div className="profile-card">
            <div className="profile-avatar">
              {user?.username?.charAt(0)?.toUpperCase() || 'U'}
            </div>
            <div className="profile-info-grid">
              <div className="profile-info-item">
                <label>用户名</label>
                <span>{user?.username || '-'}</span>
              </div>
              <div className="profile-info-item">
                <label>邮箱</label>
                <span>{user?.email || '-'}</span>
              </div>
              <div className="profile-info-item">
                <label>角色</label>
                <span className={`badge ${user?.role === 'admin' ? 'badge-warning' : 'badge-info'}`}>
                  {user?.role === 'admin' ? '管理员' : '普通用户'}
                </span>
              </div>
            </div>
          </div>

          <div className="profile-card">
            <h3>收货地址</h3>
            {addrMsg && (
              <div className={`message ${addrMsg.includes('✅') ? 'message-success' : 'message-error'}`}>
                {addrMsg}
              </div>
            )}
            <textarea
              className="form-textarea"
              value={address}
              onChange={e => setAddress(e.target.value)}
              placeholder="请输入您的默认收货地址"
              rows={3}
            />
            <button
              className="btn btn-primary"
              onClick={handleSaveAddress}
              disabled={addrSaving}
              style={{ marginTop: 12 }}
            >
              {addrSaving ? '保存中...' : '保存地址'}
            </button>
          </div>
        </div>
      )}

      {/* ━━ 修改密码 Tab ━━ */}
      {activeTab === 'password' && (
        <div className="profile-section">
          <div className="profile-card">
            <h3>修改登录密码</h3>
            {pwdMsg && (
              <div className={`message ${pwdMsg.includes('✅') ? 'message-success' : 'message-error'}`}>
                {pwdMsg}
              </div>
            )}
            <form onSubmit={handleChangePassword}>
              <div className="form-group">
                <label className="form-label">旧密码</label>
                <input
                  type="password"
                  className="form-input"
                  value={oldPassword}
                  onChange={e => setOldPassword(e.target.value)}
                  placeholder="请输入旧密码"
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">新密码</label>
                <input
                  type="password"
                  className="form-input"
                  value={newPassword}
                  onChange={e => setNewPassword(e.target.value)}
                  placeholder="至少 6 位字符"
                  required
                  minLength={6}
                />
              </div>
              <div className="form-group">
                <label className="form-label">确认新密码</label>
                <input
                  type="password"
                  className="form-input"
                  value={confirmPassword}
                  onChange={e => setConfirmPassword(e.target.value)}
                  placeholder="再次输入新密码"
                  required
                />
              </div>
              <button type="submit" className="btn btn-primary" disabled={pwdSaving}>
                {pwdSaving ? '修改中...' : '修改密码'}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Profile;
