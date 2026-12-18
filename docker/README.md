# Docker 部署

使用 Git、已启动的 Docker Engine 和支持 `up --wait` 的 Docker Compose v2。Compose 仅部署 Web、Worker 和 Nginx，连接独立服务器上的 PostgreSQL；应用宿主机无需安装 Python、Node.js 或 PostgreSQL 服务。以下命令在仓库根目录执行，适用于 Linux / macOS 终端。

```bash
docker info
docker compose version
```

`docker info` 无法连接时先启动 Docker 服务；这与项目配置无关。

## 首次部署

提前在数据库服务器创建专用数据库和账号（例如 `studio`），授予该数据库的连接、应用 schema 的建表/迁移及表数据读写权限。Web 启动会初始化或迁移表结构，不会创建 PostgreSQL 数据库或角色。数据库应允许应用服务器的出口 IP 连接，并按环境配置监听、`pg_hba.conf`、安全组和 TLS；容器内的 `localhost` / `127.0.0.1` 指向容器自身，连接地址需填写数据库服务器可达的 IP 或域名。

如需自行部署数据库，使用 [独立 PostgreSQL / pgvector 部署脚本](postgresql/README.md)，在数据库服务器运行 `bash deploy.sh start`，按提示配置公网地址与允许来源，自动生成密码和 TLS 证书并创建 `studio` 业务库；也支持为其他项目建库。应用与数据库各自使用自己的 `.env` 和 Compose 项目。

推荐使用根目录的 Bash 脚本，无需在宿主机安装 Python 或 Node.js：

```bash
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife
bash deploy.sh start
```

首次运行会构建后端镜像，调用项目初始化程序生成根目录 `.env`，打印待填写项后退出（退出码 2），不会启动站点。使用 `nano .env` 或 `vi .env` 填写下表中的配置，再运行 `bash deploy.sh start`。已有 `.env` 不会被覆盖，脚本会将其权限收紧到 600；配置通过 Compose 解析、应用校验和外部数据库连接检查后，才启动业务服务。连接检查只执行 `SELECT 1`，不会建表或迁移；建表与迁移权限在 Web 正式启动时使用。

脚本自动创建 `.models` 并通过容器的 UID 10001 检查写权限。Linux 如提示不可写，按提示执行 `sudo chown 10001:10001 .models` 和 `sudo chmod 755 .models`，再运行 `start`。脚本不能验证站点域名解析、网站入口的云安全组、外层 HTTPS 代理或真实上游是否可用，这些按本文后续步骤检查。

| 命令                     | 用途                                                                           |
| ------------------------ | ------------------------------------------------------------------------------ |
| `bash deploy.sh start`   | 检查前置条件、构建并启动全部服务；不拉取 Git 更新                              |
| `bash deploy.sh stop`    | 停止并移除应用容器及网络，保留媒体卷、`.env` 与 `.models`；外部数据库独立管理  |
| `bash deploy.sh restart` | 构建并校验成功后停止旧应用，重新创建 Web、Worker、网关以应用代码及 `.env` 修改 |
| `bash deploy.sh update`  | 要求 Git 工作区干净，执行 `git pull --ff-only`，再用新版脚本重启               |
| `bash deploy.sh status`  | 查看服务状态                                                                   |
| `bash deploy.sh logs`    | 持续查看最近日志，Ctrl+C 只退出日志查看                                        |
| `bash deploy.sh help`    | 查看用法，不要求 Docker 已启动                                                 |

脚本会定位自身所在的仓库目录，允许从其他目录调用。每次操作完成后再执行下一次，避免同时更新或启停。首次生成配置或缓存权限待处理返回 2，其他失败返回非零；按输出提示修复后重试。重启会等待在途任务完成；拉取或构建失败时不会停止旧服务，启动或迁移失败时则可能已停机，应查看日志并按本文的备份恢复流程处理，脚本不自动回滚。`update` 会更新当前分支的上游，不创建提交或覆盖本地修改，也不自动备份数据；先完成下文的配套备份。

如需手动操作，可使用以下等效步骤：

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

创建项目级模型缓存目录。容器以 UID 10001 运行；Linux 宿主机如遇写入权限错误，执行 `sudo chown 10001:10001 .models`。macOS Docker Desktop 通常不需要调整属主。

```bash
mkdir -p .models
```

| 配置                    | 部署要求                                                          |
| ----------------------- | ----------------------------------------------------------------- |
| `DATABASE_TYPE`         | 设置为 `postgresql`；Compose 固定使用 PostgreSQL，本地默认 SQLite |
| `DATABASE_URL`          | 必填，填写外部 PostgreSQL 连接 URL，不能保留模板的 SQLite 地址    |
| `STUDIO_BIND_HOST`      | 默认 127.0.0.1 供同机代理访问；直接公网访问用 0.0.0.0，并开放端口 |
| `STUDIO_PORT`           | 默认 8080，宿主机网站端口                                         |
| `STUDIO_ALLOWED_HOSTS`  | 添加实际域名/IP，保留 localhost,127.0.0.1；不带协议或端口         |
| `STUDIO_SECURE_COOKIES` | HTTP 用 0；HTTPS 用 1，外层代理转发 `X-Forwarded-Proto: https`    |

数据库配置示例（替换主机、端口、数据库、用户名与密码）：

```dotenv
DATABASE_TYPE=postgresql
DATABASE_URL='postgresql+psycopg://studio:replace-with-password@db.example.internal:5432/studio?sslmode=require'
```

密码中的 `@`、`:`、`/`、`#`、`?`、`%` 等特殊字符需 URL 百分号编码，例如 `@` 写成 `%40`；URL 外的单引号用于防止 Compose 展开 `$`。TLS 参数按实际数据库配置；`sslmode=require` 要求加密，证书身份验证需按服务商要求配置 `verify-full` 和容器可读的 CA 证书。Web 与 Worker 使用同一连接信息。数据库改密应先在数据库侧完成，再同步修改 `.env` 并重建应用容器。

保留初始化生成的主密钥、渠道加密密钥和管理员密码。推荐由脚本完成启动前连接检查；手动操作时先检查配置，再启动，Web 健康检查会检查数据库。校验使用 `--quiet`，避免在终端展开输出密钥：

```bash
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
curl --fail http://127.0.0.1:8080/healthz/
```

默认 `STUDIO_BIND_HOST=127.0.0.1`，在服务器本机访问 `http://127.0.0.1:8080/create`；从其他机器访问需使用下方 HTTPS 代理，或临时改为 `0.0.0.0` 并开放端口。修改过 `STUDIO_PORT` 时替换命令中的 8080。后台路径为 `/admin`，健康检查 `/healthz/` 正常返回 `{"status":"ok"}`。

Compose 部署 Web、Worker 和 Nginx，数据库连接直接读取 `.env` 的 `DATABASE_URL`，不创建数据库容器或数据库卷。媒体保存在 `media` 卷，后端端口不直接暴露。镜像不带宿主机 `.env`，由 Compose 注入配置；首次背景抠除需联网下载模型，缓存保存在仓库根目录 `.models` 并由 Web、Worker 共用，重建容器后无需重新下载。模型缓存可重新生成，不属于数据库或媒体备份；旧容器中的临时缓存不会自动迁移到宿主机目录。

开发环境的 SQLite 数据不会自动导入 PostgreSQL。更新已有部署时保持仓库目录名或 Compose 项目名一致，以复用原媒体卷；外部数据库由 `DATABASE_URL` 决定，修改连接目标不会自动迁移原库数据。

### 从旧版内置数据库迁移

旧版 Compose 的 `db` 容器和 `database` 卷不会自动转移到外部服务器。升级前使用旧版配置停止应用写入，导出原数据库并备份媒体与 `.env`；在外部的全新数据库恢复，保留原主密钥和渠道加密密钥，再更新代码、填写外部 `DATABASE_URL` 并启动验证。旧 `.env` 中的 `POSTGRES_PASSWORD` 已不再使用。新版 Compose 不管理旧 `db` 容器，旧容器可能显示为 orphan；验证迁移成功前保留旧容器和数据卷，不要用 `--remove-orphans` 或卷清理命令代替迁移。具体导出应在切换前按旧版部署文档执行，外部库恢复见下文。

## HTTPS 与外层代理

正式站点可由宿主机 Nginx 终止 HTTPS，再代理到 `127.0.0.1:8080`。根目录 `.env` 设置：

```dotenv
STUDIO_BIND_HOST=127.0.0.1
STUDIO_PORT=8080
STUDIO_ALLOWED_HOSTS=localhost,127.0.0.1,images.example.com
STUDIO_SECURE_COOKIES=1
```

将域名解析到服务器、准备好证书后，在宿主机 Nginx 配置以下站点；替换域名、证书路径和端口：

```nginx
server {
    listen 80;
    server_name images.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name images.example.com;
    ssl_certificate /etc/letsencrypt/live/images.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/images.example.com/privkey.pem;

    client_max_body_size 128m;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 120s;
    }
}
```

校验宿主机 `nginx -t` 后重新加载配置，并重建应用容器使 `.env` 生效。若仍通过 HTTP 调试，`STUDIO_SECURE_COOKIES` 必须设为 0；否则浏览器不会发送登录 Cookie。外层代理须覆盖上述转发头，且容器网关保持仅本机绑定。

如果希望验证码、认证和图片工具按真实访客 IP 限流，还需让容器内 Nginx 信任外层代理。默认内层使用直接连接地址，经过同一个代理的访客会共用限流计数。宿主机代理通常通过 Docker 网桥入口连接网关，可查看该网关地址：

```bash
docker inspect "$(docker compose ps -q gateway)" \
  --format '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}'
```

在 [nginx.conf](nginx.conf) 的 `server` 块加入以下指令，将示例 IP 替换为外层代理连接网关时的实际地址，再重新构建网关。只信任该代理地址，网桥变化时同步调整：

```nginx
set_real_ip_from 172.18.0.1;
real_ip_header X-Real-IP;
```

仓库网关的请求体上限为 128 MiB，容纳合计 100 MiB 参考图、最多 20 MiB 标记图及表单开销；实际图片格式、单张大小与数量仍由应用校验。其他外层代理或 CDN 也需允许相应上传大小。

## 首次登录与上线检查

初始管理员凭据在 `.env` 中。登录 `/admin` 后，按[渠道配置说明](../swiss-knife-frontend/start.md#配置渠道和模型)填写渠道，点击下一步读取目录、配置并启用模型，最后点击“保存渠道”。读取目录不会保存配置；模型删除也需要保存渠道后生效。

前台左下角后台入口仅对初始化超级管理员显示，账号菜单不再重复显示。普通注册账号没有后台权限，默认每人每日免费 50 张、全站每日 1000 张；管理员在“配额管理”调整默认值和全站上限，也可为普通账号设置个人免费覆盖。免费额度按北京时间 00:00 换日，不足时使用兑换到账的永久余额，两种来源都受全站总额约束。个人上限为 0 表示没有免费份额，全站上限为 0 表示暂停普通用户新增生成，管理员不限额。

“兑换码管理”提供批量生成、单码/整批复制、CSV 和作废，用户在个人中心兑换并查看永久余额及流水。截止时间只限制兑换，余额不会过期。“用户管理”提供密码重置、封禁与解封；重置撤销旧会话并要求下次登录先改密，封禁结束排队任务并释放免费及余额预留，已发出的请求正常结算。操作说明见[前端说明](../swiss-knife-frontend/start.md#个人中心与兑换码)和[用户与配额管理](../swiss-knife-frontend/start.md#用户与配额管理)。已有管理员的密码通过个人中心修改，修改 `.env` 不会重置。

“系统管理”可设置图片与生成记录保留天数，以及独立的登录、注册验证码开关；登录开关覆盖后台登录，保存后即时生效，无需修改 `.env` 或重启容器。保留期默认 7 天，仅影响之后结束的任务。成功任务可从详情转存为公共模板，结果图与参考图独立长期保存；备份与恢复时仍需配套保留数据库和媒体卷。

上线前逐项确认：

1. `docker compose ps` 中 Web 健康、Worker 与网关运行，日志出现“Web 初始化完成，可以接收请求”和“Worker 初始化完成”，公网域名的 `/healthz/` 也成功；外部 PostgreSQL 的运行与备份状态在数据库服务器检查。
2. 管理员能进入后台；普通注册用户没有后台入口，访问后台被拒绝，新用户额度与站点设置一致。
3. 模型删除后取消编辑并重开应恢复，重新删除并保存才生效；用专用测试配置执行保存和删除验收。
4. 选择一次小规模生成确认任务由排队进入终态、图片能预览与下载。该步骤会请求真实上游，可能产生费用；容器健康不代表上游渠道可用。
5. 刷新 `/create`、`/history`、`/admin` 正常；素材为空时等待 Worker 首次同步，或在后台手动同步并检查失败原因。
6. 用专用测试账号检查用户查询、个人额度覆盖与恢复默认、配额预览、重置后的强制改密和封禁/解封；确认旧会话失效、用量保留，避免对业务账号执行验收操作。
7. 在隔离 PostgreSQL 项目检查兑换批次的复制/CSV、一次兑换、本人重试及两个账号争抢；核对失败释放余额预留、全站不足不占用余额。迁移与并发检查步骤见[后端验收说明](../swiss-knife-backend/start.md#手动页面验收)，默认 SQLite 测试不替代 PostgreSQL 行锁验证。
8. 核对系统管理的保留天数及两个验证码开关；在专用测试数据中检查多图素材上传、全屏预览和成功任务转存公共模板。确认旧任务到期时间保留，公共模板不依赖原任务清理，具体步骤见[后端验收说明](../swiss-knife-backend/start.md#手动页面验收)。

## 日常维护

```bash
docker compose logs -f --tail=100 web worker gateway
# 修改 .env 后重新创建应用容器；同时重建网关以重新解析 Web 地址。
docker compose up -d --wait --force-recreate web worker gateway
```

仅执行 `docker compose restart` 不会应用新的环境变量。修改 Dockerfile、前端代码或 `docker/nginx.conf` 时还需重新构建镜像，使用下方更新流程。日志级别、颜色、第三方请求与超时配置见[后端说明](../swiss-knife-backend/start.md#日志与超时)。

日常停止用 `docker compose down`；**`down -v` 会删除媒体卷**，外部 PostgreSQL 由数据库服务器单独管理。Worker 停止时会等待在途任务，Compose 默认为其预留执行时限加 30 秒；不要因等待较久就强制终止。

## 备份、更新与恢复

数据库、媒体及 `.env` 配套备份，特别保留 `STUDIO_CHANNEL_KEY`，否则已保存的渠道密钥和完整兑换码无法解密。`backups/` 已被 Git 和 Docker 构建上下文排除，备份完成后另存服务器之外，同时保留实际部署的源码或镜像。

### 备份

以下示例在应用服务器执行，需要额外安装 PostgreSQL 客户端 `pg_dump`、`pg_restore`（客户端主版本不得低于数据库服务器版本，建议一致）。填写与 `DATABASE_URL` 对应的主机、端口、用户、数据库及 TLS 设置；密码由工具交互提示输入，不把连接 URL 直接传给 PostgreSQL CLI，它不识别 `postgresql+psycopg` 驱动前缀。也可由数据库管理员在数据库服务器导出，再将同一备份时间点的归档复制到应用备份目录。

脚本先停止应用写入，再生成带时间的备份目录、检查数据库归档和媒体压缩包，成功后恢复服务。备份期间站点暂停访问；若有其他应用实例或其他写入者，也需同时停止。任何一步失败都会停止脚本，先排查后再恢复应用：

```bash
bash <<'BASH'
set -euo pipefail
umask 077
export PGHOST=db.example.internal PGPORT=5432 PGUSER=studio PGDATABASE=studio PGSSLMODE=require
BACKUP_DIR="backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
docker compose stop gateway worker web
pg_dump --password --format=custom > "$BACKUP_DIR/database.dump"
docker compose run --rm -T --no-deps --user root --entrypoint tar web \
  -C /app/media -czf - . > "$BACKUP_DIR/media.tar.gz"
cp .env "$BACKUP_DIR/site.env"
git rev-parse HEAD > "$BACKUP_DIR/commit.txt"
pg_restore --list "$BACKUP_DIR/database.dump" > /dev/null
tar -tzf "$BACKUP_DIR/media.tar.gz" > /dev/null
docker compose start web worker gateway
printf '备份目录：%s\n' "$BACKUP_DIR"
BASH
```

`commit.txt` 记录 Git 提交；如部署代码含未提交修改，需要另行保留这些源码。归档列表检查只能确认文件可读，恢复能力仍需在隔离环境演练。

### 更新

确认备份成功后更新，不重新初始化 `.env`，保留媒体卷、Compose 项目名和外部数据库连接目标。先拉取代码并构建，再停止旧应用并启动同一版本的 Web / Worker，避免新旧代码同时使用迁移中的数据库。当前数据库版本为 **15**，Web 启动时自动迁移；14 → 15 增加独立登录、注册验证码开关，默认开启且保留已有系统配置，登录开关覆盖后台登录，无需新增环境变量。13 → 14 增加系统配置及任务模板长期图片字段，保留已有任务到期时间。成功任务的参考图改为随任务到期清理，管理员转存的公共模板图片独立长期保存。12 → 13 增加可空渠道展示名称，旧渠道保持空值并在模型目录使用默认编号。11 → 12 增加兑换码、永久余额及流水，扩展任务预留与日用量来源计数，保留原账号、任务、媒体及额度账本。旧账号初始永久余额为 0，旧在途任务按免费来源继续结算，旧成功/失败任务不重复结算。保留原加密密钥；从内置数据库部署升级时还需按上文迁移至外部 PostgreSQL，并补充 `DATABASE_URL`。较早版本的迁移范围先看[迁移说明](../swiss-knife-backend/start.md#更新与数据迁移)。

```bash
bash <<'BASH'
set -euo pipefail
git pull --ff-only
docker compose config --quiet
docker compose build
docker compose stop gateway worker web
docker compose up -d --wait --force-recreate web worker gateway
docker compose ps
curl --fail http://127.0.0.1:8080/healthz/
BASH
```

同步检查 Worker 日志与上述页面验收。若构建失败，旧容器仍可继续运行；若启动迁移失败，保留日志，按备份版本恢复后再尝试。`.env` 新增项不会自动补写，按模板比较后补充自己的值，保留原密钥、管理员账号和数据库密码。

### 在新环境恢复

以下示例用于**外部 PostgreSQL 的全新空数据库和应用的全新媒体卷**。先由数据库管理员创建目标数据库、账号并授权，再准备备份对应的代码、整个备份目录及匹配的 PostgreSQL 客户端。目标数据库版本应与备份兼容；不要先启动 Web / Worker 初始化空站点，也不要把媒体覆盖解压到仍有业务数据的卷。已有站点应另建隔离项目验证，避免覆盖生产数据。

```bash
# 替换为实际备份目录。
BACKUP_DIR="backups/20261205-120000"
cp "$BACKUP_DIR/site.env" .env
chmod 600 .env
```

现在编辑恢复的 `.env`，调整 `DATABASE_URL` 指向新的外部数据库，并按新环境调整域名、监听地址和 Cookie 配置；保留原主密钥、渠道加密密钥和管理员账号。下面的 PostgreSQL CLI 变量必须与新 `DATABASE_URL` 对应，目录与上面保持一致：

```bash
bash <<'BASH'
set -euo pipefail
BACKUP_DIR="backups/20261205-120000"
export PGHOST=db.example.internal PGPORT=5432 PGUSER=studio PGDATABASE=studio PGSSLMODE=require
docker compose config --quiet
docker compose stop gateway worker web
docker compose build
pg_restore --list "$BACKUP_DIR/database.dump" > /dev/null
tar -tzf "$BACKUP_DIR/media.tar.gz" > /dev/null
pg_restore --password --dbname="$PGDATABASE" \
  --no-owner --no-privileges --exit-on-error --single-transaction \
  "$BACKUP_DIR/database.dump"
docker compose run --rm -T --no-deps --user root --entrypoint tar web \
  -C /app/media -xzf - < "$BACKUP_DIR/media.tar.gz"
docker compose up -d --wait
docker compose ps
curl --fail http://127.0.0.1:8080/healthz/
BASH
```

恢复后用原账号登录，核对渠道密钥可用、模型与配额、历史图片、个人素材及头像。数据库和媒体卷仍需使用同一组备份，后端固定 UID 10001 必须能够读写恢复后的媒体文件。

### 回滚

已自动迁移的数据库不能直接交给旧代码。回滚时停止应用，使用备份对应的代码或镜像，在外部的全新数据库和全新媒体卷恢复同一次备份的数据库、媒体和 `.env`，验证后再切换访问。原环境保留到确认恢复成功；仅切换 Git 提交或重新拉取旧镜像不会撤销数据迁移。

## 常见部署问题

| 现象                                                   | 检查位置                                                                        |
| ------------------------------------------------------ | ------------------------------------------------------------------------------- |
| Compose 提示缺少 `DATABASE_URL` 或脚本提示运行配置无效 | 编辑根目录 `.env`，填写外部 PostgreSQL URL，不能保留默认 SQLite 地址            |
| 外部 PostgreSQL 连接检查失败                           | 检查数据库与账号是否创建、密码编码、主机/端口、网络白名单、`pg_hba.conf` 和 TLS |
| 连接检查通过但迁移失败                                 | 检查账号对目标 schema 的 CREATE 权限及已有表的属主/迁移权限，查看 Web 日志      |
| 服务器能访问、外部打不开                               | 默认只绑定 127.0.0.1；检查 HTTPS 代理或绑定地址、防火墙与端口                   |
| 登录后马上掉线或验证码失效                             | HTTP / HTTPS 与 Secure Cookie 配置是否一致；代理是否保留 Host 并覆盖转发头      |
| 上传返回 413                                           | 外层代理 / CDN 和容器网关的请求体限制是否一致，内层当前为 128 MiB               |
| 任务长期排队                                           | Worker 是否运行、数据库及密钥是否一致，检查“Worker 初始化完成”和超时日志        |
| 更新 Web 后出现 502                                    | Web 健康后重新创建 gateway，刷新 Nginx 对 Web 服务地址的解析                    |
| 更换环境后数据或图片缺失                               | 核对 `DATABASE_URL` 是否指向原库，以及 Compose 项目名是否选择了原媒体卷         |
| 新数据库没有模型或灵感素材                             | 管理员保存并启用渠道模型；等待 Worker 同步或后台手动同步来源                    |
