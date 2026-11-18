"""生成任务模块的兼容入口。

实际实现按职责放在 ``generation`` 包中。本模块保留已有导入路径，供 Web、
Worker 和后台服务渐进迁移；只重导出对象，不复制业务实现或维护第二套规则。
"""

from .generation.constants import BEIJING, RETENTION, SITE_SCOPE
from .generation.contracts import JobInput, JobRejected
from .generation.queries import available_models, visible_jobs
from .generation.quota import (
    lock_usage,
    quota_today,
    reserve_quota,
    settle_quota,
    user_quota,
    user_scope,
)
from .generation.routing import channel_order, route_model
from .generation.submission import existing_request, submit_job

__all__ = [
    "BEIJING",
    "RETENTION",
    "SITE_SCOPE",
    "JobInput",
    "JobRejected",
    "available_models",
    "visible_jobs",
    "lock_usage",
    "quota_today",
    "reserve_quota",
    "settle_quota",
    "user_quota",
    "user_scope",
    "channel_order",
    "route_model",
    "existing_request",
    "submit_job",
]
