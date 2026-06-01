import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchDashboard } from '../../api/admin';
import type { DashboardStats } from '../../types/admin';

const Dashboard: React.FC = () => {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchDashboard()
      .then(res => {
        if (res.ok) setStats(res.data.data);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const formatCurrency = (n: number) =>
    '¥' + n.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  const cards = [
    {
      label: '商品总数',
      value: stats?.product_count ?? '—',
      icon: '📦',
      color: '#059669',
      bg: '#ECFDF5',
      to: '/admin/products',
    },
    {
      label: '订单总数',
      value: stats?.order_count ?? '—',
      icon: '📋',
      color: '#0EA5E9',
      bg: '#F0F9FF',
      to: '/admin/orders',
    },
    {
      label: '待审核售后',
      value: stats?.pending_after_sales ?? '—',
      icon: '🔧',
      color: stats?.pending_after_sales ? '#F97316' : '#6B7280',
      bg: stats?.pending_after_sales ? '#FFF7ED' : '#F9FAFB',
      to: '/admin/after-sales',
    },
    {
      label: '今日收入',
      value: stats?.today_revenue !== undefined ? formatCurrency(stats.today_revenue) : '—',
      icon: '💰',
      color: '#7C3AED',
      bg: '#F5F3FF',
      to: '/admin/orders',
    },
  ];

  return (
    <div>
      <h1 className="page-title">仪表盘</h1>
      <p className="page-subtitle">商城运营数据概览</p>
      <div className="admin-stats-grid">
        {cards.map((card, i) => (
          <Link
            key={i}
            to={card.to}
            className="admin-stat-card"
            style={{ borderTopColor: card.color }}
          >
            {loading ? (
              <div className="admin-stat-card-skeleton">
                <div className="skeleton-line admin-stat-sk-title" />
                <div className="skeleton-line admin-stat-sk-value" />
              </div>
            ) : (
              <>
                <div className="admin-stat-card-header">
                  <span className="admin-stat-card-label">{card.label}</span>
                  <span className="admin-stat-card-icon" style={{ background: card.bg }}>
                    {card.icon}
                  </span>
                </div>
                <div className="admin-stat-card-value" style={{ color: card.color }}>
                  {card.value}
                </div>
              </>
            )}
          </Link>
        ))}
      </div>

      {/* 快速入口 */}
      <div className="admin-quick-actions" style={{ marginTop: 32 }}>
        <h2 className="admin-section-title">快速操作</h2>
        <div className="admin-quick-grid">
          <Link to="/admin/products" className="admin-quick-card">
            <span className="admin-quick-icon">➕</span>
            <span className="admin-quick-label">发布新商品</span>
          </Link>
          <Link to="/admin/categories" className="admin-quick-card">
            <span className="admin-quick-icon">📁</span>
            <span className="admin-quick-label">管理分类</span>
          </Link>
          <Link to="/admin/after-sales" className="admin-quick-card">
            <span className="admin-quick-icon">🔍</span>
            <span className="admin-quick-label">审核售后</span>
          </Link>
          <Link to="/admin/orders" className="admin-quick-card">
            <span className="admin-quick-icon">📊</span>
            <span className="admin-quick-label">查看订单</span>
          </Link>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
