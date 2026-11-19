"""Web、Worker 与提供商共用的超时默认值，避免各层等待策略互相矛盾。"""

DEFAULT_JOB_TIMEOUT_SECONDS = 600
DEFAULT_QUEUE_TIMEOUT_SECONDS = 600
# Web 独立检查到期状态，不依赖正在等待上游的 Worker 返回。
JOB_SWEEP_INTERVAL_SECONDS = 15
