# 本地开发与调试

## 环境与目录

开发基线为 Python 3.12.x、Node.js 22、uv 和 npm。后端声明支持 `>=3.12,<3.14`，`.python-version` 固定开发环境为 3.12。不要依赖系统 Python 或向系统环境安装项目依赖。

从仓库根目录创建项目虚拟环境：

```bash
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --project backend --locked --python 3.12
.venv/bin/python --version
cp .env.example .env
```

`uv sync` 使用锁文件安装开发依赖，包括 pytest。需要更新依赖时，应修改 `backend/pyproject.toml` 并重新生成锁文件；日常安装使用 `--locked`。前端从 `frontend` 运行 `npm ci`，不要用删除锁文件来解决安装错误。

## 数据库选择

本地可使用 PostgreSQL 或 SQLite。公开部署和并行 Worker 使用 PostgreSQL；SQLite 仅适合个人开发和隔离测试，其写操作会串行化。

无需安装本机 PostgreSQL 时，可以只启动 Compose 数据库：

```bash
docker compose up -d db
```

此数据库默认没有宿主机端口映射，只供 Compose 网络访问。让本地 Python 连接它，需要另加一个仅绑定 `127.0.0.1` 的开发端口映射；也可以使用已有的远程开发数据库。不要将生产数据库密码写进共享运行配置。

最少依赖的单人开发方式：在根目录 `.env` 中设置 `DATABASE_URL=sqlite:///./studio.sqlite3`。相对 SQLite 路径以进程工作目录为准；按本文从 `backend` 启动时，数据库位于 `backend/studio.sqlite3`，被 Git 忽略。切换数据库不会迁移已有数据。

远程 PostgreSQL 示例：

```dotenv
DATABASE_URL=postgresql+psycopg://studio:REPLACE_WITH_PASSWORD@db.example.com:5432/studio?sslmode=verify-full&sslrootcert=/absolute/path/ca.crt
```

数据库密码含特殊字符时必须做 URL 编码。证书和实际连接串保存在本机受保护的位置。

## PyCharm

用 PyCharm 打开仓库根目录，在 Python Interpreter 中选择已有 `.venv/bin/python`。仓库提供三个可共享配置：

| 配置 | 模块 | 工作目录 |
| --- | --- | --- |
| FastAPI | `uvicorn app.main:app --host 127.0.0.1 --port 8000` | `backend` |
| Image Worker | `app.worker` | `backend` |
| Backend Tests | `pytest -q` | `backend` |

配置通过 `$PROJECT_DIR$` 解析路径。首次导入若 IDE 未自动关联模块，手动选择当前项目解释器；`.idea/` 是本机状态，不进入版本库。

先运行 FastAPI，再运行 Image Worker。断点可以放在 `app/public.py:create_job`、`app/jobs.py:submit_job`、`app/worker.py:process_job` 或具体 provider adapter。调试时只开一个本地 Worker，避免另一个进程先领取待观察任务。

首次启动会校验环境配置、创建或升级数据库、初始化管理员和四个提示词模板。已有管理员的密码不会因为修改 `.env` 自动改变。

## 前端与后端联调

```bash
cd frontend
npm ci
npm run dev
```

Vite 监听 5173，将 `/api/` 和 `/healthz/` 转发到 `http://127.0.0.1:8000`。前端通过同源代理使用会话 Cookie 和 CSRF，无需额外 CORS 配置。前端地址为 `/create`、`/templates`、`/history`、`/admin` 和 `/tools/<operation>`。

后端不在默认地址时，在 `frontend/.env.local` 写 `BACKEND_URL=http://127.0.0.1:8001` 并重启 Vite。这个变量用于 Vite 开发和预览代理，不会改变生产 Nginx 的上游地址。

终端方式与 PyCharm 等价：

```bash
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

另一个终端从 `backend` 启动 `../.venv/bin/python -m app.worker`。Worker 也可使用 `--once`：清理一次存储，并最多领取一个排队任务，然后退出；它不是“只检查不执行”的命令。

## 验证与结束调试

后端运行 `../.venv/bin/python -m pytest -q`；前端运行 `npm test` 和 `npm run build`。后端测试使用 pytest 的临时目录与 SQLite，不读取本机 `.env`，也不需要本机 PostgreSQL。适配器测试验证请求格式与错误语义，不向真实厂商付费请求。

涉及 PostgreSQL 锁、多个 Worker 或真实模型时，还需要在隔离开发环境验证。对外部模型先查看目录，再以该账号实际可用模型做小数量验证。目录中出现一个模型，不等于它支持生图、编辑或所有参数。

结束后用 IDE Stop 或终端 Ctrl-C 关闭自己启动的 FastAPI、Worker、Vite 和浏览器测试进程，删除本次创建的临时测试目录。不要停止共享测试服务器的正常服务，也不要删除数据库或媒体卷来“清缓存”。
