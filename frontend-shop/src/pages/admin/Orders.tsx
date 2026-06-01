import React, { useEffect, useState, useCallback } from 'react';
import { fetchAllOrders } from '../../api/admin';
import type { AdminOrder } from '../../types/admin';

const statusTabs = [
  { key: '', label: '全部' },
  { key: 'pending', label: '待支付' },
  { key: 'paid', label: '已支付' },
  { key: 'shipped', label: '已发货' },
  { key: 'completed', label: '已完成' },
  { key: 'cancelled', label: '已取消' },
];

const statusLabels: Record<string, string> = {
  pending: '待支付',
  paid: '已支付',
  shipped: '已发货',
  completed: '已完成',
  cancelled: '已取消',
};

const statusColors: Record<string, string> = {
  pending: 'admin-badge-warning',
  paid: 'admin-badge-info',
  shipped: 'admin-badge-primary',
  completed: 'admin-badge-success',
  cancelled: 'admin-badge-muted',
};

const Orders: React.FC = () => {
  const [orders, setOrders] = useState<AdminOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeStatus, setActiveStatus] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 20;

  const load = useCallback(() => {
    setLoading(true);
    const status = activeStatus || undefined;
    fetchAllOrders(page, pageSize, status)
      .then(res => {
        if (res.ok) {
          setOrders(res.data.data);
          setTotal(res.data.total);
        }
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [page, activeStatus]);

  useEffect(() => { load(); }, [load]);

  const totalPages = Math.ceil(total / pageSize);
  const formatPrice = (n: number) => '¥' + n.toFixed(2);

  return (
    <div>
      <h1 className="page-title">订单管理</h1>

      {/* 状态筛选 Tabs */}
      <div className="admin-tabs">
        {statusTabs.map(tab => (
          <button
            key={tab.key}
            className={`admin-tab${activeStatus === tab.key ? ' active' : ''}`}
            onClick={() => { setActiveStatus(tab.key); setPage(1); }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead>
            <tr>
              <th>订单号</th>
              <th>用户</th>
              <th>金额</th>
              <th>状态</th>
              <th>商品数</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              Array.from({ length: 6 }).map((_, i) => (
                <tr key={i}>
                  {Array.from({ length: 6 }).map((_, j) => (
                    <td key={j}><div className="skeleton-line admin-sk-cell" /></td>
                  ))}
                </tr>
              ))
            ) : orders.length === 0 ? (
              <tr>
                <td colSpan={6}><div className="admin-empty">暂无订单</div></td>
              </tr>
            ) : (
              orders.map(order => (
                <tr key={order.id}>
                  <td className="admin-td-mono" title={order.order_no}>
                    {order.order_no.slice(-12)}
                  </td>
                  <td>
                    <div className="admin-td-user">
                      <span className="admin-td-username">{order.user.username}</span>
                      <span className="admin-td-email">{order.user.email}</span>
                    </div>
                  </td>
                  <td className="admin-td-price">{formatPrice(order.total_amount)}</td>
                  <td>
                    <span className={`admin-badge ${statusColors[order.status] || 'admin-badge-muted'}`}>
                      {statusLabels[order.status] || order.status}
                    </span>
                  </td>
                  <td>{order.items?.length || 0} 件</td>
                  <td className="admin-td-time">{new Date(order.created_at).toLocaleDateString('zh-CN')}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* 分页 */}
      {totalPages > 1 && (
        <div className="admin-pagination">
          <button
            className="btn btn-sm btn-outline"
            disabled={page <= 1}
            onClick={() => setPage(p => Math.max(1, p - 1))}
          >
            上一页
          </button>
          <span className="admin-pagination-info">
            第 {page} / {totalPages} 页，共 {total} 条
          </span>
          <button
            className="btn btn-sm btn-outline"
            disabled={page >= totalPages}
            onClick={() => setPage(p => p + 1)}
          >
            下一页
          </button>
        </div>
      )}
    </div>
  );
};

export default Orders;
