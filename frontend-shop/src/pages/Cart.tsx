import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import type { CartItem } from '../types';
import { apiFetch } from '../api/client';

const Cart: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState<CartItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchCart = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ items: CartItem[]; total_amount: number }>('/cart');
      if (res.ok) {
        setItems(res.data.items || []);
        setTotal(res.data.total_amount || 0);
      } else {
        setError((res.data as Record<string, string>)?.detail || '获取购物车失败');
      }
    } catch {
      setError('网络错误');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) { navigate('/login'); return; }
    fetchCart();
  }, [isAuthenticated, fetchCart, navigate]);

  const updateQty = async (productId: number, qty: number) => {
    try {
      const res = await apiFetch(`/cart/items/${productId}`, {
        method: 'PUT',
        body: JSON.stringify({ quantity: qty }),
      });
      if (res.ok) fetchCart();
      else setError((res.data as Record<string, string>)?.detail || '操作失败');
    } catch {
      setError('操作失败');
    }
  };

  const removeItem = async (productId: number, productName: string) => {
    if (!window.confirm(`确定要从购物车中移除「${productName}」吗？`)) return;
    try {
      const res = await apiFetch(`/cart/items/${productId}`, {
        method: 'DELETE',
      });
      if (res.ok) fetchCart();
      else setError((res.data as Record<string, string>)?.detail || '删除失败');
    } catch {
      setError('操作失败');
    }
  };

  if (!isAuthenticated) return null;

  return (
    <div className="cart-page">
      <h1 className="page-title">购物车</h1>

      {error && <div className="message message-error">{error}</div>}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 60 }}>
          <div className="cart-empty-icon" style={{ fontSize: 36, marginBottom: 8 }}>⏳</div>
          <div className="cart-empty-text">正在加载购物车...</div>
        </div>
      ) : items.length === 0 ? (
        <div className="cart-empty">
          <div className="cart-empty-icon">🛒</div>
          <p className="cart-empty-text">购物车还是空的，去看看有什么好物吧</p>
          <a href="/" className="btn btn-primary">去逛逛</a>
        </div>
      ) : (
        <>
          {items.map(item => (
            <div key={item.product_id} className="cart-item">
              <div className="cart-item-image">📦</div>
              <div className="cart-item-info">
                <div className="cart-item-name">{item.product_name}</div>
                <div className="cart-item-price">¥{Number(item.price).toFixed(2)}</div>
              </div>
              <div className="cart-qty">
                <button onClick={() => updateQty(item.product_id, item.quantity - 1)} disabled={item.quantity <= 1}>−</button>
                <span>{item.quantity}</span>
                <button onClick={() => updateQty(item.product_id, item.quantity + 1)}>+</button>
              </div>
              <div className="cart-item-subtotal">¥{Number(item.subtotal).toFixed(2)}</div>
              <button
                className="btn btn-sm btn-outline"
                onClick={() => removeItem(item.product_id, item.product_name)}
              >
                删除
              </button>
            </div>
          ))}
          <div className="cart-footer">
            <div className="cart-total">
              合计：<span className="cart-total-price">¥{total.toFixed(2)}</span>
            </div>
            <button className="btn btn-primary btn-lg" onClick={() => navigate('/checkout')}>
              去结算
            </button>
          </div>
        </>
      )}
    </div>
  );
};

export default Cart;
