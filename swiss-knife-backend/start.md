# 后端本地启动

后端工程名和目录名均为 `swiss-knife-backend`。Web 处理登录、管理和生成请求，Worker 独立执行图片任务并定时清理过期生成图片；实际生图需要两个进程都运行。

## 第一次安装

准备 Git、uv 和 Python 3.12。uv 可以按需准备 Python 3.12；本地默认使用 SQLite，无需 PostgreSQL 或 Docker。以下命令适用于 macOS / Linux。

如果尚未克隆：

```bash
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife
```

已经克隆时，请在 PyCharm 中打开整个 `swiss-knife` 仓库，并让终端位于仓库根目录；若当前就在本文件所在目录，先执行 `cd ..`。下面两步均在根目录执行：

```bash
# 锁定 Python 与依赖版本，只使用仓库根目录这一个虚拟环境。
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --project swiss-knife-backend --locked --python 3.12

# 创建根目录 .env，自动生成随机密钥和首次管理员密码。
.venv/bin/python swiss-knife-backend/main.py --init-env
```

不要手工把 `.env.example` 中的空密钥原样当作配置使用。`--init-env` 遇到已有 `.env` 会拒绝覆盖；已有配置请按根目录 [.env.example](../.env.example) 的中文说明编辑。

## 启动 Web 和 Worker

打开两个终端，都先进入仓库根目录：

```bash
# 终端一：Web；开发时 --reload 会在后端代码变动后重启。
.venv/bin/python swiss-knife-backend/main.py --reload
```

```bash
# 终端二：图片任务执行与定时清理。
.venv/bin/python swiss-knife-backend/run_worker.py
```

Web 健康检查为 <http://localhost:8000/healthz/>，成功返回 `{"status":"ok"}`。首次启动会创建 `swiss-knife-backend/studio.sqlite3`、数据库表、初始管理员和素材目录。默认媒体目录为 `swiss-knife-backend/media/`；Web 与 Worker 读取同一份根目录 `.env`，入口脚本会统一工作目录。

浏览器中的完整界面由前端提供，请继续按照 [前端 start.md](../swiss-knife-frontend/start.md) 启动前端。访问 <http://localhost:5173/admin>，使用 `.env` 的 `STUDIO_ADMIN_USERNAME`、`STUDIO_ADMIN_PASSWORD` 登录。新数据库没有任何生图渠道，需在“渠道与模型”填写自己的地址和 Key、拉取并启用模型。

只看页面和管理数据时可以暂不启动 Worker；提交真实生图任务后，Worker 必须运行，否则任务会一直排队。终端按 `Ctrl+C` 停止进程；Worker 会等待当前任务结束再退出。

## 在 PyCharm 中运行

1. 打开仓库根目录 `swiss-knife`，完成上述依赖安装与配置初始化。
2. 在 Python Interpreter 中添加“已有环境”，选择根目录 `.venv/bin/python`；根项目和后端模块都使用这个解释器。不要另建 `swiss-knife-backend/.venv`。
3. 右键 `swiss-knife-backend/main.py`，选择运行；运行 `swiss-knife-backend/run_worker.py` 启动 Worker，并允许两个进程同时运行。
4. 需要自动重载时，在 Web 运行配置的 Parameters 中填写 `--reload`。若手工填写 Working directory，设为 `swiss-knife-backend` 的绝对路径。

项目不再保存 `.run/` 共享配置，以上入口可以直接运行。PyCharm 自动生成的 `.idea/` 只是本机状态，不进入仓库。

## 日常检查与排查

以下命令在仓库根目录执行，不调用真实生图服务：

```bash
# 更新本机依赖，仍使用锁文件和根目录 .venv。
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --project swiss-knife-backend --locked --python 3.12

# 后端静态检查、排版和隔离测试。
.venv/bin/python tools/check.py --backend-only

# 前后端依赖均已安装时，可执行完整检查。
make check
```

- 更换 Web 端口：运行 `main.py --port 8001`，同时在前端目录 `.env.local` 设置 `BACKEND_URL=http://127.0.0.1:8001`，重启前端。
- 仍连接旧数据库：检查根目录 `.env` 的 `DATABASE_URL`；SQLite 开发值为 `sqlite:///./studio.sqlite3`。
- 配置修改未生效：重启 Web 和 Worker；更改首次管理员配置不会重置已有密码。
- 任务排队：检查 Worker 终端、后台渠道和模型是否启用，以及 Web/Worker 是否连接同一个数据库。
- 首次背景抠除较慢：本地推理模型首次使用需联网下载，其缓存与生成图片分开保存。

已有本地数据库和媒体需要继续使用时请保留它们及原 `.env`。服务器部署、数据库备份和升级步骤见 [根 README](../README.md)。

## 入口与模块

本目录只提供两个启动入口：`main.py` 创建并启动 Web，`run_worker.py` 启动任务进程，都可直接在 PyCharm 运行。Docker 也使用这两个入口。`app/` 只存放功能模块，根部的 `__init__.py` 只声明 Python 包，不再放第二套启动文件：

| 模块 | 职责 |
| --- | --- |
| `app/core/` | 运行配置与渠道密钥加密 |
| `app/persistence/` | 数据库连接、核心模型、迁移与查询辅助 |
| `app/auth/` | 密码、验证码、会话、认证服务与路由 |
| `app/generation/` | 任务提交、额度、选路、执行与过期清理 |
| `app/media/` | 图片文件、编辑工具与模板图片 |
| `app/providers/` | 渠道协议适配、模型发现、能力与预设 |
| `app/library/` | 案例、个人素材、姿势与配方 |
| `app/admin/` | 管理接口与管理用例 |
