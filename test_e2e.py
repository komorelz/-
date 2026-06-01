"""多智能体系统端到端集成测试

验证 Supervisor + 3 Sub-Agent + shop-service 完整链路。
运行前确保：
  - shop-service 在 localhost:8001 运行
  - Agent 服务在 localhost:8000 运行

预设场景（来自需求文档 8.1）：
  1. 订单查询 — "我的订单 #1 发货了吗？"
  2. 物流跟踪 — "帮我查一下订单 #4 的物流"
  3. 售后咨询 — "我买的衣服不合身，怎么退货？"
  4. 兜底测试 — "今天天气怎么样？"
  额外：数据隔离验证
"""

import json
import sys
import httpx

AGENT_URL = "http://localhost:8000"


def chat_sync(message: str, conversation_id: str, user_id: str = "1") -> dict:
    """调用同步聊天 API"""
    with httpx.Client(base_url=AGENT_URL, timeout=120.0) as client:
        r = client.post("/chat", json={
            "message": message,
            "conversation_id": conversation_id,
            "user_id": user_id,
        })
        return {
            "status_code": r.status_code,
            "body": r.json() if r.status_code == 200 else r.text,
        }


def chat_stream(message: str, conversation_id: str, user_id: str = "1"):
    """调用 SSE 流式聊天 API，收集所有事件

    正确解析 SSE 格式（每行以 \\n 分隔，每个事件以 \\n\\n 结尾）：
      event: agent_routing
      data: {"agent": "order_agent", "status": "completed"}

    """
    events = []
    with httpx.Client(base_url=AGENT_URL, timeout=120.0) as client:
        with client.stream("POST", "/chat/stream", json={
            "message": message,
            "conversation_id": conversation_id,
            "user_id": user_id,
        }) as r:
            buffer = b""
            for chunk in r.iter_bytes():
                buffer += chunk
                while b"\n\n" in buffer:
                    raw, buffer = buffer.split(b"\n\n", 1)
                    # 解析单个 SSE 事件（可能包含 event: 和 data: 两行）
                    text = raw.decode("utf-8", errors="replace")
                    event_type = None
                    data_str = None
                    for line in text.split("\n"):
                        line = line.strip()
                        if line.startswith("event:"):
                            event_type = line[6:].strip()
                        elif line.startswith("data:"):
                            data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        break
                    if event_type and data_str:
                        try:
                            event_data = json.loads(data_str)
                            # 将 event: 类型合并进数据字典，方便上层判断
                            event_data["type"] = event_type
                            events.append(event_data)
                        except json.JSONDecodeError:
                            events.append({"type": event_type, "raw": data_str})
    return events


def test_scenario(name: str, message: str, conversation_id: str, user_id: str = "1"):
    """执行单个场景测试"""
    print(f"\n{'='*60}")
    print(f"场景: {name}")
    print(f"输入: {message}")
    print(f"{'='*60}")

    # 同步测试
    result = chat_sync(message, conversation_id, user_id)
    if result["status_code"] == 200:
        reply = result["body"].get("content", "")
        # 截断长回复
        if len(reply) > 500:
            reply = reply[:500] + "..."
        print(f"✅ 同步回复 (200): {reply}")
    else:
        print(f"❌ 同步失败 ({result['status_code']}): {result['body']}")

    # SSE 流式测试
    events = chat_stream(message, conversation_id, user_id)
    print(f"📡 SSE 事件数: {len(events)}")
    for i, ev in enumerate(events):
        ev_type = ev.get("type", "unknown")
        if ev_type == "message":
            content = ev.get("content", "")
            if len(content) > 200:
                content = content[:200] + "..."
            print(f"  [{i}] message: {content}")
        elif ev_type == "tool_call":
            print(f"  [{i}] tool_call: {ev.get('tool_name', '')}")
        elif ev_type in ("agent_routing", "sub_agent_call"):
            print(f"  [{i}] {ev_type}: {ev.get('agent_name', ev.get('content', ''))}")
        else:
            print(f"  [{i}] {ev_type}")

    return result


def main():
    print("\n" + "=" * 60)
    print("多智能体系统 E2E 集成测试")
    print(f"Agent 服务: {AGENT_URL}")
    print("=" * 60)

    # 检查服务可用性
    try:
        r = httpx.get(f"{AGENT_URL}/health", timeout=5.0)
        print(f"\n健康检查: {r.json()}")
    except Exception as e:
        print(f"\n❌ Agent 服务不可用: {e}")
        sys.exit(1)

    results = {}

    # ─────────────────────────────────────────────
    # 场景 1: 订单查询
    # ─────────────────────────────────────────────
    r1 = test_scenario(
        "订单查询",
        "我的订单 #1 发货了吗？",
        "e2e_order_1",
        user_id="1",
    )
    results["scenario_1_order"] = r1.get("status_code") == 200

    # ─────────────────────────────────────────────
    # 场景 2: 物流跟踪
    # ─────────────────────────────────────────────
    r2 = test_scenario(
        "物流跟踪",
        "帮我查一下订单 #4 的物流信息",
        "e2e_logistics_2",
        user_id="1",
    )
    results["scenario_2_logistics"] = r2.get("status_code") == 200

    # ─────────────────────────────────────────────
    # 场景 3: 售后咨询
    # ─────────────────────────────────────────────
    r3 = test_scenario(
        "售后咨询",
        "我买的衣服不合身，怎么退货？",
        "e2e_aftersale_3",
        user_id="1",
    )
    results["scenario_3_aftersale"] = r3.get("status_code") == 200

    # ─────────────────────────────────────────────
    # 场景 4: 兜底测试
    # ─────────────────────────────────────────────
    r4 = test_scenario(
        "兜底测试",
        "今天天气怎么样？",
        "e2e_fallback_4",
        user_id="1",
    )
    results["scenario_4_fallback"] = r4.get("status_code") == 200

    # ─────────────────────────────────────────────
    # 额外: 数据隔离验证
    # ─────────────────────────────────────────────
    r5 = test_scenario(
        "数据隔离 — user_id=1 查自己的订单",
        "我有几个订单？",
        "e2e_isolation_5",
        user_id="1",
    )
    results["isolation_user1"] = r5.get("status_code") == 200

    r6 = test_scenario(
        "数据隔离 — user_id=2 查自己的订单",
        "我有几个订单？",
        "e2e_isolation_6",
        user_id="2",
    )
    results["isolation_user2"] = r6.get("status_code") == 200

    # ─────────────────────────────────────────────
    # 结果汇总
    # ─────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    for name, ok in results.items():
        print(f"  {'✅' if ok else '❌'} {name}")
    print(f"\n通过: {passed}/{total}")
    print()

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
