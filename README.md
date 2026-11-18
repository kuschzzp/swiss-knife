# 折光 · AI 图片工作台

Vue 3 + TypeScript 前端，FastAPI + SQLAlchemy 后端。支持提示词生图、最多8张参考图、素材与姿势图库、个人素材、创作配方和七日生成记录。普通用户默认每天50张，管理员可配置个人和全站额度。

工程统一使用 `swiss-knife` 命名：后端目录为 `swiss-knife-backend`，前端目录为 `swiss-knife-frontend`；页面品牌保留“折光”。

本地开发请直接阅读对应文档：

- [后端本地启动与 PyCharm 配置](swiss-knife-backend/start.md)
- [前端本地启动与后端联调](swiss-knife-frontend/start.md)

## 服务器部署

服务器需安装 Git、Docker Engine 与 Docker Compose v2。以下命令适用于 Linux / macOS，均在仓库根目录执行；服务器不需要另装 Python、Node.js 或 PostgreSQL。

```bash
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife

# 构建后端镜像；Docker 会在镜像内安装锁定的 Python 依赖。
docker build --file docker/backend.Dockerfile --tag swiss-knife-backend:local .

# 借用镜像中的 Python 初始化宿主机 .env；使用当前用户写文件，避免生成 root 所属文件。
# 此命令只生成随机密钥和初始管理员密码，不启动服务；已有 .env 时拒绝覆盖。
docker run --rm --user "$(id -u):$(id -g)" \
  --volume "$PWD:/workspace" --workdir /workspace \
  swiss-knife-backend:local python swiss-knife-backend/main.py --init-env
```

按照 [.env.example](.env.example) 的逐项中文说明编辑根目录 `.env`：

1. 填写 `POSTGRES_PASSWORD`，建议使用 `openssl rand -hex 24` 生成的值。
2. 若直接通过服务器 IP 访问，将 `STUDIO_BIND_HOST` 改为 `0.0.0.0`，按需修改 `STUDIO_PORT`，并在服务器防火墙开放该端口。若由同机反向代理接入，保留 `127.0.0.1`。
3. 在 `STUDIO_ALLOWED_HOSTS` 加入实际域名或 IP，保留 `localhost,127.0.0.1`，例如 `localhost,127.0.0.1,images.example.com`。
4. HTTP 调试保留 `STUDIO_SECURE_COOKIES=0`；通过 HTTPS 提供服务后改为 `1`，并由外层反向代理转发 `X-Forwarded-Proto: https`。

```bash
# 构建前端并启动数据库、Web、Worker 和 Nginx。
docker compose up --build -d --wait
docker compose ps
```

默认入口为 `http://服务器IP:8080/create`，管理后台为 `/admin`，健康检查为 `/healthz/`；若保留本机绑定，则仅在服务器本机访问 `http://localhost:8080`。管理员账号与首次随机密码查看 `.env` 的 `STUDIO_ADMIN_USERNAME`、`STUDIO_ADMIN_PASSWORD`。登录后台，在“渠道与模型”填写生图服务地址与 Key，拉取并启用模型。

Compose 内部使用 PostgreSQL，覆盖 `.env` 中供本地开发使用的 SQLite 地址；媒体保存在 `media` 数据卷，数据库保存在 `database` 数据卷。Web 和 Worker 不直接向宿主机暴露端口。首次使用背景抠除时会下载本地推理模型，容器需要能访问模型下载地址。

排查启动问题可执行 `docker compose logs --tail=100 web worker gateway db`。配置修改后使用 `docker compose up -d --force-recreate web worker gateway` 重新创建服务。已有管理员的密码不会因修改初始化配置而自动重置。

## 备份、更新与恢复

数据库、媒体和 `.env` 必须配套保留；渠道密钥由 `.env` 中的 `STUDIO_CHANNEL_KEY` 加密。以下命令使用的 `backups/` 已被 Git 忽略，备份应另存到服务器之外。

```bash
# 在仓库根目录执行；暂停写入，再导出数据库和媒体。
mkdir -p backups
docker compose stop web worker
docker compose exec -T db pg_dump -U studio -d studio -Fc > backups/database.dump
docker compose run --rm -T --no-deps --user root --entrypoint tar web \
  -C /app/media -czf - . > backups/media.tar.gz
cp .env backups/site.env
chmod 600 backups/database.dump backups/media.tar.gz backups/site.env
docker compose start web worker

# 更新代码和镜像；保留原 .env 与数据卷，不重新运行 --init-env。
git pull --ff-only
docker compose up --build -d --wait
```

在新服务器恢复时，先拉取同一版本代码，将三份备份放入 `backups/`，然后执行：

```bash
cp backups/site.env .env
chmod 600 .env
# 按新服务器的域名、监听地址调整 .env，保留原密钥和数据库密码。
docker compose build
docker compose up -d --wait db
docker compose exec -T db pg_restore -U studio -d studio --clean --if-exists \
  < backups/database.dump
docker compose run --rm -T --no-deps --user root --entrypoint tar web \
  -C /app/media -xzf - < backups/media.tar.gz
docker compose up -d --wait
```

恢复命令会覆盖目标数据库同名表，应在新建或明确要恢复的环境执行。日常停止使用 `docker compose down`；`down -v` 会删除数据库与媒体数据卷。

## 仓库说明

`swiss-knife-frontend/public/library/` 是素材库实际使用的案例、缩略图和来源信息，首次拉取约增加400 MB。请保留作者与来源标注。虚拟环境、依赖目录、构建产物、密钥、数据库、用户上传图片和本机 IDE 状态不进入仓库。

Docker 文件的构建步骤、用户权限与代理配置均附中文注释，位于 [docker/](docker/)。前后端的本地检查命令与依赖审计说明见各自的 `start.md`。
