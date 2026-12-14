# 后端镜像：Web 与 Worker 共用同一份代码和运行环境，由 Compose 分别指定启动命令。
# 构建上下文必须是仓库根目录，例如：
# docker build -f docker/backend.Dockerfile -t swiss-knife-backend:local .
FROM python:3.12-slim

# 只从固定版本的官方 uv 镜像复制安装工具，不额外安装宿主机 Python 或 uv。
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /usr/local/bin/uv

# 不写 .pyc；立即输出日志，便于 docker compose logs 排查。
# 使用基础镜像自带 Python，禁止 uv 再下载解释器；限制本地抠图计算线程。
# 模型缓存挂载到仓库根目录 .models，与保存用户图片的 /app/media 分开。
# 将虚拟环境放到 PATH 最前面，后面的 python、uvicorn 均使用锁定的依赖。
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    OMP_NUM_THREADS=1 \
    U2NET_HOME=/app/.models \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# 先复制依赖声明与锁文件，源码变化时可以复用依赖安装层。
# --locked 拒绝锁文件过期；--no-dev 不安装测试/排版工具；--no-cache 不保留安装缓存。
COPY swiss-knife-backend/pyproject.toml swiss-knife-backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache \
    && useradd --system --create-home --uid 10001 studio \
    && mkdir -p /app/media /app/.models \
    && chown studio:studio /app/media /app/.models

# app/ 内包含业务代码及素材订阅源配置；第三方素材在运行时同步到数据库。
# .env、虚拟环境、用户数据库与媒体已由根目录 .dockerignore 排除出构建上下文。
COPY swiss-knife-backend/app/ app/

# 本地与容器共用后端根目录的两个入口，避免维护两套启动流程。
# 镜像不复制 .env.example；Compose 已注入完整配置时，入口不会尝试在镜像中创建 .env。
COPY swiss-knife-backend/main.py swiss-knife-backend/run_worker.py ./

# 某些本地推理库会写用户缓存，固定到非 root 用户可写的主目录。
# 模型首次使用需联网下载；Compose 将 /app/.models 绑定到仓库目录以持久化缓存。
ENV HOME=/home/studio NUMBA_CACHE_DIR=/home/studio/.cache/numba

# 应用使用固定 UID 的普通用户运行；Compose 把 /app/media 挂载为持久化媒体数据卷。
# EXPOSE 只声明镜像内端口，不会自动向公网开放；宿主机仅发布 Nginx 的端口。
USER studio
EXPOSE 8000
