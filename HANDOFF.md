# 交接文档 — 下一个 AI 从这里开始

> 生成时间：2026-06-01
> 当前阶段：Phase K B端入口 + 管理员权限检测完成 ✅ | 全量测试 135/135 通过 | frontend-shop Vite build ✅

---

## 项目概要

智能客服 Demo：FastAPI 电商后端 + LangGraph 多智能体客服系统 + React 电商前端 + 客服互联。

- **shop-service**（Docker, 端口 8001）：C 端/B 端 REST API + 内部 API + Redis 缓存 + 限流 + 调度器
- **Agent Service**（Docker, 端口 8000）：Supervisor + OrderAgent/LogisticsAgent/AfterSaleAgent
- **frontend-shop**（React + Vite, 构建为静态文件）：电商 SPA，6 个页面 + 客服悬浮窗
- **frontend**（React + Vite, 构建为静态文件 base=/chat/）：独立聊天机器人
- **Nginx**（Docker, 端口 80）：统一入口，反向代理（DNS resolver 已配置）
- **数据库**：PostgreSQL 15 + Redis 7

---

## 当前进度（只读概览）

| 接口组 | 总数 | 已实现 |
|--------|------|--------|
| 内部接口（AI 客服调用） | 12 | 12 |
| C 端接口（客户前端） | 19 | **19** ← 阶段 D 完成 |
| B 端接口（管理后台） | 12 | **12** ← 阶段 I 完成 |
| **合计** | **44** | **44** |

---

## 已完成：阶段 H 收尾 — #8 管理员订单激活 + 全量验收 ✅

> 最后一个占位端点 `GET /internal/admin/orders` 激活，项目 41/41 端点全线完工

### 新增/修改

| 文件 | 变更 | 说明 |
|------|------|------|
| `shop-service/routers/internal_future.py` | #8 激活 | 内部 Token 鉴权的全量订单列表，支持状态筛选 + 分页 |
| `shop-service/tests/test_api.py` | no_impl→功能测试 | 3 条新测试替换原来的 not_implemented 占位测试 |

### #8 接口说明

```
GET /internal/admin/orders?status=&page=1&page_size=20
  → 200 返回分页订单列表，含 items + user 信息
  → 与 B 端 GET /api/shop/admin/orders 逻辑一致，仅鉴权方式不同
```

---

## 已完成：阶段 H — 内部写入接口激活 ✅

> `shop-service/routers/internal_future.py` 三个占位接口激活

### 新增/修改

| 文件 | 变更 | 说明 |
|------|------|------|
| `shop-service/routers/internal_future.py` | 完整实现 #9/#10/#11 | 内部 Token 鉴权，不依赖购物车/JWT |
| `shop-service/tests/test_internal_write.py` | 新增 18 条测试 | 覆盖认证、创建、支付、取消全场景 |

### 接口说明

```
POST /internal/orders
  Body: { user_id, address, items: [{product_id, quantity}] }
  → 201 创建成功，扣减库存，返回完整订单

POST /internal/orders/{id}/pay
  Body: { user_id? }   (可选，传入则校验归属)
  → 200 支付成功（pending → paid）

POST /internal/orders/{id}/cancel
  Body: { user_id? }   (可选，传入则校验归属)
  → 200 取消成功（pending → cancelled），恢复库存
```

---

## 已完成：阶段 G — 前端 + Nginx + 全链路验收 ✅

> 电商前端 (React 18 + TypeScript + Vite 6) + Nginx 统一路由 + 客服互联 + E2E 测试

### 新增模块

| 模块 | 目录/文件 | 说明 |
|------|----------|------|
| 电商前端 | `frontend-shop/` | React SPA，6 页面：首页/商品详情/购物车/下单/登录/订单 |
| 客服互联 | `frontend-shop/src/components/ChatWidget.tsx` | 右下角悬浮按钮→内联聊天窗口，SSE 流式 |
| Nginx 配置 | `nginx/nginx.conf` + `conf.d/default.conf` | `/`→电商, `/chat/`→客服, API 反向代理 |
| E2E 测试 | `test_g_e2e.py` | 5 场景：购物全流程/聊天/SSE/错误/并发库存 |

### 启动方式

```bash
cd E:\高级实训资料\agent
# 启动全部服务
docker compose up -d

# 访问
# 电商前端: http://localhost/
# 客服前端: http://localhost/chat/
```

### 路由架构

```
Browser :80 → nginx:alpine
    /               → 电商前端（frontend-shop dist）
    /chat/          → 客服前端（frontend dist, base=/chat/）
    /chat/stream    → agent:8000（SSE 流式，proxy_buffering off）
    /conversations  → agent:8000（会话管理）
    /api/shop/*     → shop-service:8001（C/B 端 API）
    /health         → agent:8000
```

---

## 完整测试汇总

- ✅ 内部 API: 17/17（test_api.py）
- ✅ C 端: 57/57（test_c_api.py）
- ✅ B 端: 34/34（test_b_api.py）
- ✅ 基础设施: 13/13（test_f_infra.py）
- ✅ 内部写入: 15/15（test_internal_write.py）
- ✅ E2E: 5/5（test_g_e2e.py）
- ✅ **合计: 141（已执行 135）** ← 阶段 I 完成（后端 B10/B11/B12 新增无回归）

---

## 必读文件（按优先级排列）

### 🔴 一级 — 必须先读
1. **`E:\高级实训资料\agent\STATUS.md`** — 项目进度、接口表、修复记录
2. **`E:\高级实训资料\agent\shop-service\routers\c_endpoint.py`** — C端路由文件（19 个接口全部实现）
3. **`E:\高级实训资料\agent\shop-service\models.py`** — 所有 Pydantic 模型（请求/响应）

### 🟡 二级 — 开发时需要
4. **`E:\高级实训资料\agent\shop-service\init.sql`** — 6 张表 DDL + 种子数据（含序列同步）
5. **`E:\高级实训资料\agent\shop-service\database.py`** — `fetch_one()`, `fetch_all()`, `get_cursor()` 用法
6. **`E:\高级实训资料\agent\shop-service\auth.py`** — `get_current_user()` JWT + `get_admin_user()` 鉴权
7. **`E:\高级实训资料\agent\shop-service\domain\user.py`** — bcrypt/JWT 工具函数
8. **`E:\高级实训资料\agent\shop-service\cache.py`** — Redis 缓存
9. **`E:\高级实训资料\agent\shop-service\middleware.py`** — 限流 + 日志中间件

### 🟢 三级 — 参考
10. **`E:\高级实训资料\agent\docker-compose.yml`** — 统一编排（6 服务）
11. **`E:\高级实训资料\agent\nginx/conf.d/default.conf`** — Nginx 路由配置
12. **`E:\高级实训资料\agent\frontend-shop/src/App.tsx`** — 电商前端入口 + 路由（含 `/admin/*`）
13. **`E:\高级实训资料\agent\frontend-shop/src/components/ChatWidget.tsx`** — 客服互联组件
14. **`E:\高级实训资料\agent\test_g_e2e.py`** — E2E 全链路测试
15. **`E:\高级实训资料\agent\frontend-shop/src/api/admin.ts`** — Admin API 客户端（独立鉴权）
16. **`E:\高级实训资料\agent\frontend-shop/src/pages/admin/AdminLayout.tsx`** — Admin 布局（侧栏+路由出口）

---

## 工作流

```bash
# 1. 启动全部服务
cd E:\高级实训资料\agent
docker compose up -d

# 2. 仅启动基础设施
docker compose up -d postgres shop-db shop-redis

# 3. 运行测试
cd shop-service
docker compose exec -T shop-service python -m pytest tests/ -v

# 4. 构建前端
cd frontend-shop
npm run build

# 5. 查看日志
docker compose logs -f nginx
docker compose logs -f shop-service
```

---

## Phase H-2：高优先级优化 ✅（2026-06-01）

> 4 项高优先级优化，不改架构、不新增 API

### H2-1 — 缓存策略完善

| 事项 | 文件 | 说明 |
|------|------|------|
| TTL 可配置 | `.env` / `config.py` | `CACHE_TTL_PRODUCT=300` / `CACHE_TTL_PRODUCT_LIST=120` / `CACHE_TTL_CATEGORIES_TREE=1800` |
| 分类树缓存 | `cache.py` | `get_categories_tree()` Read-Through 模式，`categories:tree` key，30min TTL |
| CRUD 失效 | `b_endpoint.py` | B2/B3/B4 分类操作后调用 `invalidate_categories_cache()` |
| 命中率统计 | `cache.py` | `get_cache_stats()` 返回 `{hits, misses, hit_rate_pct}` 按命名空间 |

### H2-2 — 前端 UX 补齐

| 事项 | 文件 | 说明 |
|------|------|------|
| 统一 API 客户端 | `frontend-shop/src/api/client.ts` | `apiFetch<T>()` 自动注入 Bearer Token，401 → 清除登录态 → 跳转 `/login` |
| 全局登出事件 | `AuthContext.tsx` | 监听 `window.addEventListener('auth:logout')` |
| 购物车删除确认 | `Cart.tsx` | `window.confirm('确定要从购物车中移除「{name}」吗？')` |
| 退出登录确认 | `Navbar.tsx` | `window.confirm('确定要退出登录吗？')` |
| Admin 视觉区分 | `Navbar.tsx` + `App.css` | `.navbar-admin` deep navy 渐变 + 金色 badge「管理」 |
| 全页面 apiFetch | 6 个页面 | Home / Cart / Checkout / Orders / ProductDetail（移除直接 localStorage 读 token） |

### H2-3 — 日志结构化

| 事项 | 文件 | 说明 |
|------|------|------|
| RequestID 中间件 | `middleware.py` | `RequestIDMiddleware` 从 `X-Request-ID` 读/生成 UUID8，回写响应头 |
| RequestID 日志过滤 | `main.py` | `RequestIDFilter` 注入 `%(request_id)s` 到所有日志格式 |
| 调度器独立标记 | `scheduler.py` | logger name = `Scheduler`，grep `\[Scheduler\]` 快速定位 |
| 日志格式 | `main.py` | `%(asctime)s %(levelname)-7s [%(name)s] [%(request_id)s] %(message)s` |

### H2-4 — 限流策略差异化

| 事项 | 文件 | 说明 |
|------|------|------|
| C 端限流 | `middleware.py` | `/api/shop/*`（非 admin）→ 100/min |
| B 端限流 | `middleware.py` | `/api/shop/admin/*` → 300/min |
| 健康检查白名单 | `middleware.py` | `/health` 不纳入限流 |
| 配置项 | `.env` / `config.py` | `RATE_LIMIT_MAX=100` / `RATE_LIMIT_ADMIN_MAX=300` |
| 测试兼容 | `middleware.py` / `internal_future.py` | `reset_rate_limiters()` 重置 C+B 两个限流器 |

---

## Phase H-3：UI/UX 全面翻新 ✅（2026-06-01）

> 基于 UI/UX Pro Max 技能 — E-commerce Clean 设计系统，不改 API、不增页面

### H3-1 — 设计系统

| 事项 | 说明 |
|------|------|
| 颜色 | 主色 Emerald #059669 / CTA Orange #F97316 / 背景 Mint #ECFDF5 |
| 字体 | Rubik（Heading）+ Nunito Sans（Body），Google Fonts preconnect |
| 圆角 | sm 6px / md 10px / lg 16px / xl 20px / full 9999px |
| 阴影 | card / card-hover / nav / modal / btn / btn-cta 六级阴影体系 |
| 过渡 | fast 150ms / base 200ms / slow 300ms |

### H3-2 — 页面改动

| 文件 | 改动 |
|------|------|
| `index.html` | Google Fonts preconnect + import |
| `App.css` | 完整重写（~350 行），CSS 变量驱动，Design Tokens 集中管理 |
| `ChatWidget.tsx` | 全部 #1677ff → #059669，背景 Mint，渐变 header，绿色加载动画 |
| `Login.tsx` | 卡片化品牌设计，Hero 区 emoji 图标，表单 autocomplete 属性 |
| `Home.tsx` | Hero 渐变横幅 + 6 骨架屏卡片 + 空搜索结果提示 |
| `Cart.tsx` | `cart-empty` CSS class 空状态 + 去逛逛 CTA + `cart-item-image` class |
| `Orders.tsx` | `orders-empty` CSS class 空状态 + 去逛逛 CTA |

### H3-3 — UX 增强

- 骨架屏（pulse 动画，6 卡片占位）
- 空状态引导（购物车/订单为空 → 绿色按钮"去逛逛"）
- 卡片 hover 绿色发光边框 + `translateY(-4px)`
- 按钮 hover/active 状态（brightness + `scale(0.98)`）
- 焦点态 `:focus-visible` ring（3px rgba 绿）
- `prefers-reduced-motion` 全局禁用动画
- 消息提示 emoji 图标前缀（⚠️ ✅ ℹ️）

### H3-4 — 关键约定（新增）

- CSS 新增 class 均使用 `--color-*` 变量，不写硬编码颜色
- 导航栏 Cart badge 使用 `--color-cta`，弹出动画 `cartPopIn`
- 商品卡片 `:hover` 触发 `--shadow-card-hover` + `border-color: --color-primary-light`
- `prefers-reduced-motion: reduce` 全局 0.01ms 停用所有动画/过渡

**测试**：135/135 全量通过（无回归） | Vite build ✅ | Nginx 重启 ✅

---

## Phase I：B 端管理后台前端开发 ✅（2026-06-01）

> 基于 Phase E 的 9 个 B 端 API，补充 3 个缺失端点 + 完整 React Admin Dashboard SPA

### 后端新增（3 个端点）

| 端点 | 路由 | 说明 |
|------|------|------|
| B10 | `GET /api/shop/admin/categories` | 分类列表（平铺，前端构建树） |
| B11 | `GET /api/shop/admin/after-sales` | 售后列表（分页 + 状态筛选 + LEFT JOIN users） |
| B12 | `GET /api/shop/admin/dashboard` | 仪表盘统计（商品数/订单数/待处理售后/今日营收） |

### 前端新增模块

| 目录/文件 | 说明 |
|----------|------|
| `frontend-shop/src/types/admin.ts` | Admin 类型定义（AdminCategory、DashboardStats、AdminOrder 等 7 个 interface） |
| `frontend-shop/src/api/admin.ts` | Admin API 客户端（独立 `admin_token` localStorage key，401→自动跳转 `/admin/login`） |
| `frontend-shop/src/pages/admin/` | 7 个 Admin 页面组件（见下方路由表） |

### Admin 路由

```
/admin/login          → AdminLogin（独立鉴权，深色渐变 + 毛玻璃卡片）
/admin                → AdminGuard → AdminLayout（固定深色侧栏 240px ↔ 64px 可收折）
  /admin              → Dashboard（4 统计卡 + 快捷操作）
  /admin/categories   → Categories（树形表格 + 内联 CRUD）
  /admin/products     → Products（状态徽章 + 上下架切换）
  /admin/orders       → Orders（6 状态标签页 + 分页）
  /admin/after-sales  → AfterSales（通过/拒绝/完成操作）
```

### 全局改动

| 文件 | 改动 |
|------|------|
| `App.tsx` | 新增 6 条 `/admin/*` 路由 + `AdminGuard` 路由守卫 |
| `Navbar.tsx` | `role='admin'` 时显示 `⚙️ 管理后台` 金色链接 |
| `App.css` | +400 行 Admin CSS：侧栏/表格/徽章/标签页/模态框/分页/骨架屏 |

### Admin 登录

- URL: `http://localhost/admin/login`
- 账号: `admin@example.com`
- 密码: `password123`
- 服务: Nginx(:80) → shop-service(:8001)

### 关键技术决策

1. **独立鉴权**：Admin 使用 `admin_token` localStorage key，与 C 端 `auth_token` 完全隔离
2. **路由守卫**：`AdminGuard` 组件校验 token 有效性，无效→自动跳转登录页
3. **CSS 隔离**：Admin 页面通过 `useEffect` 添加 `body.admin-page` 类，CSS 隐藏 C 端 Navbar 和 ChatWidget
4. **分类树构建**：API 返回平铺列表，前端 `buildTree()` + `Map<number, TreeNode>` 实现 O(n) 树构建
5. **数据嵌套注意**：`apiFetch` 将 HTTP 响应体作为 `res.data`，后端返回 `{code, data}` → 实际数组在 `res.data.data`

### Admin 数据注意

- `adminFetch<T>()` 基 URL 为 `/api/shop/admin`，已含 Bearer Token
- Categories 直接从 `res.data` 获取（B10 返回 `{code, data: AdminCategory[]}`）
- Dashboard 返回 4 字段：`product_count`、`order_count`、`pending_after_sales`、`today_revenue`

---

## Phase J：C 端前端补齐 ✅（2026-06-01）

> 审计发现后端 19 个 C 端端点中有 6 个无对应前端页面，一次性补齐

### 新增页面（3 个）

| 页面 | 路由 | 覆盖端点 | 核心功能 |
|------|------|----------|----------|
| Profile | `/profile` | C4 `PUT /users/me/password` + C5 `PUT /users/me/address` | 个人资料展示、地址编辑、密码修改（双标签页） |
| OrderDetail | `/orders/:id` | C16 `GET /orders/{id}` + C17 `GET /logistics` + C18 `POST /after-sales` | 订单详情/商品明细/物流时间线/售后入口+记录/申请弹窗 |
| AfterSalesPage | `/after-sales` | C19 `GET /after-sales` | 所有售后记录表格（类型/状态标签/关联订单链接） |

### 全局改动

| 文件 | 改动 |
|------|------|
| `src/App.tsx` | 新增 3 条路由 |
| `src/components/Navbar.tsx` | 新增 `🛡️ 售后记录` 导航，用户名改为 `/profile` 链接 |
| `src/types/index.ts` | 新增 `Logistics` / `LogisticsNode` / `AfterSale` 类型 |
| `src/App.css` | +230 行新页面样式 |

### C 端路由全景

```
/ → Home           → 商品列表
/product/:id       → 商品详情
/cart              → 购物车
/checkout          → 结算
/login             → 登录/注册
/orders            → 订单列表
/orders/:id        → ⭐ 订单详情（物流+售后）
/profile           → ⭐ 个人中心（资料+密码+地址）
/after-sales       → ⭐ 售后记录
```

### 新增类型

```typescript
interface LogisticsNode { time, status, location }
interface Logistics { id, order_id, carrier?, tracking_no?, status, estimated_delivery?, nodes[], created_at }
interface AfterSale { id, order_id, type, reason?, status, refund_amount?, created_at }
```

### 数据注意

- C16 订单详情：直接返回 `OrderDetailData`（含 `items`），不走 `{ code, data }` 包装
- C17 物流：`GET /logistics?order_id=N`，`nodes` 为 JSONB，已自动解析
- C18 售后申请：`POST /after-sales` body `{ order_id, type, reason }`
- C19 售后列表：返回 `{ data: AfterSale[] }`，支持 `?order_id=` 筛选

---

## Phase K：B 端入口 + 管理员权限检测 ✅（2026-06-01）

> 标准电商系统的 B 端入口：登录时自动检测管理员身份，智能跳转 B 端；多处添加入口

### 改动文件

| 文件 | 改动内容 |
|------|----------|
| `src/context/AuthContext.tsx` | `login()`/`register()` 返回 `User`；admin 用户自动同步 `admin_token`；`logout()` 双清 |
| `src/pages/Login.tsx` | 新增 `👤 用户登录` / `🛡️ 管理员登录` 模式切换；管理员模式使用 admin API；智能跳转；互跳入口 |
| `src/components/Navbar.tsx` | Admin 用户：渐变胶囊按钮 `⚙️ 管理后台`；普通用户：C 端导航；未登录：灰色「管理」链接 |
| `src/pages/Home.tsx` | Admin 用户可见深色横幅：`🛡️ 管理后台 — 进入后台` |
| `src/App.css` | +150 行新样式（登录模式标签/btn-admin/横幅/Navbar 按钮） |

### 权限检测链

```
用户打开 /login
  ├─ 点击「管理员登录」Tab
  │   └─ POST /api/shop/admin/auth/login
  │       └─ SQL: WHERE email=? AND role='admin'  ← DB 层硬检测
  │           ├─ 非 admin → 401 "邮箱或密码错误"
  │           └─ admin → 返回 token → 存 admin_token → 跳 /admin
  │
  └─ 使用「用户登录」Tab（admin 账号也可走）
      └─ POST /api/shop/auth/login
          └─ SQL: WHERE email=? (不限 role)
              └─ user.role === 'admin' → 同步 admin_token → 跳 /admin
              └─ user.role !== 'admin' → 跳 /
```

### 入口点分布

| 位置 | 入口 | 可见条件 |
|------|------|----------|
| Login 页 | `🛡️ 管理员登录` Tab | 始终可见 |
| Login 页底部 | `管理员入口 →` | 始终可见 |
| Navbar（已登录 admin） | 绿色渐变胶囊按钮 `⚙️ 管理后台` | `user.role === 'admin'` |
| Navbar（未登录） | 灰色小字 `管理` | 始终可见 |
| 首页 | 深色横幅 `🛡️ 管理后台` | `user.role === 'admin'` |

### 管理员种子账号

| 邮箱 | 密码 | 角色 |
|------|------|------|
| `admin@example.com` | `password123` | `admin` |

> **注意**：测试用户 `user1@example.com` 的 role 为 `user`，无法通过 B 端登录或进入管理后台。

---

## 关键约定

- ✅ 完成后更新 `STATUS.md`，标记进度
- ✅ 写完测试确保通过（pytest -v）
- ✅ 新建测试文件放 `shop-service/tests/`
- ✅ 每次有意义的工作后追加 `.workbuddy/memory/YYYY-MM-DD.md`
- ❌ 不要删除 `.workbuddy` 目录
- ❌ 不要修改 `init.sql` 中已有的种子数据 id
- ⚠️ 修改代码后重建：`docker compose build <service> && docker compose up -d <service>`
