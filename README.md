# 折光 · AI 图片工作台

面向公开注册用户的图片生成站点。支持提示词与参考图生图、Markdown 提示词模板、七日生成记录与下载，以及本地 CPU 抠图、放大和增强。管理员可以管理生图渠道、模型能力、模板和每日额度。

前端使用 Vue 3、TypeScript、Vite；后端使用 FastAPI、SQLAlchemy；生产数据库使用 PostgreSQL。任务由独立 Worker 处理，图片保存在本地媒体卷。当前实现不依赖 Django、Redis 或 Celery。

## 开始使用

需要 Python **3.12.x**、uv、Node.js **22** 和 npm。根目录 `.python-version` 标明开发版本，后端依赖与前端依赖分别通过 `backend/uv.lock`、`frontend/package-lock.json` 锁定。

```bash
cp .env.example .env
UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --project backend --locked --python 3.12
```

先按 [配置说明](docs/configuration.md) 填写密钥、数据库和初始管理员信息。然后在三个终端分别启动：

```bash
# 终端一：仓库根目录
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# 终端二：仓库根目录
cd backend
../.venv/bin/python -m app.worker
```

```bash
# 终端三：仓库根目录
cd frontend
npm ci
npm run dev
```

访问 [创作台](http://localhost:5173/create) 与 [管理台](http://localhost:5173/admin)。管理员由环境配置初始化；普通用户在前台注册。PyCharm 可直接使用仓库中的 `.run/` 配置，详见 [本地开发](docs/getting-started.md)。

也可以使用 Docker Compose：配置根目录 `.env` 后执行 `docker compose up --build -d`，默认仅监听本机 [8080 端口](http://localhost:8080)。公开访问、HTTPS、备份与更新见 [部署说明](docs/deployment.md)。

## 渠道与模型

后台内置 OpenAI、Google Gemini、阿里云百炼千问、火山方舟 Seedream、硅基流动和自定义 OpenAI 兼容渠道预设。预设填写服务地址与协议，不自动开通模型、不附带密钥，也不保证账号拥有相应模型权限。

保存渠道后，读取目录并勾选模型，配置尺寸、参考图、单次张数、质量和背景能力。不同厂商使用独立协议适配器；内置参考列表与上游返回的目录会分别标明来源。具体接口、限制和添加新渠道的方法见 [渠道接入指南](docs/channels.md)。

同一上游模型可以配置多个渠道，前台合并展示。后端选择能完整满足本次参数的最高优先级渠道；不会拼接不同渠道的能力，也不会在结果不确定时自动重试。普通用户默认每日 50 张，全站普通用户合计默认每日 1000 张，均可在后台修改；超级管理员不受配额限制。

## 文档

- [本地开发与 PyCharm](docs/getting-started.md)：环境、进程、调试和测试。
- [环境配置](docs/configuration.md)：全部配置项、密钥、数据库与管理员初始化。
- [渠道接入](docs/channels.md)：预设、协议、目录来源与模型能力。
- [API 说明](docs/api.md)：会话、CSRF、任务、模板、后台接口和错误码。
- [代码架构与扩展](docs/architecture.md)：模块职责、调用链和适配器扩展步骤。
- [部署与更新](docs/deployment.md)：Compose、反向代理、备份、发布与回滚。
- [运维与故障排查](docs/operations.md)：任务状态、配额、清理和常见问题。
- [控制台设计说明](docs/design/2026-11-14-console-redesign.md)：当前视觉规范与交互范围。

## 验证

```bash
(cd backend && PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python -m pytest -q)
(cd frontend && npm test && npm run build)
```

后端测试使用隔离的临时 SQLite；协议测试使用 MockTransport，不调用付费生图服务。它们不能替代 PostgreSQL 并发验证或厂商真实账号验证。复杂浏览器验收按项目协作约定另行执行。
