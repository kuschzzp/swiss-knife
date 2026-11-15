# 环境配置

后端通过 `app/settings.py` 读取仓库根目录 `.env`，环境变量优先于文件。不要提交 `.env`、数据库备份、媒体文件或真实 API Key。示例文件只提供变量名和占位值。

## 生成密钥

安装虚拟环境后，从仓库根目录分别运行：

```bash
.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))'
.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

第一项填 `STUDIO_SECRET_KEY`，第二项填 `STUDIO_CHANNEL_KEY`。它们用途不同，必须分别生成。输出只写入自己的 `.env` 或部署秘密管理系统。

## 后端配置项

| 变量 | 默认值 / 要求 | 作用 |
| --- | --- | --- |
| `DATABASE_URL` | 默认根目录 `backend/studio.sqlite3` 的 SQLite URL | 生产使用 `postgresql+psycopg://...`；远程连接配置 TLS |
| `STUDIO_SECRET_KEY` | 必填，至少 32 字符 | CSRF 签名、认证限流来源摘要 |
| `STUDIO_CHANNEL_KEY` | 必填，有效 Fernet key | 加解密数据库中的渠道 API Key |
| `STUDIO_MEDIA_ROOT` | `backend/media` | 本地私有图片目录；相对路径按仓库根目录解析 |
| `STUDIO_ADMIN_USERNAME` | 后端默认 `admin`；示例与 Compose 为 `studio-admin` | 初始化管理员用户名，之后须保持与已有管理员一致 |
| `STUDIO_ADMIN_PASSWORD` | 首次初始化必填 | 8–256 字符且不能全部为数字；不会覆盖已有管理员密码 |
| `STUDIO_ALLOWED_HOSTS` | 后端默认 `localhost,127.0.0.1,[::1]` | 允许的请求主机，逗号分隔，不带协议与端口 |
| `STUDIO_SECURE_COOKIES` | `0` | HTTPS 对外环境设为 `1`；HTTP 本地开发保持 `0` |
| `STUDIO_TRUST_PROXY` | `0`；Compose 固定 `1` | 信任入口提供的 `X-Real-IP`，用于认证限流来源 |

后端 `Settings` 可接受 PostgreSQL 或 SQLite URL，其他驱动会在建引擎时报错。数据库时区数据按 UTC 保存，配额日与页面日期采用北京时间。

`STUDIO_CHANNEL_KEY` 必须与数据库一起备份。换成新 key 后，旧渠道密文无法解开；目前没有自动密钥轮换工具。恢复原 key，或在后台逐个重新填写渠道 API Key，才能继续生成。`STUDIO_SECRET_KEY` 改变后，现有 CSRF token 失效，需要刷新会话；它不会自动清空会话表。

## Compose 与前端配置项

| 变量 | 默认值 / 要求 | 作用 |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Compose 必填 | 内置 PostgreSQL 的 `studio` 用户密码，首次创建卷时生效 |
| `STUDIO_BIND_HOST` | `127.0.0.1` | Nginx 宿主机监听地址；测试服务器需外部访问时显式设为对应地址或 `0.0.0.0` |
| `STUDIO_PORT` | `8080` | 宿主机入口端口 |
| `BACKEND_URL` | `http://127.0.0.1:8000` | 仅 Vite 开发/预览代理；写在 `frontend/.env.local` 或前端进程环境 |

Compose 使用内置数据库：其应用 `DATABASE_URL` 在 `compose.yaml` 中由 `POSTGRES_PASSWORD` 拼出，不读取根目录 `.env` 中同名 URL 的值。已有远程 PostgreSQL 要通过专用 override 显式替换 web 与 worker 的 `DATABASE_URL`，并处理 `depends_on`；不要只改 `.env` 后就以为已切换数据库。

建议 `POSTGRES_PASSWORD` 使用足够长的随机十六进制字符串，避免拼接 URL 的编码问题。修改已有数据卷的环境密码不会自动修改 PostgreSQL 用户密码；需通过数据库管理操作单独变更，并同时更新应用配置。

## 初始管理员与配额

初始化逻辑在 Web 与 Worker 启动时运行，并使用 PostgreSQL advisory lock 防止重复初始化。新数据库会创建一个超级管理员、配额策略与四个提示词模板，不会创建渠道或启用任何模型。

如果用户名已经属于普通用户，启动会失败，不会自动提权；如果数据库已有超级管理员但环境用户名不匹配，也会拒绝启动。注册接口永远创建普通用户，且保留初始化管理员用户名。

默认每日个人额度 50 张、全站普通用户额度 1000 张；在管理台「站点配额」修改，不是环境变量。0 表示普通用户没有对应生成额度。管理员的限额和剩余额度返回 `null`，表示免配额；仍受模型单次张数、文件大小和协议支持范围限制。
