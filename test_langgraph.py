"""LangGraph 升级端到端验证测试（长超时版本）"""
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


# 1. Health
print("1. Health Check")
h = api_get("/health")
check("health endpoint", h["status"] == "ok")

# 2. Create conversation
print("\n2. Create Conversation")
conv = api_post("/conversations", {"user_id": "test_user"})
conv_id = conv["conversation_id"]
check("got conversation_id", bool(conv_id))
print(f"   conversation_id: {conv_id}")

# 3. Chat (first round)
print("\n3. Chat Round 1: '我要退货怎么办？'")
t0 = time.time()
try:
    chat1 = api_post("/chat", {
        "conversation_id": conv_id,
        "message": "我要退货怎么办？"
    }, timeout=120)
    elapsed = time.time() - t0
    print(f"   Elapsed: {elapsed:.1f}s")
    check("got final_answer type", chat1["type"] == "final_answer", chat1.get("type", ""))
    check("has content", len(chat1.get("content", "")) > 10)
    print(f"   Response: {chat1['content'][:200]}")
except Exception as e:
    print(f"   [FAIL] Chat round 1 failed after {time.time()-t0:.1f}s: {e}")
    results["failed"] += 1

# 4. History
print("\n4. Conversation History")
try:
    history = api_get(f"/conversations/{conv_id}")
    check("has messages", len(history["messages"]) > 0)
    for m in history["messages"]:
        role = m['role']
        content = m['content'][:60] if m.get('content') else '(no content)'
        print(f"   [{role}] turn={m['turn_number']} {content}")
except Exception as e:
    print(f"   [FAIL] History fetch failed: {e}")
    results["failed"] += 1

# Summary
print(f"\n{'='*40}")
print(f"Results: {results['passed']} passed, {results['failed']} failed")
if results["failed"] == 0:
    print("Phase 0: ALL PASSED")
    sys.exit(0)
else:
    print("Phase 0: SOME TESTS FAILED")
    sys.exit(1)
