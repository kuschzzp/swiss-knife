"""额度范围与日历等跨生成用例共享的业务常量。"""

from zoneinfo import ZoneInfo

SITE_SCOPE = "site"
# 每日额度按北京时间换日，数据库时间戳仍统一存储为 UTC。
BEIJING = ZoneInfo("Asia/Shanghai")
