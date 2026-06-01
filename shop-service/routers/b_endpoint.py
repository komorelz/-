"""
B 端管理接口（管理后台调用）
------------------------------
9 个端点，对应需求 B1-B9。

端点分组:
  B1      管理员登录
  B2-B4   分类管理（创建/编辑/删除）
  B5-B7   商品管理（发布/编辑/上下架）
  B8      全部订单查看
  B9      售后审核
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth import get_admin_user
from cache import invalidate_categories_cache, invalidate_product_cache
from database import fetch_all, fetch_one, get_cursor
from domain.user import create_access_token, verify_password
from models import (
    AfterSaleAuditRequest,
    CategoryCreateRequest,
    CategoryUpdateRequest,
    LoginRequest,
    LoginResponse,
    OrderDetailResponse,
    OrderItemResponse,
    OrderResponse,
    ProductCreateRequest,
    ProductStatusRequest,
    ProductUpdateRequest,
    UserResponse,
)

router = APIRouter()


# ━━━ 管理员登录 ━━━

# ════════════════════════════════════════════════════════
# B1 — POST /auth/login  管理员登录
# ════════════════════════════════════════════════════════

@router.post("/auth/login", response_model=LoginResponse, summary="管理员登录")
async def admin_login(body: LoginRequest):
    """管理员登录。

    仅 role='admin' 的用户可登录。
    登录成功返回 JWT token（payload 含 role='admin'）。

    Raises:
        401: 邮箱或密码错误 / 非管理员用户
    """
    row = fetch_one(
        "SELECT id, username, email, password_hash, phone, address, role "
        "FROM users WHERE email = %s AND role = 'admin'",
        (body.email,),
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    if not verify_password(body.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    token = create_access_token(user_id=row["id"], role="admin")
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": UserResponse(
            id=row["id"],
            username=row["username"],
            email=row["email"],
            phone=row["phone"],
            address=row["address"],
            role=row["role"],
        ),
    }


# ━━━ 分类管理 ━━━

# ════════════════════════════════════════════════════════
# B2 — POST /categories  创建分类
# ════════════════════════════════════════════════════════

@router.post("/categories", summary="创建分类")
async def admin_create_category(
    body: CategoryCreateRequest,
    admin: dict = Depends(get_admin_user),
):
    """创建商品分类。

    需要 Authorization: Bearer <admin_jwt_token>。

    Args:
        name: 分类名称（唯一）
        parent_id: 可选，父分类 ID

    Raises:
        401: Token 缺失/无效/非管理员
        400: 分类名已存在 / 父分类不存在
    """
    # 校验父分类存在性
    if body.parent_id is not None:
        parent = fetch_one("SELECT id FROM categories WHERE id = %s", (body.parent_id,))
        if not parent:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="父分类不存在",
            )

    # 校验名称唯一
    existing = fetch_one("SELECT id FROM categories WHERE name = %s", (body.name,))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="分类名称已存在",
        )

    with get_cursor() as cur:
        cur.execute(
            "INSERT INTO categories (name, parent_id) VALUES (%s, %s) RETURNING id",
            (body.name, body.parent_id),
        )
        row = cur.fetchone()

    invalidate_categories_cache()
    return {"message": "分类创建成功", "category_id": row["id"]}


# ════════════════════════════════════════════════════════
# B3 — PUT /categories/{id}  编辑分类
# ════════════════════════════════════════════════════════

@router.put("/categories/{category_id}", summary="编辑分类")
async def admin_update_category(
    category_id: int,
    body: CategoryUpdateRequest,
    admin: dict = Depends(get_admin_user),
):
    """编辑分类名称或父分类。

    需要 Authorization: Bearer <admin_jwt_token>。

    Raises:
        401: Token 缺失/无效/非管理员
        404: 分类不存在
        400: 名称冲突 / 父分类不存在 / 不能设为自身的子孙
    """
    cat = fetch_one("SELECT id, name, parent_id FROM categories WHERE id = %s", (category_id,))
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="分类不存在",
        )

    new_name = body.name if body.name is not None else cat["name"]
    new_parent = body.parent_id if body.parent_id is not None else cat["parent_id"]

    # 名称唯一
    if body.name and body.name != cat["name"]:
        dup = fetch_one("SELECT id FROM categories WHERE name = %s AND id != %s", (body.name, category_id))
        if dup:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="分类名称已存在",
            )

    # 父分类校验
    if body.parent_id is not None and body.parent_id != cat["parent_id"]:
        if body.parent_id == category_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="父分类不能设为自身",
            )
        # 检查父分类是否存在
        parent = fetch_one("SELECT id FROM categories WHERE id = %s", (body.parent_id,))
        if not parent:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="父分类不存在",
            )
        # 防环：新 parent 不能是当前分类的子孙
        descendant_ids = _get_descendant_ids(category_id)
        if body.parent_id in descendant_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="不能将分类移到其子分类下",
            )

    with get_cursor() as cur:
        cur.execute(
            "UPDATE categories SET name = %s, parent_id = %s WHERE id = %s",
            (new_name, new_parent, category_id),
        )

    invalidate_categories_cache()
    return {"message": "分类更新成功"}


def _get_descendant_ids(category_id: int) -> list[int]:
    """递归获取某分类的所有子孙 ID（DFS 后序：子树先于根）。"""
    result: list[int] = []
    children = fetch_all(
        "SELECT id FROM categories WHERE parent_id = %s", (category_id,)
    )
    for child in children:
        cid = child["id"]
        result.extend(_get_descendant_ids(cid))
        result.append(cid)
    return result


# ════════════════════════════════════════════════════════
# B4 — DELETE /categories/{id}  删除分类
# ════════════════════════════════════════════════════════

@router.delete("/categories/{category_id}", summary="删除分类")
async def admin_delete_category(
    category_id: int,
    admin: dict = Depends(get_admin_user),
):
    """删除分类（及其所有子分类）。

    需要 Authorization: Bearer <admin_jwt_token>。

    Raises:
        401: Token 缺失/无效/非管理员
        404: 分类不存在
    """
    cat = fetch_one("SELECT id, name FROM categories WHERE id = %s", (category_id,))
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="分类不存在",
        )

    # 递归删除子分类（从最深开始，避免 FK 约束冲突）
    descendant_ids = _get_descendant_ids(category_id)
    all_ids = list(descendant_ids) + [category_id]

    with get_cursor() as cur:
        for cid in all_ids:
            cur.execute("DELETE FROM categories WHERE id = %s", (cid,))

    invalidate_categories_cache()
    return {"message": f"分类 '{cat['name']}' 已删除"}


# ━━━ 商品管理 ━━━

# ════════════════════════════════════════════════════════
# B5 — POST /products  发布商品
# ════════════════════════════════════════════════════════

@router.post("/products", summary="发布商品")
async def admin_create_product(
    body: ProductCreateRequest,
    admin: dict = Depends(get_admin_user),
):
    """发布新商品。

    需要 Authorization: Bearer <admin_jwt_token>。

    通过 category_id 解析分类名称存入 products.category。

    Raises:
        401: Token 缺失/无效/非管理员
        400: 分类不存在 / 商品名重复
    """
    # 解析分类名称
    cat_row = fetch_one("SELECT name FROM categories WHERE id = %s", (body.category_id,))
    if not cat_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="分类不存在",
        )

    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO products (name, description, category, price, stock, image_url, status)
               VALUES (%s, %s, %s, %s, %s, %s, 'active')
               RETURNING id""",
            (body.name, body.description, cat_row["name"], body.price, body.stock, body.image_url),
        )
        row = cur.fetchone()

    # 新商品上架，失效列表缓存
    invalidate_product_cache()

    return {"message": "商品发布成功", "product_id": row["id"]}


# ════════════════════════════════════════════════════════
# B6 — PUT /products/{id}  编辑商品
# ════════════════════════════════════════════════════════

@router.put("/products/{product_id}", summary="编辑商品")
async def admin_update_product(
    product_id: int,
    body: ProductUpdateRequest,
    admin: dict = Depends(get_admin_user),
):
    """编辑商品信息。

    需要 Authorization: Bearer <admin_jwt_token>。

    Raises:
        401: Token 缺失/无效/非管理员
        404: 商品不存在
        400: 分类不存在
    """
    prod = fetch_one("SELECT id, name FROM products WHERE id = %s", (product_id,))
    if not prod:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="商品不存在",
        )

    # 解析分类
    category_name: str | None = None
    if body.category_id is not None:
        cat_row = fetch_one("SELECT name FROM categories WHERE id = %s", (body.category_id,))
        if not cat_row:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="分类不存在",
            )
        category_name = cat_row["name"]

    # 构建动态 UPDATE
    sets: list[str] = []
    params: list = []

    if body.name is not None:
        sets.append("name = %s")
        params.append(body.name)
    if body.description is not None:
        sets.append("description = %s")
        params.append(body.description)
    if category_name is not None:
        sets.append("category = %s")
        params.append(category_name)
    if body.price is not None:
        sets.append("price = %s")
        params.append(body.price)
    if body.stock is not None:
        sets.append("stock = %s")
        params.append(body.stock)
    if body.image_url is not None:
        sets.append("image_url = %s")
        params.append(body.image_url)

    if sets:
        params.append(product_id)
        with get_cursor() as cur:
            cur.execute(
                f"UPDATE products SET {', '.join(sets)} WHERE id = %s",
                tuple(params),
            )

    # 编辑后失效单品 + 列表缓存
    invalidate_product_cache(product_id)
    invalidate_product_cache()

    return {"message": "商品更新成功"}


# ════════════════════════════════════════════════════════
# B7 — PATCH /products/{id}/status  上下架
# ════════════════════════════════════════════════════════

@router.patch("/products/{product_id}/status", summary="上下架")
async def admin_toggle_product_status(
    product_id: int,
    body: ProductStatusRequest,
    admin: dict = Depends(get_admin_user),
):
    """切换商品上下架状态。

    需要 Authorization: Bearer <admin_jwt_token>。

    Raises:
        401: Token 缺失/无效/非管理员
        404: 商品不存在
        400: status 无效（仅支持 active / inactive）
    """
    if body.status not in ("active", "inactive"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="状态无效，仅支持 active / inactive",
        )

    prod = fetch_one("SELECT id FROM products WHERE id = %s", (product_id,))
    if not prod:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="商品不存在",
        )

    with get_cursor() as cur:
        cur.execute(
            "UPDATE products SET status = %s WHERE id = %s",
            (body.status, product_id),
        )

    status_text = "上架" if body.status == "active" else "下架"

    # 上下架后失效单品 + 列表缓存
    invalidate_product_cache(product_id)
    invalidate_product_cache()

    return {"message": f"商品已{status_text}"}


# ━━━ 订单管理 ━━━

# ════════════════════════════════════════════════════════
# B8 — GET /orders  查看全部订单
# ════════════════════════════════════════════════════════

@router.get("/orders", summary="查看全部订单")
async def admin_list_orders(
    status_filter: str = Query(None, alias="status", description="按状态筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    admin: dict = Depends(get_admin_user),
):
    """管理员查看全部订单。

    需要 Authorization: Bearer <admin_jwt_token>。

    支持状态筛选 + 分页，返回含用户信息 + 订单明细。
    """
    where = ""
    params: list = []

    if status_filter:
        where = " WHERE o.status = %s"
        params.append(status_filter)

    # 计数
    count_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM orders o{where}",
        tuple(params) if params else None,
    )
    total = count_row["cnt"] if count_row else 0

    # 分页
    offset = (page - 1) * page_size
    params.extend([page_size, offset])

    rows = fetch_all(
        f"""SELECT o.id, o.order_no, o.total_amount, o.status,
                   o.shipping_address, o.created_at, o.updated_at,
                   o.user_id, u.username, u.email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            {where}
            ORDER BY o.created_at DESC
            LIMIT %s OFFSET %s""",
        tuple(params),
    )

    data: list[dict] = []
    for row in rows:
        items = fetch_all(
            """SELECT product_id, product_name, product_price, quantity, subtotal
               FROM order_items WHERE order_id = %s""",
            (row["id"],),
        )
        data.append({
            "id": row["id"],
            "order_no": row["order_no"],
            "total_amount": float(row["total_amount"]),
            "status": row["status"],
            "shipping_address": row["shipping_address"],
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            "items": [dict(it) for it in items],
            "user": {
                "user_id": row["user_id"],
                "username": row["username"],
                "email": row["email"],
            },
        })

    return {
        "data": data,
        "page": page,
        "size": page_size,
        "total": total,
    }


# ━━━ 售后审核 ━━━

# ════════════════════════════════════════════════════════
# B9 — PUT /after-sales/{id}  售后审核
# ════════════════════════════════════════════════════════

@router.put("/after-sales/{after_sale_id}", summary="售后审核")
async def admin_audit_after_sale(
    after_sale_id: int,
    body: AfterSaleAuditRequest,
    admin: dict = Depends(get_admin_user),
):
    """管理员审核售后申请。

    需要 Authorization: Bearer <admin_jwt_token>。

    状态机:
        - approve:  pending → approved
        - reject:   pending → rejected
        - complete: approved → completed

    Raises:
        401: Token 缺失/无效/非管理员
        404: 售后记录不存在
        400: action 无效 / 当前状态不允许此操作
    """
    if body.action not in ("approve", "reject", "complete"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="审核操作无效，仅支持 approve / reject / complete",
        )

    record = fetch_one(
        "SELECT id, status FROM after_sales WHERE id = %s",
        (after_sale_id,),
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="售后记录不存在",
        )

    current_status = record["status"]
    action = body.action

    # 状态机校验
    allowed: dict[str, list[str]] = {
        "approve":  ["pending"],
        "reject":   ["pending"],
        "complete": ["approved"],
    }
    if current_status not in allowed.get(action, []):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前状态 '{current_status}' 不允许执行 '{action}' 操作",
        )

    # 映射 action → 目标状态
    target_status: dict[str, str] = {
        "approve":  "approved",
        "reject":   "rejected",
        "complete": "completed",
    }
    new_status = target_status[action]

    with get_cursor() as cur:
        cur.execute(
            "UPDATE after_sales SET status = %s, updated_at = NOW() WHERE id = %s",
            (new_status, after_sale_id),
        )

    return {"message": f"售后审核完成，状态已变更为 '{new_status}'"}


# ━━━ 补充查询端点 ━━━

# ════════════════════════════════════════════════════════
# B10 — GET /categories  查看分类列表
# ════════════════════════════════════════════════════════

@router.get("/categories", summary="查看分类列表")
async def admin_list_categories(
    admin: dict = Depends(get_admin_user),
):
    """管理员查看全部分类（含 parent_id，扁平列表）。

    需要 Authorization: Bearer <admin_jwt_token>。
    前端可基于 parent_id 构建树形结构。
    """
    rows = fetch_all(
        "SELECT id, name, parent_id FROM categories ORDER BY id"
    )
    return {"data": [dict(r) for r in rows]}


# ════════════════════════════════════════════════════════
# B11 — GET /after-sales  查看售后列表
# ════════════════════════════════════════════════════════

@router.get("/after-sales", summary="查看售后列表")
async def admin_list_after_sales(
    status_filter: str = Query(None, alias="status", description="按状态筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    admin: dict = Depends(get_admin_user),
):
    """管理员查看全部售后申请。

    需要 Authorization: Bearer <admin_jwt_token>。
    支持状态筛选 + 分页。
    """
    where = ""
    params: list = []

    if status_filter:
        where = " WHERE a.status = %s"
        params.append(status_filter)

    count_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM after_sales a{where}",
        tuple(params) if params else None,
    )
    total = count_row["cnt"] if count_row else 0

    offset = (page - 1) * page_size
    params.extend([page_size, offset])

    rows = fetch_all(
        f"""SELECT a.id, a.order_id, a.user_id, a.type, a.reason,
                   a.status, a.refund_amount, a.created_at, a.updated_at,
                   u.username, u.email
            FROM after_sales a
            JOIN users u ON u.id = a.user_id
            {where}
            ORDER BY a.created_at DESC
            LIMIT %s OFFSET %s""",
        tuple(params),
    )

    data = []
    for row in rows:
        data.append({
            "id": row["id"],
            "order_id": row["order_id"],
            "user_id": row["user_id"],
            "type": row["type"],
            "reason": row["reason"],
            "status": row["status"],
            "refund_amount": float(row["refund_amount"]) if row["refund_amount"] else 0,
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            "user": {
                "username": row["username"],
                "email": row["email"],
            },
        })

    return {"data": data, "page": page, "size": page_size, "total": total}


# ════════════════════════════════════════════════════════
# B12 — GET /dashboard  仪表盘统计
# ════════════════════════════════════════════════════════

@router.get("/dashboard", summary="仪表盘统计")
async def admin_dashboard(
    admin: dict = Depends(get_admin_user),
):
    """管理员仪表盘统计数据。

    需要 Authorization: Bearer <admin_jwt_token>。
    返回：商品总数、订单总数、待审核售后数、今日收入。
    """
    product_count = fetch_one("SELECT COUNT(*) AS cnt FROM products")
    order_count = fetch_one("SELECT COUNT(*) AS cnt FROM orders")
    pending_as = fetch_one(
        "SELECT COUNT(*) AS cnt FROM after_sales WHERE status = 'pending'"
    )
    today_revenue = fetch_one(
        "SELECT COALESCE(SUM(total_amount), 0) AS total FROM orders "
        "WHERE status NOT IN ('cancelled') AND created_at::date = CURRENT_DATE"
    )

    return {
        "data": {
            "product_count": product_count["cnt"] if product_count else 0,
            "order_count": order_count["cnt"] if order_count else 0,
            "pending_after_sales": pending_as["cnt"] if pending_as else 0,
            "today_revenue": float(today_revenue["total"]) if today_revenue else 0,
        },
    }
