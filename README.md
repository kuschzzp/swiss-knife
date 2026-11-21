# 依墨 · AI 图像工作室

Vue 3 + TypeScript 前端，FastAPI + SQLAlchemy 后端，OpenAI/Gemini通过官方Python SDK调用。支持提示词生图、最多8张参考图、素材与姿势图库、个人素材、创作配方和七日生成记录。普通用户默认每天50张，管理员可配置个人和全站额度。

产品页面统一使用“依墨”品牌；工程继续使用 `swiss-knife` 命名，后端目录为 `swiss-knife-backend`，前端目录为 `swiss-knife-frontend`。

前端采用白色界面、墨黑主操作和湖绿色选中状态。登录与注册为 `/login`、`/register` 独立完整页面；管理员访问 `/admin` 时会先检查会话，未获得管理员权限则进入 `/admin/login`。认证页使用固定的雪山湖泊与红色列车图片，窄屏优先显示表单。入口与联调细节见[前端说明](swiss-knife-frontend/start.md#页面入口与界面说明)。

## 2026-11-22 版本更新

- 默认头像重设计为「小墨团」，采用墨黑主体、暖白表情与浅湖绿背景，输出 512×512 WebP；前后台和个人中心共用该默认图片。
- 简化画面联想标题，移除手动暂停按钮，保留输入时自动暂停、后台标签页暂停及系统减少动态效果适配。
- 模型目录增加首次加载完成状态，避免登录后在首个目录请求完成前误报“暂无可用模型”；账号切换时重置该状态。

本次未新增依赖或数据库迁移。头像生成提示词及文件说明见[品牌素材说明](swiss-knife-frontend/public/brand/README.md)。

## 2026-11-21 版本更新

- 依墨前后台统一品牌、登录页和控件样式，移除内容区重复的大标题；图片创作保留画面联想标题，每七秒切换，输入时自动暂停，并遵循减少动态效果设置。
- 首页随机推荐真实可见素材，管理员模板自动进入灵感素材；旧 `/templates` 跳转到 `/library`。参考图只作建议，封面和生成示例不会作为原案例参考图兜底。
- 画图设置中的模型改为下拉框；订阅来源采用紧凑列表。校验与接口异常统一使用顶部消息，历史失败原因可查看、复制。
- 前后台圆形头像菜单提供 `/profile` 个人中心、修改头像、修改密码与退出；修改密码后当前会话轮换，其他设备需重新登录。
- 控制台按日志级别显示颜色，可通过 `STUDIO_LOG_COLOR=auto / always / never` 配置，JSON 日志保持无色。

本次更新未新增 Python 或 npm 依赖。数据库版本 **7 → 8** 自动增加头像字段，并将已有管理员模板补入素材目录，保留版本 7 中的账号、任务、素材及收藏。更早版本的历史清理规则见[升级说明](swiss-knife-backend/start.md#素材订阅与后台配置)。更新后重启 Web、Worker 和前端。

本地开发请直接阅读对应文档：

- [后端本地启动与 PyCharm 配置](swiss-knife-backend/start.md)
- [前端本地启动与后端联调](swiss-knife-frontend/start.md)

已有本地项目升级时，按锁文件同步依赖，再重启 Web、Worker 和前端；从旧版本更新时尤其需要安装此前引入的 OpenAI/Gemini 官方 SDK。完整命令见[本地更新步骤](swiss-knife-backend/start.md#已有本地项目更新)。原有 `.env`、数据库和媒体目录应保留，个人中心修改的密码不会回写到初始化 `.env`。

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

本地直接运行 Web 或 Worker 时会自动创建缺失的 `.env`，不必先执行 `--init-env`。Docker Compose 则需要在容器启动前读取宿主机 `.env` 以填充密钥和数据库密码，因此部署时先执行上面的显式初始化。运行镜像不包含配置模板或宿主机 `.env`；完整配置由 Compose 注入环境变量，应用不会在镜像中另建一份配置。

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

Compose 内部显式设置 `DATABASE_TYPE=postgresql`，并覆盖 `.env` 中供本地开发使用的数据库连接地址；本地默认 `DATABASE_TYPE=sqlite`。启动日志会显示实际选择的数据库类型。媒体保存在 `media` 数据卷，数据库保存在 `database` 数据卷。Web 和 Worker 不直接向宿主机暴露端口。首次使用背景抠除时会下载本地推理模型，容器需要能访问模型下载地址。

排查启动问题可执行 `docker compose logs --tail=100 web worker gateway db`。配置修改后使用 `docker compose up -d --force-recreate web worker gateway` 重新创建服务。已有管理员的密码不会因修改初始化配置而自动重置。

应用日志直接写入控制台，不额外创建日志文件。时间使用 `yyyy-MM-dd HH:mm:ss.SSS`，文本中的请求编号直接显示，不再输出event。文本级别标签默认在终端和 PyCharm 中按颜色显示，`STUDIO_LOG_COLOR=auto / always / never` 控制自动、强制开启或关闭；JSON 始终无色。根目录 `.env` 设置 `STUDIO_LOG_LEVEL=DEBUG` 可查看第三方API参数和响应（提示词可见，密钥及图片编码脱敏），`STUDIO_LOG_FORMAT=json` 适合采集；修改后重启 Web/Worker。使用 `docker compose logs -f --tail=100 web worker gateway` 跟踪请求和任务：请求编号对应响应头 `X-Request-ID`，`job_id` 连接提交与 Worker 执行。详细配置见[后端日志说明](swiss-knife-backend/start.md#查看控制台日志)。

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

第三方素材通过订阅源同步：数据库保存提示词与来源元数据，页面直接加载远程案例图，参考图仅在用户明确添加时获取。仓库不再打包第三方图库。内置七个来源首次由 Worker 自动同步，也可在后台“素材与来源 → 订阅来源”立即同步；更新默认每天一次，管理员可以隐藏条目或关闭来源。虚拟环境、依赖目录、构建产物、密钥、数据库、用户上传图片和本机 IDE 状态不进入仓库。

本次素材订阅重构会在首次升级时清空旧公共素材目录、收藏关联与旧内置模板，并删除 OpenAI、Gemini 之外的渠道及模型配置；不转换旧数据。个人上传、个人配方正文、账号和生成记录独立保留。具体配置与手动验收见[后端启动说明](swiss-knife-backend/start.md#素材订阅与后台配置)。

Docker 文件的构建步骤、用户权限与代理配置均附中文注释，位于 [docker/](docker/)。前后端的本地检查命令与依赖审计说明见各自的 `start.md`。
