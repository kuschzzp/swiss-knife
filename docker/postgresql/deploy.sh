#!/usr/bin/env bash
# 在数据库服务器运行；不把 .env 当作 shell 脚本执行。
set -euo pipefail
umask 077
ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
die() { printf '错误：%s\n' "$*" >&2; exit 1; }
compose() { docker compose --project-directory "$ROOT_DIR" --env-file "$ROOT_DIR/.env" -f "$ROOT_DIR/compose.public.yaml" "$@"; }
usage() {
  cat <<'HELP'
用法：bash deploy.sh [start|stop|restart|status|logs|create-db 名称|help]
  start       首次按提示配置公网地址与允许来源，自动生成密码/TLS、启动并创建 studio 库
  stop        停止数据库，保留所有数据、证书和配置
  restart     应用已有配置重新创建容器（会中断所有项目的连接）
  status      查看数据库状态
  logs        持续查看日志
  create-db   为另一个项目创建同名数据库、普通账号并启用 vector
连接信息保存到 .public/connections/名称.env，不输出密码。
首次需要终端输入；云安全组须放行允许来源到配置端口。
HELP
}
prompt() {
  local value
  [[ -t 0 ]] || die '首次配置需要交互终端，请直接运行 bash deploy.sh start。'
  read -r -p "$1" value || die '输入已取消。'
  printf '%s' "$value"
}
valid_ipv4_cidr() {
  local value="$1" ip prefix octet
  [[ "$value" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}(/[0-9]{1,2})?$ ]] || return 1
  ip="${value%%/*}"
  prefix=32
  [[ "$value" != */* ]] || prefix="${value##*/}"
  (( 10#$prefix >= 1 && 10#$prefix <= 32 )) || return 1
  local IFS=.
  for octet in $ip; do (( 10#$octet <= 255 )) || return 1; done
}
initialize() {
  local host allowed port admin_password
  if [[ ! -f .public/settings ]]; then
    host="$(prompt '数据库公网 IPv4 或域名（例如 db.example.com）：')"
    [[ "$host" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$ ]] || die '请输入有效的 IPv4 或域名，不包含协议、端口或路径。'
    allowed="$(prompt '允许连接的应用服务器公网 IPv4 或 CIDR（多个用英文逗号分隔）：')"
    local item
    local -a sources
    local IFS=,
    read -r -a sources <<< "$allowed"
    [[ ${#sources[@]} -gt 0 && "$allowed" != *, && "$allowed" != ,* && "$allowed" != *,,* ]] || die '允许来源不能为空。'
    for item in "${sources[@]}"; do valid_ipv4_cidr "$item" || die "无效来源：$item（支持 IPv4 或 /1 至 /32 的 CIDR）。"; done
    port="$(prompt '数据库公网端口 [5432]：')"
    port="${port:-5432}"
    [[ "$port" =~ ^[0-9]{1,5}$ ]] && (( 10#$port >= 1 && 10#$port <= 65535 )) || die '端口必须为 1～65535。'
    port="$((10#$port))"
    mkdir -p .public/connections .public/bootstrap
    if [[ ! -e .env ]]; then
      admin_password="$(openssl rand -hex 32)"
      (set -o noclobber; printf 'POSTGRES_USER=postgres\nPOSTGRES_DB=postgres\nPOSTGRES_PASSWORD=%s\nPOSTGRES_PORT=%s\nPOSTGRES_SHM_SIZE=256mb\n' "$admin_password" "$port" > .env)
    else
      printf '保留已有 .env；公网端口使用其中的 POSTGRES_PORT（未配置时为 5432）。\n'
    fi
    printf '%s\n' "$host" > .public/host
    {
      printf 'local all all trust\nhostssl all all 127.0.0.1/32 scram-sha-256\n'
      for item in "${sources[@]}"; do
        [[ "$item" == */* ]] || item="$item/32"
        printf 'hostssl all all %s scram-sha-256\n' "$item"
      done
      printf 'host all all 0.0.0.0/0 reject\nhost all all ::/0 reject\n'
    } > .public/pg_hba.conf
    chmod 644 .public/pg_hba.conf
    printf 'configured\n' > .public/settings
  fi
  [[ -r .env && -r .public/host && -f .public/pg_hba.conf ]] || die '部署配置不完整，请检查 .env 和 .public 目录。'
  chmod 600 .env
  mkdir -p .public/bootstrap .public/connections
  if [[ ! -f .public/bootstrap/server.crt || ! -f .public/bootstrap/server.key ]]; then
    host="$(cat .public/host)"
    local san="DNS:$host"
    [[ ! "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || san="IP:$host"
    openssl req -x509 -nodes -newkey rsa:3072 -sha256 -days 365 \
      -subj "/CN=$host" -addext "subjectAltName=$san" \
      -keyout .public/bootstrap/server.key -out .public/bootstrap/server.crt >/dev/null 2>&1
  fi
  openssl x509 -checkend 0 -noout -in .public/bootstrap/server.crt >/dev/null || die 'TLS 证书已过期，请按 README 更新证书。'
  compose config --quiet || die 'Compose 配置无效；需要支持 !override 的 Compose v2.24.4 或更新版本，并填写 .env。'
}
install_tls() {
  # 使用镜像中的 postgres 用户，避免硬编码宿主机 UID 或要求宿主机 chown。
  compose run --rm -T --no-deps --user root --volume "$ROOT_DIR/.public/bootstrap:/bootstrap:ro" --entrypoint sh postgres -ec '
cp /bootstrap/server.crt /etc/postgresql/tls/server.crt
cp /bootstrap/server.key /etc/postgresql/tls/server.key
chown postgres:postgres /etc/postgresql/tls/server.crt /etc/postgresql/tls/server.key
chmod 600 /etc/postgresql/tls/server.key
chmod 644 /etc/postgresql/tls/server.crt
'
}
admin_psql() {
  compose exec -T postgres sh -c 'exec psql --no-psqlrc --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=on "$@"' sh "$@"
}
create_database() {
  local name="$1" password exists target public_port
  [[ "$name" =~ ^[a-z][a-z0-9_]{0,47}$ && "$name" != postgres && "$name" != template* ]] || die '库名使用小写字母开头及字母/数字/下划线，最长 48 位，不使用 postgres/template 前缀。'
  target=".public/connections/$name.env"
  # 先记录密码，以便创建中断后重试；不接管已有同名角色或数据库。
  if [[ ! -f "$target" ]]; then
    exists="$(printf "SELECT EXISTS (SELECT FROM pg_roles WHERE rolname = '%s') OR EXISTS (SELECT FROM pg_database WHERE datname = '%s');\n" "$name" "$name" | admin_psql -At)"
    [[ "$exists" == f ]] || die "已有 $name 角色或数据库，但没有本脚本的连接文件；请保留原凭据并手动管理。"
    public_port="$(compose exec -T postgres printenv DEPLOY_PUBLIC_PORT)"
    [[ "$public_port" =~ ^[0-9]{1,5}$ ]] && (( 10#$public_port >= 1 && 10#$public_port <= 65535 )) || die '无法读取运行中实例的公网端口，请先执行 start。'
    password="$(openssl rand -hex 32)"
    printf 'DATABASE_TYPE=postgresql\nDATABASE_URL=postgresql+psycopg://%s:%s@%s:%s/%s?sslmode=require\n' \
      "$name" "$password" "$(cat .public/host)" "$public_port" "$name" > "$target"
  fi
  password="$(sed -n 's|^DATABASE_URL=postgresql+psycopg://[^:]*:\([0-9a-f]*\)@.*|\1|p' "$target")"
  [[ "$password" =~ ^[0-9a-f]{64}$ ]] || die "连接文件格式无效：$target"
  admin_psql <<SQL
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', '$name', '$password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$name') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', '$name', '$name')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$name') \gexec
REVOKE CONNECT ON DATABASE "$name" FROM PUBLIC;
GRANT CONNECT ON DATABASE "$name" TO "$name";
\connect "$name"
CREATE EXTENSION IF NOT EXISTS vector;
SQL
  # 从 TCP/TLS 实际认证，确保保存的密码可用，并验证 vector。
  printf '%s\n' "$password" | compose exec -T postgres sh -ec '
IFS= read -r PGPASSWORD
export PGPASSWORD PGSSLMODE=require
exec psql --no-psqlrc -h 127.0.0.1 -U "$1" -d "$1" --set ON_ERROR_STOP=on -c "SELECT '\''[1,2,3]'\''::vector <-> '\''[4,5,6]'\''::vector"
' sh "$name" >/dev/null
  printf '数据库 %s 已准备，应用连接配置保存在 %s/%s\n' "$name" "$ROOT_DIR" "$target"
}
main() {
  local action="${1:-start}"
  case "$action" in
    help|-h|--help) usage; return ;;
    start|stop|restart|status|logs) [[ $# -le 1 ]] || die '参数过多。' ;;
    create-db) [[ $# == 2 ]] || die '用法：bash deploy.sh create-db project_b' ;;
    *) usage; die "未知操作：$action" ;;
  esac
  command -v docker >/dev/null || die '需要安装 Docker Engine 和 Compose。'
  docker info >/dev/null 2>&1 || die 'Docker 未启动或当前用户没有访问权限。'
  if [[ "$action" == start || "$action" == restart || "$action" == create-db || "$action" == stop ]]; then
    mkdir .deploy-lock 2>/dev/null || die '另一个部署正在执行；若上次被强制终止，请确认没有脚本运行后移除 .deploy-lock 空目录。'
    trap 'rmdir "$ROOT_DIR/.deploy-lock"' EXIT
  fi
  if [[ "$action" == start || "$action" == restart ]]; then
    command -v openssl >/dev/null || die '需要安装 openssl。'
    initialize
    install_tls
    if [[ "$action" == restart ]]; then
      compose up -d --wait --force-recreate
    else
      compose up -d --wait
    fi
    # 使用容器环境中的管理员密码验证 TLS，失败时不继续创建业务库。
    compose exec -T postgres sh -ec 'PGPASSWORD="$POSTGRES_PASSWORD" PGSSLMODE=require psql -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" --set ON_ERROR_STOP=on -c "SELECT 1"' >/dev/null
    create_database studio
    compose ps
    printf '公网 TLS 数据库已启动。请在云安全组放行允许来源到数据库端口；真实外部连通性由应用服务器验证。\n'
  else
    [[ -f .env && -f .public/settings ]] || die '请先运行 bash deploy.sh start。'
    case "$action" in
      stop) compose stop ;;
      status) compose ps --all ;;
      logs) compose logs -f --tail=100 postgres ;;
      create-db)
        command -v openssl >/dev/null || die '需要安装 openssl。'
        create_database "$2"
        ;;
    esac
  fi
}
main "$@"
