"""生成任务应用模块。

contracts 定义提交契约，routing 选择可完整满足参数的单个渠道，quota
负责额度锁与结算，submission 将幂等、文件和数据库事务串成一个提交用例。
routes 适配前台 HTTP 请求，execution 由独立 Worker 调用上游并处理终态；
业务提交和额度模块不反向依赖 HTTP 路由或启动入口。
"""
