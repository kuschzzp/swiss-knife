"""查询字符串的纯构造函数；不依赖 ORM、HTTP 或具体业务模型。"""


def literal_contains_pattern(value: str) -> str:
    """构造 LIKE 包含匹配，保留用户输入的百分号、下划线和反斜线字面含义。

    调用方仍需向 SQLAlchemy 的 like/ilike 传入 ``escape="\\\\"``。
    这里不是 SQL 拼接或 SQL 注入防护：参数化绑定继续由 ORM 完成；转义负责
    防止用户搜索的 ``100%`` 或 ``part_name`` 意外扩大为通配符搜索。
    """
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
