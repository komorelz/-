"""
Redis 缓存层 — 商品数据 + 分类树缓存

缓存策略：Read-Through（读未命中从 DB 加载后回填）
失效策略：Write-Invalidate（写操作删除对应缓存 key）
"""

import json
import logging
import threading
from collections import defaultdict

import redis

from config import settings

logger = logging.getLogger("shop-service.cache")

# ═══════════════════════════════════════════════════
# 全局连接（延迟初始化，支持无 Redis 场景）
# ═══════════════════════════════════════════════════

_redis_client: redis.Redis | None = None
_redis_available: bool | None = None

# 缓存命中率统计（线程安全）
_stats_lock = threading.Lock()
_cache_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"hits": 0, "misses": 0})

# TTL 从配置读取
_PRODUCT_TTL = settings.CACHE_TTL_PRODUCT
_PRODUCT_LIST_TTL = settings.CACHE_TTL_PRODUCT_LIST
_CATEGORIES_TREE_TTL = settings.CACHE_TTL_CATEGORIES_TREE


def init_redis():
    """初始化 Redis 连接，内部调用 connect() 并探测可用性。"""
    global _redis_client, _redis_available
    try:
        _redis_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            socket_connect_timeout=2,
            decode_responses=True,
        )
        _redis_client.ping()
        _redis_available = True
        logger.info("Redis 连接成功 | TTL: product=%ss list=%ss categories_tree=%ss",
                    _PRODUCT_TTL, _PRODUCT_LIST_TTL, _CATEGORIES_TREE_TTL)
    except Exception as exc:
        _redis_available = False
        _redis_client = None
        logger.warning("Redis 不可用，缓存功能关闭: %s", exc)


def close_redis():
    """关闭 Redis 连接。"""
    global _redis_client, _redis_available
    if _redis_client:
        try:
            _redis_client.close()
        except Exception:
            pass
    _redis_client = None
    _redis_available = False


def _r() -> redis.Redis:
    """获取 Redis 客户端。"""
    if not _redis_available or _redis_client is None:
        raise RuntimeError("Redis 不可用")
    return _redis_client


def _record_hit(namespace: str):
    """记录缓存命中"""
    with _stats_lock:
        _cache_stats[namespace]["hits"] += 1


def _record_miss(namespace: str):
    """记录缓存未命中"""
    with _stats_lock:
        _cache_stats[namespace]["misses"] += 1


def get_cache_stats() -> dict:
    """获取缓存命中率统计快照"""
    with _stats_lock:
        result = {}
        for ns, stats in _cache_stats.items():
            total = stats["hits"] + stats["misses"]
            hit_rate = round(stats["hits"] / total * 100, 1) if total > 0 else 0
            result[ns] = {
                "hits": stats["hits"],
                "misses": stats["misses"],
                "hit_rate_pct": hit_rate,
            }
        return result


def reset_cache_stats():
    """重置缓存统计"""
    with _stats_lock:
        _cache_stats.clear()


# ═══════════════════════════════════════════════════
# 商品缓存
# ═══════════════════════════════════════════════════


def cache_product(product_id: int, data: dict, ttl: int | None = None):
    """缓存单个商品。"""
    try:
        key = f"product:{product_id}"
        _r().setex(key, ttl or _PRODUCT_TTL, json.dumps(data, default=str))
    except Exception:
        pass  # 缓存失败不阻塞业务


def get_cached_product(product_id: int) -> dict | None:
    """获取缓存的单个商品。"""
    try:
        key = f"product:{product_id}"
        raw = _r().get(key)
        if raw:
            _record_hit("product")
            return json.loads(raw)
        _record_miss("product")
        return None
    except Exception:
        _record_miss("product")
        return None


def cache_product_list(
    category: str | None,
    keyword: str | None,
    page: int,
    page_size: int,
    data: dict,
    ttl: int | None = None,
):
    """缓存商品列表。"""
    try:
        cat_key = category or "_all"
        kw_key = keyword or "_all"
        key = f"products:{cat_key}:{kw_key}:{page}:{page_size}"
        _r().setex(key, ttl or _PRODUCT_LIST_TTL, json.dumps(data, default=str))
    except Exception:
        pass


def get_cached_product_list(
    category: str | None,
    keyword: str | None,
    page: int,
    page_size: int,
) -> dict | None:
    """获取缓存的商品列表。"""
    try:
        cat_key = category or "_all"
        kw_key = keyword or "_all"
        key = f"products:{cat_key}:{kw_key}:{page}:{page_size}"
        raw = _r().get(key)
        if raw:
            _record_hit("product_list")
            return json.loads(raw)
        _record_miss("product_list")
        return None
    except Exception:
        _record_miss("product_list")
        return None


# ═══════════════════════════════════════════════════
# 分类树缓存
# ═══════════════════════════════════════════════════

_CATEGORIES_TREE_KEY = "categories:tree"


def cache_categories_tree(data: list[dict], ttl: int | None = None):
    """缓存分类树。"""
    try:
        _r().setex(
            _CATEGORIES_TREE_KEY,
            ttl or _CATEGORIES_TREE_TTL,
            json.dumps(data, default=str),
        )
    except Exception:
        pass


def get_cached_categories_tree() -> list[dict] | None:
    """获取缓存的分类树。"""
    try:
        raw = _r().get(_CATEGORIES_TREE_KEY)
        if raw:
            _record_hit("categories_tree")
            return json.loads(raw)
        _record_miss("categories_tree")
        return None
    except Exception:
        _record_miss("categories_tree")
        return None


def invalidate_categories_cache():
    """清除分类树缓存（分类 CRUD 后调用）。"""
    try:
        _r().delete(_CATEGORIES_TREE_KEY)
        logger.info("分类树缓存已失效")
    except Exception:
        pass


def get_categories_tree() -> list[dict]:
    """获取分类树（Read-Through 模式）。

    优先从 Redis 读取，未命中则从 DB 构建并回填缓存。
    返回格式: [{id, name, parent_id, children: [...]}, ...]
    """
    cached = get_cached_categories_tree()
    if cached is not None:
        return cached

    # 从 DB 加载
    from database import fetch_all

    rows = fetch_all("SELECT id, name, parent_id FROM categories ORDER BY id")
    tree = _build_tree(rows)
    cache_categories_tree(tree)
    logger.info("分类树缓存已回填: %d 个根节点", len(tree))
    return tree


def _build_tree(rows: list[dict]) -> list[dict]:
    """将扁平分类行构建为嵌套树结构。"""
    node_map: dict[int, dict] = {}
    roots: list[dict] = []

    for row in rows:
        node = {
            "id": row["id"],
            "name": row["name"],
            "parent_id": row.get("parent_id"),
            "children": [],
        }
        node_map[row["id"]] = node

    for node in node_map.values():
        pid = node["parent_id"]
        if pid is not None and pid in node_map:
            node_map[pid]["children"].append(node)
        else:
            roots.append(node)

    return roots


# ═══════════════════════════════════════════════════
# 通用失效
# ═══════════════════════════════════════════════════


def invalidate_product_cache(product_id: int | None = None):
    """清除商品相关缓存。

    Args:
        product_id: 如果给出，清除单品的缓存；否则清除所有商品列表缓存。
    """
    try:
        r = _r()
        if product_id:
            r.delete(f"product:{product_id}")
        # 清除列表缓存（scan 避免阻塞）
        cursor = 0
        while True:
            cursor, keys = r.scan(cursor=cursor, match="products:*", count=100)
            if keys:
                r.delete(*keys)
            if cursor == 0:
                break
        logger.info(
            "缓存已失效: %s",
            f"product:{product_id}" if product_id else "all product lists",
        )
    except Exception:
        pass
