import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import type { Order } from '../types';
import { apiFetch } from '../api/client';

const STATUS_LABELS: Record<string, string> = {
  pending: '待支付',
  paid: '已支付',
  shipped: '已发货',
  completed: '已完成',
  cancelled: '已取消',
};

const Orders: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionMsg, setActionMsg] = useState('');

  const fetchOrders = async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ data: Order[] }>('/orders');
      if (res.ok) {
        setOrders(res.data.data || []);
      } else {
        setError((res.data as Record<string, string>)?.detail || '获取订单失败');
      }
    } catch {
      setError('网络错误');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isAuthenticated) { navigate('/login'); return; }
    fetchOrders();
  }, [isAuthenticated, navigate]);

  const handlePay = async (orderId: number) => {
    setActionMsg('');
    try {
      const res = await apiFetch<{ message?: string; detail?: string }>(`/orders/${orderId}/pay`, {
        method: 'POST',
      });
      if (res.ok) {
        setActionMsg('支付成功！');
        fetchOrders();
      } else {
        setActionMsg(res.data.message || res.data.detail || '支付失败');
      }
    } catch {
      setActionMsg('网络错误');
    }
  };

  const handleCancel = async (orderId: number) => {
    if (!window.confirm('确定要取消这个订单吗？')) return;
    setActionMsg('');
    try {
      const res = await apiFetch<{ message?: string; detail?: string }>(`/orders/${orderId}/cancel`, {
        method: 'POST',
      });
      if (res.ok) {
        setActionMsg('订单已取消');
        fetchOrders();
      } else {
        setActionMsg(res.data.message || res.data.detail || '取消失败');
      }
    } catch {
      setActionMsg('网络错误');
    }
  };

  if (!isAuthenticated) return null;

  return (
    <div className="orders-page">
      <h1 className="page-title">我的订单</h1>

      {error && <div className="message message-error">{error}</div>}
      {actionMsg && (
        <div className={`message ${actionMsg.includes('失败') ? 'message-error' : 'message-success'}`}>
          {actionMsg}
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 60 }}>
          <div className="orders-empty-icon" style={{ fontSize: 36, marginBottom: 8 }}>⏳</div>
          <div className="orders-empty-text">正在加载订单...</div>
        </div>
      ) : orders.length === 0 ? (
        <div className="orders-empty">
          <div className="orders-empty-icon">📋</div>
          <p className="orders-empty-text">还没有订单，快去挑选心仪的商品吧</p>
          <a href="/" className="btn btn-primary">去逛逛</a>
        </div>
      ) : (
        orders.map(order => (
          <div key={order.id} className="order-card">
            <div className="order-header">
              <span className="order-no">{order.order_no}</span>
              <span className={`order-status status-${order.status}`}>
                {STATUS_LABELS[order.status] || order.status}
              </span>
            </div>
            {order.items?.map((item, i) => (
              <div key={i} style={{ fontSize: 13, color: '#666', marginBottom: 4 }}>
                {item.product_name} × {item.quantity}
              </div>
            ))}
            <div className="order-amount">¥{Number(order.total_amount).toFixed(2)}</div>
            <div style={{ marginTop: 8, display: 'flex', gap: 8 }}>
              {order.status === 'pending' && (
                <>
                  <button className="btn btn-primary btn-sm" onClick={() => handlePay(order.id)}>
                    立即支付
                  </button>
                  <button className="btn btn-outline btn-sm" onClick={() => handleCancel(order.id)}>
                    取消订单
                  </button>
                </>
              )}
            </div>
          </div>
        ))
      )}
    </div>
  );
};

export default Orders;
