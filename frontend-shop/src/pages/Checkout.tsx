import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import type { CartItem } from '../types';
import { apiFetch } from '../api/client';

const Checkout: React.FC = () => {
  const { isAuthenticated, user } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState<CartItem[]>([]);
  const [total, setTotal] = useState(0);
  const [address, setAddress] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isAuthenticated) { navigate('/login'); return; }
    setAddress(user?.address || '');
    (async () => {
      try {
        const res = await apiFetch<{ items: CartItem[]; total_amount: number }>('/cart');
        if (res.ok && res.data.items?.length > 0) {
          setItems(res.data.items);
          setTotal(res.data.total_amount);
        } else {
          navigate('/cart');
        }
      } catch {
        setError('获取购物车失败');
      } finally {
        setLoading(false);
      }
    })();
  }, [isAuthenticated, navigate, user]);

  const placeOrder = async () => {
    if (!address.trim()) { setError('请输入收货地址'); return; }
    setSubmitting(true);
    setError('');
    try {
      const res = await apiFetch<{ order_no?: string; id?: number; message?: string; detail?: string }>('/orders', {
        method: 'POST',
        body: JSON.stringify({ address: address.trim() }),
      });
      if (res.ok) {
        setSuccess(`订单创建成功！订单号：${res.data.order_no || res.data.id}`);
        setTimeout(() => navigate(`/orders`), 2000);
      } else {
        setError(res.data.message || res.data.detail || '下单失败');
      }
    } catch {
      setError('网络错误');
    } finally {
      setSubmitting(false);
    }
  };

  if (!isAuthenticated) return null;
  if (loading) return <div style={{ textAlign: 'center', padding: 60, color: '#999' }}>加载中...</div>;

  return (
    <div className="checkout-page">
      <h1 className="page-title">确认订单</h1>

      {error && <div className="message message-error">{error}</div>}
      {success && <div className="message message-success">{success}</div>}

      <div style={{ marginBottom: 24 }}>
        <label className="form-label">收货地址</label>
        <input
          className="form-input"
          type="text"
          placeholder="请输入收货地址"
          value={address}
          onChange={e => setAddress(e.target.value)}
        />
      </div>

      <h3 style={{ marginBottom: 12 }}>订单明细</h3>
      {items.map(item => (
        <div key={item.product_id} className="cart-item">
          <span style={{ fontSize: 28 }}>📦</span>
          <div className="cart-item-info">
            <div className="cart-item-name">{item.product_name}</div>
            <div className="cart-item-price">¥{Number(item.price).toFixed(2)} × {item.quantity}</div>
          </div>
          <div className="cart-item-subtotal">¥{Number(item.subtotal).toFixed(2)}</div>
        </div>
      ))}

      <div className="cart-footer">
        <div className="cart-total">
          合计：<span className="cart-total-price">¥{total.toFixed(2)}</span>
        </div>
        <button
          className="btn btn-primary btn-lg"
          onClick={placeOrder}
          disabled={submitting || !!success}
        >
          {submitting ? '提交中...' : '提交订单'}
        </button>
      </div>
    </div>
  );
};

export default Checkout;
