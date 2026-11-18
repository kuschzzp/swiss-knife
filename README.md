# 折光 · AI 图片工作台

Vue 3 + TypeScript 前端，FastAPI + SQLAlchemy 后端。支持提示词生图、最多8张参考图、真实案例素材、姿势图库与编辑、个人素材、创作配方和七日生成记录。普通用户默认每天50张，管理员可调整个人和全站额度。

## 从 GitHub 拉取后第一次启动

本地开发使用 **Python 3.12、Node.js ≥22.16 且 <23、uv、npm、Git**。下面的命令适用于 macOS / Linux；uv 会按需准备 Python 3.12。本地默认使用 SQLite，无需安装 PostgreSQL 或 Docker。

```bash
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife

# 严格按锁文件安装，统一创建仓库根目录 .venv
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --project backend --locked --python 3.12

# 创建本机 .env，自动生成密钥与初始管理员密码
.venv/bin/python backend/main.py --init-env

# 安装前端依赖
cd frontend
npm ci
cd ..
```

初始化只创建配置，已有 `.env` 时会拒绝覆盖。首次启动 Web 会自动创建 `backend/studio.sqlite3`、数据库表、初始管理员和内置素材目录。管理员账号和随机密码分别查看根目录 `.env` 的 `STUDIO_ADMIN_USERNAME`、`STUDIO_ADMIN_PASSWORD`。

依次在三个终端运行：

```bash
# 终端一，在仓库根目录启动后端
.venv/bin/python backend/main.py
```

```bash
# 终端二，在仓库根目录启动图片任务进程
.venv/bin/python backend/run_worker.py
```

```bash
# 终端三，启动前端
cd frontend
npm run dev
```

- 创作台：<http://localhost:5173/create>
- 管理后台：<http://localhost:5173/admin>
- 后端健康检查：<http://localhost:8000/healthz/>

只查看页面时，启动 Web 和前端即可。实际生图还需要 Worker；登录管理后台，在“渠道与模型”配置自己的服务地址与 Key，拉取并启用模型。

新拉取的代码不包含个人账号、渠道密钥、私人素材或历史图片。这些数据由各自的数据库与媒体目录保存。

## 在 PyCharm 中运行

1. 先完成上面的依赖安装和 `.env` 初始化，然后在 PyCharm 中打开 **swiss-knife 仓库根目录**。
2. 添加已有解释器，选择根目录 `.venv/bin/python`。后端模块如单独显示解释器设置，也选择同一个环境。
3. 在顶部运行配置中启动 **FastAPI**；实际生图时再启动 **Image Worker**。如果配置未被识别，可以直接右键运行对应入口文件。
4. 前端在 PyCharm 底部 Terminal 执行 `cd frontend`、`npm run dev`，也可以在 `frontend/package.json` 中运行 `dev` 脚本。

| 共享运行配置 | 入口 | 用途 |
| --- | --- | --- |
| FastAPI | [backend/main.py](backend/main.py) | Web 服务 |
| Image Worker | [backend/run_worker.py](backend/run_worker.py) | 领取并执行生图任务 |
| Backend Tests | `python -m pytest`，工作目录 `backend` | 后端隔离测试 |
| Quality Checks | [tools/check.py](tools/check.py) | 完整质量检查 |

`.idea/` 是本机 IDE 状态，不进入仓库；`.run/` 中的共享运行配置随代码保存。Python 依赖安装命令中的 `UV_PROJECT_ENVIRONMENT` 用来固定根目录 `.venv`，后续更新依赖时也使用相同命令。

## 日常开发

```bash
# 后端代码变化时自动重启
.venv/bin/python backend/main.py --reload

# 更新 Python 依赖环境，仍使用锁文件与同一个虚拟环境
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --project backend --locked --python 3.12

# 质量检查：不调用真实生图服务
make check
```

只检查一侧可运行 `make check-backend` 或 `make check-frontend`。也可以直接执行 `.venv/bin/python tools/check.py`。后端测试使用隔离数据库与模拟上游，检查结束自动回收临时目录。

依赖审计可在 `frontend` 中运行 `npm audit`。截至2026-11-18，开发工具链的间接依赖 picomatch 存在[尚无修复版本的 ReDoS 通告](https://github.com/advisories/GHSA-fc5q-39xc-vjpf)，安装时可能显示6条连锁告警；需在上游发布修复后更新锁文件。功能测试通过不代表依赖审计已清零。

后端默认端口为8000。更换端口时运行 `backend/main.py --port 8001`，并在 `frontend/.env.local` 中设置 `BACKEND_URL=http://127.0.0.1:8001`。

常见情况：

- **页面打不开**：确认前端终端已经显示5173地址；网站入口由前端提供。
- **任务一直排队**：确认 Image Worker 正在运行，并与 Web 读取同一份根目录 `.env`。
- **启动时仍连接旧数据库**：检查根目录 `.env` 的 `DATABASE_URL`，本地默认值见 `.env.example`。
- **第一次看到空模型列表**：登录管理后台配置渠道和模型。
- **更改 `.env` 后未生效**：重启 Web 和 Worker；已存在管理员的密码不会因修改初始化配置而自动变更。

## Docker 部署

先执行本地配置初始化，填写 `.env` 中的 `POSTGRES_PASSWORD`。Compose 会使用独立 PostgreSQL 和媒体卷，数据库配置与本地 SQLite 分开。

```bash
docker compose up --build -d
```

默认访问 <http://localhost:8080>。需要直接对外监听时，将 `STUDIO_BIND_HOST` 设为 `0.0.0.0`，并在 `STUDIO_ALLOWED_HOSTS` 中加入域名或 IP；保留 `localhost,127.0.0.1` 供容器健康检查使用。更新前备份数据库、媒体和 `.env`。

## 仓库内容

`backend/app/` 按认证、生成任务、渠道协议、素材和后台管理分包；`frontend/src/features/` 按功能组织页面状态与组件。

`frontend/public/library/` 包含素材库实际使用的案例图片、缩略图和来源信息，是应用运行资源，首次拉取约需额外400 MB。保留原作者与来源，不包含参考站点的程序。

虚拟环境、`node_modules`、构建产物、`.env`、本机 IDE 配置、数据库、用户上传图片、调试截图和日志由 `.gitignore` 排除。重新拉取后按首次启动步骤安装即可。
