# 前端使用多阶段构建：第一阶段安装 Node.js 工具并生成静态文件，
# 第二阶段仅保留 Nginx 和产物，最终镜像不包含 node_modules 或前端源码。
# 从仓库根目录构建：docker build -f docker/frontend.Dockerfile .
FROM node:22-alpine AS build
WORKDIR /app

# 先安装锁定依赖，以便仅修改页面时复用 Docker 的依赖缓存层。
# npm ci 严格使用 package-lock.json；构建需要 TypeScript/Vite 等开发依赖。
COPY swiss-knife-frontend/package.json swiss-knife-frontend/package-lock.json ./
RUN npm ci

# public/library/ 中的图片是站点实际运行资源，会随 Vite 复制到 dist/。
# 本地 node_modules、dist 和密钥配置由 .dockerignore 排除，不会覆盖容器内依赖。
COPY swiss-knife-frontend/ .
RUN npm run build

# 运行阶段：Nginx 提供页面和静态图片，并把 API 请求代理给 Compose 的 web 服务。
# 这是 Nginx 官方镜像的默认进程模型；非 root 的 studio 用户仅用于后端镜像。
FROM nginx:alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/

# 确保 Nginx 工作进程能够读取所有静态文件，并遍历目录。
RUN chmod -R a+rX /usr/share/nginx/html
