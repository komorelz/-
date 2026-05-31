# 智能客服 Demo 需求文档

## 一、项目背景

### 1.1 项目目标
开发一个智能客服 Demo，用于向老板演示 AI 客服的能力，核心说服点是「AI 替代人工客服可降低人力成本」，以此争取正式立项。

### 1.2 目标用户
- **演示对象**：老板（决策者）
- **使用方式**：网页聊天界面，现场输入问题，观察 AI 自动应答

### 1.3 功能范围
| 模块 | 说明 |
|------|------|
| FAQ 知识库问答 | 读取指定文件夹内的多份 Markdown 文件，根据用户提问智能检索并返回匹配答案 |
| 订单查询 | 用户输入订单号，返回订单状态、商品、金额等信息 |
| 物流查询 | 用户输入订单号，返回物流轨迹信息 |

> **⚠ 数据来源说明**：订单与物流数据来源于外部电商系统（后期对接），当前 Demo 阶段通过 `OrderRepository` 接口预留对接位置，暂时采用代码级 mock 数据模拟。

### 1.4 不做的事
- 售前咨询（商品推荐、商品对比）
- 用户认证 / 权限管理
- 生产级部署方案

---

## 二、技术选型

| 层级 | 技术选型 | 版本 | 理由 |
|------|----------|------|------|
| 后端框架 | FastAPI | 0.115+ | 异步支持、自动生成 OpenAPI 文档，适合 Demo 快速迭代 |
| Agent 框架 | LangGraph | 1.x | 状态图编排、内置 Checkpointer 管理会话上下文、工具调用开箱即用 |
| 前端 | HTML + CSS + JavaScript（原生） | — | 无需前端框架，单页面即可满足演示需求 |
| LLM 接口 | OpenAI 兼容 API | — | 统一的 API 协议，支持 Chat 和 Embedding 两类模型调用 |
| 数据库 | PostgreSQL + pgvector 扩展 | 15+ | 仅存储 FAQ Embedding 向量数据 |
| FAQ 检索 | pgvector 向量相似度检索（cosine distance） | — | Embedding 向量检索替代关键词匹配，语义理解更准确；API 级 Embedding 模型免本地部署 |
| 订单/物流数据 | 外部电商系统 API（后期对接） | — | Demo 阶段通过 Repository 接口预留对接位置，暂用 mock 数据模拟 |
| 会话管理 | LangGraph Checkpointer（MemorySaver） | — | 内存存储会话状态，支持多轮对话上下文，开箱即用 |

---

## 三、项目结构（DDD 分层架构）

```
test4/
├── main.py                       # FastAPI 应用入口（启动 + 依赖注入 + 挂载路由）
├── requirements.txt              # Python 依赖
├── config.py                     # 配置项（API Key、路径等）
├── docs/                         # 文档目录
│   ├── requirements.md           # 本需求文档
│   └── faq/                      # FAQ 知识库 Markdown 文件
│
├── domain/                       # === 领域层 ===
│   ├── __init__.py
│   ├── faq/
│   │   ├── __init__.py
│   │   ├── entity.py             # FaqItem 实体
│   │   └── repository.py         # FaqRepository 接口
│   └── order/
│       ├── __init__.py
│       ├── entity.py             # Order、LogisticsTrace 实体
│       └── repository.py         # OrderRepository 接口
│
├── application/                  # === 应用层 ===
│   ├── __init__.py
│   ├── faq_service.py            # FAQ 查询应用服务（依赖 FaqRepository 接口）
│   ├── order_service.py          # 订单查询应用服务（依赖 OrderRepository 接口）
│   └── chat_service.py           # 聊天编排应用服务（依赖 Agent + FaqService + OrderService）
│
├── infrastructure/               # === 基础设施层 ===
│   ├── __init__.py
│   ├── database.py               # PostgreSQL 连接池管理（asyncpg）
│   ├── faq_repository.py         # pgvector FAQ 仓储实现（实现 FaqRepository 接口）
│   ├── order_repository.py       # 订单仓储实现（Demo 阶段 Mock 数据，通过 OrderRepository 接口预留外部 API 对接位置）
│   ├── llm_client.py             # LLM 客户端封装（Chat + Embedding）
│   └── agent/
│       ├── __init__.py
│       ├── graph.py              # LangGraph Agent 图构建（llm_node → tools_node 循环）
│       └── tools.py              # Agent 工具工厂函数 create_tools()
│
├── interfaces/                   # === 接口层 ===
│   ├── __init__.py
│   ├── api/
│   │   ├── __init__.py
│   │   └── chat_router.py        # FastAPI 路由（/api/chat）
│   └── schemas/
│       ├── __init__.py
│       └── chat_schema.py        # Pydantic 请求/响应模型
│
├── db/                           # 数据库初始化
│   └── init.sql                  # pgvector 扩展注册 + FAQ 向量表建表
├── static/                       # 前端页面（⚠ 仅用于演示和测试，不在此文档详述）
└── tests/                        # 测试目录（可选）
```

### DDD 分层职责

| 层 | 职责 | 依赖方向 |
|----|------|----------|
| **domain** | 核心业务实体、值对象、仓储接口定义。不依赖任何外部框架或库 | 无外部依赖 |
| **application** | 用例编排、应用服务。依赖 domain 接口，不依赖 infrastructure 实现 | → domain |
| **infrastructure** | domain 接口的具体实现、LLM 客户端、LangGraph Agent。依赖 domain 接口 | → domain |
| **interfaces** | HTTP 路由、请求/响应模型。依赖 application 和 infrastructure | → application, infrastructure |

依赖注入在 `main.py` 中完成：将 infrastructure 实现注入到 application 服务中。

---

## 四、模块详细设计（按 DDD 分层）

### 4.1 领域层 — `domain/`

领域层定义核心业务概念和仓储接口，不依赖任何外部框架。

---

#### 4.1.1 FAQ 实体 — `domain/faq/entity.py`

```python
@dataclass(frozen=True)
class FaqItem:
    id: str          # 唯一标识（由 source_file + title 生成）
    title: str       # 问题标题
    content: str     # 正文内容
    source_file: str # 来源文件名
```

---

#### 4.1.2 FAQ 仓储接口 — `domain/faq/repository.py`

```python
class FaqRepository(ABC):
    """FAQ 知识库仓储接口（领域层只定义接口，实现在基础设施层）"""

    @abstractmethod
    async def init_schema(self) -> None:
        """初始化 pgvector 扩展和表结构，首次启动时调用"""
        ...

    @abstractmethod
    async def load_all(self, faq_items: List[FaqItem]) -> None:
        """将 FAQ 条目 embedding 化后批量写入 pgvector，每次启动时调用"""
        ...

    @abstractmethod
    async def search(self, query: str) -> Optional[FaqItem]:
        """对 query 做 embedding，在 pgvector 中通过 cosine distance 检索最相似条目"""
        ...
```

---

#### 4.1.3 订单实体 — `domain/order/entity.py`

```python
@dataclass(frozen=True)
class LogisticsTrace:
    time: str
    status: str
    location: Optional[str] = None

@dataclass(frozen=True)
class Order:
    order_id: str
    status: str
    product: str
    amount: float
    order_time: str
    recipient: str
    address: str

@dataclass(frozen=True)
class Logistics:
    order_id: str
    carrier: str
    tracking_no: str
    status: str
    traces: List[LogisticsTrace]
```

---

#### 4.1.4 订单仓储接口 — `domain/order/repository.py`

```python
class OrderRepository(ABC):
    """订单仓储接口"""

    @abstractmethod
    def find_order(self, order_id: str) -> Optional[Order]:
        """根据订单号查询订单"""
        ...

    @abstractmethod
    def find_logistics(self, order_id: str) -> Optional[Logistics]:
        """根据订单号查询物流"""
        ...
```

---

### 4.2 应用层 — `application/`

应用层编排用例，依赖领域层接口，不依赖基础设施层实现。

---

#### 4.2.1 FAQ 应用服务 — `application/faq_service.py`

| 方法 | 输入 | 输出 | 说明 |
|------|------|------|------|
| `search_faq(query)` | 用户问题 str | 匹配内容 str | 异步调用 FaqRepository.search，返回匹配结果或"未找到"提示 |

**依赖注入**：构造函数接收 `FaqRepository` 接口实例。

---

#### 4.2.2 订单应用服务 — `application/order_service.py`

| 方法 | 输入 | 输出 | 说明 |
|------|------|------|------|
| `query_order(order_id)` | 订单号 str | 订单信息 str | 调用 OrderRepository.find_order，返回格式化后的订单详情 |
| `query_logistics(order_id)` | 订单号 str | 物流信息 str | 调用 OrderRepository.find_logistics，返回格式化后的物流轨迹 |

**依赖注入**：构造函数接收 `OrderRepository` 接口实例。

---

#### 4.2.3 聊天应用服务 — `application/chat_service.py`

| 方法 | 输入 | 输出 | 说明 |
|------|------|------|------|
| `process_message(message, thread_id)` | 用户消息 + 会话ID | 回复 str | 调用 LangGraph Agent 处理对话，Agent 内部通过工具（tools）调用 FaqService 和 OrderService |

**处理流程**：
```
用户消息 → Agent (LangGraph)
              ├─ LLM 判断 → 直接回复
              └─ LLM 判断需要工具 → 调用 tools（tools 内部调用 FaqService / OrderService）→ 结果回传 LLM → 生成回复
```

**依赖注入**：构造函数接收编译好的 LangGraph agent 实例。

---

### 4.3 基础设施层 — `infrastructure/`

基础设施层实现领域层定义的接口，并提供 LLM 客户端和 LangGraph Agent。

---

#### 4.3.1 FAQ 仓储实现 — `infrastructure/faq_repository.py`

**功能**：实现 `FaqRepository` 接口，基于 **PostgreSQL + pgvector** 进行语义向量检索。

**处理流程**：
1. **启动初始化**：调用 `init_schema()` 注册 pgvector 扩展、创建 `faq_embeddings` 表（字段：`id`、`title`、`content`、`source_file`、`embedding vector(1024)`）
2. **数据加载**：从 `docs/faq/` 目录读取 Markdown 文件，解析为 FaqItem 列表，通过 LLM Embedding API 将每个条目的 `title + content` 转为向量，批量 INSERT 到 `faq_embeddings` 表
3. **查询检索**：将用户 query 通过 Embedding API 转为向量，在 pgvector 中执行 `ORDER BY embedding <=> query_embedding LIMIT 1`（cosine distance），返回最相似条目；相似度低于阈值时返回 None

Embedding 模型与维度由 `config.py` 中的 `EMBEDDING_MODEL` 统一配置。

---

#### 4.3.2 订单仓储实现 — `infrastructure/order_repository.py`（外部 API 接口 + Mock）

**功能**：实现 `OrderRepository` 接口。

**当前实现（Demo 阶段）**：在代码中以硬编码方式提供三条模拟订单数据（与 FAQ 示例对应），`find_order` / `find_logistics` 方法直接返回匹配的 mock 数据。

**后期对接**：`OrderRepository` 接口已预留对接位置，后续只需替换实现为调用外部电商系统 API，上层 `OrderApplicationService` 无需任何改动。

---

#### 4.3.3 LLM 客户端 — `infrastructure/llm_client.py`

**功能**：封装 OpenAI 兼容 API，提供 Chat 和 Embedding 两类 LLM 调用。

**配置项**（`config.py`）：
```python
import os
from dotenv import load_dotenv

load_dotenv()

LLM_API_KEY = os.getenv("LLM_API_KEY", "your-api-key")
LLM_API_BASE = os.getenv("LLM_API_BASE", "https://api.openai.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-3.5-turbo")
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "1000"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.7"))
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-ada-002")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/cs_demo")
```

| 方法 | 输入 | 输出 | 说明 |
|------|------|------|------|
| `get_llm()` | — | `ChatOpenAI` 实例 | 返回配置好的 Chat LLM 实例 |
| `get_embedding(text)` | str | `List[float]` | 调用 Embedding API，返回文本的向量表示（1536 维） |

---

#### 4.3.4 Agent 工具函数 — `infrastructure/agent/tools.py`

**功能**：通过工厂函数 `create_tools()` 接收 FaqApplicationService 和 OrderApplicationService 实例，返回 LangChain `@tool` 函数列表，供 Agent 绑定。

| 工具名 | 输入 | 输出 | 说明 |
|--------|------|------|------|
| `search_faq(query)` | str | str | 检索 FAQ 知识库，返回匹配内容 |
| `query_order(order_id)` | str | str | 查询订单详情 |
| `query_logistics(order_id)` | str | str | 查询物流轨迹 |

```python
from langchain_core.tools import tool

def create_tools(faq_service: FaqApplicationService, order_service: OrderApplicationService):
    @tool
    def search_faq(query: str) -> str:
        """当用户询问退换货政策、保修、使用说明等知识类问题时，调用此工具。"""
        return faq_service.search_faq(query)

    @tool
    def query_order(order_id: str) -> str:
        """当用户需要查询订单状态、订单详情（商品、金额、收件人）时，调用此工具。"""
        return order_service.query_order(order_id)

    @tool
    def query_logistics(order_id: str) -> str:
        """当用户需要查询物流进度、快递轨迹时，调用此工具。"""
        return order_service.query_logistics(order_id)

    return [search_faq, query_order, query_logistics]
```

---

#### 4.3.5 Agent 图定义 — `infrastructure/agent/graph.py`

**功能**：构建 LangGraph Agent 图，将 LLM 与工具绑定，通过 Checkpointer 管理会话上下文。

**LangGraph 图结构**：
```
START ──→ llm_node ──→ ┌─ has_tool_calls? ──→ tools_node ──→ llm_node (循环)
                        └─ no ──→ END
```

| 节点 | 说明 |
|------|------|
| `llm_node` | 调用 LLM（绑定 tools），LLM 自主决定直接回复或调用工具 |
| `tools_node` | 执行 LLM 请求的工具调用，结果回传 LLM |

**状态定义**：
```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
```

**核心方法**：

| 方法 | 输入 | 输出 | 说明 |
|------|------|------|------|
| `build_agent(llm, tools)` | LLM 实例 + 工具列表 | `CompiledGraph` | 构建并编译 Agent 图 |

**Checkpointer**：
```python
from langgraph.checkpoint.memory import MemorySaver

checkpointer = MemorySaver()  # 内存存储，后续可切换 SqliteSaver
```

**系统 Prompt**（注入 LLM 节点）：
```
你是电商平台的智能客服助手。你可以帮助用户：
1. 回答 FAQ 知识库中的问题（退换货政策、保修、使用说明等）
2. 查询订单状态和详情
3. 查询物流轨迹

请使用提供的工具来获取准确信息，然后用自然、友好的语气回复用户。
如果用户的问题超出你的能力范围，请礼貌地引导用户联系人工客服。
```

---

#### 4.3.6 数据库连接模块 — `infrastructure/database.py`

**功能**：管理 PostgreSQL 异步连接池，供各仓储实现共享。

```python
import asyncpg
from config import DATABASE_URL

async def get_pool() -> asyncpg.Pool:
    """创建或返回全局连接池（单例），应用启动时初始化"""
    ...
```

| 方法 | 输入 | 输出 | 说明 |
|------|------|------|------|
| `get_pool()` | — | `asyncpg.Pool` | 返回全局连接池实例 |

**初始化脚本** — `db/init.sql`（首次启动前手动执行一次）：
```sql
CREATE EXTENSION IF NOT EXISTS vector;  -- pgvector 扩展

-- FAQ 向量表
CREATE TABLE IF NOT EXISTS faq_embeddings (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    source_file TEXT NOT NULL,
    embedding   vector(1024) NOT NULL
);
```

---

### 4.4 接口层 — `interfaces/`

#### 4.4.1 Pydantic 模型 — `interfaces/schemas/chat_schema.py`

```python
class ChatRequest(BaseModel):
    message: str
    thread_id: str

class ChatResponse(BaseModel):
    reply: str
```

#### 4.4.2 聊天路由 — `interfaces/api/chat_router.py`

| 路由 | 方法 | 请求体 | 响应体 | 说明 |
|------|------|--------|--------|------|
| `/api/chat` | POST | `ChatRequest` | `ChatResponse` | 核心对话接口 |

#### 4.4.3 应用入口 — `main.py`

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from interfaces.api.chat_router import router as chat_router
from infrastructure.database import get_pool

@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()  # 启动时初始化连接池
    yield
    # 关闭时释放连接池（可选）

app = FastAPI(title="智能客服 Demo", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], ...)  # Demo 阶段允许所有来源
app.include_router(chat_router)
app.mount("/", StaticFiles(directory="static", html=True), name="static")
```

启动方式：
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

#### 4.4.4 依赖注入（在 `main.py` 中完成）

```
PostgreSQL (pgvector)  →  database.get_pool()  →  PgFaqRepository
PgFaqRepository       →  FaqApplicationService
MockOrderRepository   →  OrderApplicationService
FaqApplicationService + OrderApplicationService → create_tools() → tools 列表
LLM + tools 列表      →  build_agent() → LangGraph Agent
Agent                 →  ChatApplicationService → chat_router
```

---

## 五、接口约定

### 5.1 聊天接口

**请求**：
```json
POST /api/chat
Content-Type: application/json

{
    "message": "我的订单20240501001发货了吗？",
    "thread_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `message` | string | 是 | 用户输入的消息 |
| `thread_id` | string | 是 | 会话标识，前端生成 UUID，同一会话内保持不变 |

**响应**：
```json
{
    "reply": "您的订单【20240501001】目前状态为「已签收」，商品 iPhone 15 Pro 已送达。\n\n物流信息：\n- 05-01 已揽件\n- 05-02 运输中（杭州分拣中心）\n- 05-03 派送中\n- 05-03 已签收\n\n如有其他问题，请随时联系我。"
}
```

### 5.2 错误处理
```json
{
    "error": "抱歉，系统处理您的请求时出错，请稍后重试。",
    "detail": "LLM API 调用超时"
}
```

---

## 六、依赖清单（`requirements.txt`）

```
fastapi==0.115.6
uvicorn[standard]==0.34.0
langgraph==1.2.2
langgraph-checkpoint-postgres==3.1.0
psycopg[binary]==3.3.4
langchain-openai==1.2.2
asyncpg==0.30.0
pgvector==0.3.6
python-dotenv==1.0.1
```

---

## 七、FAQ 知识库示例（`docs/faq/` 目录下文件示例）

### `docs/faq/退换货政策.md`
```markdown
# 退换货政策

## 支持几天的无理由退换货？
签收后 7 天内可申请无理由退换货，商品需保持原包装完好。

## 退货流程是怎样的？
1. 在订单详情页点击「申请退货」
2. 填写退货原因并提交
3. 审核通过后，按指引寄回商品
4. 仓库签收后 3 个工作日内退款到原支付账户

## 换货流程是怎样的？
1. 在订单详情页点击「申请换货」
2. 填写换货原因并提交
3. 审核通过后寄回原商品
4. 仓库签收后 2 个工作日内发出新商品
```

### `docs/faq/物流相关.md`
```markdown
# 物流相关

## 物流多久能到？
正常情况下，下单后 1-3 个工作日发货，具体送达时间以物流信息为准。

## 怎么查物流？
在订单详情页点击「查看物流」即可看到实时物流轨迹。

## 物流超时怎么办？
如果超过预计送达时间未收到商品，请联系客服，我们会为您跟进处理。
```

### `docs/faq/售后服务.md`
```markdown
# 售后服务

## 商品保修多久？
所有商品均享受国家三包政策，电子产品保修期为 1 年。

## 收到商品有质量问题怎么办？
签收 24 小时内发现质量问题，请联系客服提供照片，核实后可安排换货或退款。

## 如何联系人工客服？
工作日上午 9:00 至下午 18:00，可拨打客服热线 400-xxx-xxxx。
```

---

## 八、开发与演示流程

1. 启动 PostgreSQL 并执行 `db/init.sql` 初始化数据库（创建 pgvector 扩展 + FAQ 向量表）
2. 配置 `.env` 文件（LLM_API_KEY、DATABASE_URL 等）
3. 放入 FAQ Markdown 文件到 `docs/faq/`
4. 安装依赖：`pip install -r requirements.txt`
5. 启动后端服务：`uvicorn main:app --reload --host 0.0.0.0 --port 8000`
6. 浏览器打开 `http://localhost:8000`
7. 在聊天界面输入问题测试各项功能
8. 确认 FAQ 问答、订单查询、物流查询、多轮对话均正常后即可向老板演示

---

## 九、后续扩展方向（Demo 验证通过后）

- Checkpointer 从 MemorySaver 升级为 PostgresSaver 以持久化会话
- pgvector 索引从 IVFFlat 升级为 HNSW 以提升检索精度
- 接入更多客服场景（售前咨询、投诉处理等）
- 对话记录与分析看板
- 部署到生产环境（Docker + Nginx）
