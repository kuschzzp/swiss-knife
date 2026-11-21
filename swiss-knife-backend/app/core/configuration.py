"""可安全写入日志的配置错误：只携带字段名与固定说明，不包含实际配置值。"""

from pydantic import ValidationError


class ConfigurationError(RuntimeError):
    """message 必须是开发者定义的说明，禁止拼接密钥、连接地址或用户输入。"""

    def __init__(self, field: str, message: str) -> None:
        self.field = field
        self.message = message
        super().__init__(message)


def configuration_error_fields(error: Exception) -> dict:
    """仅从已知配置错误提取安全诊断信息，未知异常仍由安全调用栈定位。"""
    if isinstance(error, ConfigurationError):
        return {"invalid_field": error.field, "reason": error.message}
    if isinstance(error, ValidationError):
        descriptions = {
            "DATABASE_TYPE": "数据库类型只能为 sqlite 或 postgresql。",
            "STUDIO_LOG_LEVEL": "日志级别只能为 DEBUG、INFO、WARNING、ERROR 或 CRITICAL。",
            "STUDIO_LOG_FORMAT": "日志格式只能为 text 或 json。",
            "STUDIO_LOG_COLOR": "日志颜色只能为 auto、always 或 never。",
        }
        aliases = {
            "database_type": "DATABASE_TYPE",
            "log_level": "STUDIO_LOG_LEVEL",
            "log_format": "STUDIO_LOG_FORMAT",
            "log_color": "STUDIO_LOG_COLOR",
        }
        for item in error.errors(include_input=False, include_context=False):
            for location in item["loc"]:
                field = aliases.get(location, location)
                if field in descriptions:
                    return {"invalid_field": field, "reason": descriptions[field]}
        return {"reason": "运行配置格式无效，请检查 .env 中的字段。"}
    return {}
