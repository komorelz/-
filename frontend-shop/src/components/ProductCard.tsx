import React from 'react';
import { Link } from 'react-router-dom';
import type { Product } from '../types';

const ProductCard: React.FC<{ product: Product }> = ({ product }) => {
  return (
    <Link to={`/product/${product.id}`} className="product-card">
      <div className="product-card-image">📦</div>
      <div className="product-card-body">
        <div className="product-card-category">{product.category}</div>
        <div className="product-card-name">{product.name}</div>
        <div className="product-card-price">
          <span className="product-card-price-symbol">¥</span>
          {Number(product.price).toFixed(2)}
        </div>
        <div className="product-card-stock">
          库存 {product.stock} 件
          {product.status !== 'active' && ' (已下架)'}
        </div>
      </div>
    </Link>
  );
};

export default ProductCard;
