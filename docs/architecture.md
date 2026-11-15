# 代码架构与扩展

## 运行单元与依赖方向

项目采用模块化单体，部署单元是 Web、独立 Worker、Nginx 和 PostgreSQL。Web 接收用户请求、预留配额、写入队列；Worker 从同一数据库领取任务，调用生图适配器并保存图片。媒体卷由 Web 与 Worker 共享，Nginx 不直接暴露私有媒体目录。

```mermaid
flowchart LR
  UI[Vue 页面与组件] --> State[功能 composables / 领域能力规则]
  State --> HTTP[HTTP + CSRF]
  HTTP --> Routes[FastAPI routes]
  Routes --> Services[应用服务 / 任务与配额]
  Services --> DB[(PostgreSQL)]
  Worker[Worker] --> DB
  Worker --> Registry[Provider registry]
  Registry --> Adapters[厂商 adapters]
  Adapters --> Transport[受限 HTTP / 图片校验]
  Transport --> Upstream[上游生图服务]
  Worker --> Media[(私有媒体卷)]
  Routes --> Media
```

没有为每张表额外建立 Repository 抽象。事务和锁是当前 SQLAlchemy 服务的显式职责；外部生图协议则通过注册表隔离。领域规则不应通过导入某个 Vue 页面或后台 route 来复用。

## 后端模块

| 路径（相对 `backend/app`） | 职责 |
| --- | --- |
| `main.py` | App 工厂、生命周期、统一错误响应、安全响应头、健康检查、路由组合 |
| `settings.py` / `db.py` / `schema.py` | 配置、数据库引擎与 UTC 时间、启动初始化与版本迁移 |
| `models.py` | 持久化模型和约束 |
| `auth.py` | 密码哈希、会话、CSRF、认证限流、权限依赖 |
| `public.py` | 前台模型、模板、任务与图片的 HTTP 入口 |
| `jobs.py` | 路由选择、参数组合、幂等、配额预留与结算 |
| `worker.py` | 领取、执行、终态写入、异常分类、清理与停止信号 |
| `files.py` / `template_assets.py` | 参考图校验、私有文件原子写入、模板示例图生命周期 |
| `image_ops.py` | 有限尺寸的本地图片处理 |
| `admin/routes/` | 各后台功能的 HTTP 参数、依赖与状态码 |
| `admin/schemas.py` | 严格输入结构与基础字段验证 |
| `admin/serializers.py` | 稳定响应表示，排除密钥 |
| `admin/services/` | channels、models、templates、policy、dashboard、jobs 各自的事务与查询 |
| `provider_presets.py` | 无密钥的厂商预设、文档地址与参考模型提示 |
| `channel_catalog.py` | 不修改配置的远程 / 内置模型目录读取 |
| `providers/types.py` | 统一图片输入输出、失败与结果不确定异常 |
| `providers/capabilities.py` | 协议能力上限与参数映射规则 |
| `providers/registry.py` | 适配器端口、注册表、执行前校验 |
| `providers/adapters/` | OpenAI、JSON Images 厂商与 Gemini 的线上格式转换 |
| `providers/transport.py` | 请求时限、响应限流、错误分类、图片解码、公开地址下载与 DNS 固定 |

`app.admin.router` 和 `app.providers.generate_images` 是稳定入口。主应用与 Worker 不依赖适配器的具体实现。不要让预设模块调用后台服务，也不要让提供商代码查询用户表或结算配额。

后台服务接收 `Session` 与必要的 `Settings`，不接收 ASGI Request。路由负责从请求中取配置并调用服务。当前业务失败使用 HTTPException，后续若出现非 HTTP 的后台调用入口，可再引入应用层异常映射，无需现在扩大抽象。

## 前端模块

| 路径（相对 `frontend/src`） | 职责 |
| --- | --- |
| `domain/types.ts` | 会话、任务、模型、参数等公共类型 |
| `domain/generation.ts` | 参数组合、剩余数量、归一化与比例规则；没有 Vue 依赖 |
| `shared/http.ts` | 同源请求、超时、CSRF、ApiError |
| `shared/formatters.ts` | 时间、尺寸、状态文本、请求 UUID |
| `api.ts` | 公共兼容导出，供现有页面使用 |
| `studio.ts` | 应用会话与身份变化协调，注入公共上下文 |
| `features/generation/useDraft.ts` | 草稿、模板套用、模型选择 |
| `features/generation/useCatalog.ts` | 模型目录加载与身份版本防串号 |
| `features/generation/useJobs.ts` | 最近任务、去重更新、轮询与配额刷新 |
| `features/generation/useWorkspace.ts` | 工作台提交、幂等重试、参考图预览与页面状态 |
| `features/admin/types.ts` / `service.ts` | 后台领域类型与请求入口 |
| `features/admin/useAdminConsole.ts` | 后台路由、加载、筛选、保存与反馈协调 |
| `features/admin/useChannelCatalog.ts` | 目录发现、手动模型、能力编辑与批量保存 |
| `features/admin/components/` | 渠道列表、模板列表、渠道预设与字段 |
| `views/` / `components/` | 页面结构、可访问交互与通用控件 |

`DrawingSettings` 在本地副本上编辑，完成才应用到共享草稿；取消和 Escape 不写回。设置弹窗、模型切换、提交请求共用 `domain/generation.ts`，避免三份能力逻辑出现差异。身份变化递增版本号，旧身份的异步加载结果不再进入当前状态。

## 新增一种生图协议

如果只是 OpenAI Images 的地址或模型不同，应新增预设或后台渠道，不要复制适配器。如果认证、图片输入或响应结构不同，再增加协议适配器。

1. 在 `providers/adapters/vendor_x.py` 编写 `generate`，接收统一的 base_url、api_key、model、prompt、size、count、reference、reference_field、quality、background，返回 `list[GeneratedImage]`。
2. 使用 `transport.request_json` 复用时限、禁止重定向、错误分类和响应限流。返回的 URL 图片必须走共享校验与下载逻辑，不要直接 `httpx.get` 任意地址。
3. 在 `registry.py` 注册新协议；在 `capabilities.py` 声明其硬上限与标签，并在需要时增加尺寸映射。业务入口、配置保存和执行时都调用同一能力验证。
4. 在 `provider_presets.py` 增加预设。目录支持远程时扩展 `channel_catalog.py`；没有同鉴权模型目录时返回明确的 builtin 来源与说明。
5. 添加 MockTransport 协议测试：端点、鉴权、文生图、参考图、默认参数省略、返回解析、超时及不确定性、不支持参数不发请求。前端预设与能力约束从后台元数据读取，无需再维护同一份厂商表。
6. 使用独立凭据做小数量真实验证，再更新接入文档；不要把模拟测试描述为真实厂商验证。

最小示意（不能直接替代厂商文档）：

```python
from ..transport import request_json, _parse_images


def generate(*, base_url, api_key, model, prompt, size, count, reference, **options):
    body = {"model": model, "prompt": prompt}
    # 在这里按厂商规范映射 size/count/reference/options。
    payload, deadline = request_json(base_url, "/vendor-endpoint", api_key, count, json=body)
    # 在这里将厂商响应转成共享解析器的数据形状。
    normalized = {"data": payload["vendor_images"]}
    return _parse_images(normalized, count, deadline)
```

不能用多次上游请求来伪装单次多图能力。需要异步提交、轮询或取消任务的厂商，必须设计新的执行生命周期；本版的千问和 Seedream 适配器只覆盖同步生图。

## 数据与事务不变量

配额预留和任务插入在同一事务中。PostgreSQL 对额度行使用锁，并发 Worker 使用 `FOR UPDATE SKIP LOCKED` 领取任务；SQLite 将写事务串行化，不能作为生产并发证明。幂等由用户与 request_id 的唯一性约束保护。

默认模型更新使用事务 advisory lock，保证全站单默认。模型配置与渠道修改通过渠道行锁协调。模板文件先安全写入，再提交引用，失败时清理新文件，成功后移除旧文件。

上游成功返回不等于本地保存成功。只有已保存并关联到任务的图片才用于成功结算；无有效结果或执行状态不明确时保持 uncertain，不自动扣成确定失败并重试。图片下载对每次重定向重新检查公开地址，并将连接固定到检查后的 IP，防止 DNS 重绑定绕过。

## 验证与变更边界

后端 `tests/` 覆盖权限、CSRF、路由、额度、幂等、模板、任务生命周期和协议契约；前端 `tests/generation.test.ts` 覆盖不能拼接的能力组合、参考图归一化、分辨率保留与额度限制。`npm run build` 同时运行 Vue 类型检查。

本轮模块拆分不新增数据表，数据库版本仍为 3。新的 schema 变更必须在 `schema.py` 添加明确迁移，并补迁移测试和回滚说明；不要仅依赖 `create_all` 修改已有表。
