# HTTP API

所有业务接口位于 `/api/`，采用同源 Cookie 会话。JSON 错误格式为 `{"error":"可展示的信息"}`；不会回传渠道的原始错误正文或 API Key。API 响应使用私有、不缓存策略。当前没有开放 OpenAPI 文档页，也没有个人 API Token 接口。

## 会话与 CSRF

先 `GET /api/session/` 获取当前账号及 CSRF Cookie。所有 POST、PUT、DELETE 请求都必须带 Cookie，并将当前 `csrftoken` Cookie 的值原样放入 `X-CSRFToken`。登录、注册、退出后应重新读取 token，因为它与会话绑定。

```js
await fetch('/api/session/', { credentials: 'same-origin' })
const csrf = () => decodeURIComponent(
  document.cookie.split('; ').find(v => v.startsWith('csrftoken='))?.slice(10) || '',
)
const response = await fetch('/api/login/', {
  method: 'POST', credentials: 'same-origin',
  headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
  body: JSON.stringify({ username: 'YOUR_ACCOUNT', password: 'YOUR_PASSWORD' }),
})
```

| 方法与路径 | 请求 | 响应 / 权限 |
| --- | --- | --- |
| GET `session/` | 无 | `{user,quota}`；匿名两项为 null |
| POST `register/` | JSON `username,password` | 201，创建普通用户并登录 |
| POST `login/` | JSON `username,password` | 200，会话信息 |
| POST `admin/login/` | 同上 | 必须为超级管理员，普通账号返回 403 |
| POST `logout/` | 空对象或无正文 | 撤销当前会话 |

用户名经过 NFKC 规范化与去首尾空白，长度 1–150，允许字母数字、Unicode 单词字符及 `.@+-`；重复检测忽略大小写。密码 8–256 字符且不能全为数字。会话 Cookie 为 HttpOnly，默认有效 14 天；CSRF Cookie 可被前端读取。

`quota` 为 `{limit,remaining}`，remaining 已扣除已用和预留额度；管理员两值均为 null。这里只显示个人额度，全站额度可能另外阻止本次提交。

## 模型与模板

需要登录：

- GET `models/`：返回启用模型，包含 `id,name,sizes,max_images,supports_reference,quality_options,background_options,variants`。同名上游模型合并，variants 不含渠道标识。
- GET `templates/`：启用模板列表，含 `id,name,category,prompt,requires_reference,example_image_url`。
- GET `templates/{id}/example/`：读取模板示例图。普通用户只能读取启用模板，管理员可以读取停用模板；响应为 WebP。

模板提示词是 Markdown 源文；展示端禁用原始 HTML 和 Markdown 图片，编辑器预览不执行脚本。

## 创建与查询生成任务

POST `jobs/` 使用 `multipart/form-data`，即使没有参考图也按表单提交：

| 字段 | 要求 |
| --- | --- |
| `request_id` | 客户端生成 UUID，用于同一用户的幂等重试 |
| `model` | 前台模型列表中的正整数 ID，不是上游模型名称 |
| `prompt` | 非空文本，最多 5000 字符 |
| `size` | 模型允许的尺寸或 `auto` |
| `count` | 整数 1–10，且满足具体模型、协议与额度限制；默认 1 |
| `quality` | `auto/low/medium/high`，默认 `auto` |
| `background` | `auto/opaque/transparent`，默认 `auto` |
| `reference` | 可选单个文件；PNG/JPEG/WebP，静态、10 MB、2000 万像素以内 |

首次提交返回 202 与 Job；相同 request_id 且参数、参考图摘要一致时返回 200 与原任务。重试时不要新建 UUID。相同 UUID 对应不同参数或过期任务返回 409，不会启动另一笔任务。前端在网络中断且输入未变时保留 request_id；主动再次生成使用新的 ID。

Job 包含 `id,prompt,model_name,size,count,quality,background,status,created_at,expires_at,error,images`，并提供执行时间、是否参考图等信息。`images` 每项含 `id,url,download_url`，URL 需要有效会话，不能当成公开永久图片链接。

| 方法与路径 | 含义 |
| --- | --- |
| GET `jobs/?page=1` | 当前账号未过期记录，每页 24，返回 `{items,next_page}` |
| GET `jobs/{uuid}/` | 当前账号的任务详情；不存在、别人的记录或已过期返回 404 |
| GET `images/{uuid}/` | 图片字节；本人或超级管理员可读未过期图片 |
| GET `images/{uuid}/?download=1` | 附件下载 |

状态为 `queued`、`running`、`succeeded`、`failed`、`uncertain`。后两种都不会自动重试；`uncertain` 特别表示上游可能已执行，预留额度暂不释放。任务结束起保留 7 天，图片与记录由 Worker 清理。

## 本地图片工具

POST `tools/{operation}/`，需要登录与 CSRF。`operation` 为 `remove-background`、`upscale` 或 `enhance`。表单字段 `image` 必填，放大可传 `scale=2` 或 `4`。

上传限制 12 MB、1200 万像素的静态 PNG/JPEG/WebP；放大后最多 2000 万像素。成功直接返回 PNG，不创建生成任务、不消耗生图配额，也不进入七日记录。本地放大使用 Lanczos，增强使用传统图像处理；抠图使用 rembg CPU 模型。它们不是额外的云端生图模型。

## 管理接口

以下路径都以 `/api/admin/` 开头，需要超级管理员；修改操作还需 CSRF。渠道的响应只有 `has_api_key`，不会回显明文或密文。所有整数记录 ID 必须为正数。

| 方法与路径 | 用途 |
| --- | --- |
| GET `channel-presets/` | 服务商预设、协议、文档地址、目录类型与协议能力上限 |
| GET / POST `channels/` | 列表 / 新增渠道 |
| PUT / DELETE `channels/{id}/` | 完整更新 / 删除 |
| POST `channels/{id}/discover/` | 返回 `{models,source,notice}`，不启用模型 |
| PUT `channels/{id}/models/` | JSON `{models:[ModelSettings...]}`，原子保存该渠道模型配置 |
| GET / POST `models/` | 所有模型配置 / 新增 |
| PUT / DELETE `models/{id}/` | 更新 / 删除单个模型 |
| GET / POST `templates/` | 所有模板 / 新增 |
| PUT / DELETE `templates/{id}/` | 更新 / 删除模板 |
| POST `templates/{id}/example/` | 表单 `image`，上传并重编码示例图 |
| DELETE `templates/{id}/example/` | 移除示例图，保留模板 |
| GET / PUT `policy/` | 读取或更新每日个人及全站普通用户上限 |
| GET `dashboard/` | 七日趋势、任务状态、模型用量、成功率及平均耗时 |
| GET `jobs/` | 全站任务分页与搜索 |
| GET `jobs/{uuid}/` | 任务详情、实际渠道快照与结果 |

ChannelInput 字段：`name,protocol,base_url,reference_field,enabled,priority,api_key`。priority 越大越优先，默认 0。编辑留空 Key 仅在同来源、同协议时保留原 Key。

ModelSettings 字段：`name,upstream_model,sizes,max_images,enabled,is_default,supports_reference,quality_options,background_options`；单独创建模型还需 `channel_id`。批量列表内上游 ID 不能重复，全站只能有一个启用的默认模型。空能力列表表示只开放自动质量或默认背景。

模板字段：`name,category,prompt,requires_reference,enabled,order`。示例图单独上传，最多 10 MB；无图时 URL 为 null。模板保存成功而后续图片上传失败时，文字已经保存，前端允许重试图片。

配额 PUT 字段为 `daily_user_limit,daily_site_limit`，范围 0–2147483647。

后台任务查询支持 `page,status,q,channel_id,created_from,created_to`。日期按北京时间计算，结束日期包含当天。q 搜索用户名、模型、渠道、提示词或完整任务 UUID；通配符作为普通字符处理。返回 `items,next_page,total,page,page_size`。图表基于仍在库中的数据，不是永久审计账本。

## 状态码

400 参数或业务条件不满足；401 未登录；403 CSRF 或管理员权限不足；404 不存在、无读取权或已过期；409 记录冲突、幂等冲突或仍被任务使用；422 参数结构或协议能力不合法；429 配额、认证尝试次数或工具并发受限；502 渠道目录读取失败；503 健康检查或本地抠图暂不可用。生图本身异步执行，失败信息从 Job 的状态与 error 字段读取。
