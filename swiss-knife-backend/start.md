# 后端本地启动

后端使用 FastAPI 和 SQLAlchemy。`main.py` 启动 Web，`run_worker.py` 启动生图、订阅同步和过期清理；实际生图需要两个进程。

## 第一次安装

准备 Git、uv、Python **3.12**。本地默认 SQLite，无需另装数据库。以下命令适用于 macOS / Linux：

```bash
# 尚未克隆时执行；已有仓库则直接进入根目录。
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife
uv sync --project swiss-knife-backend --locked --python 3.12
source swiss-knife-backend/.venv/bin/activate
```

虚拟环境位置可自选。若复用其他位置的环境，先激活，再执行 `uv sync --project swiss-knife-backend --locked --active`；Web、Worker 和检查命令使用同一解释器即可。

首次启动 Web 或 Worker 会自动创建缺失的根目录 `.env`，生成主密钥、渠道加密密钥和初始管理员密码；已有文件不改写、不自动补字段。也可手动复制 [.env.example](../.env.example)，但必须填写必填项。可选命令 `python swiss-knife-backend/main.py --init-env` 只创建配置，遇到已有文件拒绝覆盖。

## 启动 Web 和 Worker

打开两个终端，分别进入仓库根目录并激活所选环境：

```bash
# 终端一；--reload 在后端代码变化后自动重启。
python swiss-knife-backend/main.py --reload
```

```bash
# 终端二
python swiss-knife-backend/run_worker.py
```

健康检查 <http://localhost:8000/healthz/> 应返回 `{"status":"ok"}`。默认数据库为 `swiss-knife-backend/studio.sqlite3`，媒体为 `swiss-knife-backend/media/`；两个入口统一工作目录并读取根目录 `.env`。

再按[前端说明](../swiss-knife-frontend/start.md)启动页面，访问 <http://localhost:5173/admin>。初始账号密码查看 `.env` 的 `STUDIO_ADMIN_USERNAME`、`STUDIO_ADMIN_PASSWORD`；新数据库需自行配置渠道和模型。

按 `Ctrl+C` 停止进程，Worker 会等待在途任务和同步请求结束。只查看页面可暂不启动 Worker，但真实生图、定时同步和清理需要它。

## 管理员权限与每日额度

超级管理员仅由数据库初始化流程创建。已有管理员后，`STUDIO_ADMIN_USERNAME` 必须保持与该账号一致；配置不能将普通注册账号提升为管理员，也不能创建第二个管理员。修改 `.env` 中的初始密码不会重置已有账号密码，已运行账号通过个人中心修改密码。

前台仅在导航左下角显示超级管理员的后台入口；后台页面、登录和全部管理业务接口都核对服务端身份。未登录访问后台业务接口返回 401，普通用户返回 403；写操作另行校验 CSRF。普通注册账号不能通过提交角色或额度字段取得管理权限。

普通用户默认每人每日 **50 张**，全站每日 **1000 张**，配置保存在数据库中，由后台“站点配额”调整，不是 `.env` 参数。额度按北京时间 00:00 换日；排队和生成中的任务预留张数，成功后按实际出图结算，失败释放未使用张数。额度不足返回 429；相同请求编号重试不会重复扣额。超级管理员豁免个人与全站生图额度。

## 在 PyCharm 中运行

1. 打开整个 `swiss-knife` 仓库，完成依赖安装。
2. Python Interpreter 选择所选虚拟环境的 `bin/python`，例如 `swiss-knife-backend/.venv/bin/python`；根项目与后端模块使用同一解释器。
3. 分别右键运行 `main.py`、`run_worker.py`，允许两个进程同时运行。Web 的 Parameters 可填 `--reload`；Working directory 设为后端目录的绝对路径。

直接选择 Python 解释器运行，无需再套 `uv run`。本机 `.idea/` 不进入仓库。

## 更新与数据迁移

先停止 Web、Worker 和前端，备份原 `.env`、数据库及整个媒体目录。默认 SQLite 的本地备份可在仓库根目录执行；进程必须已经停止，避免数据库与图片在备份期间继续变化：

```bash
umask 077
BACKUP_DIR="backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
cp .env "$BACKUP_DIR/site.env"
cp swiss-knife-backend/studio.sqlite3 "$BACKUP_DIR/database.sqlite3"
tar -C swiss-knife-backend/media -czf "$BACKUP_DIR/media.tar.gz" .
git rev-parse HEAD > "$BACKUP_DIR/commit.txt"
```

自定义数据库或媒体位置时替换为实际路径；PostgreSQL 使用 `pg_dump`，不要复制数据库文件。将备份另存到机器之外，确认每一步成功后再更新：

```bash
git pull --ff-only
uv sync --project swiss-knife-backend --locked
```

其他位置的环境先激活，依赖命令加 `--active`。前端目录执行 `npm ci`，然后重启三个进程；当前前端包含 ECharts 和 Element Plus，Python 包以 `uv.lock` 为准。

保留原 `.env`、数据库和媒体。修改初始化管理员密码配置不会重置已有账号密码；个人中心修改密码也不会回写 `.env`。

数据库当前版本 **10**，启动自动迁移，升级前先备份：

- **9 → 10**：为模型增加输出格式、压缩、复杂度、审核、输入保真度、遮罩/标记图和参考图上限能力；为任务保存新增参数、遮罩/标记图摘要、上游用量和实际参数快照。已有模型默认只开放 PNG 输出，参考图上限沿用旧值。
- **8 → 9**：为用户删除的终态任务保留匿名统计行，旧任务默认未删除。
- **7 → 8**：增加头像字段、将管理员模板纳入素材目录，保留账号、任务、素材及收藏。
- **早于 7**：清理旧公共素材目录、旧公共收藏关联、旧内置模板以及 OpenAI/Gemini 之外的渠道和模型；相关待执行任务转为失败并释放额度。保留账号、生成记录、个人上传和个人配方正文，移除配方中指向旧公共素材的关联。清理仅执行一次。
- 旧 PostgreSQL 配置需补 `DATABASE_TYPE=postgresql`；已有 `.env` 不自动补写，日志和超时等可选项使用程序默认值。

Docker 升级及配套备份见[部署说明](../docker/README.md#备份更新与恢复)。

更新后依次启动 Web、Worker 和前端，确认 `/healthz/`、日志中的“Web 初始化完成，可以接收请求”/“Worker 初始化完成”及页面状态。升级失败时先保留失败日志；若要回滚，应恢复备份对应的代码、数据库、媒体与密钥，不能直接用旧代码打开已经迁移的数据库。本次入口去重和模型删除草稿修复未新增数据库版本。

## 数据库与密钥

在根目录 `.env` 配置；修改后同时重启 Web 和 Worker：

```dotenv
# 默认：不需要安装数据库服务
DATABASE_TYPE=sqlite
DATABASE_URL=sqlite:///./studio.sqlite3

# 改用 PostgreSQL 时，同时替换上面两项
# DATABASE_TYPE=postgresql
# DATABASE_URL=postgresql+psycopg://用户名:密码@主机:5432/数据库名
```

仅接受 `sqlite` / `postgresql`，类型与地址必须匹配。PostgreSQL 数据库需先建好，密码特殊字符做 URL 编码；切换地址不会自动迁移原数据。媒体相对路径按仓库根目录解析。

`STUDIO_SECRET_KEY` 用于认证相关校验；`STUDIO_CHANNEL_KEY` 是 Fernet 渠道密钥加密密钥，**不是上游 API Key**。保留原加密密钥才能读取已保存的渠道配置。所有字段说明以 [.env.example](../.env.example) 为准。

## 日志与超时

日志直接输出到终端或 PyCharm Run 窗口。根目录 `.env` 可配置：

| 配置                                | 默认值 | 说明                                                        |
| ----------------------------------- | ------ | ----------------------------------------------------------- |
| `STUDIO_LOG_LEVEL`                  | `INFO` | 可选 DEBUG / INFO / WARNING / ERROR / CRITICAL              |
| `STUDIO_LOG_FORMAT`                 | `text` | 毫秒时间、级别、角色、请求编号和说明；也可用 json           |
| `STUDIO_LOG_COLOR`                  | `auto` | 终端/PyCharm 按级别着色；always 强制、never 关闭，JSON 无色 |
| `STUDIO_QUEUE_TIMEOUT_SECONDS`      | `600`  | 排队时限，允许 30～86400 秒                                 |
| `STUDIO_GENERATION_TIMEOUT_SECONDS` | `600`  | 开始执行后的总时限，允许 30～3600 秒                        |
| `STUDIO_WORKER_CONCURRENCY`         | `5`    | 每个 Worker 进程的并发生成任务数，修改后重启 Worker         |

Worker 有空闲线程时领取任务，满载时其余任务继续排队。启动多个 Worker 时，每个进程各用自己的并发上限。

时间格式为 `yyyy-MM-dd HH:mm:ss.SSS`，不输出 `event`；文本请求编号直接显示。DEBUG 可查看第三方请求参数和响应，包含提示词；密钥、认证信息和图片编码脱敏，长内容截断。排查时用响应头 `X-Request-ID` 找 Web 日志，再以 `job_id` 关联 Worker；不启用 SDK 原始调试输出。

排队与执行分别计时，默认各 10 分钟；执行预算覆盖上游请求和图片下载，连续 120 秒无数据可提前失败，心跳不延长总时限。Web 每 15 秒回收到期任务，Worker 停止时也能结束等待。失败释放未出图部分预留额度，“重新生成”按原参数创建新任务；SDK 自动重试已关闭，手动重试可能再次计费。

失败原因保留上游 HTTP 状态、错误码和说明，经脱敏后最多展示 500 字符；历史卡片、后台任务行展示摘要，详情支持查看和复制。旧任务未保存的原始错误无法恢复。

## 渠道、素材与存储

渠道使用 OpenAI / Gemini 协议和官方 `openai` / `google-genai` SDK。上游目录用于查找模型 ID，生图和带图能力以实际接口响应为准。参考图能力按渠道内单条模型配置生效，模型路由会筛选支持本次参考图输入的渠道。配置操作见[前端说明](../swiss-knife-frontend/start.md#配置渠道和模型)。

OpenAI 高级参数同样按单条模型的能力声明逐项校验：输出格式、压缩率、规划复杂度、内容审核、输入保真度、遮罩图和标记图未声明时不会发送。GPT Image 2 系列支持 16 倍数、1:3～3:1、最大 3840x2160 的任意合法尺寸；其他 GPT Image 仅标准尺寸；未知网关模型按管理员配置的尺寸白名单执行。透明背景只允许 PNG/WebP，压缩率只用于 WebP/JPEG，遮罩与标记图互斥且均需与第一张参考图同尺寸。

删除渠道会立即移除其配置和加密密钥；渠道编辑内删除模型先记入草稿，点击“保存渠道”后才删除本站配置，取消编辑会放弃待删除项。两种操作都保留历史任务快照，有相关排队或生成中任务时需等待结束。模型批量接口将新增、修改与显式删除统一校验并提交，活动任务冲突时整批模型改动不生效；渠道连接仍是独立请求，模型批次失败不会撤销已保存的连接。

生成图片和任务参考图保留七天。确认删除任务会同时移除记录及相关图片；排队任务可取消并释放额度，生成中需等待结束，已出图额度不因删除退还。终态记录删除后不再出现在前台或后台任务列表，但运营概览保留匿名统计。个人素材和头像不参与七日清理；头像限静态 JPEG/PNG/WebP、5 MB、2000 万像素，统一保存为 512×512 WebP。

七个内置来源由 Worker 首次及定时同步（默认每日），后台也可立即同步。新内容直接展示，隐藏状态在同步后保留；内置来源可关闭，自定义来源可删除。管理员模板同步进入同一目录。数据库保存提示词和来源元数据，浏览器按需加载远端案例图；用户明确添加参考图时后端才获取、校验，不在仓库打包第三方图库。

同步失败保留上次内容。内置来源支持固定 jsDelivr 回退，共用 45 秒预算；自定义地址需为公共 HTTPS JSON，不跟随重定向。最小订阅格式：

```json
[
  {
    "id": "portrait-001",
    "title": "自然光人像",
    "prompt": "在窗边自然光下拍摄一张人像。",
    "coverUrl": "https://example.com/portrait.webp",
    "sourceUrl": "https://example.com/prompts/portrait-001",
    "author": "作者",
    "tags": ["人像"],
    "referenceImageUrls": []
  }
]
```

`id/title/prompt` 必填，id 在来源内稳定唯一；快照 1～15000 条、至多 16 MB，提示词至多 32000 字符。整份校验成功才替换，不再提供的条目停止展示。`coverUrl` 是效果示例，不能当作输入参考图；`referenceImageUrls` 明确提供参考图，使用与否由用户决定。

## 工程与检查

业务分布于 `app/core`（配置与日志）、`persistence`（数据库与迁移）、`auth`（认证与资料）、`generation`（任务与额度）、`providers`（协议适配）、`media`（图片）、`library`（素材）和 `admin`（管理）。启动入口只有后端根目录的两个脚本。

在仓库根目录、所选环境中按需执行：

```bash
python tools/check.py --backend-only  # 静态检查、格式与隔离测试，无真实生图调用
make check                           # 前后端依赖安装后执行完整检查
```

端口冲突可用 `main.py --port 8001`，并调整[前端代理](../swiss-knife-frontend/start.md#与后端联调)。排队不动先检查 Worker 和数据库一致性，配置不生效先重启两个进程。首次背景抠除会下载推理模型，需可联网。

## 手动页面验收

按需手动检查以下流程，真实生图可能计费；复杂页面测试由用户操作或另行授权：

1. **创作与记录**：切换模型、保存/取消画图设置、刷新恢复设置；生成中/成功/失败布局、记录自动加载、详情抽屉、下载复用和删除确认。
2. **素材**：常驻搜索筛选、自动加载、收藏和套用；参考图可选，效果图不混入输入图。后台隐藏/关闭来源后前台不可见，重新同步不重置隐藏。
3. **渠道与后台**：默认进入连接设置，点下一步校验并拉取目录；应用模型能力后保存。删除测试模型后先取消，重开应恢复；再次删除并保存才生效。有活动任务时保存删除应被拦截。另查运营刷新、日期范围和同步失败后旧素材展示。
4. **账号与权限**：管理员入口只保留左下角，普通注册用户不可见且不能访问后台；新用户默认显示每日 50 张，管理员显示不限。检查验证码、密码查看、头像替换与恢复默认；修改密码后当前会话可用，其他会话失效。
5. **反馈与排查**：失败原因展示与复制、删除前确认、顶部消息消失及悬停暂停；DEBUG 参数和响应可查，敏感信息已脱敏。
6. **布局**：桌面和窄屏操作无遮挡；联想标题输入时暂停、减少动态效果时静止，图片加载失败显示占位。
