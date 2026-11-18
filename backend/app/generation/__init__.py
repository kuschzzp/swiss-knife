"""生成任务应用模块。

contracts 定义提交契约，routing 选择可完整满足参数的单个渠道，quota
负责额度锁与结算，submission 将幂等、文件和数据库事务串成一个提交用例。
此包不依赖 HTTP 路由，也不直接调用上游；上游执行由独立 Worker 负责。
"""
