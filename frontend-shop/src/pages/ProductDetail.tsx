import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import type { Product } from '../types';
import { apiFetch } from '../api/client';

const ProductDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [addingCart, setAddingCart] = useState(false);
  const [cartMsg, setCartMsg] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const res = await apiFetch<Product>(`/products/${id}`);
        if (res.ok) {
          setProduct(res.data);
        } else {
          setError((res.data as Record<string, string>)?.detail || '商品不存在');
        }
      } catch {
        setError('网络错误');
      } finally {
        setLoading(false);
      }
    })();
  }, [id]);

  const addToCart = async () => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    setAddingCart(true);
    setCartMsg('');
    try {
      const res = await apiFetch<{ message?: string; detail?: string }>('/cart/items', {
        method: 'POST',
        body: JSON.stringify({ product_id: Number(id), quantity: 1 }),
      });
      if (res.ok) {
        setCartMsg('已加入购物车');
      } else {
        setCartMsg(res.data.message || res.data.detail || '操作失败');
      }
    } catch {
      setCartMsg('网络错误');
    } finally {
      setAddingCart(false);
    }
  };

  if (loading) return <div style={{ textAlign: 'center', padding: 60, color: '#999' }}>加载中...</div>;
  if (error) return <div className="message message-error">{error}</div>;
  if (!product) return null;

  return (
    <div>
      <div className="product-detail">
        <div className="product-detail-image">📦</div>
        <div className="product-detail-info">
          <div className="product-detail-category">{product.category}</div>
          <h1 className="product-detail-name">{product.name}</h1>
          <div className="product-detail-price">
            <span className="product-detail-price-symbol">¥</span>
            {Number(product.price).toFixed(2)}
          </div>
          <div className="product-detail-stock">库存：{product.stock} 件</div>
          {product.description && (
            <div className="product-detail-desc">{product.description}</div>
          )}
          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
            <button
              className="btn btn-primary btn-lg"
              onClick={addToCart}
              disabled={addingCart || product.stock <= 0 || product.status !== 'active'}
            >
              {product.stock <= 0 ? '已售罄' : product.status !== 'active' ? '已下架' : addingCart ? '添加中...' : '加入购物车'}
            </button>
            {cartMsg && <span style={{ color: cartMsg.includes('失败') ? '#ff4d4f' : '#52c41a', fontSize: 14 }}>{cartMsg}</span>}
          </div>
        </div>
      </div>
    </div>
  );
};

export default ProductDetail;
