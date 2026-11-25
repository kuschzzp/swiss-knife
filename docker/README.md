# Docker 部署

使用 Git、Docker Engine 和 Docker Compose v2，宿主机无需安装 Python、Node.js 或 PostgreSQL。以下命令在仓库根目录执行。

## 首次部署

```bash
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife
docker build --file docker/backend.Dockerfile --tag swiss-knife-backend:local .

# 使用当前用户初始化宿主机 .env；已有文件时拒绝覆盖。
docker run --rm --user "$(id -u):$(id -g)" \
  --volume "$PWD:/workspace" --workdir /workspace \
  swiss-knife-backend:local python swiss-knife-backend/main.py --init-env
```

本地运行可自动创建配置，但 Compose 启动前就需要读取宿主机 `.env`，因此先显式初始化。参照 [.env.example](../.env.example) 编辑：

| 配置                    | 部署要求                                                                      |
| ----------------------- | ----------------------------------------------------------------------------- |
| `POSTGRES_PASSWORD`     | 必填，建议 `openssl rand -hex 24`；数据库初始化后改此值不会同步修改数据库密码 |
| `STUDIO_BIND_HOST`      | 默认 127.0.0.1 供同机代理访问；直接公网访问用 0.0.0.0，并开放端口             |
| `STUDIO_PORT`           | 默认 8080，宿主机网站端口                                                     |
| `STUDIO_ALLOWED_HOSTS`  | 添加实际域名/IP，保留 localhost,127.0.0.1；不带协议或端口                     |
| `STUDIO_SECURE_COOKIES` | HTTP 用 0；HTTPS 用 1，外层代理转发 `X-Forwarded-Proto: https`                |

保留初始化生成的主密钥、渠道加密密钥和管理员密码，再启动：

```bash
docker compose up --build -d --wait
docker compose ps
```

访问 `http://服务器IP:8080/create`，后台 `/admin`，健康检查 `/healthz/`；默认本机绑定时仅服务器本机可访问。初始管理员凭据在 `.env` 中，登录后配置自己的渠道和模型。

Compose 提供 PostgreSQL、Web、Worker 和 Nginx，固定使用内部 PostgreSQL，覆盖本地 SQLite 配置。数据库和媒体分别保存在 `database`、`media` 卷，后端端口不直接暴露。镜像不带宿主机 `.env`，由 Compose 注入配置；首次背景抠除需联网下载模型，当前模型缓存不挂卷，重建容器后可能重新下载。

## 日常维护

```bash
docker compose logs -f --tail=100 web worker gateway db
# 修改配置后重建应用容器；不重置已有账号密码。
docker compose up -d --force-recreate web worker gateway
```

日志级别、颜色、第三方请求与超时配置见[后端说明](../swiss-knife-backend/start.md#日志与超时)。日常停止用 `docker compose down`；**`down -v` 会删除数据库与媒体卷**。

## 备份、更新与恢复

数据库、媒体及 `.env` 配套备份，特别保留 `STUDIO_CHANNEL_KEY`，否则已保存的渠道密钥无法解密。`backups/` 已被 Git 忽略，备份完成后另存服务器之外。

```bash
mkdir -p backups
docker compose stop web worker
docker compose exec -T db pg_dump -U studio -d studio -Fc > backups/database.dump
docker compose run --rm -T --no-deps --user root --entrypoint tar web \
  -C /app/media -czf - . > backups/media.tar.gz
cp .env backups/site.env
chmod 600 backups/database.dump backups/media.tar.gz backups/site.env
docker compose start web worker
```

确认备份成功后更新；不重新初始化 `.env`，保留数据卷。旧版数据清理范围先看[迁移说明](../swiss-knife-backend/start.md#更新与数据迁移)。

```bash
git pull --ff-only
docker compose up --build -d --wait
```

新服务器恢复时，先拉取备份对应版本代码，将三份文件放入 `backups/`。恢复会覆盖目标数据库同名表，应在新建或明确需要恢复的环境执行：

```bash
cp backups/site.env .env
chmod 600 .env
# 仅按新环境调整域名和监听地址，保留密钥及数据库密码。
docker compose build
docker compose up -d --wait db
docker compose exec -T db pg_restore -U studio -d studio --clean --if-exists \
  < backups/database.dump
docker compose run --rm -T --no-deps --user root --entrypoint tar web \
  -C /app/media -xzf - < backups/media.tar.gz
docker compose up -d --wait
```
