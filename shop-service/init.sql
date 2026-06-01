-- ============================================
-- shop-service MVP 数据库初始化脚本
-- 包含：6 张表 DDL + 索引 + 种子数据
-- ============================================

-- --------------------------------------------
-- 1. users — 用户表
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(100) NOT NULL,
    email         VARCHAR(200) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    phone         VARCHAR(20),
    address       TEXT,
    role          VARCHAR(20) DEFAULT 'user',
    created_at    TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------
-- 2. categories — 商品分类表
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL UNIQUE,
    parent_id  INTEGER REFERENCES categories(id),
    created_at TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------
-- 3. products — 商品表
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS products (
    id            SERIAL PRIMARY KEY,
    name          VARCHAR(300) NOT NULL,
    description   TEXT,
    category      VARCHAR(100) NOT NULL,
    price         NUMERIC(10,2) NOT NULL,
    stock         INTEGER NOT NULL DEFAULT 0,
    image_url     VARCHAR(500),
    status        VARCHAR(20) DEFAULT 'active',
    created_at    TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------
-- 4. orders — 订单主表
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS orders (
    id               SERIAL PRIMARY KEY,
    user_id          INTEGER NOT NULL REFERENCES users(id),
    order_no         VARCHAR(50) NOT NULL UNIQUE,
    total_amount     NUMERIC(10,2) NOT NULL,
    status           VARCHAR(20) NOT NULL DEFAULT 'pending',
    shipping_address TEXT,
    created_at       TIMESTAMP DEFAULT NOW(),
    updated_at       TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------
-- 5. order_items — 订单明细
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS order_items (
    id              SERIAL PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id      INTEGER NOT NULL REFERENCES products(id),
    product_name    VARCHAR(300) NOT NULL,
    product_price   NUMERIC(10,2) NOT NULL,
    quantity        INTEGER NOT NULL,
    subtotal        NUMERIC(10,2) NOT NULL
);

-- --------------------------------------------
-- 6. logistics — 物流记录
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS logistics (
    id                 SERIAL PRIMARY KEY,
    order_id           INTEGER NOT NULL REFERENCES orders(id),
    carrier            VARCHAR(100),
    tracking_no        VARCHAR(100),
    status             VARCHAR(50) DEFAULT 'pending',
    estimated_delivery DATE,
    nodes              JSONB DEFAULT '[]',
    created_at         TIMESTAMP DEFAULT NOW(),
    updated_at         TIMESTAMP DEFAULT NOW()
);

-- --------------------------------------------
-- 7. after_sales — 售后记录
-- --------------------------------------------
CREATE TABLE IF NOT EXISTS after_sales (
    id              SERIAL PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders(id),
    user_id         INTEGER NOT NULL REFERENCES users(id),
    type            VARCHAR(20) NOT NULL,
    reason          TEXT,
    status          VARCHAR(20) DEFAULT 'pending',
    refund_amount   NUMERIC(10,2),
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

-- ============================================
-- 索引
-- ============================================
CREATE INDEX IF NOT EXISTS idx_orders_user_id      ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status       ON orders(status);
CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_logistics_order_id  ON logistics(order_id);
CREATE INDEX IF NOT EXISTS idx_after_sales_user_id  ON after_sales(user_id);
CREATE INDEX IF NOT EXISTS idx_after_sales_order_id ON after_sales(order_id);
CREATE INDEX IF NOT EXISTS idx_products_category   ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_status     ON products(status);
CREATE INDEX IF NOT EXISTS idx_categories_parent_id ON categories(parent_id);

-- ============================================
-- 种子数据
-- ============================================

-- 密码统一：password123（bcrypt $2b$12$ 哈希）
-- 实际哈希值：$2b$12$LJ3m4ys3GZfnYMz8kVsKaOSxq.BfZfHgFQjH1nVFN7MxGEqFjOJGS
INSERT INTO users (id, username, email, password_hash, phone, address, role) VALUES
(1, 'zhangsan', 'zhangsan@example.com',
 '$2b$12$oJSf.EOarnG2.FVmGep.dOEQryMYn6dpfR5IXAFIN/sVC.a7Lf502',
 '13800138001', '广东省深圳市南山区科技园路100号', 'user'),
(2, 'lisi', 'lisi@example.com',
 '$2b$12$oJSf.EOarnG2.FVmGep.dOEQryMYn6dpfR5IXAFIN/sVC.a7Lf502',
 '13800138002', '北京市朝阳区望京街道200号', 'user'),
(3, 'admin', 'admin@example.com',
 '$2b$12$oJSf.EOarnG2.FVmGep.dOEQryMYn6dpfR5IXAFIN/sVC.a7Lf502',
 NULL, NULL, 'admin')
ON CONFLICT (id) DO NOTHING;

-- 分类数据
INSERT INTO categories (id, name, parent_id) VALUES
(1, '电子产品', NULL),
(2, '服装鞋帽', NULL),
(3, '家居日用', NULL)
ON CONFLICT (id) DO NOTHING;

-- 商品数据
INSERT INTO products (id, name, description, category, price, stock, image_url, status) VALUES
(1,  'iPhone 15 Pro',      'Apple iPhone 15 Pro 256GB 深空黑色 智能手机',        '电子产品', 7999.00, 50,  '/images/iphone15.jpg',      'active'),
(2,  'MacBook Air M3',     'Apple MacBook Air M3 芯片 8GB+256GB',               '电子产品', 8999.00, 30,  '/images/macbook.jpg',       'active'),
(3,  'AirPods Pro',        'Apple AirPods Pro 第二代 主动降噪',                  '电子产品', 1599.00, 100, '/images/airpods.jpg',       'active'),
(4,  '轻薄羽绒服',          '冬季轻薄保暖羽绒服 男女同款',                        '服装鞋帽', 599.00,  200, '/images/down_jacket.jpg',   'active'),
(5,  '运动跑鞋',            '透气减震运动跑鞋 多色可选',                          '服装鞋帽', 399.00,  150, '/images/sneakers.jpg',     'active'),
(6,  '休闲T恤',             '纯棉圆领短袖T恤 夏季新款',                           '服装鞋帽', 129.00,  0,   '/images/tshirt.jpg',        'active'),
(7,  '智能台灯',            'LED护眼智能台灯 无级调光',                           '家居日用', 299.00,  80,  '/images/lamp.jpg',         'active'),
(8,  '保温杯',              '316不锈钢真空保温杯 500ml',                          '家居日用', 89.00,   500, '/images/thermos.jpg',      'active'),
(9,  '蓝牙音箱（旧款）',     '便携蓝牙音箱 已停产旧款 库存清仓',                  '电子产品', 299.00,  0,   '/images/speaker_old.jpg',  'inactive'),
(10, '已下架商品',           '测试用已下架商品',                                  '家居日用', 199.00,  30,  '/images/placeholder.jpg',  'inactive')
ON CONFLICT (id) DO NOTHING;

-- 订单数据（覆盖完整状态机）
INSERT INTO orders (id, user_id, order_no, total_amount, status, shipping_address, created_at, updated_at) VALUES
(1, 1, 'ORD20260531001', 7999.00,  'pending',   '广东省深圳市南山区科技园路100号', '2026-05-31 09:00:00', '2026-05-31 09:00:00'),
(2, 1, 'ORD20260531002', 10598.00, 'paid',      '广东省深圳市南山区科技园路100号', '2026-05-30 14:00:00', '2026-05-30 14:05:00'),
(3, 1, 'ORD20260531003', 387.00,   'cancelled', '广东省深圳市南山区科技园路100号', '2026-05-29 10:00:00', '2026-05-29 11:00:00'),
(4, 1, 'ORD20260531004', 998.00,   'shipped',   '广东省深圳市南山区科技园路100号', '2026-05-28 08:00:00', '2026-05-28 10:00:00'),
(5, 1, 'ORD20260531005', 687.00,   'completed', '广东省深圳市南山区科技园路100号', '2026-05-25 12:00:00', '2026-05-27 18:00:00'),
(6, 2, 'ORD20260531006', 399.00,   'paid',      '北京市朝阳区望京街道200号',      '2026-05-30 16:00:00', '2026-05-30 16:02:00')
ON CONFLICT (id) DO NOTHING;

-- 订单明细
INSERT INTO order_items (order_id, product_id, product_name, product_price, quantity, subtotal) VALUES
(1, 1, 'iPhone 15 Pro',      7999.00, 1, 7999.00),
(2, 2, 'MacBook Air M3',     8999.00, 1, 8999.00),
(2, 3, 'AirPods Pro',        1599.00, 1, 1599.00),
(3, 6, '休闲T恤',            129.00,  3, 387.00),
(4, 4, '轻薄羽绒服',         599.00,  1, 599.00),
(4, 5, '运动跑鞋',           399.00,  1, 399.00),
(5, 7, '智能台灯',           299.00,  2, 598.00),
(5, 8, '保温杯',             89.00,   1, 89.00),
(6, 5, '运动跑鞋',           399.00,  1, 399.00);

-- 物流数据
INSERT INTO logistics (id, order_id, carrier, tracking_no, status, estimated_delivery, nodes, created_at, updated_at) VALUES
(1, 2, '顺丰速运', 'SF123456789', 'pending',    '2026-06-03', '[]'::jsonb,                                              '2026-05-30 14:10:00', '2026-05-30 14:10:00'),
(2, 3, '圆通快递', 'YT987654321', 'pending',    '2026-06-01', '[]'::jsonb,                                              '2026-05-29 10:05:00', '2026-05-29 10:05:00'),
(3, 4, '京东物流', 'JD111222333', 'in_transit', '2026-06-02', '[{"time":"2026-05-28 10:30","status":"已揽收","location":"深圳转运中心"},{"time":"2026-05-28 18:00","status":"运输中","location":"广州分拨中心"},{"time":"2026-05-29 08:00","status":"到达","location":"广州配送站"}]'::jsonb, '2026-05-28 10:00:00', '2026-05-29 08:00:00'),
(4, 5, '申通快递', 'ST444555666', 'delivered',  '2026-05-27', '[{"time":"2026-05-25 14:00","status":"已揽收","location":"深圳中心"},{"time":"2026-05-26 06:00","status":"运输中","location":"广州市"},{"time":"2026-05-27 09:00","status":"派送中","location":"广州天河站"},{"time":"2026-05-27 18:00","status":"已签收","location":"广州收货地址"}]'::jsonb, '2026-05-25 14:00:00', '2026-05-27 18:00:00');

-- 售后数据
INSERT INTO after_sales (id, order_id, user_id, type, reason, status, refund_amount, created_at) VALUES
(1, 2, 1, 'refund', '商品与描述不符，申请退款',           'pending',   10598.00, '2026-05-31 10:00:00'),
(2, 4, 1, 'return', '尺码不合适，申请退货',              'approved',  998.00,   '2026-05-29 15:00:00'),
(3, 5, 1, 'refund', '台灯有质量问题，申请退款',           'completed', 598.00,   '2026-05-26 10:00:00');

-- 同步所有 SERIAL 序列（种子数据显式指定了 id，需手动更新序列）
SELECT setval('users_id_seq',        (SELECT COALESCE(MAX(id), 0) FROM users));
SELECT setval('categories_id_seq',   (SELECT COALESCE(MAX(id), 0) FROM categories));
SELECT setval('products_id_seq',     (SELECT COALESCE(MAX(id), 0) FROM products));
SELECT setval('orders_id_seq',       (SELECT COALESCE(MAX(id), 0) FROM orders));
SELECT setval('order_items_id_seq',  (SELECT COALESCE(MAX(id), 0) FROM order_items));
SELECT setval('logistics_id_seq',    (SELECT COALESCE(MAX(id), 0) FROM logistics));
SELECT setval('after_sales_id_seq', (SELECT COALESCE(MAX(id), 0) FROM after_sales));
