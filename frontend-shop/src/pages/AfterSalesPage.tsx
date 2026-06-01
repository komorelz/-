import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../api/client';
import type { AfterSale } from '../types';

const TYPE_LABELS: Record<string, string> = {
  refund: '仅退款',
  return: '退货退款',
};

const STATUS_LABELS: Record<string, string> = {
  pending: '待审核',
  approved: '已通过',
  rejected: '已拒绝',
  completed: '已完成',
};

const AfterSalesPage: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [afterSales, setAfterSales] = useState<AfterSale[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchAfterSales = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch<{ data: AfterSale[] }>('/after-sales');
      if (res.ok) {
        setAfterSales(res.data.data || []);
      } else {
        setError((res.data as Record<string, string>)?.detail || '获取售后记录失败');
      }
    } catch {
      setError('网络错误');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isAuthenticated) { navigate('/login'); return; }
    fetchAfterSales();
  }, [isAuthenticated, navigate]);

  if (!isAuthenticated) return null;

  return (
    <div className="after-sales-page">
      <h1 className="page-title">售后记录</h1>

      {error && <div className="message message-error">{error}</div>}

      {loading ? (
        <div className="loading-state">
          <div className="orders-empty-icon" style={{ fontSize: 36, marginBottom: 8 }}>⏳</div>
          <div className="orders-empty-text">正在加载售后记录...</div>
        </div>
      ) : afterSales.length === 0 ? (
        <div className="orders-empty">
          <div className="orders-empty-icon">🛡️</div>
          <p className="orders-empty-text">暂无售后记录</p>
          <p style={{ color: '#999', fontSize: 13, marginBottom: 16 }}>
            如果您对订单有疑问，可以进入订单详情页申请售后
          </p>
          <Link to="/orders" className="btn btn-primary">查看我的订单</Link>
        </div>
      ) : (
        <div className="data-table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>订单编号</th>
                <th>售后类型</th>
                <th>原因</th>
                <th>退款金额</th>
                <th>状态</th>
                <th>申请时间</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {afterSales.map(as => (
                <tr key={as.id}>
                  <td className="cell-mono">{as.id}</td>
                  <td>
                    <Link to={`/orders/${as.order_id}`} className="link">
                      #{as.order_id}
                    </Link>
                  </td>
                  <td>
                    <span className={`badge badge-${as.type === 'refund' ? 'warning' : 'info'}`}>
                      {TYPE_LABELS[as.type] || as.type}
                    </span>
                  </td>
                  <td>{as.reason || '-'}</td>
                  <td>¥{Number(as.refund_amount || 0).toFixed(2)}</td>
                  <td>
                    <span className={`badge badge-${as.status === 'approved' ? 'success' : as.status === 'rejected' ? 'danger' : as.status === 'completed' ? 'info' : 'warning'}`}>
                      {STATUS_LABELS[as.status] || as.status}
                    </span>
                  </td>
                  <td>{new Date(as.created_at).toLocaleString('zh-CN')}</td>
                  <td>
                    <Link to={`/orders/${as.order_id}`} className="link">查看订单</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default AfterSalesPage;
