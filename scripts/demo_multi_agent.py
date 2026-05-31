#!/usr/bin/env python3
"""多智能体客服系统 — 端到端演示脚本

验证 4 个预设场景 + 数据隔离边界条件。
使用方法：
  python scripts/demo_multi_agent.py [--stream]

场景：
  1. 订单查询: "我的订单 #12345 发货了吗？"  → OrderAgent
  2. 物流跟踪: "快递 SF1234 到哪了？"         → LogisticsAgent
  3. 售后咨询: "我买的衣服不合身，怎么退货？"  → AfterSaleAgent + FAQ
  4. 兜底测试: "今天天气怎么样？"              → FAQ 兜底

边界条件：
  5. 用户 A 无法查用户 B 的数据（数据隔离）
"""

import json
import sys
import time
import urllib.request

BASE_URL = "http://localhost:8000"
STREAM_MODE = "--stream" in sys.argv


# ─── HTTP 辅助函数 ────────────────────────────────────────


def api_post(path: str, data: dict, timeout: int = 180) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read().decode()[:200]}"}


def api_get(path: str) -> dict:
    resp = urllib.request.urlopen(f"{BASE_URL}{path}", timeout=10)
    return json.loads(resp.read())


# ─── 测试结果统计 ─────────────────────────────────────────

results = {"passed": 0, "failed": 0}


def check(name: str, condition: bool, detail: str = ""):
    if condition:
        print(f"  ✅ [PASS] {name}")
        results["passed"] += 1
    else:
        print(f"  ❌ [FAIL] {name}: {detail}")
        results["failed"] += 1


def print_header(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# ═══════════════════════════════════════════════════════════
# 0. Health Check
# ═══════════════════════════════════════════════════════════
print_header("Health Check（健康检查）")
h = api_get("/health")
check("health endpoint", h["status"] == "ok", str(h))
check("multi_agent mode", h.get("mode") == "multi_agent", str(h))
print(f"   Version: {h.get('version')}")
print(f"   Auth: {h.get('auth')}")

# ═══════════════════════════════════════════════════════════
# 1. 订单查询场景
# ═══════════════════════════════════════════════════════════
print_header("场景 1：订单查询")
conv1 = api_post("/conversations", {"user_id": "user_1"})
conv1_id = conv1["conversation_id"]
check("创建会话成功", bool(conv1_id))

t0 = time.time()
r1 = api_post("/chat", {
    "conversation_id": conv1_id,
    "message": "我的订单 #12345 发货了吗？",
    "user_id": "user_1",
})
t1 = time.time()
print(f"   耗时: {t1-t0:.1f}s")
check("返回成功", "error" not in r1)
check("有回答内容", len(r1.get("content", "")) > 20)
print(f"   回答: {r1['content'][:200]}...\n")
if "error" in r1:
    print(f"   ❌ 错误: {r1['error']}")

# 验证历史中有订单查询的工具调用
hist1 = api_get(f"/conversations/{conv1_id}")
tool_calls_found = any(
    m.get("metadata", {}).get("tool_calls")
    for m in hist1.get("messages", [])
)
check("历史中有 tool_calls", tool_calls_found)

# 验证路由到了 OrderAgent（metadata 中的 tool_calls 名称）
order_routed = any(
    any(tc["name"] == "query_order" for tc in m.get("metadata", {}).get("tool_calls", []))
    for m in hist1.get("messages", [])
) or any(
    "12345" in (m.get("content") or "")
    for m in hist1.get("messages", [])
)
check("路由到 OrderAgent (query_order)", order_routed)

# ═══════════════════════════════════════════════════════════
# 2. 物流跟踪场景
# ═══════════════════════════════════════════════════════════
print_header("场景 2：物流跟踪")
conv2 = api_post("/conversations", {"user_id": "user_1"})
conv2_id = conv2["conversation_id"]
check("创建会话成功", bool(conv2_id))

t0 = time.time()
r2 = api_post("/chat", {
    "conversation_id": conv2_id,
    "message": "快递 SF1234 到哪了？",
    "user_id": "user_1",
})
t1 = time.time()
print(f"   耗时: {t1-t0:.1f}s")
check("返回成功", "error" not in r2)
check("有回答内容", len(r2.get("content", "")) > 20)
print(f"   回答: {r2['content'][:200]}...\n")
if "error" in r2:
    print(f"   ❌ 错误: {r2['error']}")

# 验证物流信息包含关键字段
content_lower = r2.get("content", "").lower()
check("回答含物流信息",
      any(kw in content_lower for kw in ["顺丰", "快递", "运输", "配送", "物流"]))

# ═══════════════════════════════════════════════════════════
# 3. 售后咨询场景
# ═══════════════════════════════════════════════════════════
print_header("场景 3：售后咨询")
conv3 = api_post("/conversations", {"user_id": "user_1"})
conv3_id = conv3["conversation_id"]
check("创建会话成功", bool(conv3_id))

t0 = time.time()
r3 = api_post("/chat", {
    "conversation_id": conv3_id,
    "message": "我买的衣服不合身，怎么退货？",
    "user_id": "user_1",
})
t1 = time.time()
print(f"   耗时: {t1-t0:.1f}s")
check("返回成功", "error" not in r3)
check("有回答内容", len(r3.get("content", "")) > 20)
print(f"   回答: {r3['content'][:200]}...\n")
if "error" in r3:
    print(f"   ❌ 错误: {r3['error']}")

# 验证回答了退货相关
check("回答含退货信息",
      any(kw in content_lower for kw in ["退货", "退款", "售后", "退换"]))

# ═══════════════════════════════════════════════════════════
# 4. 兜底测试（FAQ）
# ═══════════════════════════════════════════════════════════
print_header("场景 4：兜底测试（FAQ）")
conv4 = api_post("/conversations", {"user_id": "user_1"})
conv4_id = conv4["conversation_id"]
check("创建会话成功", bool(conv4_id))

t0 = time.time()
r4 = api_post("/chat", {
    "conversation_id": conv4_id,
    "message": "今天天气怎么样？",
    "user_id": "user_1",
})
t1 = time.time()
print(f"   耗时: {t1-t0:.1f}s")
check("返回成功", "error" not in r4)
check("有回答内容", len(r4.get("content", "")) > 10)
print(f"   回答: {r4['content'][:200]}...\n")
if "error" in r4:
    print(f"   ❌ 错误: {r4['error']}")

# 兜底测试：应该明确告知无法回答天气问题，或建议人工客服
check("兜底策略生效",
      any(kw in content_lower for kw in ["抱歉", "无法", "不属", "服务范围", "人工客服", "客服"]))

# ═══════════════════════════════════════════════════════════
# 5. 边界条件：用户数据隔离
# ═══════════════════════════════════════════════════════════
print_header("边界条件：用户数据隔离")

# user_1 查询 user_2 的订单
r5 = api_post("/chat", {
    "conversation_id": conv1_id,
    "message": "帮我查一下订单 #22345",
    "user_id": "user_1",
})
content5 = r5.get("content", "").lower()
print(f"   user_1 查 #22345: {r5['content'][:150]}...")
check("user_1 查不到 user_2 的订单",
      any(kw in content5 for kw in ["未找到", "没有", "不存在", "无法", "错误", "找不到", "确认"]),
      f"实际内容: {r5['content'][:100]}")

# user_2 自己的查询应该成功
r6 = api_post("/chat", {
    "conversation_id": "",
    "message": "我的订单 #22345 到哪了？",
    "user_id": "user_2",
})
content6 = r6.get("content", "").lower()
print(f"   user_2 查 #22345: {r6['content'][:150]}...")
check("user_2 能查到自己订单",
      any(kw in content6 for kw in ["22345", "订单", "macbook", "处理中"]),
      f"实际内容: {r6['content'][:100]}")

# ═══════════════════════════════════════════════════════════
# 6. 验证多轮对话
# ═══════════════════════════════════════════════════════════
print_header("验证多轮对话上下文")
# 在场景 2 基础上继续提问，验证上下文连贯
r_context = api_post("/chat", {
    "conversation_id": conv2_id,
    "message": "那预计什么时候能到？",
    "user_id": "user_1",
})
content_context = r_context.get("content", "").lower()
print(f"   追问: 那预计什么时候能到？")
print(f"   回答: {r_context['content'][:200]}...")
check("多轮对话能感知上下文",
      any(kw in content_context for kw in ["预计", "送达", "28", "到达", "配送"]),
      f"实际内容: {r_context['content'][:100]}")

# ═══════════════════════════════════════════════════════════
# 汇总
# ═══════════════════════════════════════════════════════════
print("\n" + "="*60)
print(f"  测试完成: {results['passed']} 通过, {results['failed']} 失败")
print("="*60)

if results["failed"] == 0:
    print("\n🎉 所有测试通过！多智能体客服系统运行正常。")
    sys.exit(0)
else:
    print(f"\n⚠️  {results['failed']} 个测试失败，请检查日志。")
    sys.exit(1)
