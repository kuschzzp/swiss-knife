"""任务保留期与额度日历等跨生成用例共享的业务常量。"""

from datetime import timedelta
from zoneinfo import ZoneInfo

# 保留期从任务进入终态开始计算，个人素材不使用这个清理规则。
RETENTION = timedelta(days=7)
SITE_SCOPE = "site"
# 每日额度按北京时间换日，数据库时间戳仍统一存储为 UTC。
BEIJING = ZoneInfo("Asia/Shanghai")
