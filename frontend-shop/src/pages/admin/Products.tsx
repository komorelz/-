import React, { useEffect, useState, useCallback } from 'react';
import {
  fetchAllProducts,
  createProduct,
  updateProduct,
  toggleProductStatus,
  fetchCategories,
} from '../../api/admin';
import type { AdminCategory, ProductForm } from '../../types/admin';
import type { Product } from '../../types';

const Products: React.FC = () => {
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<{ type: string; text: string } | null>(null);

  // 弹窗
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [form, setForm] = useState<ProductForm>({
    name: '', description: '', category_id: 0, price: 0, stock: 0, image_url: '',
  });

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([fetchAllProducts(1, 200), fetchCategories()])
      .then(([prodRes, catRes]) => {
        if (prodRes.ok) {
          const data = (prodRes.data as any)?.data || prodRes.data || [];
          setProducts(data);
        }
        if (catRes.ok) setCategories(catRes.data.data);
      })
      .catch(() => setMsg({ type: 'error', text: '加载失败' }))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const openCreate = () => {
    setEditing(null);
    setForm({ name: '', description: '', category_id: categories[0]?.id || 0, price: 0, stock: 0, image_url: '' });
    setModalOpen(true);
  };

  const openEdit = (prod: Product) => {
    const catId = categories.find(c => c.name === prod.category)?.id || 0;
    setEditing(prod);
    setForm({
      name: prod.name,
      description: prod.description || '',
      category_id: catId,
      price: prod.price,
      stock: prod.stock,
      image_url: prod.image_url || '',
    });
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = editing
      ? await updateProduct(editing.id, form)
      : await createProduct(form);
    if (res.ok) {
      setMsg({ type: 'success', text: editing ? '商品更新成功' : '商品发布成功' });
      setModalOpen(false);
      load();
    } else {
      setMsg({ type: 'error', text: (res.data as any)?.detail || '操作失败' });
    }
  };

  const handleToggleStatus = async (prod: Product) => {
    const newStatus = prod.status === 'active' ? 'inactive' : 'active';
    const action = newStatus === 'active' ? '上架' : '下架';
    if (!window.confirm(`确定${action}商品「${prod.name}」？`)) return;
    const res = await toggleProductStatus(prod.id, newStatus as any);
    if (res.ok) {
      setMsg({ type: 'success', text: `商品已${action}` });
      load();
    } else {
      setMsg({ type: 'error', text: (res.data as any)?.detail || '操作失败' });
    }
  };

  const formatPrice = (n: number) => '¥' + n.toFixed(2);

  return (
    <div>
      <div className="admin-page-header">
        <h1 className="page-title">商品管理</h1>
        <button className="btn btn-primary" onClick={openCreate}>
          ➕ 发布新商品
        </button>
      </div>

      {msg && (
        <div className={`message message-${msg.type}`}>
          {msg.text}
          <button className="admin-msg-close" onClick={() => setMsg(null)}>✕</button>
        </div>
      )}

      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>名称</th>
              <th>分类</th>
              <th>价格</th>
              <th>库存</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              Array.from({ length: 6 }).map((_, i) => (
                <tr key={i}>
                  {Array.from({ length: 7 }).map((_, j) => (
                    <td key={j}><div className="skeleton-line admin-sk-cell" /></td>
                  ))}
                </tr>
              ))
            ) : products.length === 0 ? (
              <tr>
                <td colSpan={7}><div className="admin-empty">暂无商品</div></td>
              </tr>
            ) : (
              products.map(prod => (
                <tr key={prod.id}>
                  <td className="admin-td-mono">#{prod.id}</td>
                  <td className="admin-td-name">{prod.name}</td>
                  <td><span className="admin-badge admin-badge-info">{prod.category}</span></td>
                  <td className="admin-td-price">{formatPrice(prod.price)}</td>
                  <td>
                    <span className={prod.stock <= 5 ? 'admin-stock-low' : ''}>
                      {prod.stock}
                    </span>
                  </td>
                  <td>
                    <span className={`admin-badge ${prod.status === 'active' ? 'admin-badge-success' : 'admin-badge-muted'}`}>
                      {prod.status === 'active' ? '上架中' : '已下架'}
                    </span>
                  </td>
                  <td>
                    <div className="admin-table-actions">
                      <button className="btn btn-sm btn-outline" onClick={() => openEdit(prod)}>
                        编辑
                      </button>
                      <button
                        className={`btn btn-sm ${prod.status === 'active' ? 'btn-danger' : 'btn-primary'}`}
                        onClick={() => handleToggleStatus(prod)}
                      >
                        {prod.status === 'active' ? '下架' : '上架'}
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* 弹窗 */}
      {modalOpen && (
        <div className="admin-modal-overlay" onClick={() => setModalOpen(false)}>
          <div className="admin-modal admin-modal-lg" onClick={e => e.stopPropagation()}>
            <div className="admin-modal-header">
              <h3>{editing ? '编辑商品' : '发布新商品'}</h3>
              <button className="admin-modal-close" onClick={() => setModalOpen(false)}>✕</button>
            </div>
            <form onSubmit={handleSubmit}>
              <div className="admin-form-grid">
                <div className="form-group">
                  <label className="form-label">商品名称</label>
                  <input className="form-input" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required />
                </div>
                <div className="form-group">
                  <label className="form-label">分类</label>
                  <select className="form-input" value={form.category_id} onChange={e => setForm({ ...form, category_id: Number(e.target.value) })} required>
                    <option value={0}>请选择分类</option>
                    {categories.map(c => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">价格 (¥)</label>
                  <input className="form-input" type="number" step="0.01" min="0" value={form.price} onChange={e => setForm({ ...form, price: Number(e.target.value) })} required />
                </div>
                <div className="form-group">
                  <label className="form-label">库存</label>
                  <input className="form-input" type="number" min="0" value={form.stock} onChange={e => setForm({ ...form, stock: Number(e.target.value) })} required />
                </div>
                <div className="form-group admin-form-full">
                  <label className="form-label">描述</label>
                  <textarea className="form-input" rows={3} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />
                </div>
                <div className="form-group admin-form-full">
                  <label className="form-label">图片 URL</label>
                  <input className="form-input" value={form.image_url || ''} onChange={e => setForm({ ...form, image_url: e.target.value })} placeholder="https://..." />
                </div>
              </div>
              <div className="admin-modal-footer">
                <button type="button" className="btn btn-outline" onClick={() => setModalOpen(false)}>取消</button>
                <button type="submit" className="btn btn-primary">{editing ? '保存' : '发布'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Products;
