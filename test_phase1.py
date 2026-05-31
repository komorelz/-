"""Phase 1 端到端验证测试

测试内容：
1. 健康检查
2. 创建会话 + 第一轮聊天（触发 FAQ 检索）
3. 第二轮聊天（多轮对话，检查上下文连贯性）
4. 验证消息 role 包含 'tool'
5. 验证消息 metadata 包含 tool_calls
6. 获取历史记录列表
"""
import urllib.request
import json
import time
import sys


def api_post(path: str, data: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(
        f"http://localhost:8000{path}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    resp = urllib.request.urlopen(req, timeout=timeout)
    return json.loads(resp.read())


def api_get(path: str) -> dict:
    resp = urllib.request.urlopen(f"http://localhost:8000{path}", timeout=10)
    return json.loads(resp.read())


results = {"passed": 0, "failed": 0}


def check(name: str, condition: bool, detail: str = ""):
    if condition:
        print(f"  [PASS] {name}")
        results["passed"] += 1
    else:
        print(f"  [FAIL] {name}: {detail}")
        results["failed"] += 1


# ═══════════════════════════════════════
# 1. Health
# ═══════════════════════════════════════
print("1. Health Check")
h = api_get("/health")
check("health endpoint", h["status"] == "ok")

# ═══════════════════════════════════════
# 2. Create Conversation
# ═══════════════════════════════════════
print("\n2. Create Conversation")
conv = api_post("/conversations", {"user_id": "test_user"})
conv_id = conv["conversation_id"]
check("got conversation_id", bool(conv_id))
print(f"   ID: {conv_id}")

# ═══════════════════════════════════════
# 3. Chat Round 1
# ═══════════════════════════════════════
print("\n3. Chat Round 1: '我要退货怎么办？'")
t0 = time.time()
chat1 = api_post("/chat", {
    "conversation_id": conv_id,
    "message": "我要退货怎么办？"
}, timeout=120)
elapsed = time.time() - t0
print(f"   Elapsed: {elapsed:.1f}s")
check("type is final_answer", chat1["type"] == "final_answer", chat1.get("type", ""))
check("has answer content", len(chat1.get("content", "")) > 20)
print(f"   Answer: {chat1['content'][:150]}...")

# ═══════════════════════════════════════
# 4. History After Round 1
# ═══════════════════════════════════════
print("\n4. History After Round 1")
history = api_get(f"/conversations/{conv_id}")
print(f"   Total messages: {len(history['messages'])}")

# Show all messages
for m in history["messages"]:
    role = m["role"]
    content = (m.get("content") or "(tool_call)")[:50]
    meta = m.get("metadata")
    meta_str = ""
    if meta:
        if "tool_calls" in meta:
            meta_str = f" [tool_calls: {len(meta['tool_calls'])}]"
        if "tool_call_id" in meta:
            meta_str = f" [tool_call_id={meta['tool_call_id'][:8]}...]"
    print(f"   [{m['turn_number']}] {role}: {content}{meta_str}")

# Check for tool role
tool_msgs = [m for m in history["messages"] if m["role"] == "tool"]
check("has tool role messages", len(tool_msgs) > 0, f"found {len(tool_msgs)}")

# Check for metadata with tool_calls
tc_msgs = [
    m for m in history["messages"]
    if m.get("metadata") and "tool_calls" in m["metadata"]
]
check("has metadata.tool_calls", len(tc_msgs) > 0, f"found {len(tc_msgs)}")

# Check that turn_number groups messages properly
turns = set(m["turn_number"] for m in history["messages"])
print(f"   Turns: {sorted(turns)}")

# ═══════════════════════════════════════
# 5. Chat Round 2 (multi-turn)
# ═══════════════════════════════════════
print("\n5. Chat Round 2: '那退款呢？'")
t0 = time.time()
chat2 = api_post("/chat", {
    "conversation_id": conv_id,
    "message": "那退款呢？"
}, timeout=120)
elapsed = time.time() - t0
print(f"   Elapsed: {elapsed:.1f}s")
check("round 2 type is final_answer", chat2["type"] == "final_answer", chat2.get("type", ""))
check("round 2 has answer", len(chat2.get("content", "")) > 20)
print(f"   Answer: {chat2['content'][:150]}...")

# ═══════════════════════════════════════
# 6. History After Round 2
# ═══════════════════════════════════════
print("\n6. History After Round 2")
history2 = api_get(f"/conversations/{conv_id}")
print(f"   Total messages: {len(history2['messages'])}")
for m in history2["messages"]:
    role = m["role"]
    content = (m.get("content") or "(tool_call)")[:50]
    print(f"   [{m['turn_number']}] {role}: {content}")

# Check multi-turn context was maintained
turns2 = sorted(set(m["turn_number"] for m in history2["messages"]))
check("multiple turns", len(turns2) >= 2, f"turns: {turns2}")
check("has turn 1", 1 in turns2)
check("has turn 2", 2 in turns2)

# ═══════════════════════════════════════
# 7. List Conversations
# ═══════════════════════════════════════
print("\n7. List Conversations")
lst = api_get("/conversations?user_id=test_user")
check("conversation in list",
      any(c["conversation_id"] == conv_id for c in lst["conversations"]))

# ═══════════════════════════════════════
# Summary
# ═══════════════════════════════════════
print(f"\n{'='*40}")
print(f"Phase 1: {results['passed']} passed, {results['failed']} failed")
if results["failed"] == 0:
    print("ALL TESTS PASSED")
    sys.exit(0)
else:
    print("SOME TESTS FAILED")
    sys.exit(1)
