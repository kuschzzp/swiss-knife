"""数据库适配器契约：集中描述驱动、引擎创建与方言插入策略。"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.engine import URL


@dataclass(frozen=True)
class DatabaseBackend:
    """每种数据库注册一次；连接和原子插入必须使用同一方言的实现。"""

    name: str
    drivers: frozenset[str]
    default_driver: str
    engine_factory: Callable[[URL], Engine]
    insert_factory: Callable[[Any], Any]
    url_validator: Callable[[URL], None] | None = None
