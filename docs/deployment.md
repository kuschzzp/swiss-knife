# Docker 部署、更新与回滚

## 首次部署

服务器需要 Docker Engine、Compose 插件、可用磁盘与能访问对应厂商接口的网络。抠图依赖 CPU 模型，首次使用会下载 u2netp；构建镜像本身不代表模型已经缓存。

克隆仓库后在根目录创建 `.env`，填写 [环境配置](configuration.md) 中的密钥、管理员、数据库密码及主机名。不要把开发环境的真实 Key 打包进镜像。

```bash
cp .env.example .env
chmod 600 .env
# 编辑 .env 后执行：
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:8080/healthz/
```

默认访问 `http://localhost:8080/create` 和 `/admin`。默认 `STUDIO_BIND_HOST=127.0.0.1`；需要测试服务器公网访问时，按网络规则设置绑定地址、端口和 `STUDIO_ALLOWED_HOSTS`。数据库与 Web 不映射公网端口，公开入口是 gateway。

Compose 创建 `database`、`media` 两个命名卷。数据不会因重建容器自动消失，但 `docker compose down -v` 会删除卷，不应作为更新命令。Web/Worker 镜像以非 root 用户运行；镜像需要的媒体目录已设置权限。

## HTTPS 与入口代理

公开使用建议由外层反向代理终止 TLS，再转发到本机 gateway。设置：

```dotenv
STUDIO_ALLOWED_HOSTS=images.example.com
STUDIO_SECURE_COOKIES=1
STUDIO_BIND_HOST=127.0.0.1
STUDIO_PORT=8080
```

外层代理要传递原始 Host 和可信的 `X-Forwarded-Proto: https`，同时允许不低于 14 MB 的请求体。仓库 Nginx 负责前端 history 回退、API 转发及图片工具入口限流。`/api/tools/` 代理读取超时为 100 秒；本地抠图首次下载慢时可能超时，应先预热或检查模型下载网络。

只有可信代理应能直接连接开启 `STUDIO_TRUST_PROXY=1` 的后端。Web 不直接对公网开放，避免来源 IP 限流被客户端伪造头影响。不要在纯 HTTP 测试地址打开 Secure Cookie，否则浏览器不会发送登录 Cookie。

## 发布前备份

以下命令从仓库根目录执行，要求 Compose 服务正常可用。示例使用 Shell 变量，备份目录应为私有目录。

```bash
release_id=$(date +%Y%m%d-%H%M%S)
backup_dir="$PWD/backups/$release_id"
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
# 先停止领取新任务，并让当前任务正常退出。
docker compose stop -t 180 worker
# 为数据库与媒体保持一致，暂停 Web 写入。
docker compose stop web
docker compose exec -T db pg_dump -U studio -d studio -Fc > "$backup_dir/database.dump"
# --no-deps 避免为了读取媒体重新启动 Web。
docker compose run --rm --no-deps --entrypoint tar web -czf - -C /app/media . > "$backup_dir/media.tar.gz"
cp .env "$backup_dir/environment.env"
cp compose.yaml "$backup_dir/compose.yaml"
# 若存在 override，应单独复制；也要记录当前镜像标签和 Git 版本。
docker compose images > "$backup_dir/images.txt"
git rev-parse HEAD > "$backup_dir/revision.txt"
```

上面的备份会短暂停止网站访问，完成后应立即继续发布或 `docker compose up -d web worker`。备份包含密钥和用户数据，不应进入 Git；建议放在仓库外，另行加密和异地保存。只备份数据库无法恢复本地图片，只备份媒体也无法恢复用户与任务关联。

## 常规更新

先审查代码差异、配置变化和 schema 版本，再在本地或 CI 运行后端测试、前端测试及构建。不要在运行任务时强制重启 Worker。

```bash
# 先按上一节备份，再更新代码与镜像。
git pull --ff-only
docker compose build web gateway
docker compose up -d web
# 等待 Web healthy 后再启动 Worker 和入口。
docker compose up -d worker gateway
docker compose ps
curl --fail http://127.0.0.1:8080/healthz/
docker compose logs --tail=80 web worker gateway
```

`docker compose up -d` 会根据依赖等待健康检查。仅 Worker 存活不代表外部生图可用，发布后还要检查登录、模型目录、设置保存、任务详情和下载。真实生图验证会消耗上游费用，应选择账号可用模型和小数量。

如果服务器存在 `compose.override.yaml`，Compose 默认自动合并。它可能覆盖镜像标签、地址和端口；更新前后都应检查服务实际使用的镜像，不能只看构建成功。`docker compose config` 会包含解析后的秘密，不要把完整输出贴到公开日志。

本次渠道预设与模块化版本不改数据库结构，仍为 schema revision 3。后续增加字段时，应先看 `schema.py` 支持的迁移路径；启动会拒绝未知版本，避免旧代码误写新结构。

## 回滚

发布前保留上一版本的后端和 gateway 镜像标签、源码版本、Compose override 与备份。用明确的 tag 切换，避免多个版本都叫 `latest`。Web 与 Worker 必须使用兼容的同一后端版本。

对于没有 schema 变化的版本，可以停止 Worker、切换旧镜像配置，重新启动 Web、Worker、gateway 并检查健康。本次从 schema 3 到 schema 3 的模块化更新适用这一方式。

旧代码不支持新 schema 时，不能只换镜像。需要维护窗口停止写入，备份当前失败状态，再把数据库和媒体从同一备份恢复，并恢复匹配的密钥与镜像。数据库恢复会覆盖备份之后的数据，必须事先确认恢复目标；本项目不自动执行降级迁移。

恢复 PostgreSQL 时可使用 `pg_restore` 对新的空库先做演练；不要直接把示例命令当作可以随意覆盖线上数据库的脚本。完成恢复后，应验证渠道密钥可解密、私有图片可读、配额与任务状态一致。

## 容量与持久化

至少监控数据库卷、媒体卷、Docker 镜像和备份占用。图片按任务结束时间保留七天，不等于磁盘永远足够：排队任务、模板示例图、数据库与备份也占空间。不要在用户访问时直接删除媒体目录，清理由 Worker 按元数据执行。

默认 Worker 单进程逐个处理任务，Web 与 Worker 独立。需要增加并发时使用 PostgreSQL 并先评估上游限流、CPU、内存与媒体卷共享；不要只增加容器数量后认为所有瓶颈都会解决。SQLite 不适合并行 Worker 的公开站点。
