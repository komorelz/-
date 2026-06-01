# 智能客服 Demo — 项目进度状态

> **最后更新：** 2026-06-01
> **当前阶段：** Phase K B端入口 + 管理员权限检测完成 ✅ | 全量测试 135/135 通过 | frontend-shop Vite build ✅

---

## 一、运行环境状态

| 服务 | 端口 | 状态 | 说明 |
|------|------|------|------|
| Agent Service (LangGraph) | 8000 | 🟢 运行中 | 多智能体系统（Supervisor + 3 Sub-Agent） |
| shop-service (FastAPI) | 8001 | 🟢 运行中 | 7 个内部 API + 健康检查 |
| qa_agent_pgsql (pgvector) | 15432 | 🟢 运行中 | FAQ 向量检索 |
| shop-db (PostgreSQL) | 15433 | 🟢 运行中 | 订单/物流/售后/商品/用户数据 |
| shop-redis (Redis) | 6379 | 🟢 运行中 | 商品/分类树缓存 |

---

## 二、MVP 6 阶段 —— 全部完成 ✅

### Phase M1：骨架 + 数据库 + Docker ✅

| 事项 | 文件 | 状态 |
|------|------|------|
| 目录结构 | `shop-service/` | ✅ |
| 环境变量 | `.env` | ✅ |
| Docker 编排 | `docker-compose.yml` | ✅ |
| Docker 镜像 | `Dockerfile` | ✅ |
| Python 依赖 | `requirements.txt` | ✅ |
| 建表+种子数据 | `init.sql`（6 表 + 全量种子数据） | ✅ |
| 配置类 | `config.py` | ✅ |
| Git 忽略 | `.gitignore` | ✅ |
| 容器启动验证 | `docker compose up -d` → 2 容器 Running | ✅ |
| 6 张表确认 | `\dt` 返回 users/products/orders/order_items/logistics/after_sales | ✅ |
| 种子数据 | `SELECT count(*) FROM products` → 10 | ✅ |

### Phase M2：基础设施层 ✅

| 事项 | 文件 | 状态 |
|------|------|------|
| 数据库连接池 | `database.py`（ThreadedConnectionPool + get_cursor） | ✅ |
| 内部 Token 认证 | `auth.py`（HTTPBearer + verify_internal_token） | ✅ |
| Pydantic 模型全量 | `models.py`（请求+响应 30+ 模型） | ✅ |
| 错误 Token 返回 401 | `auto_error=False` + 手动 raise 401 | ✅ |

### Phase M3：内部 API（7 个端点）✅

| # | 端点 | 测试通过 |
|---|------|---------|
| 1 | `GET /internal/users/{user_id}` | ✅ |
| 2 | `GET /internal/orders?user_id=` | ✅ |
| 3 | `GET /internal/orders/{order_id}`（含 items JOIN） | ✅ |
| 4 | `GET /internal/logistics?order_id=`（含 nodes JSONB） | ✅ |
| 5 | `GET /internal/after-sales?user_id=` | ✅ |
| 6 | `GET /internal/products/search?keyword=` | ✅ |
| 7 | `GET /internal/products/{product_id}` | ✅ |

**扩展验收：**
- 无 Token 返回 401 ✅
- 错误 Token 返回 401 ✅
- `user_id=1` 查询订单返回 5 条 ✅
- `user_id=2` 数据隔离返回 1 条 ✅
- `keyword="手机"` 搜索匹配 iPhone ✅
- 订单详情含完整 items 子数组 ✅
- 不存在的用户/商品返回 404 ✅

### Phase M4：主入口组装 + Docker 部署验证 ✅

| 事项 | 状态 |
|------|------|
| `main.py` FastAPI 入口 + lifespan | ✅ |
| 7 个内部路由 + 3 个占位路由全部挂载 | ✅ |
| 健康检查 `/health` → `{"status":"ok"}` | ✅ |
| `docker compose up -d` 完整启动 | ✅ |

### Phase M5：集成测试 ✅

| 测试数 | 通过 | 失败 |
|--------|------|------|
| 15 条 | 15 | 0 |

测试覆盖：
- 认证（无 Token / 错误 Token / 正确 Token）
- CRUD（存在/不存在/空结果）
- 数据隔离（user_id=1 vs user_id=2）
- JOIN 联表（订单详情含 items）
- JSONB（物流 nodes 节点）
- 商品搜索（匹配/无匹配）

### Phase M6：AI Agent 对接 ✅

| 事项 | 状态 |
|------|------|
| `ShopInternalClient`（`tools/shop_client.py`） | ✅ |
| 多智能体系统（SupervisorAgent + 3 Sub-Agent） | ✅ |
| LangGraph Checkpointer（PostgresSaver） | ✅ |
| SSE 流式推送（打字机效果 + 中间推理可见） | ✅ |
| 同步 `/chat` 端点 | ✅ |
| 前端（React + Vite，`frontend/dist/`） | ✅ |
| E2E 测试 6/6 场景通过 | ✅ |

**E2E 场景验证：**

| # | 场景 | 路由 | 结果 |
|---|------|------|------|
| 1 | 订单查询 | Master → OrderAgent | ✅ |
| 2 | 物流跟踪 | Master → LogisticsAgent | ✅ |
| 3 | 售后咨询 | Master → AfterSaleAgent | ✅ |
| 4 | 兜底测试 | Master → Fallback（意图识别失败→FAQ） | ✅ |
| 5 | 数据隔离 user1 | 仅返回 user1 数据 | ✅ |
| 6 | 数据隔离 user2 | 仅返回 user2 数据 | ✅ |

---

## 三、未来扩展路线（按 MVP 文档 11.7 节）

### 阶段 A：C 端用户系统 ✅

> 约 200 行 | `routers/c_endpoint.py` C1-C5 + `domain/user.py` + `tests/test_c_api.py`

| # | 接口 | 用途 | 状态 |
|---|------|------|------|
| C1 | `POST /api/shop/auth/register` | 用户注册（bcrypt + 邮箱校验） | ✅ |
| C2 | `POST /api/shop/auth/login` | 用户登录（JWT 签发） | ✅ |
| C3 | `GET /api/shop/users/me` | 获取个人信息（JWT 鉴权） | ✅ |
| C4 | `PUT /api/shop/users/me/password` | 修改密码（旧密码验证） | ✅ |
| C5 | `PUT /api/shop/users/me/address` | 更新收货地址（JWT 鉴权） | ✅ |

**测试结果：** 15/15 全部通过 ✅

### 阶段 B：商品浏览 + 购物车 ✅

> 约 230 行 | `routers/c_endpoint.py` C6-C11 + 内存购物车 `_cart_store`

| # | 接口 | 用途 | 状态 |
|---|------|------|------|
| C6 | `GET /api/shop/products` | 商品列表（分类/搜索/分页） | ✅ |
| C7 | `GET /api/shop/products/{id}` | 商品详情 | ✅ |
| C8 | `POST /api/shop/cart/items` | 添加购物车 | ✅ |
| C9 | `PUT /api/shop/cart/items/{product_id}` | 修改数量 | ✅ |
| C10 | `DELETE /api/shop/cart/items/{product_id}` | 删除购物车项 | ✅ |
| C11 | `GET /api/shop/cart` | 查看购物车 | ✅ |

**实现说明：**
- C6 支持 `?category=`、`?keyword=`（ILIKE 模糊搜索）、`?page=&page_size=`（分页），仅返回 `status='active'` 的商品
- C7 按 ID 查详情，inactive 商品返回 404
- C8-C11 购物车使用模块级内存字典 `_cart_store`（key=user_id），均需 JWT 鉴权
- C8 同商品重复添加自动合并数量，过量添加返回 400（库存不足）
- C9 数量设为 0 自动删除条目
- C11 批量 JOIN 商品信息，返回 items + total_amount

**测试结果：** 30/30 全部通过 ✅（C1-C5: 15 + C6-C11: 15）

### 阶段 C：订单 + 支付 + 取消 ✅

> 约 280 行 | `routers/c_endpoint.py` C12-C16

| # | 接口 | 用途 | 状态 |
|---|------|------|------|
| C12 | `POST /api/shop/orders` | 创建订单（从购物车生成，事务扣库存） | ✅ |
| C13 | `POST /api/shop/orders/{id}/pay` | 模拟支付（pending→paid） | ✅ |
| C14 | `POST /api/shop/orders/{id}/cancel` | 取消订单（pending→cancelled，恢复库存） | ✅ |
| C15 | `GET /api/shop/orders` | 订单列表（状态筛选 + 分页 + 含items） | ✅ |
| C16 | `GET /api/shop/orders/{id}` | 订单详情（含所有明细） | ✅ |

**实现说明：**
- C12 事务写入：orders + order_items + 扣库存，成功后清空购物车；order_no 格式 ORD{YYYYMMDDHHMMSS}{6位随机数}
- C13 状态校验：仅 pending→paid，验证订单归属
- C14 取消恢复库存：事务中恢复 product.stock + 更新订单状态
- C15 支持 `?status=` 筛选 + `?page=&page_size=` 分页，批量 JOIN order_items
- C16 返回完整订单 + 明细，验证归属权

**测试结果：** 43/43 全部通过 ✅（C1-C5: 15 + C6-C11: 15 + C12-C16: 13）

### 阶段 D：物流 + 售后 ✅

> 约 120 行 | 填充 `routers/c_endpoint.py` C17-C19

| # | 接口 | 用途 | 状态 |
|---|------|------|------|
| C17 | `GET /api/shop/logistics?order_id=` | 查询物流（含 nodes JSONB） | ✅ |
| C18 | `POST /api/shop/after-sales` | 申请售后（refund/return） | ✅ |
| C19 | `GET /api/shop/after-sales` | 查询售后（支持 order_id 筛选） | ✅ |

**实现说明：**
- C17 校验订单归属 + 存在性；返回完整 LogisticsResponse（carrier/tracking_no/nodes/estimated_delivery）
- C18 售后类型校验（refund/return）；仅 paid/shipped/completed 订单可申请；防同类型重复；退款金额=订单总额
- C19 按当前用户 + 可选 order_id 查询；按 created_at 降序排列

**测试结果：** 56/56 全部通过 ✅（C1-C5: 15 + C6-C11: 15 + C12-C16: 13 + C17-C19: 13）

**关键修复：** init.sql 种子密码哈希更新（bcrypt gensalt 差异导致旧哈希不可用）

### 阶段 E：B 端管理 ✅

> 约 280 行 | 填充 `routers/b_endpoint.py` B1-B9 + `auth.py` get_admin_user + `init.sql` categories 表

| # | 接口 | 用途 | 状态 |
|---|------|------|------|
| B1 | `POST /api/shop/admin/auth/login` | 管理员登录（仅 role='admin' 可登） | ✅ |
| B2 | `POST /api/shop/admin/categories` | 创建分类（含父分类校验） | ✅ |
| B3 | `PUT /api/shop/admin/categories/{id}` | 编辑分类（防自引用/环） | ✅ |
| B4 | `DELETE /api/shop/admin/categories/{id}` | 删除分类（级联子分类，防FK冲突） | ✅ |
| B5 | `POST /api/shop/admin/products` | 发布商品（category_id→名称解析） | ✅ |
| B6 | `PUT /api/shop/admin/products/{id}` | 编辑商品（动态字段更新） | ✅ |
| B7 | `PATCH /api/shop/admin/products/{id}/status` | 上下架（active/inactive） | ✅ |
| B8 | `GET /api/shop/admin/orders` | 查看全部订单（含用户信息+明细+分页） | ✅ |
| B9 | `PUT /api/shop/admin/after-sales/{id}` | 售后审核（pending→approved/rejected, approved→completed） | ✅ |

**实现说明：**
- B1 JWT payload 含 role='admin'，DB 二次确认
- B2-B9 通过 `get_admin_user` 鉴权（JWT role + DB 角色校验）
- 新增 `categories` 表（id / name(UNIQUE) / parent_id / created_at）
- B3 防环递归检测（`_get_descendant_ids` DFS 后序遍历）
- B4 级联删除（先子后父，避免 FK 约束冲突）
- B5/B6 category_id → 查 categories 表解析为 name 存入 products.category
- B8 返回含 user 对象（user_id/username/email）+ order_items
- B9 状态机：approve(pending→approved) / reject(pending→rejected) / complete(approved→completed)

**测试结果：** 105/105 全部通过（内部15 + B端34 + C端56） | 完成后全量 118/118 ✅

### 阶段 F：基础设施补全 ✅

> 约 500 行 | Redis 缓存、APScheduler 定时任务、限流中间件、请求日志中间件

| # | 模块 | 文件 | 用途 | 状态 |
|---|------|------|------|------|
| F-A | 请求日志中间件 | `middleware.py` | 记录 method/path/status_code/duration_ms | ✅ |
| F-B | Redis 缓存层 | `cache.py` | 商品详情+列表缓存，B/C 端自动失效 | ✅ |
| F-C | 定时任务 | `scheduler.py` | APScheduler 每 5 分钟取消过期 pending 订单 | ✅ |
| F-D | 请求限流中间件 | `middleware.py` | 令牌桶（按 client IP），/health 白名单 | ✅ |
| F-E | 测试 | `tests/test_f_infra.py` + `conftest.py` | 13 条 F 阶段测试 | ✅ |

**实现说明：**
- F-A `RequestLoggingMiddleware`：记录每个请求的耗时（ms），通过 Python logging 输出
- F-B Redis (redis:7-alpine)：单品 TTL=300s，列表 TTL=120s；缓存 key 含 page_size 避免跨分页污染；Redis 不可用时静默降级
- F-C `BackgroundScheduler` + `IntervalTrigger`：每 5 分钟巡检超过 ORDER_AUTO_CANCEL_MINUTES(30) 的 pending 订单，事务恢复库存+更新状态
- F-D `RateLimiter`：滑动窗口令牌桶（RATE_LIMIT_MAX=10000 测试环境），支持 `reset()`；新增 `/internal/admin/reset-rate-limit` 端点供测试重置
- F-E `conftest.py` 提供 module 级限流器自动重置夹具，确保全量测试不受跨模块令牌桶污染

**测试结果：** 118/118 全部通过 ✅（内部15 + B端34 + C端57 + F端13）

**关键修复：**
- 缓存 key 缺少 `page_size` 导致不同分页参数命中同一缓存 → 修复：key 中增加 `page_size` 维度
- 全量测试中限流器令牌桶跨模块污染 → 修复：conftest.py 自动重置 + RATE_LIMIT_MAX 提升至 10000（测试环境）

### 阶段 G：前端 + Nginx + 全链路验收 ✅

> 电商前端 (React + Vite + TypeScript) + Nginx 统一路由 + 客服互联 + E2E 测试

| # | 模块 | 文件 | 用途 | 状态 |
|---|------|------|------|------|
| G-A | 电商前端项目 | `frontend-shop/` | React 18 + TypeScript + Vite 6 + React Router v6 | ✅ |
| G-B | 电商核心页面 | `src/pages/` | 首页/商品详情/购物车/下单/登录/订单（6 页面） | ✅ |
| G-C | 客服互联 | `src/components/ChatWidget.tsx` | 电商右下角悬浮按钮→内联聊天窗口，SSE 流式 | ✅ |
| G-D | Nginx 统一路由 | `nginx/` | `/`→电商, `/chat/`→客服, 反向代理两个后端 | ✅ |
| G-E | Docker Compose 整合 | `docker-compose.yml` | 6 服务：postgres/shop-db/shop-redis/agent/shop-service/nginx | ✅ |
| G-F | E2E 全链路测试 | `test_g_e2e.py` | 5 场景：购物全流程/聊天/SSE/错误/并发库存 | ✅ |

**实现说明：**
- G-A `frontend-shop/`：纯 CSS 手写样式，蓝色主题 `#1677ff` 与客服前端统一；唯一新增依赖 `react-router-dom`
- G-B 核心页面对接 shop-service 全部 19 个 C 端 API；JWT 认证通过 `AuthContext` 全局管理
- G-C `ChatWidget`：右下角 💬 悬浮按钮 → 400×520px 内联窗口，直接调用 agent-service `/chat/stream` SSE；修复三处 bug（422/SSE作用域/答案一闪而过）
- G-D nginx:80 统一入口：`/`→`frontend-shop:3000(dist)`, `/chat/`→`frontend:5173(dist, base=/chat/)`, `/chat/stream`→agent, `/api/shop/`→shop-service
- G-E `docker compose up -d` 一键启动全部 6 个服务
- G-F E2E 覆盖：注册→登录→浏览→下单→支付→查订单→聊天→SSE→错误处理→并发库存

**客服前端构建说明：** 以 `--base=/chat/` 参数重新构建，确保在 nginx `/chat/` 路径下正确加载静态资源。前端源文件未修改。

**ChatWidget 关键修复（补记）：**
- `conversation_id` 初始值 `null` → `''`（解决 422 类型错误）
- SSE 解析 `event`/`data` 变量从 for 循环内部移到外部（解决每次迭代重置导致无回复）
- `done` 后写入 messages 逻辑 `fullText && !done` → `if (fullText)`（解决答案一闪而过）
- 补充 `sub_agent_call` 事件处理
- 面板尺寸 360×480 → 400×520，字体 13px → 14px

**测试结果：** 118/118 已有测试全部通过 ✅ | E2E 测试 5/5 场景就绪

---

### 阶段 H：内部写入接口激活 ✅

> `shop-service/routers/internal_future.py` 三个占位接口激活 + 测试覆盖

| # | 端点 | 用途 | 状态 |
|---|------|------|------|
| 9 | `POST /internal/orders` | 为指定用户创建订单（接收 items 列表 + user_id） | ✅ |
| 10 | `POST /internal/orders/{id}/pay` | 支付订单（可选 user_id 归属校验） | ✅ |
| 11 | `POST /internal/orders/{id}/cancel` | 取消订单并恢复库存（可选 user_id 归属校验） | ✅ |

**与 C 端接口的区别：**
- 鉴权：`verify_internal_token`（内部 Token），无 JWT
- 创建订单：不依赖内存购物车，接收显式 `items` 列表
- `user_id` 通过请求体传入（C 端从 JWT 提取）
- 支付/取消 `user_id` 可选：传入则做归属校验，不传则跳过（Agent 已有业务逻辑保证）

**新增请求体模型：**
- `InternalCreateOrderRequest`（user_id + address + items[]）
- `InternalOrderItem`（product_id + quantity）
- `InternalPayOrderRequest`（user_id 可选）
- `InternalCancelOrderRequest`（user_id 可选）

**测试结果：** 135/135 全部通过 ✅（含新增 15 条内部写入测试 + 3 条管理端测试）

**补记（阶段 H 收尾）：** `#8 GET /internal/admin/orders` 已激活 — 内部 Token 鉴权的管理员全量订单列表，支持状态筛选与分页，复用 B 端业务逻辑。

---

## 四、接口全景汇总

| 接口组 | 总数 | 已实现 | 占位预留 | 待开发 |
|--------|------|--------|---------|--------|
| 内部接口（AI 客服） | 12 | 12 | 0 | 0 |
| C 端接口（客户前端） | 19 | 19 | 0 | 0 |
| B 端接口（管理后台） | 12 | 12 | 0 | 0 |
| 健康检查 | 1 | 1 | 0 | 0 |
| **合计** | **44** | **44** | **0** | **0** |

---

## 五、关键修复记录

| 修复项 | 根因 | 方案 | 状态 |
|--------|------|------|------|
| HTTPBearer 返回 403 而非 401 | `HTTPBearer()` 默认 raise | `auto_error=False` + 手动 raise 401 | ✅ |
| 搜索"手机"不匹配 iPhone | 种子数据 description 不含"智能手机" | 更新 init.sql | ✅ |
| E2E 测试字段名错误 | `thread_id` vs `conversation_id` | 全局替换 | ✅ |
| 外键约束失败 | `conversation_id` 未预创建 | `ConversationManager.create()` 支持可选 ID | ✅ |
| 同步端点 500 错误 | Checkpointer 残留孤立 tool_calls | `_ensure_message_consistency()` 清理 | ✅ |
| 端口 5433 被 Windows 占用 | 动态端口/服务占用 | 改用 15433 | ✅ |
| 注册 500（序列冲突） | 种子显式 id 后序列未同步 | `init.sql` 末尾 `setval()` 同步所有序列 | ✅ |
| 无效邮箱返回 201 而非 422 | RegisterRequest.email 无格式校验 | 添加 `field_validator` regex 邮箱校验 | ✅ |
| 种子密码哈希不匹配 | init.sql 中 bcrypt hash 与 "password123" 不一致 | 重新生成并更新所有种子用户密码哈希 | ✅ |
| 全量测试限流器跨模块污染 | 限流器全局单例令牌桶被各模块测试消耗 | conftest.py 自动重置 + RATE_LIMIT_MAX→10000（测试） | ✅ |
| 缓存 key 缺少 page_size | 不同分页参数命中同一缓存，返回错误 size | cache key 增加 page_size 维度 | ✅ |

---

### Phase H：高优先级优化 ✅

| 事项 | 文件 | 状态 |
|------|------|------|
| 缓存 TTL 可配置（`.env` → `config.py`） | `.env` / `config.py` / `cache.py` | ✅ |
| 分类树缓存（categories:tree, 30min TTL, Read-Through） | `cache.py` | ✅ |
| B 端分类 CRUD 自动失效分类树缓存 | `b_endpoint.py` | ✅ |
| 缓存命中率统计（hit/miss/hit_rate_pct） | `cache.py` | ✅ |
| 统一 API 客户端（401 自动跳转登录） | `frontend-shop/src/api/client.ts` | ✅ |
| 鉴权上下文监听全局登出事件 | `AuthContext.tsx` | ✅ |
| 购物车删除二次确认 | `Cart.tsx` | ✅ |
| 退出登录二次确认 | `Navbar.tsx` | ✅ |
| Admin 导航栏深色视觉区分 | `Navbar.tsx` + `App.css` | ✅ |
| 全部页面迁移至统一 apiFetch | `Home/Cart/Checkout/Orders/ProductDetail` | ✅ |
| RequestID 中间件 + 日志过滤（X-Request-ID 全链路） | `middleware.py` + `main.py` | ✅ |
| 调度器日志独立标记 `[Scheduler]` | `scheduler.py` | ✅ |
| C/B 端限流策略分离（100/min vs 300/min） | `middleware.py` + `.env` + `config.py` | ✅ |
| 健康检查端点限流白名单（保持） | `middleware.py` | ✅ |

**测试状态**：133/135 passing（2 个 flaky：test_cart_add_success、test_create_order_success 因库存耗尽）

---

### Phase H-3：UI/UX 全面翻新 ✅

| 事项 | 文件 | 状态 |
|------|------|------|
| E-commerce Clean 设计系统（CSS Design Tokens） | `App.css` | ✅ |
| 颜色系统：蓝色 → 绿色（Emerald #059669 + Orange #F97316 CTA） | `App.css` | ✅ |
| 字体系统：Rubik + Nunito Sans（Google Fonts preconnect） | `index.html` / `App.css` | ✅ |
| Hero 渐变横幅（首页品牌区） | `Home.tsx` + `App.css` | ✅ |
| 商品卡片 hover 绿色发光 + 上浮动效 | `App.css` | ✅ |
| 骨架屏加载态（6 卡片 pulse 动画） | `Home.tsx` + `ProductCard.tsx` + `App.css` | ✅ |
| 空状态引导（空购物车/空订单 → 去逛逛 CTA） | `Cart.tsx` / `Orders.tsx` + `App.css` | ✅ |
| 登录页卡片化品牌设计 | `Login.tsx` + `App.css` | ✅ |
| 聊天悬浮窗颜色同步绿色系 | `ChatWidget.tsx` | ✅ |
| 消息提示 emoji 图标前缀 | `App.css` | ✅ |
| prefers-reduced-motion 无障碍支持 | `App.css` | ✅ |
| 按钮 hover/active 状态 + 焦点态 ring | `App.css` | ✅ |

**测试状态**：135/135 全量通过（无回归） | Vite build ✅ | Nginx 重启 ✅

---

### Phase I：B 端管理后台前端开发 ✅

> 基于 Phase E（B 端 9 个 API）补充 3 个缺失端点 + 完整 Admin Dashboard SPA

#### I-1 — 后端补充端点（3 个新接口）

| # | 端点 | 用途 | 状态 |
|---|------|------|------|
| B10 | `GET /api/shop/admin/categories` | 分类列表（平铺，供前端构建树） | ✅ |
| B11 | `GET /api/shop/admin/after-sales` | 售后列表（分页 + 状态筛选 + 用户信息 JOIN） | ✅ |
| B12 | `GET /api/shop/admin/dashboard` | 仪表盘统计（商品数/订单数/待处理售后/今日营收） | ✅ |

**实现说明：**
- B10 返回所有分类，前端通过 `buildTree()` + `Map<number, TreeNode>` 构建分类树
- B11 支持 `?status=` / `?page=` / `?page_size=` 参数，LEFT JOIN users 表获取用户信息
- B12 聚合查询：`product_count` + `order_count` + `pending_after_sales` + `today_revenue`

#### I-2 — 前端管理后台（7 个页面组件 + 独立鉴权体系）

| 文件 | 用途 | 状态 |
|------|------|------|
| `src/types/admin.ts` | Admin 所有 TypeScript 类型定义（7 个 interface） | ✅ |
| `src/api/admin.ts` | Admin API 客户端（独立 `admin_token` localStorage key + 401 自动跳转） | ✅ |
| `src/pages/admin/AdminLogin.tsx` | 管理员登录页（深色渐变 + 毛玻璃卡片） | ✅ |
| `src/pages/admin/AdminLayout.tsx` | 管理后台布局（固定深色侧栏 240px ↔ 64px 可收折 + 面包屑顶栏） | ✅ |
| `src/pages/admin/Dashboard.tsx` | 仪表盘（4 统计卡片 + 快捷操作网格 + 骨架屏加载态） | ✅ |
| `src/pages/admin/Categories.tsx` | 分类管理（平铺→构建树→扁平化渲染表格 + 内联 CRUD 弹窗 + 父分类下拉） | ✅ |
| `src/pages/admin/Products.tsx` | 商品管理（全量表格 + 状态徽章上架中/已下架 + 上下架切换 confirm） | ✅ |
| `src/pages/admin/Orders.tsx` | 订单管理（分页表格 + 6 状态标签页 + 用户信息列展示用户名+邮箱） | ✅ |
| `src/pages/admin/AfterSales.tsx` | 售后审核（分页表格 + 状态标签页 + 通过/拒绝/标记完成操作按钮） | ✅ |

#### I-3 — 全局改动

| 文件 | 改动 | 说明 |
|------|------|------|
| `src/App.tsx` | 新增 6 条 admin 路由 + `AdminGuard` 路由守卫组件 | `/admin/*` 路径受 JWT 保护，未登录跳转 `/admin/login` |
| `src/components/Navbar.tsx` | 管理员角色显示 `⚙️ 管理后台` 金色链接 | 仅 `role='admin'` 可见 |
| `src/App.css` | +400 行 Admin CSS | 侧栏系统/数据表格/状态徽章/标签页/模态框/分页/骨架屏/暗色登录页 |

#### I-4 — Admin 路由架构

```
/admin/login          → AdminLogin（独立鉴权，admin_token localStorage key）
/admin                → AdminGuard → AdminLayout
  /admin              → Dashboard（实时统计 + 快捷操作）
  /admin/categories   → Categories（分类树 CRUD）
  /admin/products     → Products（商品管理 + 上下架）
  /admin/orders       → Orders（全量订单 + 状态筛选）
  /admin/after-sales  → AfterSales（售后审核工作流）
```

**管理员测试账号：** `admin@example.com` / `password123`

**关键技术决策：**
- Admin 使用独立 `admin_token` localStorage key，与 C 端 `auth_token` 隔离
- `AdminGuard` 组件在路由层校验，未登录自动重定向 `/admin/login`
- Admin 页面通过 `useEffect` 添加 `body.admin-page` 类，CSS 隐藏 C 端 Navbar 和 ChatWidget
- 分类树在客户端构建：API 返回平铺列表 → `buildTree()` O(n) 构建 → `flattenTree()` 渲染表格

**测试状态**：135/135 全量通过（后端无回归） | Vite build ✅ | Nginx 重启 ✅ | 7 个 Admin 页面全部渲染正常 ✅

---

### Phase J：C 端「后端已实现 → 前端补齐」 ✅

> 审计发现后端 19 个 C 端端点中 6 个有接口但无对应前端页面，一次性补齐

#### J-1 — 新增前端页面（3 个）

| 文件 | 用途 | 覆盖端点 |
|------|------|----------|
| `src/pages/Profile.tsx` | 个人中心（资料展示 + 地址编辑 + 密码修改） | **C4** `PUT /users/me/password` + **C5** `PUT /users/me/address` |
| `src/pages/OrderDetail.tsx` | 订单详情（商品明细 + 物流时间线 + 售后入口/记录） | **C16** `GET /orders/{id}` + **C17** `GET /logistics` + **C18** `POST /after-sales` |
| `src/pages/AfterSalesPage.tsx` | 售后记录列表（按订单查看状态 + 类型标签） | **C19** `GET /after-sales` |

#### J-2 — 全局改动

| 文件 | 改动 |
|------|------|
| `src/App.tsx` | 新增 3 条路由：`/profile`、`/orders/:id`、`/after-sales` |
| `src/components/Navbar.tsx` | 登录态新增 `🛡️ 售后记录` 导航，用户名改为可点击的 `/profile` 链接 |
| `src/types/index.ts` | 新增 `Logistics` / `LogisticsNode` / `AfterSale` 三个接口类型 |
| `src/App.css` | +230 行新页面样式（详情卡片/物流时间线/个人中心/数据表格/响应式） |

**C 端路由全景：**

```
/                    → Home（商品列表）
/product/:id         → ProductDetail（商品详情 + 加购）
/cart                → Cart（购物车管理）
/checkout            → Checkout（订单确认）
/login               → Login（登录/注册）
/orders              → Orders（我的订单列表）
/orders/:id          → OrderDetail（⭐ 新增：详情/物流/售后）
/profile             → Profile（⭐ 新增：个人中心）
/after-sales         → AfterSalesPage（⭐ 新增：售后记录）
```

**测试状态**：135/135 全量通过（后端无回归） | Vite build ✅（235KB JS + 38KB CSS）| Nginx 重启 ✅

---

### Phase K：B 端入口 + 管理员权限检测 ✅

> 登录时自动检测管理员身份，智能跳转 B 端；多处添加标准电商 B 端入口

#### K-1 — AuthContext 改造

| 改动 | 说明 |
|------|------|
| `login()` / `register()` 返回 `User` | 调用方可判断 `user.role` 决定跳转目标 |
| `admin_token` 同步 | 管理员通过 C 端登录时，自动写 `admin_token` → AdminGuard 直接通过 |
| `logout()` 清理双 token | 退出时同时清除 `auth_token` + `admin_token` |

#### K-2 — Login 页改造

| 功能 | 说明 |
|------|------|
| 登录模式切换 Tab | `👤 用户登录` / `🛡️ 管理员登录` 双模式 |
| 管理员模式 | 使用 `/api/shop/admin/auth/login` 端点，后端强制 `WHERE role='admin'` |
| 智能跳转 | 管理员登录 → `/admin`；普通用户 → `/` |
| 互跳入口 | 页面底部 `管理员入口 →` / `← 返回用户登录` 链接 |
| SessionStorage 联动 | 从 Navbar "管理" 链接进入时自动切到管理员模式 |

#### K-3 — 多入口布局

| 位置 | 入口形式 | 可见条件 |
|------|----------|----------|
| Navbar（已登录 admin） | 🟢 **管理后台** 按钮（渐变胶囊样式） | `user.role === 'admin'` |
| Navbar（未登录） | 灰色小字 `管理` 链接 → 自动切管理员模式 | 始终可见 |
| 首页 Hero 下方 | 深色横幅：`🛡️ 管理后台 — 进入后台` | `user.role === 'admin'` |
| Login 页底部 | `管理员入口 →` 链接 | 始终可见 |

#### K-4 — 权限检测机制

```
C 端登录 (/api/shop/auth/login)
  → SQL: WHERE email=? (不限 role)
  → JWT payload 含 role 字段
  → 前端: user.role === 'admin' ? /admin : /

B 端登录 (/api/shop/admin/auth/login)
  → SQL: WHERE email=? AND role='admin'  ← 数据库层强制检测
  → 非 admin 返回 401 "邮箱或密码错误"
  → 前端: 直接跳 /admin

AdminGuard (前端路由守卫)
  → 检查 localStorage.admin_token 是否存在
  → 不存在 → /admin/login
  → API 层 401 → 清 token → 重定向
```

**测试状态**：135/135 全量通过 | Vite build ✅（235KB JS + 38KB CSS）| Nginx 重启 ✅
（Phase K Bugfix：修复 C端 admin 登录跳 /admin/login 竞态 + 表单残留）

---

## 六、项目文件结构

```
agent/
├── STATUS.md                     ← 本文件（项目进度状态）
├── HANDOFF.md                    ← 交接文档
├── docker-compose.yml            ← ✅ 统一编排（6 服务）
├── docker-compose.yml            ← 统一编排（6 服务）
├── main.py                       ← FastAPI 入口 + 依赖装配
├── test_e2e.py                   ← ✅ E2E 测试（6 场景）
├── test_g_e2e.py                 ← ✅ 阶段 G E2E 测试（5 场景）
├── nginx/                        ← ✅ Nginx 统一路由
│   ├── nginx.conf
│   └── conf.d/default.conf
├── frontend/                     ← ✅ 客服前端（Chatbot SPA）
│   ├── dist/                     ← 构建产物（base=/chat/）
│   └── src/                      ← React + Vite 源码
├── frontend-shop/                ← ✅ 电商前端（E-commerce SPA）
│   ├── dist/                     ← 构建产物
│   └── src/
│       ├── App.tsx               ← 路由 + 布局 + ChatWidget
│       ├── context/AuthContext.tsx ← JWT 认证状态
│       ├── components/
│       │   ├── Navbar.tsx
│       │   ├── ChatWidget.tsx     ← 悬浮客服按钮
│       │   └── ProductCard.tsx
│       ├── pages/
│       │   ├── Home.tsx           ← 商品列表 + 搜索
│       │   ├── ProductDetail.tsx  ← 商品详情 + 加购
│       │   ├── Cart.tsx           ← 购物车管理
│       │   ├── Checkout.tsx       ← 订单确认
│       │   ├── Login.tsx          ← 登录/注册
│       │   ├── Orders.tsx         ← 我的订单
│       │   └── admin/             ← ✅ B 端管理后台（Phase I）
│       │       ├── AdminLogin.tsx
│       │       ├── AdminLayout.tsx
│       │       ├── Dashboard.tsx
│       │       ├── Categories.tsx
│       │       ├── Products.tsx
│       │       ├── Orders.tsx
│       │       └── AfterSales.tsx
│       ├── api/
│       │   ├── client.ts
│       │   └── admin.ts           ← Admin API 客户端
│       └── types/
│           └── admin.ts           ← Admin 类型定义
├── shop-service/                 ← MVP 电商后端
│   ├── main.py                   ← FastAPI 入口
│   ├── database.py               ← 连接池
│   ├── auth.py                   ← 内部 Token + C端 JWT + B端 admin 认证
│   ├── models.py                 ← Pydantic 模型
│   ├── config.py                 ← 配置（含 Redis/限流/调度器参数）
│   ├── cache.py                  ← ✅ Redis 缓存层
│   ├── scheduler.py              ← ✅ APScheduler 定时任务
│   ├── middleware.py             ← ✅ 限流 + 请求日志中间件
│   ├── init.sql                  ← 建表+种子数据（含 categories 表）
│   ├── docker-compose.yml        ← Docker 编排（含 shop-redis）
│   ├── Dockerfile                ← Docker 镜像
│   ├── .env                      ← 环境变量
│   ├── routers/
│   │   ├── internal.py           ← ✅ 7 个内部 API
│   │   ├── internal_future.py    ← ✅ 4 个内部接口激活（#8/#9/#10/#11）+ reset-rate-limit
│   │   ├── c_endpoint.py         ← ✅ 19 个 C 端全部实现
│   │   └── b_endpoint.py         ← ✅ 9 个 B 端全部实现
│   ├── domain/
│   │   └── user.py               ← ✅ bcrypt 密码 + JWT
│   └── tests/
│       ├── conftest.py           ← ✅ 限流器自动重置夹具
│       ├── test_api.py           ← ✅ 15 条内部 API 测试
│       ├── test_c_api.py         ← ✅ 57 条 C 端测试
│       ├── test_b_api.py         ← ✅ 34 条 B 端测试
│       ├── test_f_infra.py       ← ✅ 13 条基础设施测试
│       └── test_internal_write.py ← ✅ 15 条内部写入接口测试（阶段 H 新增）
├── domain/customer_service/
│   ├── multi_agent.py            ← Supervisor + 3 Sub-Agent（LangGraph）
│   └── agent.py                  ← ReAct Agent（保留）
├── tools/
│   ├── shop_client.py            ← ShopInternalClient
│   ├── order_tools.py            ← 订单工具
│   ├── logistics_tools.py        ← 物流工具
│   ├── after_sale_tools.py       ← 售后工具
│   └── faq_search.py             ← FAQ 检索
├── apps/customer_service/        ← API 路由
└── docs/faq/                     ← FAQ 知识库 Markdown
```

---

> **文档版本：** v1.0
> **编写日期：** 2026-05-31
> **图例：** ✅ 已完成 | 🔲 占位/待开发 | 🟢 运行中
