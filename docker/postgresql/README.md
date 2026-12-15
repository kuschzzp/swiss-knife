# 独立 PostgreSQL 与 pgvector

本目录用于在数据库服务器上独立部署 PostgreSQL，多个项目可共用一个实例，并分别使用自己的数据库和账号。应用服务器仍使用仓库根目录的 Compose，通过 `DATABASE_URL` 连接这里的数据库。

镜像为 [`pgvector/pgvector:0.8.7-pg17-bookworm`](https://hub.docker.com/r/pgvector/pgvector/tags?name=0.8.7-pg17-bookworm)，包含 PostgreSQL 17 和 pgvector 0.8.7。无需自行编译扩展；扩展的 SQL 名称是 `vector`。

## 公网一键部署（推荐使用脚本）

将整个目录复制到数据库服务器，在该目录运行一次即可（宿主机需 Docker Engine、Compose v2.24.4 或更新版本和支持 `req -addext` 的 OpenSSL）：

```bash
bash deploy.sh start
```

首次按提示填写三个值：数据库公网 IPv4 或域名、允许连接的应用服务器公网 IPv4/CIDR（英文逗号分隔），以及端口（默认 5432）。无需先手动复制或修改 `.env`。脚本自动生成管理员密码、自签 TLS 证书、来源白名单，启动 PostgreSQL，创建 `studio` 普通账号与同名数据库并启用 `vector`，最后通过 TCP/TLS 验证管理员和业务密码及向量运算。公网映射使用 `0.0.0.0`，支持云服务器公网 IP 经 NAT 映射的情况。

来源规则只接受指定 IPv4/CIDR 的 TLS + SCRAM 密码连接；其他来源及未加密的远程连接会被 PostgreSQL 拒绝。请在云安全组及宿主机 Docker 转发规则中放行这些来源到所选端口；脚本无法修改云安全组，也无法在数据库服务器证明应用服务器的真实外部连通性。来源填写应用服务器的实际公网出口地址，而非其容器 IP。

完成后使用 `.public/connections/studio.env` 中的 `DATABASE_URL`，填到**应用仓库根目录**的 `.env`，并运行应用的 `bash deploy.sh start` 或 `restart`。数据库管理员密码保存在数据库目录的 `.env`；业务密码独立随机生成，脚本不在日志输出密码。现有 `.env` 会保留，其端口优先于首次输入。`.public/` 包含私钥和业务连接信息，已加入 Git 及构建忽略规则，需与数据库备份一起保密保存。

| 命令                                 | 用途                                                                                                 |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| `bash deploy.sh start`               | 首次配置并启动；后续复用配置和密码，不覆盖已有数据库                                                 |
| `bash deploy.sh stop`                | 停止实例，保留数据、证书和配置                                                                       |
| `bash deploy.sh restart`             | 重新创建实例，应用配置或访问规则修改；所有项目连接会中断                                             |
| `bash deploy.sh status`              | 查看实例状态                                                                                         |
| `bash deploy.sh logs`                | 持续查看日志，Ctrl+C 退出                                                                            |
| `bash deploy.sh create-db project_b` | 自动创建其他项目的数据库、普通账号和 vector 扩展，连接文件保存到 `.public/connections/project_b.env` |

如遇已有同名角色或数据库，但没有本脚本保存的连接文件，脚本会停止建库步骤，保留原账号与密码；不会接管已有业务库。建库中断后可重跑，密码从保存的文件复用。切换旧实例为公网前先备份；初始化环境变量不会修改已有数据库中的管理员密码，若两者不一致，连接检查会失败，需要先同步密码。

证书有效期一年。默认连接文件使用 `sslmode=require`，保证加密；要验证服务器身份，将 `.public/bootstrap/server.crt` 复制到应用服务器并挂载到应用容器，使用 `sslmode=verify-full&sslrootcert=/容器内证书路径`，连接主机须匹配首次填写的 IP/域名。后续可将证书和私钥替换为自己的证书，再运行 `restart`；自签证书到期时，停止实例，将 `.public/bootstrap/server.crt` 和 `server.key` 移到保密备份目录，再运行 `start` 生成新证书，使用证书校验的客户端也需更新信任文件。

此模式使用 `compose.public.yaml`，**启停始终使用本目录脚本**；查询、备份和管理 SQL 使用 `docker compose -f compose.public.yaml ...`。直接运行不带 `-f` 的 `docker compose up` 会切回下方无 TLS 的基础配置。日常操作见[维护与备份](#日常维护与备份)。

## 内网手动部署

将整个 `docker/postgresql/` 目录复制到数据库服务器，例如 `/opt/shared-postgresql/`，保留 `init/10-vector.sql` 的相对路径。以下命令均在该目录执行，需要 Docker Engine 和支持 `up --wait` 的 Compose：

```bash
cd /opt/shared-postgresql
# 已有 .env 时跳过复制，保留原配置。
if [ ! -e .env ]; then cp .env.example .env; fi
chmod 600 .env
openssl rand -hex 32
nano .env
```

将生成的密码填入 `POSTGRES_PASSWORD`。跨服务器连接时，将 `POSTGRES_BIND_HOST` 改为数据库服务器实际拥有的内网 IP，例如：

```dotenv
POSTGRES_USER=postgres
POSTGRES_DB=postgres
POSTGRES_PASSWORD='替换为生成的管理员密码'
POSTGRES_BIND_HOST=10.0.0.20
POSTGRES_PORT=5432
POSTGRES_SHM_SIZE=256mb
```

默认 `127.0.0.1` 仅供数据库服务器本机访问。按应用服务器的出口 IP 限制数据库端口来源，使用云安全组或适用于 Docker 发布端口的宿主机转发规则；不要仅依赖可能被 Docker 转发绕过的 UFW 入站规则。此配置没有挂载 TLS 证书，适合受控内网或 VPN；若需 TLS，需另行配置 PostgreSQL 的证书、私钥和 `ssl=on`，再给客户端设置相应 SSL 参数。

```bash
docker compose config --quiet
docker compose up -d --wait
docker compose ps
docker compose logs --tail=100 postgres
```

数据保存在命名卷 `shared-postgresql_data`，项目名在 Compose 中固定。不要随意修改项目名或使用 `-p`，否则会选择另一个数据卷。初始化脚本在默认数据库（默认 `postgres`）启用 `vector`，只在空卷首次启动时执行；已有数据卷不会重新执行初始化，也不会因修改 `.env` 自动改名、建库或改密码。

## 为每个项目创建数据库与账号

在数据库部署目录进入管理终端，按当前部署方式选择一条命令。命令从容器环境读取管理员名称，支持修改过 `POSTGRES_USER` 的部署：

```bash
# 公网 TLS 部署
docker compose -f compose.public.yaml exec postgres sh -c \
  'exec psql --no-psqlrc --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=on'
```

```bash
# 内网手动部署
docker compose -f compose.yaml exec postgres sh -c \
  'exec psql --no-psqlrc --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=on'
```

公网脚本部署优先使用 `bash deploy.sh create-db project_b`；`studio` 库已由 `start` 自动创建。以下 SQL 用于手动创建尚不存在的账号和数据库，已有同名对象时不要重复执行。在 `psql` 中依次执行；`\password` 会交互输入密码，无需在 SQL 里保存明文密码：

```sql
CREATE ROLE studio LOGIN;
\password studio
CREATE DATABASE studio OWNER studio;
REVOKE CONNECT ON DATABASE studio FROM PUBLIC;
GRANT CONNECT ON DATABASE studio TO studio;
\connect studio
CREATE EXTENSION IF NOT EXISTS vector;
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';
\quit
```

`studio` 不是超级用户，其拥有的数据库允许它创建和迁移本项目的表。其他项目按同样步骤换用不同库名和角色名（例如 `project_b`），使用不同密码，并分别限制数据库的 `CONNECT` 权限。不要把管理员连接信息交给业务应用，也不要让不同项目共用 `studio` 账号。

pgvector 随镜像安装，但需要在每个使用它的数据库分别执行 `CREATE EXTENSION vector`。应由管理员启用，业务账号无需超级用户权限；本项目目前不依赖向量字段，保留扩展供后续项目使用即可。启用后可在对应数据库验证一次向量计算：

```sql
SELECT '[1,2,3]'::vector <-> '[4,5,6]'::vector AS distance;
```

## 应用服务器的连接配置

在**应用仓库根目录**的 `.env` 设置。公网脚本部署从数据库服务器的 `.public/connections/studio.env` 复制连接配置，保留 URL 中的 `sslmode=require`；使用证书身份校验时按上文改为 `verify-full`。

内网手动部署使用下面的示例，密码替换为上面为 `studio` 创建的业务密码：

```dotenv
DATABASE_TYPE=postgresql
DATABASE_URL='postgresql+psycopg://studio:业务账号密码@10.0.0.20:5432/studio'
```

密码特殊字符需 URL 编码，例如 `@` 写成 `%40`。内网基础配置未启用 TLS，因此上述内网示例不添加 `sslmode=require`；公网 TLS 部署应保留该参数。若使用自定义宿主机端口，将 URL 中的 `5432` 一并替换。

回到应用仓库目录执行 `bash deploy.sh start`（已有服务则执行 `bash deploy.sh restart`）。脚本会从应用容器检查数据库连接，连接成功后才继续启停应用。数据库侧无需运行应用的 `deploy.sh`。

## 日常维护与备份

以下命令均在**数据库服务器的部署目录**执行，该目录包含数据库的 `.env`、Compose 文件和 `init/`。此处的 `deploy.sh` 管理共享数据库；应用仓库根目录的同名脚本管理 Web、Worker 和网关。数据库停止或重建会影响连接它的所有项目，应先安排维护窗口。

### 公网 TLS 部署

```bash
bash deploy.sh status
bash deploy.sh logs
```

需要停止、恢复或应用配置修改时，按实际操作分别执行：

```bash
bash deploy.sh stop
bash deploy.sh start
# 修改配置后重新创建容器；连接会中断。
bash deploy.sh restart
```

脚本固定使用 `compose.public.yaml`，保留 TLS、来源规则和原数据卷。查询时也显式选择公网配置：

```bash
docker compose -f compose.public.yaml config --quiet
docker compose -f compose.public.yaml exec -T postgres sh -c \
  'exec psql --no-psqlrc --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=on -c "SHOW ssl;" -c "SHOW hba_file;"'
```

预期 `ssl` 为 `on`，`hba_file` 为 `/etc/postgresql/pg_hba.conf`。脚本启动时会在容器内验证 TCP/TLS 认证；应用服务器还需验证实际网络、白名单和连接 URL。`pg_isready` 健康检查本身不证明业务密码有效或公网可达。

### 内网手动部署

使用基础配置，显式指定 `compose.yaml`：

```bash
docker compose -f compose.yaml ps --all
docker compose -f compose.yaml logs -f --tail=100 postgres
```

需要停止或启动时分别执行；修改 `.env` 后用最后一条命令重新创建容器：

```bash
docker compose -f compose.yaml stop
docker compose -f compose.yaml up -d --wait
docker compose -f compose.yaml up -d --wait --force-recreate
```

基础配置不启用 TLS，也不挂载公网脚本生成的来源规则，适用于前文的受控内网或 VPN。公网部署不要使用这一组启停命令。两种配置共享固定项目名和数据库卷，切换配置会修改同一实例。

`stop` 或 `down` 保留数据卷；`down -v` 会删除整个实例的数据，包括所有项目的数据库。保持原 Compose 项目名，维护时不要使用 `--remove-orphans` 或卷清理命令代替正常启停。

### 修改访问规则、端口和密码

- 公网来源白名单：编辑 `.public/pg_hba.conf`，新增来源使用 `hostssl` 和 `scram-sha-256`，保留本地管理规则与末尾拒绝规则；确保文件权限为 644，再执行 `bash deploy.sh restart`。应用服务器出口地址变更时，同时调整云安全组和宿主机转发规则。
- 公网端口：修改数据库目录 `.env` 中的 `POSTGRES_PORT`，执行 `bash deploy.sh restart`，同步调整端口放行规则、各应用的 `DATABASE_URL` 和 `.public/connections/*.env` 中保存的 URL。脚本不会自动改写已有连接文件中的主机或端口。
- 公网主机名或 IP：同步修改 `.public/host`、各应用及保存的连接 URL；使用新主机匹配的证书后重启。`.public/host` 用于生成新连接文件和自签证书，单改它不会重签已有证书。
- 内网绑定地址或端口：修改 `.env` 的 `POSTGRES_BIND_HOST` / `POSTGRES_PORT`，执行 `docker compose -f compose.yaml up -d --wait --force-recreate`，同步更新应用 URL 和网络规则。
- 数据库密码：通过前文对应模式的管理终端执行 `\password 角色名`，再同步修改应用连接配置；管理员改密还需更新数据库目录 `.env` 的 `POSTGRES_PASSWORD` 并重新创建容器。仅编辑 `.env` 不会修改数据库内已有角色的密码。

公网脚本保存的业务连接文件用于重试认证，改密后也要同步更新 `.public/connections/名称.env`。当前脚本要求其中的业务密码为 64 位小写十六进制值，可用 `openssl rand -hex 32` 生成后通过 `\password` 设置；其他格式的密码需自行管理，并调整脚本后再使用其 `start`、`restart` 或 `create-db` 功能。

### 更新公网 TLS 证书

查看证书有效期：

```bash
openssl x509 -noout -dates -in .public/bootstrap/server.crt
```

替换证书前停止实例，将匹配的证书和私钥分别放入 `.public/bootstrap/server.crt`、`.public/bootstrap/server.key`，执行 `chmod 600 .public/bootstrap/server.key`，再运行 `bash deploy.sh start`。脚本会复制到 TLS 卷并设置容器内权限。沿用自签证书时，可按前文流程移走旧证书和私钥，让 `start` 重新生成；不要删除整个 `.public/`，其中还保存访问规则和业务密码。使用 `verify-full` 的应用需同步信任证书，并确认连接主机与证书 SAN 匹配。

### 备份数据库与部署配置

以下示例在数据库部署目录执行。**公网部署保留 `DB_COMPOSE_FILE=compose.public.yaml`；内网手动部署改为 `DB_COMPOSE_FILE=compose.yaml`。**脚本只导出和校验，不停止服务；需要与媒体文件一致的恢复时间点时，先停止相关应用写入，再备份，成功后恢复应用。

```bash
bash <<'BASH'
set -euo pipefail
umask 077
DB_COMPOSE_FILE=compose.public.yaml
compose() { docker compose --env-file .env -f "$DB_COMPOSE_FILE" "$@"; }
compose config --quiet
BACKUP_DIR="backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
compose exec -T postgres sh -c \
  'exec pg_dumpall --username "$POSTGRES_USER" --globals-only' > "$BACKUP_DIR/roles.sql"
compose exec -T postgres sh -c \
  'exec pg_dump --username "$POSTGRES_USER" --dbname studio --format=custom' > "$BACKUP_DIR/studio.dump"
compose exec -T postgres pg_restore --list < "$BACKUP_DIR/studio.dump" > /dev/null
cp .env "$BACKUP_DIR/server.env"
cp compose.yaml compose.public.yaml deploy.sh "$BACKUP_DIR/"
cp -R init "$BACKUP_DIR/init"
if [[ "$DB_COMPOSE_FILE" == compose.public.yaml ]]; then
  tar -czf "$BACKUP_DIR/public-config.tar.gz" .public
  tar -tzf "$BACKUP_DIR/public-config.tar.gz" > /dev/null
fi
printf '%s\n' "$DB_COMPOSE_FILE" > "$BACKUP_DIR/compose-file.txt"
printf '备份目录：%s\n' "$BACKUP_DIR"
BASH
```

角色归档包含密码哈希；`.env` 和公网配置归档包含密码、连接文件及私钥，整个备份目录都需限制访问。归档列表检查只确认可读取，不能替代实际恢复验证。其他业务库分别执行 `pg_dump`，本示例只导出 `studio` 库及实例角色，不是整个实例的全量备份。

备份应另存到服务器之外，并在隔离实例验证恢复。部署配置和 `.public` 归档不包含命名卷中的数据库数据；恢复业务库按[应用部署文档](../README.md#在新环境恢复)准备全新数据库，实例角色归档应由管理员在隔离环境审查后按需恢复。涉及多个项目时分别协调各应用的备份时间。

### 更新镜像与 pgvector 扩展

先完成备份，记录当前镜像标签和镜像 ID，再安排维护窗口；重建会中断所有项目的连接。更新 Compose 中的镜像版本时，修改基础文件 `compose.yaml`，公网配置会继承该镜像。

公网部署按顺序执行：

```bash
docker compose -f compose.public.yaml images postgres
docker compose -f compose.public.yaml pull postgres
bash deploy.sh restart
bash deploy.sh status
```

内网手动部署按顺序执行：

```bash
docker compose -f compose.yaml images postgres
docker compose -f compose.yaml pull postgres
docker compose -f compose.yaml up -d --wait --force-recreate
docker compose -f compose.yaml ps
```

pgvector 镜像升级后，由管理员通过对应模式的管理终端，在每个已启用扩展的业务库执行：

```sql
\connect studio
ALTER EXTENSION vector UPDATE;
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';
SELECT '[1,2,3]'::vector <-> '[4,5,6]'::vector AS distance;
```

将 `studio` 替换为其他业务库名，逐库检查。公网模式还需复核 `SHOW ssl;`、`SHOW hba_file;`，并从应用服务器检查实际连接、应用健康与读写。升级失败时保留日志和现有数据，使用配套备份在隔离实例验证恢复后再切换；不要直接用旧版扩展镜像打开已升级的库。

日常升级保持 PostgreSQL 主版本为 17。跨 PostgreSQL 主版本升级需使用导出恢复或 `pg_upgrade`，不能直接更换镜像主版本后复用当前数据卷。当前为单实例部署；有高可用需求时需另外规划复制和故障切换。
