"""PostgresSaver 异步适配器

PostgresSaver v3.x 的 aput/aget_tuple/aget 方法未实现。
本适配器通过 asyncio.to_thread 将异步调用委托给同步方法。
"""

import asyncio
import logging
from typing import Any, Optional

from langgraph.checkpoint.postgres import PostgresSaver

logger = logging.getLogger(__name__)


class AsyncPostgresSaver(PostgresSaver):
    """支持异步的 PostgresSaver（委托给同步方法）"""

    async def aget_tuple(self, config: Any) -> Optional[Any]:
        return await asyncio.to_thread(self.get_tuple, config)

    async def aget(self, config: Any) -> Optional[Any]:
        return await asyncio.to_thread(self.get, config)

    async def aput(
        self,
        config: Any,
        checkpoint: Any,
        metadata: Any,
        new_versions: Any,
        **kwargs,
    ) -> Any:
        return await asyncio.to_thread(
            self.put, config, checkpoint, metadata, new_versions
        )

    async def aput_writes(
        self,
        config: Any,
        writes: Any,
        task_id: str,
        **kwargs,
    ) -> None:
        return await asyncio.to_thread(
            self.put_writes, config, writes, task_id
        )

    async def alist(self, config: Any, **kwargs) -> list[Any]:
        return await asyncio.to_thread(self.list, config, **kwargs)
