"""统一控制台日志：格式、上下文、敏感信息处理与安全异常调用栈。

只向标准输出写日志，由 PyCharm、终端或 Docker 收集；不另建日志文件。
业务事件通过 log_event 记录结构化字段，ContextVar 将请求/任务编号带入
同步线程与异步调用。异常只输出类型与调用位置，避免异常文本夹带 SQL 参数、
上游响应、密码或用户提示词；诊断原因应使用调用方提供的安全 reason 枚举。
"""

import json
import logging
import logging.config
import math
import os
import re
import sys
import traceback
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from app.core.provider_logging import ProviderDebugPayload, sanitize_provider_payload

_CONTEXT: ContextVar[dict[str, object]] = ContextVar("studio_log_context", default={})
_URL = re.compile(r"\b(?:https?|postgres(?:ql)?(?:\+psycopg)?|sqlite)://[^\s<>\"']+", re.I)
_TOKEN = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{10,})\b")
_AUTH = re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.I)
_ASSIGNMENT = re.compile(
    r"\b(?:authorization|proxy-authorization|cookie|set-cookie|x-api-key|api[_-]key|"
    r"x-goog-api-key|password|passwd|token|secret|prompt|b64_json)[\"']?\s*[:=]\s*[^\r\n]+",
    re.I,
)
_ENCODED = re.compile(r"[A-Za-z0-9+/=_-]{256,}")
_PRIVATE_FIELDS = {
    "body",
    "payload",
    "request",
    "response",
    "headers",
    "image",
    "images",
    "reference",
    "filename",
    "file_name",
    "base_url",
    "url",
    "database_url",
    "api_key",
    "data",
}
_RESERVED = {"timestamp", "level", "service", "logger", "event", "message"}
_LEVEL_COLORS = {
    logging.DEBUG: "\033[36m",
    logging.INFO: "\033[32m",
    logging.WARNING: "\033[33m",
    logging.ERROR: "\033[31m",
    logging.CRITICAL: "\033[1;35m",
}


def console_uses_color(mode: str = "auto") -> bool:
    """自动识别终端与 PyCharm；普通重定向保持纯文本，显式配置可覆盖自动判断。"""
    if mode not in {"auto", "always", "never"}:
        raise ValueError("日志颜色只能为 auto、always 或 never。")
    if mode != "auto":
        return mode == "always"
    if "NO_COLOR" in os.environ:
        return False
    # Run/Debug 控制台不一定报告 TTY，但 PyCharm 会提供此标记并渲染 ANSI 颜色。
    if os.environ.get("PYCHARM_HOSTED") == "1":
        return True
    if os.environ.get("TERM") == "dumb":
        return False
    try:
        return bool(sys.stdout.isatty())
    except (AttributeError, OSError, ValueError):
        # 被关闭或替换的输出流不能导致应用的日志初始化失败。
        return False


@contextmanager
def log_context(**fields: object) -> Iterator[None]:
    """临时关联请求/任务信息；退出时恢复，防止并发请求和后续任务串号。"""
    token = _CONTEXT.set({**_CONTEXT.get(), **fields})
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def log_event(
    logger: logging.Logger,
    level: int,
    event: str,
    message: str,
    *,
    exc_info: bool = False,
    **fields: object,
) -> None:
    """记录语义明确的事件；在产生记录时冻结上下文，便于测试和后续异步收集。"""
    if logger.isEnabledFor(level):
        logger.log(
            level,
            message,
            exc_info=exc_info,
            extra={"event": event, "fields": fields, "log_context": dict(_CONTEXT.get())},
        )


class ConsoleFormatter(logging.Formatter):
    """同一事件可渲染为单行文本或 JSON；两种格式共用敏感字段规则。"""

    def __init__(
        self,
        service: str = "web",
        log_format: str = "text",
        sensitive_values: tuple[str, ...] | list[str] = (),
        use_color: bool = False,
    ) -> None:
        super().__init__()
        self.service = service
        self.log_format = log_format
        self.use_color = use_color
        self.sensitive_values = tuple(value for value in sensitive_values if len(value) >= 8)

    @staticmethod
    def _public_url(match: re.Match) -> str:
        """URL 只保留 HTTP 主机与端口；移除认证、私密路径、查询参数和片段。"""
        try:
            url = urlsplit(match.group())
            if url.scheme.lower() not in {"http", "https"}:
                return "[database URL omitted]"
            host = url.hostname or "unknown"
            if ":" in host:
                host = f"[{host}]"
            port = f":{url.port}" if url.port else ""
            suffix = "/[path omitted]" if url.path not in {"", "/"} else url.path
            return f"{url.scheme}://{host}{port}{suffix}"
        except ValueError:
            return "[URL omitted]"

    def _text(self, value: str, limit: int = 500) -> str:
        """脱敏后再截断，避免先截断导致密钥只露出一半而逃过匹配。"""
        # Uvicorn 的 lifespan 会把格式化后的 traceback 当普通消息记录。
        # 这类原文可能包含 SQL/配置值；应用已单独记录安全栈，此处不能再次回显。
        if "Traceback (most recent call last):" in value:
            return "运行异常，详细调用位置请查看对应应用错误事件"
        for secret in self.sensitive_values:
            value = value.replace(secret, "[redacted]")
        value = _URL.sub(self._public_url, value)
        value = _AUTH.sub("[authorization omitted]", value)
        value = _TOKEN.sub("[redacted]", value)
        value = _ASSIGNMENT.sub("[sensitive value omitted]", value)
        value = _ENCODED.sub("[encoded data omitted]", value)
        value = "".join(character if character.isprintable() else " " for character in value)
        return value[:limit]

    def _value(self, value: object, depth: int = 0) -> object:
        """不对任意业务对象调用 repr；只接受有界的简单字段和容器。"""
        if isinstance(value, ProviderDebugPayload):
            # 只有显式SDK诊断快照可含提示词；仍补做应用主密钥脱敏。
            return sanitize_provider_payload(value.value, sensitive_values=self.sensitive_values)
        if depth > 3:
            return "[nested value omitted]"
        if value is None or isinstance(value, (bool, int)):
            return value
        if isinstance(value, float):
            return round(value, 3) if math.isfinite(value) else None
        if isinstance(value, (str, UUID, Path)):
            return self._text(str(value))
        if isinstance(value, Mapping):
            return self._fields(value, depth + 1)
        if isinstance(value, (tuple, list)):
            return [self._value(item, depth + 1) for item in value[:30]]
        return "[object omitted]"

    def _fields(self, fields: Mapping, depth: int = 0) -> dict:
        """黑名单字段不进入任何格式；公开元数据也有长度和层级上限。"""
        output = {}
        for key, value in list(fields.items())[:40]:
            if not isinstance(key, str):
                continue
            normalized = key.lower().replace("-", "_")
            if (
                normalized in _PRIVATE_FIELDS | _RESERVED
                or any(
                    part in normalized
                    for part in (
                        "password",
                        "passwd",
                        "secret",
                        "token",
                        "cookie",
                        "authorization",
                        "prompt",
                    )
                )
                or normalized.endswith(("_body", "_payload", "_data", "_headers", "_api_key"))
            ):
                continue
            output[self._text(key, 60)] = self._value(value, depth)
        return output

    def _exception(self, exc_info: tuple) -> dict:
        """保留有界调用位置与异常因果链，不输出异常消息、源代码行和局部变量。"""
        output = {"error_type": exc_info[0].__name__, "error_frames": []}
        error, trace = exc_info[1], exc_info[2]
        visited = set()
        causes = []
        while error is not None and id(error) not in visited and len(causes) < 5:
            visited.add(id(error))
            frames = [
                f"{Path(frame.filename).name}:{frame.lineno} in {frame.name}"
                for frame in traceback.extract_tb(trace)
            ]
            if not causes:
                output["error_frames"] = frames
                if isinstance(error, OSError) and error.errno is not None:
                    output["errno"] = error.errno
            else:
                causes[-1] += " | " + " -> ".join(frames)
            error = error.__cause__ or (
                error.__context__ if not error.__suppress_context__ else None
            )
            if error is not None:
                causes.append(type(error).__name__)
                trace = error.__traceback__
        if causes:
            output["error_causes"] = causes
        return output

    def formatException(self, exc_info: tuple) -> str:
        """兼容 logging 调用；始终使用安全调用栈，而不是默认的异常字符串。"""
        return json.dumps(self._exception(exc_info), ensure_ascii=False)

    def format(self, record: logging.LogRecord) -> str:
        fields = {
            **getattr(record, "log_context", _CONTEXT.get()),
            **getattr(record, "fields", {}),
        }
        if record.exc_info and record.exc_info[0]:
            fields.update(self._exception(record.exc_info))
        try:
            message = record.getMessage()
        except Exception:
            # logging 默认的格式失败处理会打印 record.args，可能暴露调用参数。
            message = "日志消息格式无效，已省略原始参数"
        output = {
            "timestamp": datetime.fromtimestamp(record.created)
            .astimezone()
            .strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "level": record.levelname,
            "service": self.service,
            "logger": self._text(record.name, 100),
            **self._fields(fields),
            "message": self._text(message),
        }
        if self.log_format == "json":
            return json.dumps(output, ensure_ascii=False)
        details = " ".join(
            f"{key}={value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}"
            for key, value in output.items()
            if key not in _RESERVED | {"request_id"}
        )
        request_id = f" {output['request_id']}" if output.get("request_id") else ""
        suffix = f" | {details}" if details else ""
        level = f"{output['level']:<7}"
        # 仅在安全字段格式化完成后为级别着色；立即复位，避免后续正文或下一行串色。
        # JSON 已在上方返回，永远不会被添加 ANSI 控制字符。
        if self.use_color and (color := _LEVEL_COLORS.get(record.levelno)):
            level = f"{color}{level}\033[0m"
        return f"{output['timestamp']} {level} [{output['service']}]{request_id} {output['message']}{suffix}"


class LibraryLogFilter(logging.Filter):
    """SDK即使在导入时受环境变量开启DEBUG，原始HTTP头也不能绕过项目诊断入口。"""

    NAMES = (
        "httpx",
        "httpx2",
        "httpcore",
        "httpcore2",
        "openai",
        "google_genai",
        "google.genai",
        "google.auth",
        "google.api_core",
        "sqlalchemy",
        "urllib3",
        "PIL",
        "watchfiles",
    )

    def filter(self, record: logging.LogRecord) -> bool:
        library = any(
            record.name == name or record.name.startswith(name + ".") for name in self.NAMES
        )
        return not library or record.levelno >= logging.WARNING


def logging_config(
    level: str = "INFO",
    log_format: str = "text",
    service: str = "web",
    sensitive_values: tuple[str, ...] = (),
    color: str = "auto",
) -> dict:
    """为入口和 Uvicorn 重载子进程生成相同配置；禁止第三方 HTTP/SQL 调试刷出数据。"""
    loggers = {
        name: {"handlers": [], "propagate": True, "level": "WARNING"}
        for name in LibraryLogFilter.NAMES
    }
    loggers.update(
        {
            "uvicorn": {"handlers": [], "propagate": True, "level": level},
            "uvicorn.error": {"handlers": [], "propagate": True, "level": level},
            "uvicorn.access": {"handlers": [], "propagate": False, "level": "CRITICAL"},
        }
    )
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"library_quiet": {"()": LibraryLogFilter}},
        "formatters": {
            "console": {
                "()": ConsoleFormatter,
                "service": service,
                "log_format": log_format,
                "sensitive_values": sensitive_values,
                "use_color": log_format == "text" and console_uses_color(color),
            }
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "console",
                "filters": ["library_quiet"],
            }
        },
        "root": {"handlers": ["console"], "level": level},
        "loggers": loggers,
    }


def configure_logging(
    level: str = "INFO",
    log_format: str = "text",
    service: str = "web",
    sensitive_values: tuple[str, ...] = (),
    color: str = "auto",
) -> dict:
    """替换本进程的控制台处理器，重复调用不叠加；返回配置供 Uvicorn 子进程复用。"""
    config = logging_config(level, log_format, service, sensitive_values, color)
    logging.config.dictConfig(config)
    return config
