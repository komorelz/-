"""Infrastructure 模块 —— 纯数据持久化层

不包含任何业务逻辑。
"""

from .database import get_db, get_connection
from .models import init_db

__all__ = [
    "get_db",
    "get_connection",
    "init_db",
]
