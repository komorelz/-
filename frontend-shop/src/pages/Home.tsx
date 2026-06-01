import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import ProductCard from '../components/ProductCard';
import { apiFetch } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { Product } from '../types';

const Home: React.FC = () => {
  const { isAuthenticated, user } = useAuth();
  const navigate = useNavigate();
  const [products, setProducts] = useState<Product[]>([]);
  const [allProducts, setAllProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [keyword, setKeyword] = useState('');

  /* ── 未登录：纯展示页 ── */
  if (!isAuthenticated) {
    return (
      <div className="landing">
        {/* Hero */}
        <section className="landing-hero">
          <div className="landing-hero-bg" />
          <div className="landing-hero-inner">
            <h1 className="landing-hero-title">智能商城</h1>
            <p className="landing-hero-subtitle">
              精选全球好物，绿色消费新体验
            </p>
            <div className="landing-hero-actions">
              <Link to="/login" className="btn btn-primary btn-lg">立即登录</Link>
              <Link to="/login" state={{ mode: 'register' }} className="btn btn-outline btn-lg">免费注册</Link>
            </div>
          </div>
        </section>

        {/* 功能亮点 */}
        <section className="landing-section">
          <h2 className="landing-section-title">为什么选择我们</h2>
          <div className="features-grid">
            <div className="feature-card">
              <span className="feature-icon">🛒</span>
              <h3>精选商品</h3>
              <p>严选品质好物，每一件都经过专业审核，让你买得放心。</p>
            </div>
            <div className="feature-card">
              <span className="feature-icon">🚚</span>
              <h3>极速物流</h3>
              <p>全国仓储布局，核心城市当日达 / 次日达，物流信息实时可查。</p>
            </div>
            <div className="feature-card">
              <span className="feature-icon">🔒</span>
              <h3>安全支付</h3>
              <p>支持多种支付方式，交易全程加密，账户资金安全有保障。</p>
            </div>
            <div className="feature-card">
              <span className="feature-icon">📞</span>
              <h3>贴心客服</h3>
              <p>7×24 小时智能客服在线，复杂问题无缝转人工处理。</p>
            </div>
          </div>
        </section>

        {/* 品牌故事 */}
        <section className="landing-section landing-section-alt">
          <div className="landing-story">
            <div className="landing-story-text">
              <h2>关于智能商城</h2>
              <p>
                我们致力于用技术重新定义购物体验。从商品推荐到物流追踪，
                从售前咨询到售后服务，每一个环节都融入了智能化的思考。
              </p>
              <p>
                成立于 2024 年，我们已服务超过 100 万用户，
                合作品牌超过 5000 家，覆盖电子、服饰、家居、美妆等全品类。
              </p>
              <Link to="/login" className="btn btn-primary">开始购物 →</Link>
            </div>
            <div className="landing-story-visual">
              <div className="landing-story-stat">
                <strong>100万+</strong>
                <span>服务用户</span>
              </div>
              <div className="landing-story-stat">
                <strong>5000+</strong>
                <span>合作品牌</span>
              </div>
              <div className="landing-story-stat">
                <strong>99.2%</strong>
                <span>好评率</span>
              </div>
            </div>
          </div>
        </section>

        {/* Footer */}
        <footer className="landing-footer">
          <p>© 2026 智能商城 · 让购物更智能</p>
          <p className="landing-footer-sub">登录后可访问完整商城功能</p>
        </footer>
      </div>
    );
  }

  /* ── 已登录：商城主页（原 Home 内容，但去掉 Admin 横幅） ── */
  useEffect(() => {
    apiFetch('/products')
      .then(res => {
        if (res.ok) {
          const list = (res.data as { data: Product[] }).data;
          setAllProducts(list);
          setProducts(list);
        }
      })
      .catch(err => console.error('加载商品列表失败', err))
      .finally(() => setLoading(false));
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = keyword.trim().toLowerCase();
    if (!q) {
      setProducts(allProducts);
    } else {
      setProducts(allProducts.filter(p =>
        p.name.toLowerCase().includes(q) ||
        (p.category && p.category.toLowerCase().includes(q))
      ));
    }
  };

  return (
    <div>
      {/* Hero 横幅 */}
      <div className="hero">
        <h1 className="hero-title">智能商城 · 发现好物</h1>
        <p className="hero-subtitle">
          精选品质商品，绿色消费新体验。搜索你想要的，即刻拥有。
        </p>
      </div>

      {/* 搜索栏 */}
      <form className="search-bar" onSubmit={handleSearch}>
        <input
          type="text"
          placeholder="🔍 搜索商品名称或分类..."
          value={keyword}
          onChange={e => setKeyword(e.target.value)}
        />
        <button type="submit" className="btn btn-primary">搜索</button>
        {keyword.trim() && (
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => { setKeyword(''); setProducts(allProducts); }}
          >
            清除
          </button>
        )}
      </form>

      {/* 加载中骨架屏 */}
      {loading && (
        <div className="products-grid">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="product-card product-card-skeleton">
              <div className="product-card-image" />
              <div className="product-card-body">
                <div className="skeleton-line" />
                <div className="skeleton-line" />
                <div className="skeleton-line" />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* 搜索结果为空 */}
      {!loading && keyword.trim() && products.length === 0 && (
        <div className="search-empty">
          <div className="search-empty-icon">🔍</div>
          <p className="search-empty-text">
            没有找到与 "{keyword}" 相关的商品
          </p>
        </div>
      )}

      {/* 商品列表 */}
      {!loading && products.length > 0 && (
        <div className="products-grid">
          {products.map(product => (
            <ProductCard key={product.id} product={product} />
          ))}
        </div>
      )}
    </div>
  );
};

export default Home;
