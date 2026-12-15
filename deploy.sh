#!/usr/bin/env bash
# Linux / macOS 部署入口；不 source .env，避免把配置作为 shell 代码执行。
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

usage() {
  cat <<'HELP'
用法：bash deploy.sh [start|stop|restart|update|status|logs|help]
  start    首次生成配置并提示；准备完成后构建、启动全部服务（默认）
  stop     停止并移除应用容器和网络，保留媒体卷与 .models
  restart  构建成功后停止旧应用，再重新创建服务，应用 .env 修改
  update   工作区干净时 git pull --ff-only，再执行新版脚本的 restart
  status   查看服务状态（包括已停止的容器）
  logs     查看 Web / Worker / 网关最近日志并持续跟踪

首次生成 .env 后返回退出码 2，请编辑配置再运行。
停止或重建时可能等待在途任务完成；脚本不会删除数据卷或覆盖已有 .env。
HELP
}

die() { printf '错误：%s\n' "$*" >&2; exit 1; }
compose() { docker compose --project-directory "$ROOT_DIR" --env-file "$ROOT_DIR/.env" -f "$ROOT_DIR/compose.yaml" "$@"; }

check_docker() {
  command -v docker >/dev/null 2>&1 || die '未找到 Docker，请先安装 Docker Engine 和 Compose。'
  docker info >/dev/null 2>&1 || die '无法连接 Docker，请启动服务并确认当前用户有 Docker 权限。'
  docker compose version >/dev/null 2>&1 || die '需要安装 docker compose 插件。'
  docker compose up --help | grep -- '--wait' >/dev/null || die 'Compose 需要支持 up --wait，请升级 Compose。'
}

config_instructions() {
  cat <<'CONFIG'
请在服务器上编辑项目根目录的 .env，然后重新执行 bash deploy.sh start。
  DATABASE_TYPE          设置为 postgresql（Compose 固定使用 PostgreSQL）。
  DATABASE_URL           必填；改为外部 PostgreSQL 的连接地址，不能保留默认 SQLite。
                         格式：postgresql+psycopg://用户名:密码@数据库服务器:5432/数据库名
                         密码特殊字符须 URL 编码，整项建议用单引号包裹；TLS 可加 ?sslmode=require。
  STUDIO_ALLOWED_HOSTS   添加实际 IP/域名，保留 localhost,127.0.0.1；不带协议和端口。
  STUDIO_BIND_HOST       本机反代用 127.0.0.1；直接通过公网 IP 访问用 0.0.0.0。
  STUDIO_PORT            默认 8080；公网访问还需放行安全组及服务器防火墙端口。
  STUDIO_SECURE_COOKIES  HTTP 用 0；HTTPS 用 1，并配置外层代理。

自动生成的管理员凭据位于 .env 的 STUDIO_ADMIN_USERNAME / STUDIO_ADMIN_PASSWORD。
保留 STUDIO_SECRET_KEY 和 STUDIO_CHANNEL_KEY；不要将 .env 发给别人或提交到 Git。
请提前在数据库服务器创建数据库和账号，授予建表/迁移及读写权限，放行应用服务器连接。
容器内 localhost 不是数据库服务器；数据库改密后同步修改 DATABASE_URL 并重建应用。
完整说明：docker/README.md
CONFIG
}

ensure_config() {
  if [[ ! -e .env ]]; then
    printf '首次部署：构建后端镜像，用现有初始化程序生成 .env…\n'
    docker build --file docker/backend.Dockerfile --tag swiss-knife-backend:local .
    docker run --rm --user "$(id -u):$(id -g)" \
      --volume "$ROOT_DIR:/workspace" --workdir /workspace \
      swiss-knife-backend:local python swiss-knife-backend/main.py --init-env
    config_instructions
    exit 2
  fi
  [[ -f .env && -r .env ]] || die '.env 必须是当前用户可读的普通文件。'
  chmod 600 .env
  if ! compose config --quiet; then
    config_instructions
    die '配置检查未通过，未启动或停止任何服务。'
  fi
}

prepare_cache() {
  mkdir -p .models
  if ! docker run --rm --user 10001:10001 \
    --volume "$ROOT_DIR/.models:/cache" --entrypoint sh \
    swiss-knife-backend:local -c 'test -w /cache'; then
    printf '模型缓存不可写，请执行：\n  sudo chown 10001:10001 "%s/.models"\n  sudo chmod 755 "%s/.models"\n然后重新运行脚本。\n' "$ROOT_DIR" "$ROOT_DIR" >&2
    exit 2
  fi
}

build_and_validate() {
  printf '构建镜像（构建失败时保留旧服务运行）…\n'
  compose build
  # 与正式容器相同的环境，先校验配置和外部数据库连接，不初始化或迁移表结构。
  compose run --rm -T --no-deps --entrypoint python web -c '
from app.core.settings import Settings
from app.persistence.backends import resolve_database_url
from sqlalchemy import create_engine, text
try:
    settings = Settings()
    settings.validate_runtime()
    url = resolve_database_url(settings.database_type, settings.database_url)
    if url.get_backend_name() != "postgresql" or not all((url.host, url.username, url.database)):
        raise ValueError("External PostgreSQL connection required")
except Exception:
    print("运行配置无效：DATABASE_URL 必须是包含主机、用户名和数据库名的 PostgreSQL 地址；并检查密钥、Host 和超时配置。")
    raise SystemExit(1)
print("运行配置校验通过。")
try:
    engine = create_engine(url, connect_args={"connect_timeout": 8})
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()
except Exception:
    print("外部 PostgreSQL 连接失败，未启停应用。请检查 DATABASE_URL、数据库/账号是否已创建、网络白名单和 TLS 配置。")
    raise SystemExit(1)
print("外部 PostgreSQL 连接检查通过（未修改数据库）。")
'
  prepare_cache
}

start_services() {
  if ! compose up -d --wait "$@"; then
    printf '启动未完成，旧应用可能已经停止。请运行 bash deploy.sh logs 检查；修复后重新 start。迁移失败按部署手册恢复，勿删除数据卷。\n' >&2
    exit 1
  fi
  compose ps
  printf '\n服务已启动。使用 .env 中的 STUDIO_PORT 和实际 IP/域名访问 /create，后台为 /admin。\n'
  printf '默认仅监听服务器本机；公网访问请核对绑定地址、允许的 Host 和防火墙。\n'
}

main() {
  [[ $# -le 1 ]] || { usage; exit 1; }
  local action="${1:-start}"
  case "$action" in
    help|-h|--help) usage; return ;;
    start|stop|restart|update|status|logs) ;;
    *) usage; die "未知操作：$action" ;;
  esac
  check_docker
  case "$action" in
    start|restart)
      ensure_config
      build_and_validate
      if [[ "$action" == restart ]]; then
        compose stop gateway worker web
        start_services --force-recreate web worker gateway
      else
        start_services
      fi
      ;;
    update)
      command -v git >/dev/null 2>&1 || die '更新需要 Git。'
      local changes
      changes="$(git status --porcelain)" || die '无法读取 Git 状态，请确认脚本位于 Git 仓库中。'
      [[ -z "$changes" ]] || die '工作区存在未提交改动，请先处理后更新；脚本不会覆盖或暂存你的改动。'
      ensure_config
      printf '更新前请按 docker/README.md 配套备份数据库、媒体和 .env。\n'
      git pull --ff-only
      # pull 后使用新版脚本，避免在旧脚本进程里沿用过时的部署步骤。
      exec bash "$ROOT_DIR/deploy.sh" restart
      ;;
    stop|status|logs)
      [[ -f .env ]] || die '未找到 .env，请先运行 bash deploy.sh start。'
      compose config --quiet
      case "$action" in
        stop) compose down; printf '应用已停止，媒体卷已保留；外部 PostgreSQL 独立管理。\n' ;;
        status) compose ps --all ;;
        logs) compose logs -f --tail=100 web worker gateway ;;
      esac
      ;;
  esac
}

main "$@"
