# LangGraph 升级实施指南

> 本文档是 LangGraph 框架升级的实施指南——将当前 ReAct Agent 升级为 LangGraph + Checkpointer 架构，实现完整会话持久化和规范化的 API 响应格式。
>
> 本次升级**不涉及多智能体**。升级完成后，图结构和数据模型天然支持后续将子 Agent 注册为主图节点，无缝扩展到多智能体协同（详见 [docs/开发文档/多智能体需求文档.md](多智能体需求文档.md)）。
>

---

## 一、实施概览

本次升级分两个阶段，共用一个目标：**将 ReAct Agent 替换为 LangGraph Agent，引入 Checkpointer 实现完整会话持久化，并规范化前端 API 响应格式。**

### 两阶段总览

| 阶段 | 内容 | 关键产出 |
|------|------|----------|
| **Phase 0：基础迁移** | ReAct Agent → LangGraph Agent | LLM 适配层、Tool 兼容转换、LangGraph 图（agent ⇄ tools 循环）、系统接入 |
| **Phase 1：持久化增强** | 引入 Checkpointer + 规范化 API | Checkpointer 注入、Checkpoint → messages 同步、API 响应格式规范化 |

Phase 0 是 Phase 1 的前置条件——必须先有 LangGraph Agent，才能在其上注入 Checkpointer。

### 关键设计原则

| # | 原则 | 说明 |
|---|------|------|
| 1 | **消息即状态** | 所有交互历史——用户输入、tool_calls、工具结果、最终答案——存在 `messages` 列表中，不做二次格式转换 |
| 2 | **框架管状态，业务管元数据** | Checkpointer 管 Agent 状态的完整持久化；ConversationManager 管会话标题、状态等业务字段 |
| 3 | **一个 conversation_id 贯穿全流程** | `conversation_id` = `thread_id`，不引入额外关联键。后续多 Agent 扩展时天然支持跨子图共享 |

### 全文结构

- **执行篇**（二~五）：Phase 0 基础迁移 → 环境依赖 → 数据库调整 → Phase 1 持久化增强
- **设计篇**（六~九）：架构总览、会话管理、API 响应格式、流式通信
- **决策篇**（十~十一）：框架选型理由、设计原则
- **附录**：变更对照表、文档索引

---

---

# 执行篇：动手做

---

## 二、Phase 0：创建 LangGraph Agent

当前系统使用 ReAct 文本解析模式的 Agent——LLM 输出 `Thought: ... Action: tool[args]` 文本，后端用正则提取后手动调度。Phase 0 将其替换为 LangGraph 框架的 Agent，核心变化是**工具调用从"文本约定"升级为"协议原生"**。

### 核心思路

ReAct Agent 的三个核心环节各自有不同的替换方式：

| ReAct 环节 | LangGraph 替代 | 性质 |
|------------|---------------|------|
| LLM 输出 `Action: xxx[args]` 文本 | `llm.bind_tools()` → LLM 返回结构化 `tool_calls` | 协议层替换——不再依赖 prompt 约束格式 |
| 正则解析 + 手动 `_dispatch_tool()` | `ToolNode` 自动解析 + 执行 | 框架层替换——不再手写解析和调度 |
| 字符串拼接 Observation 回传 | `add_messages` reducer 自动追加 `ToolMessage` | 状态管理层替换——不再拼接 prompt 文本 |
| Python `for` 循环控制步数 | 条件边 `_should_continue` + `recursion_limit` | 控制流替换——循环逻辑从代码移入图拓扑 |

**关键认识**：不是"给旧 Agent 套一个 LangGraph 壳"——而是用 LangGraph 的 StateGraph 节点和边重新表达 ReAct 的执行流程。`agent ⇄ tools` 的循环结构自然产生与 ReAct 等价的"思考-行动-观察"节奏，但每个环节都由框架保证正确性。

### 需要的三个基础设施

**① LLM 适配层**

当前 `ChatService` 是 OpenAI 原生客户端（`client.chat.completions.create()`），LangGraph 需要 LangChain 的 `BaseChatModel` 接口。

适配思路：创建一个 `BaseChatModel` 子类，内部委托给 `ChatService.chat()`。核心工作是实现 `_generate()` 方法——接收 LangChain 的 `messages` 列表，转成 OpenAI 格式调用 `ChatService`，返回 `ChatResult`。`ChatService` 已有的重试、超时、异常处理全部保留。

**② Tool 兼容转换**

当前 `Tool` 类有自己的 `run()`、`to_prompt_desc()`、`to_openai_schema()` 方法。LangGraph 的 `ToolNode` 和 `bind_tools()` 需要 LangChain 的 `StructuredTool` 类型。

转换思路：`Tool` 已有 `to_openai_schema()` 输出 JSON Schema 格式，与 `StructuredTool` 所需格式一致。只需新增一个方法，将 `Tool.run()` 包装为 `StructuredTool`——函数名、描述、参数 Schema 三者直接从现有的 `Tool` 字段映射，不需要改写任何已有工具。

**③ LangGraph 图构建**

核心工作：创建一个 `StateGraph`，内部是 `agent ⇄ tools` 的循环结构。这本质上是将 [docs/langgraph.md](langgraph.md) 中描述的概念落地为代码。

图的构成：
- **State**：`TypedDict`，核心字段 `messages`（`add_messages` reducer）、`step_count`、`max_steps`
- **agent 节点**：`llm.bind_tools(tools)` → 调用 LLM → 返回 `AIMessage`（可能含 `tool_calls`）
- **tools 节点**：`ToolNode(tools)` —— LangGraph 预置，自动执行工具调用
- **条件边**：检查最后一条消息是否含 `tool_calls` → 有则去 tools，无则 END
- **普通边**：tools → agent（工具执行后继续推理）

编译后形成循环：`START → agent → [有 tool_calls?] → tools → agent → ... → END`。

### 实现注意事项

> **① `bind_tools()` 需手动实现**：`BaseChatModel` 基类不提供 `bind_tools()` 的默认实现。LangGraph 的 `ToolNode` 依赖 LLM 返回结构化 `tool_calls`，必须覆写该方法，将 LangChain `StructuredTool` 的 name / description / args_schema 转换为 OpenAI function calling 格式后注入子类实例。

> **② 工具参数序列化用 `json.dumps()` 而非 `str()`**：OpenAI API 的 `function.arguments` 字段要求 JSON 字符串（双引号格式）。`str(dict)` 产出 Python repr（单引号格式），不符合 JSON 规范，部分 API 后端可能拒绝解析。

> **③ 工具参数反序列化用 `json.loads()` 而非 `eval()`**：LLM 返回的 `function.arguments` 为 JSON 字符串，`eval()` 有代码注入风险。用 `json.loads()` 解析，对 `JSONDecodeError` 做降级处理（返回空 dict）。

> **④ Pydantic Field 不接受下划线前缀**：Pydantic v2 将 `_` 开头的属性视为私有字段，适配层中用于内部委托的字段须改用非下划线命名。

### 封装与接口兼容

LangGraph 编译后的图通过 `invoke()` 执行。但系统现有调用方（routes.py）通过 `agent.run(user_input, conversation_id) → AgentResponse` 接口使用 Agent。

封装思路：创建一个 LangGraphAgent 类，内部持有编译后的图，对外暴露 `run()` 方法。`run()` 内部完成：构建初始 state → `graph.invoke()` → 从 `final_state` 提取最终答案 → 返回 `AgentResponse`。接口签名和返回值与旧版 `CustomerServiceAgent.run()` 完全兼容，调用方无需改动。

### 系统接入

接入点是应用启动时的 Agent 实例化。原有的 `CustomerServiceAgent(llm=chat_service, tools=[search_faq_tool])` 替换为：先用适配层包装 LLM、再用转换方法包装 tools、最后实例化 LangGraphAgent。其余部分——conversation_manager、路由、app.state——完全不变。

### Phase 0 验证标准

- [ ] LLM 适配层能正常调用并返回 LangChain 兼容的响应
- [ ] Tool 能成功转为 StructuredTool，`bind_tools` 后 LLM 能识别并调用
- [ ] 单轮对话：用户提问 → Agent 调工具 → 返回答案
- [ ] 多轮对话：同个 conversation_id 多次调用，上下文保持连贯
- [ ] 旧版 `AgentResponse` 格式不变，前端接口不受影响
- [ ] 旧版 `agent.py` 保留可用，可随时回退

---

## 三、环境与依赖

### 新增依赖

```
# requirements.txt 新增项
langgraph-checkpoint-postgres  # PostgresSaver（生产持久化）
langgraph-checkpoint           # MemorySaver（开发测试，已有 langgraph 包包含）
```

### 开发阶段简化

开发阶段可先用 `MemorySaver` 快速验证流程，无需 PostgreSQL：

```python
from langgraph.checkpoint.memory import MemorySaver
graph = workflow.compile(checkpointer=MemorySaver())
```

切换到生产只需替换一行。

> **注意**：`langgraph-checkpoint-postgres` 依赖 `psycopg`（即 psycopg 3.x），与项目中可能已存在的 `psycopg2` **不冲突但不可替代**。若依赖解析报错，需添加 `psycopg[binary]`。

---

## 四、数据库调整

### 4.1 messages 表：role CHECK 约束

**当前 DDL**（`infrastructure/models.py`）：

```sql
role VARCHAR(16) CHECK(role IN ('user', 'assistant', 'system'))
```

**目标 DDL**——加入 `'tool'`：

```sql
role VARCHAR(16) CHECK(role IN ('user', 'assistant', 'system', 'tool'))
```

**执行命令**（PostgreSQL）：

```sql
ALTER TABLE messages DROP CONSTRAINT messages_role_check;
ALTER TABLE messages ADD CONSTRAINT messages_role_check
    CHECK (role IN ('user', 'assistant', 'system', 'tool'));
```

注意：约束名 `messages_role_check` 是 PostgreSQL 自动生成的，实际名称可能不同。先用以下语句查询：

```sql
SELECT conname FROM pg_constraint
WHERE conrelid = 'messages'::regclass AND contype = 'c';
```

### 4.2 Checkpointer 自带表

`PostgresSaver` 首次调用 `graph.invoke()` 时自动创建三张表：

| 表 | 存储内容 | 关键字段 |
|----|----------|----------|
| `checkpoints` | 每个 super-step 的完整 state 快照 | `thread_id`, `checkpoint_id`, `checkpoint` (JSONB) |
| `checkpoint_blobs` | state 中大型字段的二进制数据 | `thread_id`, `checkpoint_id`, `channel`, `blob` (BYTEA) |
| `checkpoint_writes` | 待处理的写入操作 | `thread_id`, `checkpoint_id`, `task_id`, `channel` |

不需要手动建表——PostgresSaver 的连接字符串有建表权限即可。

### 4.3 执行顺序

```
① ALTER TABLE messages ... 改 CHECK 约束
② 部署新代码（包含 PostgresSaver 初始化逻辑）
③ 首次请求触发 Checkpointer 自动建表
```

**先改 DDL，再部署代码**——否则 ToolMessage 写入会因 CHECK 约束失败。

### 4.4 JSONB 读取兼容

`messages.metadata` 为 JSONB 类型。部分 PostgreSQL 驱动（如 psycopg2 默认配置）将 JSONB 列以**字符串**形式返回，而非 Python dict。若数据访问层将原始值直接传给 Pydantic 的 `dict` 类型字段，会因类型不匹配导致校验失败。

**统一处理方式**：在读取端做兼容转换——若为字符串则 `json.loads()`，若已是 dict 则透传。不要在写入端做额外序列化（驱动和 Pydantic 均已处理 JSON 边界）。

---

## 五、Phase 1：引入 Checkpointer 与会话持久化

这是升级的第二阶段——在 LangGraph Agent 基础上注入 Checkpointer，实现完整会话持久化。

### 5.1 编译图时注入 Checkpointer

当前 `main.py` 构建图的方式：

```python
agent = LangGraphAgent(llm=llm, conversation_manager=conversation_manager, ...)
# LangGraphAgent.__init__ 内部：
#   self.graph = build_graph(llm, tools, max_steps)
#   build_graph 最后调用 workflow.compile()  ← 没有 checkpointer
```

改造为：编译图时注入 Checkpointer，编译好的图传入 Agent。

> **注意**：`PostgresSaver.from_conn_string()` 使用 `@contextmanager` 装饰器，返回的是上下文管理器（生成器）而非 Checkpointer 实例，必须用 `with ... as` 进入后才能传入 `compile()`。`setup()` 需显式调用一次——该方法执行 DDL 创建 checkpoint 系列表，`from_conn_string()` 只管理连接生命周期，不负责建表。

### 5.2 改造 run() 方法

对照 `graph.py` 第 212-269 行，改动点：

| 当前行为 | 目标行为 |
|----------|----------|
| 每次 `invoke` 构建全新 `initial_state`，`messages` 只有当前 `HumanMessage` | 从 Checkpointer 恢复历史 state，`messages` 是完整链 |
| 历史消息作为 `context` 字符串注入 | 历史消息以 LangChain 消息对象放入 `messages` 列表 |
| 只存 `add_message(id, "assistant", final_answer)` | Checkpointer 自动存所有消息类型 |
| 无 `thread_id` 概念 | `conversation_id` 作为 `thread_id` 贯穿全流程 |
| 图编译时无 checkpointer | `graph.compile(checkpointer=PostgresSaver)` |

改造后的 `run()` 执行流程：

```
① 记录当前 messages 长度 n（用于后续同步）
     ↓
② 尝试从 Checkpointer 恢复历史 state
   checkpointer.get_tuple({"configurable": {"thread_id": conversation_id}})
     ├─ 有历史 → 在历史 messages 后追加 HumanMessage(新输入)
     └─ 无历史 → 创建新 state，messages = [HumanMessage(新输入)]
     ↓
③ graph.invoke(state, {"configurable": {"thread_id": conversation_id}})
   → Checkpointer 每个 super-step 自动存盘
     ↓
④ 同步新消息到 messages 表（§5.3）
     ↓
⑤ 同步业务元数据到 ConversationManager（标题、时间戳）
     ↓
⑥ 返回 AgentResponse（格式见 §八）
```

> **注意**：
> - **历史消息自动合并**：注入 Checkpointer 后，`graph.invoke(state, config)` 会将输入的 state 与 checkpoint 中持久化的 state **通过 reducer 自动合并**（消息列表使用的 `operator.add` 会将输入追加到历史后面）。无需手动拼接历史消息——每次调用只需传入本轮新增的 `[HumanMessage(new_input)]`，框架自动完成合并。
> - **system_prompt 仅首次注入**：通过 `graph.get_state(config)` 检查是否存在历史 checkpoint。无历史时注入 system_prompt，有历史时 system_prompt 已存在于 checkpoint 中，不需要重复注入。

### 5.3 Checkpoint → messages 同步

每次 `invoke()` 完成后，将本轮新产生的消息从 `final_state["messages"]` 同步到 messages 表。

**同步逻辑**：记录 invoke 前 messages 的长度 n，`final_state["messages"][n:]` 即为本轮新增。

**类型映射**：

| LangChain 消息类型 | messages.role | messages.content | messages.metadata |
|-------------------|---------------|------------------|-------------------|
| `HumanMessage` | `user` | 用户输入文本 | NULL |
| `AIMessage`（调工具） | `assistant` | NULL | `{"tool_calls": [...], "agent": "master"}` |
| `AIMessage`（最终答案） | `assistant` | 答案文本 | `{"agent": "master"}` |
| `ToolMessage` | `tool` | 工具返回结果 | `{"tool_call_id": "..."}` |
| `SystemMessage` | `system` | 系统消息文本 | NULL |

**注意事项**：

| # | 注意点 | 说明 |
|---|--------|------|
| 1 | **只同步增量** | `invoke()` 返回的 `final_state["messages"]` 包含全量消息（历史 + 本轮新增）。必须在 invoke 前通过 `graph.get_state()` 记录已有消息数 n，仅同步 `[n:]` 部分，否则每次调用都会重复写入历史消息 |
| 2 | **content 可为 NULL** | AIMessage 调工具时 content 为 NULL，messages 表的 TEXT 字段接受 NULL。前端按 role + metadata 渲染，不依赖 content |
| 3 | **metadata 存结构化信息** | tool_calls/tool_call_id/agent 放入 metadata JSONB，不序列化为字符串塞进 content |
| 4 | **同步失败需报错** | 同步写入失败时应让请求返回错误——不能让 Checkpointer 有状态而 messages 表没有 |
| 5 | **与 step_history 的关系** | 当前 graph.py 的 `step_history` 构建逻辑可删除——messages 表替代其作用 |

### 5.4 去掉 context 字符串

当前 `_format_context` 将历史消息拼接为 `"[user]: xxx\n[assistant]: yyy"` 字符串，注入到 `state["context"]`。改造后历史消息以结构化对象放入 `messages` 列表，`state["context"]` 字段不再需要（可保留为空字符串向后兼容）。

### 5.5 验证标准

- [ ] 同个 conversation_id 多次调用，LLM 能感知前几轮的上下文
- [ ] 前端刷新后，历史消息完整展示（含 tool_calls 和 tool 结果）
- [ ] 服务重启后，继续使用同个 conversation_id 调用，上下文不丢失
- [ ] messages 表中存在 role='tool' 的记录
- [ ] metadata JSONB 中包含 tool_calls 和 tool_call_id
- [ ] `GET /api/conversations/{id}/messages` 返回的 JSON 格式符合 §八 规范

---

---

# 设计篇：为什么这样做

---

## 六、架构总览

```
┌─ 前端 (React + Vite) ───────────────────────────────────────────┐
│  聊天 UI │ SSE 流式接收 │ 中间推理过程可见                        │
└──────────────────────┬───────────────────────────────────────────┘
                       │ HTTP POST /api/chat (SSE 流式响应)
                       │ GET  /api/conversations/{id}/messages
                       ▼
┌─ FastAPI 路由层 ─────────────────────────────────────────────────┐
│  /api/chat         → 接收消息，委托 Agent                        │
│  /api/conversations → CRUD 会话元数据 + 消息历史查询              │
└──────────────────────┬───────────────────────────────────────────┘
                       │
                       ▼
┌─ LangGraphAgent (业务封装) ──────────────────────────────────────┐
│                                                                   │
│  run(user_input, conversation_id)                                 │
│    │                                                              │
│    ├─ ① Checkpointer.get(thread_id=conversation_id)               │
│    │      从 checkpoint 恢复上次的完整 AgentState                  │
│    │                                                              │
│    ├─ ② 构建新 state：历史 messages + HumanMessage(新输入)        │
│    │                                                              │
│    ├─ ③ graph.invoke(state, config)                               │
│    │    ┌──────────────────────────────────────────────────┐     │
│    │    │  agent (LLM) ⇄ tools (ToolNode)                  │     │
│    │    │                                                   │     │
│    │    │  messages 流转：                                   │     │
│    │    │  HumanMessage → AIMessage(tool_calls)             │     │
│    │    │              → ToolMessage(result)                │     │
│    │    │              → AIMessage(final_answer)            │     │
│    │    │                                                   │     │
│    │    │  Checkpointer 每节点执行自动存盘                   │     │
│    │    └──────────────────────────────────────────────────┘     │
│    │                                                              │
│    ├─ ④ 同步新消息到 messages 表（§5.3）                          │
│    ├─ ⑤ ConversationManager 同步业务元数据                        │
│    └─ ⑥ 返回 AgentResponse                                       │
│                                                                   │
└───────────────────────────────────────────────────────────────────┘
                       │
                       ▼
┌─ 持久化层 ───────────────────────────────────────────────────────┐
│                                                                   │
│  ┌─ LangGraph Checkpointer ─┐  ┌─ ConversationManager ─┐         │
│  │ checkpoints 表            │  │ conversations 表       │         │
│  │ ├─ thread_id (PK)         │  │ ├─ conversation_id     │         │
│  │ ├─ checkpoint_id (PK)     │  │ ├─ user_id             │         │
│  │ ├─ checkpoint (JSONB)     │  │ ├─ title               │         │
│  │ └─ metadata               │  │ ├─ status              │         │
│  │                           │  │ └─ created_at/updated  │         │
│  │ checkpoint_blobs          │  │                        │         │
│  │ checkpoint_writes         │  │ messages 表 (读模型)    │         │
│  │                           │  │ └─ 所有消息类型         │         │
│  │ 桥接键：                  │  │                        │         │
│  │ conversation_id ≡         │  │ conversation_id ≡       │         │
│  │ thread_id                 │  │ thread_id               │         │
│  └───────────────────────────┘  └────────────────────────┘         │
│                                                                   │
└───────────────────────────────────────────────────────────────────┘
```

**分层职责**：

- **LangGraph Checkpointer**：Agent 状态的完整持久化——所有消息类型（含 tool_calls 和 ToolMessage）、步骤计数、中间推理结果
- **ConversationManager**：业务元数据——会话标题、状态、user_id，以及前端展示所需的查询接口
- **一个键桥接两层**：`conversation_id` = `thread_id`，不需额外外键。后续多 Agent 扩展时，所有子图共享同一个 `thread_id`，消息天然汇聚

**升级后与多 Agent 的衔接**：当前 `agent ⇄ tools` 是单图循环。多 Agent 阶段，将此图作为子图注册到 Supervisor 主图即可——messages 列表现有结构已支持 `metadata.agent` 标记来源，Checkpointer 的 `thread_id` 机制天然跨子图共享，本次升级建立的持久化层无需任何改造。

---

## 七、会话管理体系

### 9.1 设计目标

| 目标 | 说明 |
|------|------|
| 内容完整保留 | 用户消息、所有 tool_calls、所有 ToolMessage、最终答案——全部持久化 |
| 幂等展示 | 同一会话每次打开，前端展示的完整交互历史一致 |
| 中断恢复 | 图执行到一半服务重启，下次调用从最后一个 checkpoint 继续，不重复执行 |

### 9.2 两层存储分工

**Checkpointer 层（状态完整性——类比 WAL）**：

- 存储粒度：每个节点执行后自动生成一个 checkpoint
- 存储内容：完整 `AgentState`（messages 列表 + 所有业务字段）
- 存储时机：节点执行完成即写入
- checkpoint 是**不可变快照**——写入后永不修改

**messages 表（前端读模型——类比物化视图）**：

- 每行一条消息，扁平结构，适合分页、排序、过滤
- 从 Checkpointer 的最新 state 增量同步写入（§5.3）
- 前端查询不依赖 checkpoint JSONB 反序列化

### 9.3 为什么不让前端直接读 Checkpointer

不是因为数据量大——单次会话几十条消息，checkpoint 总量只有几十 KB。而是**数据形状不匹配**：

| | Checkpointer | messages 表 |
|---|---|---|
| 存储形状 | 嵌套 JSONB——每个快照是累积的完整 state | 扁平行——每条消息一行 |
| 查询方式 | `checkpointer.get_tuple()` Python API | 标准 SQL |
| 职责类比 | 预写日志（崩溃恢复） | 物化视图（查询展示） |

### 9.4 幂等性

checkpoint 是**不可变追加写入**。前端每次打开会话，读取最新 checkpoint 的 messages 列表——内容永远一致。这是"存储不覆盖、查询不漂移"的幂等，不是"不重复执行"的幂等。

---

## 八、API 响应格式与前端展示

### 9.1 查询接口

```
GET /api/conversations/{conversation_id}/messages
```

**SQL**：

```sql
SELECT id, role, content, turn_number, metadata, created_at
FROM messages
WHERE conversation_id = ?
ORDER BY turn_number ASC, created_at ASC;
```

排序逻辑：`turn_number` 做一级分组（轮次），`created_at` 做二级排序（同轮内按时间先后）。一轮对话内 user → assistant(tool_calls) → tool → assistant(answer) 的自然顺序由写入时序保证，不需要手动干预。

### 9.2 完整响应示例

以下是一次用户提问"我的订单 12345 到哪了？"的完整响应，Agent 内部调用了 `search_order` 工具：

```json
{
  "conversation_id": "conv-abc123",
  "messages": [
    {
      "id": 1,
      "role": "user",
      "content": "我的订单 12345 到哪了？",
      "turn_number": 1,
      "metadata": null,
      "created_at": "2026-05-27T10:00:00Z"
    },
    {
      "id": 2,
      "role": "assistant",
      "content": null,
      "turn_number": 1,
      "metadata": {
        "agent": "master",
        "tool_calls": [
          {
            "name": "search_order",
            "args": { "order_id": "12345" }
          }
        ]
      },
      "created_at": "2026-05-27T10:00:02Z"
    },
    {
      "id": 3,
      "role": "tool",
      "content": "订单状态：已发货，预计明天到达",
      "turn_number": 1,
      "metadata": {
        "tool_call_id": "call_abc"
      },
      "created_at": "2026-05-27T10:00:03Z"
    },
    {
      "id": 4,
      "role": "assistant",
      "content": "您的订单 12345 已发货，预计明天到达。如有其他问题请随时联系我。",
      "turn_number": 1,
      "metadata": {
        "agent": "master"
      },
      "created_at": "2026-05-27T10:00:05Z"
    }
  ]
}
```

### 9.3 前端渲染对照

上述 JSON 在前端的展示效果：

```
┌─ turn 1 ───────────────────────────────────────────┐
│                                                      │
│  🧑 我的订单 12345 到哪了？                          │  ← role=user
│                                                      │
│  ┌─ Agent 推理过程 ──────────────────────────┐      │  ← 可折叠区域
│  │                                            │      │
│  │  🔍 调用工具：search_order                 │      │  ← role=assistant
│  │     参数：{"order_id": "12345"}            │      │    content=null
│  │                                            │      │    metadata.tool_calls
│  │  ✓ 返回结果：                              │      │
│  │     订单状态：已发货，预计明天到达          │      │  ← role=tool
│  │                                            │      │    metadata.tool_call_id
│  └────────────────────────────────────────────┘      │
│                                                      │
│  🤖 您的订单 12345 已发货，预计明天到达。             │  ← role=assistant
│     如有其他问题请随时联系我。                        │    content 非空
│                                                      │
└──────────────────────────────────────────────────────┘
```

### 9.4 为什么 content 不够——前端需要完整字段

| 仅返回 content | 前端无法判断 |
|----------------|-------------|
| `"订单状态：已发货，预计明天到达"` | 这是工具返回的结果还是 Agent 的最终回答？ |
| `null` | 这条 assistant 消息是什么意思？不知道在调工具 |
| `"您的订单 12345 已发货..."` | 单纯文本，没有来源标识 |

前端按 **`role` 决定渲染模板 + `metadata` 决定细节填充**：

```
role='user'                       → 右对齐气泡，显示 content
role='assistant' + content=null   → 工具调用卡片：渲染 metadata.tool_calls（函数名 + 参数）
role='assistant' + content 非空   → 左对齐气泡 + metadata.agent 标签
role='tool'                       → 工具结果卡片：通过 metadata.tool_call_id 关联到上方的调用
```

### 9.5 字段说明

| 字段 | 类型 | 说明 | 前端用途 |
|------|------|------|----------|
| `id` | int | 消息唯一 ID | 列表 key |
| `role` | string | `user` / `assistant` / `tool` / `system` | 决定渲染模板 |
| `content` | string \| null | 消息正文；assistant 调工具时为 null | 正文展示 |
| `turn_number` | int | 对话轮次，同轮次消息归为一组 | 按轮次折叠 |
| `metadata.agent` | string \| null | 消息来源 Agent 名称 | Agent 标签 |
| `metadata.tool_calls` | array \| null | 工具调用列表（函数名 + 参数） | 工具调用卡片 |
| `metadata.tool_call_id` | string \| null | tool_call 唯一 ID | 关联调用与结果 |
| `created_at` | string | ISO 8601 时间戳 | 时间展示 |

> **Schema 设计要点**：`content` 必须声明为 `Optional[str]`（可为 null）。这是 LangChain 协议设计——AIMessage 含 `tool_calls` 时 `content` 为 `None`，空 content 表示该消息的语义由 `metadata.tool_calls` 承载。前端据此区分渲染模板（content=null + metadata.tool_calls → 工具调用卡片；content 非空 → 普通气泡）。

### 9.6 多轮对话示例

两轮对话的前端效果：

```
┌─ turn 1 ───────────────────────────────────┐
│ 🧑 我的订单 12345 到哪了？                  │
│   [推理过程] 🔍 search_order → 已发货       │  ← 折叠
│ 🤖 您的订单已发货，预计明天到达              │
├─ turn 2 ───────────────────────────────────┤
│ 🧑 那物流呢？                               │
│   [推理过程] 🔍 check_logistics → 在北京    │  ← 折叠
│ 🤖 您的快递正在北京分拣中心                  │
└────────────────────────────────────────────┘
```

同一轮次内 user 和 assistant 之间的 tool_calls/tool 序列默认折叠，点击展开可看详情。用户可选**简洁模式**（只看 user + 最终 assistant）或**平铺模式**（看到全部推理过程）。

### 9.7 增量更新

上述 `GET /messages` 接口用于**打开已有会话**时的全量加载。进行中的对话通过 SSE 增量推送（见 §九），前端将 SSE 推送的消息 append 到当前轮次。SSE 事件中每条消息的 JSON 结构与上述响应格式一致——前端用同一套解析和渲染逻辑处理历史消息和实时推送。

---

## 九、流式通信设计

### 9.1 实现方式

LangGraph 用 `graph.astream()` 替代 `graph.invoke()` 实现流式输出。每个节点执行完后 yield 当前 state 快照，业务层解析快照 → 映射为 SSE 事件 → 推送到前端。

### 9.2 SSE 事件类型

| SSE 事件 | 触发时机 | 前端展示 |
|----------|----------|----------|
| `agent_thinking` | Agent 正在推理 | 思考中状态指示器 |
| `tool_calling` | Agent 调用工具 | "正在查询..." + 工具名称 |
| `tool_result` | 工具返回结果 | 可折叠的工具返回内容 |
| `final_answer` | Agent 输出最终答案 | 打字机效果流式展示（逐 token） |
| `error` | 任何环节出错 | 错误提示 |
| `done` | 全部完成 | 结束状态指示器 |

### 9.3 与历史消息的一致性

SSE 事件中每条消息的 JSON 字段结构与 `GET /messages` 返回的格式完全相同（§8.2）。前端用同一套渲染逻辑处理历史消息和实时推送，不需要两套解析代码。

---

# 附录

## A. 与旧版 ReAct 的变更对照表

| 旧版（agent.py） | 新版（LangGraph + Checkpointer） |
|------------------|----------------------------------|
| `_parse_output()` 正则提取 Action | LLM 原生 `tool_calls` JSON，不需要 |
| `_dispatch_tool()` 手动调度 | `ToolNode` 自动完成 |
| `_format_step_history()` 字符串拼接 Observation | `add_messages` reducer + messages 表同步 |
| `for step in range(max_steps)` 循环 | 条件边 `_should_continue` + `recursion_limit` |
| prompts.py 中 40% 篇幅教输出格式 | 提示词只保留角色定义和工具描述 |
| messages 表只存 user + assistant | messages 表存全部 4 种 role（user/assistant/tool/system） |
| 无状态恢复能力 | Checkpointer 支持中断恢复 |
| `GET /messages` 返回 role + content 纯文本 | 返回 role + content + metadata（tool_calls、tool_call_id、agent） |

## B. 相关文档索引

| 文档 | 内容 |
|------|------|
| [docs/langgraph.md](langgraph.md) | LangGraph 核心概念、API、深入理解（Checkpointer、提示词迁移等） |
| [docs/multi_agent_extension_discussion.md](multi_agent_extension_discussion.md) | 多智能体扩展需求、架构决策、演示场景、验收标准 |
| [docs/langgraph_upgrade_plan.md](langgraph_upgrade_plan.md) | 本文档——单 Agent 升级实施指南 |
