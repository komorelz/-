import React, { useEffect, useState, useCallback } from 'react';
import { fetchCategories, createCategory, updateCategory, deleteCategory } from '../../api/admin';
import type { AdminCategory, CategoryTreeNode } from '../../types/admin';

function buildTree(list: AdminCategory[]): CategoryTreeNode[] {
  const map = new Map<number, CategoryTreeNode>();
  const roots: CategoryTreeNode[] = [];
  for (const c of list) map.set(c.id, { ...c, children: [] });
  for (const c of list) {
    const node = map.get(c.id)!;
    if (c.parent_id && map.has(c.parent_id)) {
      map.get(c.parent_id)!.children.push(node);
    } else {
      roots.push(node);
    }
  }
  return roots;
}

function flattenTree(nodes: CategoryTreeNode[], depth = 0): { node: CategoryTreeNode; depth: number }[] {
  let result: { node: CategoryTreeNode; depth: number }[] = [];
  for (const n of nodes) {
    result.push({ node: n, depth });
    result = result.concat(flattenTree(n.children, depth + 1));
  }
  return result;
}

const Categories: React.FC = () => {
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<{ type: string; text: string } | null>(null);

  // 弹窗状态
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<AdminCategory | null>(null);
  const [formName, setFormName] = useState('');
  const [formParentId, setFormParentId] = useState<number | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    fetchCategories()
      .then(res => { if (res.ok) setCategories(res.data.data); })
      .catch(() => setMsg({ type: 'error', text: '加载分类失败' }))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const tree = buildTree(categories);
  const flat = flattenTree(tree);

  const openCreate = (parentId: number | null = null) => {
    setEditing(null);
    setFormName('');
    setFormParentId(parentId);
    setModalOpen(true);
  };

  const openEdit = (cat: AdminCategory) => {
    setEditing(cat);
    setFormName(cat.name);
    setFormParentId(cat.parent_id);
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formName.trim()) return;
    const res = editing
      ? await updateCategory(editing.id, formName.trim(), formParentId)
      : await createCategory(formName.trim(), formParentId);
    if (res.ok) {
      setMsg({ type: 'success', text: editing ? '分类更新成功' : '分类创建成功' });
      setModalOpen(false);
      load();
    } else {
      setMsg({ type: 'error', text: (res.data as any)?.detail || '操作失败' });
    }
  };

  const handleDelete = async (cat: AdminCategory) => {
    if (!window.confirm(`确定删除分类「${cat.name}」？子分类也会被删除。`)) return;
    const res = await deleteCategory(cat.id);
    if (res.ok) {
      setMsg({ type: 'success', text: '分类已删除' });
      load();
    } else {
      setMsg({ type: 'error', text: (res.data as any)?.detail || '删除失败' });
    }
  };

  const parentOptions = categories.filter(c => c.id !== editing?.id);

  return (
    <div>
      <div className="admin-page-header">
        <h1 className="page-title">分类管理</h1>
        <button className="btn btn-primary" onClick={() => openCreate(null)}>
          ➕ 新建分类
        </button>
      </div>

      {msg && (
        <div className={`message message-${msg.type}`}>
          {msg.text}
          <button className="admin-msg-close" onClick={() => setMsg(null)}>✕</button>
        </div>
      )}

      {loading ? (
        <div className="admin-table-skeleton">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="skeleton-line admin-sk-row" />
          ))}
        </div>
      ) : (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th style={{ width: '50%' }}>分类名称</th>
                <th style={{ width: '20%' }}>父分类</th>
                <th style={{ width: '30%' }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {flat.length === 0 ? (
                <tr>
                  <td colSpan={3}>
                    <div className="admin-empty">暂无分类，点击上方按钮创建</div>
                  </td>
                </tr>
              ) : (
                flat.map(({ node, depth }) => (
                  <tr key={node.id}>
                    <td>
                      <span style={{ paddingLeft: depth * 24 }}>
                        {depth > 0 && '└ '}
                        {node.name}
                      </span>
                    </td>
                    <td>
                      <span className="admin-badge admin-badge-muted">
                        {node.parent_id
                          ? categories.find(c => c.id === node.parent_id)?.name || '—'
                          : '根分类'}
                      </span>
                    </td>
                    <td>
                      <div className="admin-table-actions">
                        <button className="btn btn-sm btn-outline" onClick={() => openCreate(node.id)}>
                          + 子分类
                        </button>
                        <button className="btn btn-sm btn-outline" onClick={() => openEdit(node)}>
                          编辑
                        </button>
                        <button className="btn btn-sm btn-danger" onClick={() => handleDelete(node)}>
                          删除
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* 弹窗 */}
      {modalOpen && (
        <div className="admin-modal-overlay" onClick={() => setModalOpen(false)}>
          <div className="admin-modal" onClick={e => e.stopPropagation()}>
            <div className="admin-modal-header">
              <h3>{editing ? '编辑分类' : '新建分类'}</h3>
              <button className="admin-modal-close" onClick={() => setModalOpen(false)}>✕</button>
            </div>
            <form onSubmit={handleSubmit}>
              <div className="form-group">
                <label className="form-label">分类名称</label>
                <input
                  className="form-input"
                  value={formName}
                  onChange={e => setFormName(e.target.value)}
                  placeholder="输入分类名称"
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">父分类</label>
                <select
                  className="form-input"
                  value={formParentId ?? ''}
                  onChange={e => setFormParentId(e.target.value ? Number(e.target.value) : null)}
                >
                  <option value="">无（根分类）</option>
                  {parentOptions.map(c => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="admin-modal-footer">
                <button type="button" className="btn btn-outline" onClick={() => setModalOpen(false)}>
                  取消
                </button>
                <button type="submit" className="btn btn-primary">
                  {editing ? '保存' : '创建'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Categories;
