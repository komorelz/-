import React, { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../api/client';
import type { Order, Logistics, AfterSale } from '../types';

const STATUS_LABELS: Record<string, string> = {
  pending: '待支付',
  paid: '已支付',
  shipped: '已发货',
  completed: '已完成',
  cancelled: '已取消',
};

const AFTER_SALE_STATUS_LABELS: Record<string, string> = {
  pending: '待审核',
  approved: '已通过',
  rejected: '已拒绝',
  completed: '已完成',
};

const LOGISTICS_STATUS_LABELS: Record<string, string> = {
  pending: '待发货',
  shipped: '运输中',
  delivered: '已签收',
  returned: '已退回',
};

interface OrderDetailData extends Order {
  user_id?: number;
  items: {
    product_id: number;
    product_name: string;
    product_price: number;
    quantity: number;
    subtotal: number;
  }[];
}

const OrderDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const [order, setOrder] = useState<OrderDetailData | null>(null);
  const [logistics, setLogistics] = useState<Logistics | null>(null);
  const [afterSales, setAfterSales] = useState<AfterSale[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // ━━ 售后申请弹窗 ━━
  const [showAfterSaleModal, setShowAfterSaleModal] = useState(false);
  const [asType, setAsType] = useState<'refund' | 'return'>('refund');
  const [asReason, setAsReason] = useState('');
  const [asSubmitting, setAsSubmitting] = useState(false);
  const [asMsg, setAsMsg] = useState('');

  const fetchOrder = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch<OrderDetailData>(`/orders/${id}`);
      if (res.ok) {
        const data = res.data as unknown as OrderDetailData;
        setOrder(data);
        // 已发货/已完成 → 拉物流
        if (data.status === 'shipped' || data.status === 'completed') {
          fetchLogistics();
        }
        // 拉售后记录
        fetchAfterSales();
      } else {
        const err = res.data as Record<string, string>;
        setError(err.detail || '订单不存在');
      }
    } catch {
      setError('网络错误');
    } finally {
      setLoading(false);
    }
  }, [id]);

  const fetchLogistics = async () => {
    try {
      const res = await apiFetch<Logistics>(`/logistics?order_id=${id}`);
      if (res.ok) {
        setLogistics(res.data as unknown as Logistics);
      }
    } catch {
      // 没有物流信息是正常的
    }
  };

  const fetchAfterSales = async () => {
    try {
      const res = await apiFetch<{ data: AfterSale[] }>(`/after-sales?order_id=${id}`);
      if (res.ok) {
        setAfterSales(res.data.data || []);
      }
    } catch {
      // 没有售后记录是正常的
    }
  };

  useEffect(() => {
    if (!isAuthenticated) { navigate('/login'); return; }
    fetchOrder();
  }, [isAuthenticated, navigate, fetchOrder]);

  const canApplyAfterSale = order?.status === 'paid' || order?.status === 'shipped' || order?.status === 'completed';

  const handleApplyAfterSale = async (e: React.FormEvent) => {
    e.preventDefault();
    setAsMsg('');
    if (!asReason.trim()) { setAsMsg('请填写售后原因'); return; }
    setAsSubmitting(true);
    try {
      const res = await apiFetch<{ message?: string; detail?: string; after_sale_id?: number }>(
        '/after-sales',
        {
          method: 'POST',
          body: JSON.stringify({ order_id: Number(id), type: asType, reason: asReason.trim() }),
        },
      );
      if (res.ok) {
        setAsMsg('售后申请已提交');
        setShowAfterSaleModal(false);
        setAsReason('');
        fetchAfterSales();
      } else {
        const err = res.data as Record<string, string>;
        setAsMsg(err.detail || err.message || '提交失败');
      }
    } catch {
      setAsMsg('网络错误');
    } finally {
      setAsSubmitting(false);
    }
  };

  if (!isAuthenticated) return null;

  if (loading) {
    return (
      <div className="order-detail-page">
        <h1 className="page-title">订单详情</h1>
        <div className="skeleton-card" style={{ minHeight: 300 }}>
          <div className="skeleton-line" style={{ width: '40%' }} />
          <div className="skeleton-line" style={{ width: '60%' }} />
          <div className="skeleton-line" style={{ width: '30%' }} />
        </div>
      </div>
    );
  }

  if (error || !order) {
    return (
      <div className="order-detail-page">
        <h1 className="page-title">订单详情</h1>
        <div className="message message-error">{error || '订单不存在'}</div>
        <Link to="/orders" className="btn btn-outline" style={{ marginTop: 16, display: 'inline-block' }}>
          ← 返回订单列表
        </Link>
      </div>
    );
  }

  return (
    <div className="order-detail-page">
      <div className="order-detail-header">
        <Link to="/orders" className="btn btn-outline btn-sm">← 返回订单列表</Link>
        <h1 className="page-title" style={{ marginTop: 12 }}>订单详情</h1>
      </div>

      {/* ━━ 订单基本信息 ━━ */}
      <div className="detail-card">
        <div className="detail-card-header">
          <span className="detail-order-no">{order.order_no}</span>
          <span className={`order-status status-${order.status}`}>
            {STATUS_LABELS[order.status] || order.status}
          </span>
        </div>

        <div className="detail-info-grid">
          <div className="detail-info-item">
            <label>下单时间</label>
            <span>{new Date(order.created_at).toLocaleString('zh-CN')}</span>
          </div>
          <div className="detail-info-item">
            <label>收货地址</label>
            <span>{order.shipping_address || '未填写'}</span>
          </div>
          <div className="detail-info-item">
            <label>订单金额</label>
            <span className="detail-price">¥{Number(order.total_amount).toFixed(2)}</span>
          </div>
        </div>

        {/* 未支付操作 */}
        {order.status === 'pending' && (
          <div style={{ marginTop: 16 }}>
            <Link to="/orders" className="btn btn-primary btn-sm">返回订单列表支付</Link>
          </div>
        )}
      </div>

      {/* ━━ 商品明细 ━━ */}
      <div className="detail-card">
        <h3>商品明细</h3>
        <table className="detail-table">
          <thead>
            <tr>
              <th>商品名称</th>
              <th>单价</th>
              <th>数量</th>
              <th>小计</th>
            </tr>
          </thead>
          <tbody>
            {order.items?.map((item, idx) => (
              <tr key={idx}>
                <td>{item.product_name}</td>
                <td>¥{Number(item.product_price).toFixed(2)}</td>
                <td>{item.quantity}</td>
                <td>¥{Number(item.subtotal).toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* ━━ 物流轨迹（已发货/已完成） ━━ */}
      {logistics && (
        <div className="detail-card">
          <h3>
            物流信息
            {logistics.carrier && (
              <span style={{ fontWeight: 400, fontSize: 13, color: '#888', marginLeft: 8 }}>
                {logistics.carrier} · {logistics.tracking_no}
              </span>
            )}
          </h3>
          <div className="logistics-status-bar">
            <span className={`badge badge-${logistics.status === 'delivered' ? 'success' : 'info'}`}>
              {LOGISTICS_STATUS_LABELS[logistics.status] || logistics.status}
            </span>
            {logistics.estimated_delivery && (
              <span style={{ fontSize: 12, color: '#888', marginLeft: 'auto' }}>
                预计送达: {logistics.estimated_delivery}
              </span>
            )}
          </div>
          {logistics.nodes && logistics.nodes.length > 0 && (
            <div className="logistics-timeline">
              {logistics.nodes.map((node, idx) => (
                <div key={idx} className={`logistics-timeline-item ${idx === 0 ? 'latest' : ''}`}>
                  <div className="logistics-dot" />
                  <div className="logistics-info">
                    <div className="logistics-status-text">{node.status}</div>
                    <div className="logistics-meta">{node.time} · {node.location}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ━━ 售后记录 ━━ */}
      {afterSales.length > 0 && (
        <div className="detail-card">
          <h3>售后记录</h3>
          <table className="detail-table">
            <thead>
              <tr>
                <th>类型</th>
                <th>原因</th>
                <th>金额</th>
                <th>状态</th>
                <th>申请时间</th>
              </tr>
            </thead>
            <tbody>
              {afterSales.map(as => (
                <tr key={as.id}>
                  <td>
                    <span className={`badge badge-${as.type === 'refund' ? 'warning' : 'info'}`}>
                      {as.type === 'refund' ? '退款' : '退货'}
                    </span>
                  </td>
                  <td>{as.reason || '-'}</td>
                  <td>¥{Number(as.refund_amount || 0).toFixed(2)}</td>
                  <td>
                    <span className={`badge badge-${as.status === 'approved' ? 'success' : as.status === 'rejected' ? 'danger' : as.status === 'completed' ? 'info' : 'warning'}`}>
                      {AFTER_SALE_STATUS_LABELS[as.status] || as.status}
                    </span>
                  </td>
                  <td>{new Date(as.created_at).toLocaleString('zh-CN')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* ━━ 申请售后入口 ━━ */}
      {canApplyAfterSale && (
        <div className="detail-card" style={{ textAlign: 'center' }}>
          <button
            className="btn btn-primary"
            onClick={() => setShowAfterSaleModal(true)}
          >
            申请售后
          </button>
        </div>
      )}

      {/* ━━ 售后申请弹窗 ━━ */}
      {showAfterSaleModal && (
        <div className="modal-overlay" onClick={() => setShowAfterSaleModal(false)}>
          <div className="modal-container" onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>申请售后</h3>
              <button className="modal-close" onClick={() => setShowAfterSaleModal(false)}>×</button>
            </div>
            <form onSubmit={handleApplyAfterSale}>
              <div className="modal-body">
                {asMsg && (
                  <div className={`message ${asMsg.includes('已提交') ? 'message-success' : 'message-error'}`}>
                    {asMsg}
                  </div>
                )}
                <div className="form-group">
                  <label className="form-label">售后类型</label>
                  <select
                    className="form-input"
                    value={asType}
                    onChange={e => setAsType(e.target.value as 'refund' | 'return')}
                  >
                    <option value="refund">仅退款</option>
                    <option value="return">退货退款</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">申请原因</label>
                  <textarea
                    className="form-textarea"
                    value={asReason}
                    onChange={e => setAsReason(e.target.value)}
                    placeholder="请详细描述您遇到的问题"
                    rows={4}
                    required
                  />
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-outline" onClick={() => setShowAfterSaleModal(false)}>
                  取消
                </button>
                <button type="submit" className="btn btn-primary" disabled={asSubmitting}>
                  {asSubmitting ? '提交中...' : '提交申请'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default OrderDetail;
