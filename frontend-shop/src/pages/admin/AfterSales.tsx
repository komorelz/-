import React, { useEffect, useState, useCallback } from 'react';
import { fetchAfterSales, auditAfterSale } from '../../api/admin';
import type { AdminAfterSale } from '../../types/admin';

const statusTabs = [
  { key: '', label: '全部' },
  { key: 'pending', label: '待审核' },
  { key: 'approved', label: '已通过' },
  { key: 'rejected', label: '已拒绝' },
  { key: 'completed', label: '已完成' },
];

const statusLabels: Record<string, string> = {
  pending: '待审核',
  approved: '已通过',
  rejected: '已拒绝',
  completed: '已完成',
};

const statusColors: Record<string, string> = {
  pending: 'admin-badge-warning',
  approved: 'admin-badge-info',
  rejected: 'admin-badge-danger',
  completed: 'admin-badge-success',
};

const AfterSales: React.FC = () => {
  const [items, setItems] = useState<AdminAfterSale[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeStatus, setActiveStatus] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [msg, setMsg] = useState<{ type: string; text: string } | null>(null);
  const pageSize = 20;

  const load = useCallback(() => {
    setLoading(true);
    const status = activeStatus || undefined;
    fetchAfterSales(page, pageSize, status)
      .then(res => {
        if (res.ok) {
          setItems(res.data.data);
          setTotal(res.data.total);
        }
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [page, activeStatus]);

  useEffect(() => { load(); }, [load]);

  const handleAudit = async (id: number, action: 'approve' | 'reject' | 'complete') => {
    const labels: Record<string, string> = { approve: '通过', reject: '拒绝', complete: '完成' };
    if (!window.confirm(`确定${labels[action]}此售后申请？`)) return;
    const res = await auditAfterSale(id, action);
    if (res.ok) {
      setMsg({ type: 'success', text: `售后已${labels[action]}` });
      load();
    } else {
      setMsg({ type: 'error', text: (res.data as any)?.detail || '操作失败' });
    }
  };

  const totalPages = Math.ceil(total / pageSize);
  const formatPrice = (n: number) => '¥' + n.toFixed(2);

  return (
    <div>
      <h1 className="page-title">售后审核</h1>

      {msg && (
        <div className={`message message-${msg.type}`}>
          {msg.text}
          <button className="admin-msg-close" onClick={() => setMsg(null)}>✕</button>
        </div>
      )}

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
              <th>ID</th>
              <th>用户</th>
              <th>类型</th>
              <th>原因</th>
              <th>退款金额</th>
              <th>状态</th>
              <th>时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <tr key={i}>
                  {Array.from({ length: 8 }).map((_, j) => (
                    <td key={j}><div className="skeleton-line admin-sk-cell" /></td>
                  ))}
                </tr>
              ))
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={8}><div className="admin-empty">暂无售后申请</div></td>
              </tr>
            ) : (
              items.map(item => (
                <tr key={item.id}>
                  <td className="admin-td-mono">#{item.id}</td>
                  <td>
                    <div className="admin-td-user">
                      <span className="admin-td-username">{item.user.username}</span>
                      <span className="admin-td-email">{item.user.email}</span>
                    </div>
                  </td>
                  <td>
                    <span className="admin-badge admin-badge-info">
                      {item.type === 'refund' ? '退款' : '退货'}
                    </span>
                  </td>
                  <td className="admin-td-reason">{item.reason || '—'}</td>
                  <td className="admin-td-price">{formatPrice(item.refund_amount)}</td>
                  <td>
                    <span className={`admin-badge ${statusColors[item.status] || 'admin-badge-muted'}`}>
                      {statusLabels[item.status] || item.status}
                    </span>
                  </td>
                  <td className="admin-td-time">{new Date(item.created_at).toLocaleDateString('zh-CN')}</td>
                  <td>
                    <div className="admin-table-actions">
                      {item.status === 'pending' && (
                        <>
                          <button
                            className="btn btn-sm btn-primary"
                            onClick={() => handleAudit(item.id, 'approve')}
                          >
                            通过
                          </button>
                          <button
                            className="btn btn-sm btn-danger"
                            onClick={() => handleAudit(item.id, 'reject')}
                          >
                            拒绝
                          </button>
                        </>
                      )}
                      {item.status === 'approved' && (
                        <button
                          className="btn btn-sm btn-success"
                          onClick={() => handleAudit(item.id, 'complete')}
                        >
                          标记完成
                        </button>
                      )}
                      {item.status !== 'pending' && item.status !== 'approved' && (
                        <span className="admin-text-muted">—</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {totalPages > 1 && (
        <div className="admin-pagination">
          <button className="btn btn-sm btn-outline" disabled={page <= 1} onClick={() => setPage(p => Math.max(1, p - 1))}>
            上一页
          </button>
          <span className="admin-pagination-info">第 {page} / {totalPages} 页，共 {total} 条</span>
          <button className="btn btn-sm btn-outline" disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}>
            下一页
          </button>
        </div>
      )}
    </div>
  );
};

export default AfterSales;
