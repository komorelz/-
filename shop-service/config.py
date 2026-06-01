"""
shop-service 配置模块
----------------------
从 .env 文件读取所有配置项，通过 Pydantic Settings 管理。
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置"""

    # ━━━ 数据库 ━━━
    DB_HOST: str = "shop-db"
    DB_PORT: int = 5432
    DB_USER: str = "shop"
    DB_PASS: str = "shop123456"
    DB_NAME: str = "shop_service"

    # ━━━ 数据库连接池 ━━━
    DB_POOL_MIN: int = 2
    DB_POOL_MAX: int = 10

    # ━━━ 认证 ━━━
    INTERNAL_API_TOKEN: str = "dev-internal-token-change-in-production"

    # ━━━ JWT（未来 C 端用） ━━━
    JWT_SECRET: str = "dev-jwt-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440  # 24 小时

    # ━━━ Redis ━━━
    REDIS_HOST: str = "shop-redis"
    REDIS_PORT: int = 6379

    # ━━━ 缓存 TTL ━━━
    CACHE_TTL_PRODUCT: int = 300          # 单品缓存 5 分钟
    CACHE_TTL_PRODUCT_LIST: int = 120     # 列表缓存 2 分钟
    CACHE_TTL_CATEGORIES_TREE: int = 1800 # 分类树缓存 30 分钟

    # ━━━ 限流 ━━━
    RATE_LIMIT_MAX: int = 100          # C 端（普通用户），次/分钟
    RATE_LIMIT_ADMIN_MAX: int = 300    # B 端（管理员），次/分钟
    RATE_LIMIT_WINDOW: int = 60

    # ━━━ 定时任务 ━━━
    ORDER_AUTO_CANCEL_MINUTES: int = 30

    # ━━━ 服务 ━━━
    SERVICE_PORT: int = 8001

    @property
    def database_url(self) -> str:
        """生成 psycopg2 DSN"""
        return (
            f"host={self.DB_HOST} port={self.DB_PORT} "
            f"dbname={self.DB_NAME} user={self.DB_USER} password={self.DB_PASS}"
        )

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }


# 全局单例
settings = Settings()
