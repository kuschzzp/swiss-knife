# 前端本地启动

前端工程名和目录名均为 `swiss-knife-frontend`，使用 Vue 3、TypeScript 和 Vite。前端开发服务器提供页面，并把 `/api/`、`/healthz/` 请求转发给本机后端。

## 第一次安装与运行

准备 Git、Node.js **≥22.16 且 <23** 和 npm，仓库根目录 `.nvmrc` 指定 Node.js 版本。后端按 [后端 start.md](../swiss-knife-backend/start.md) 安装，并启动 Web 服务；真实生图还需启动 Worker。

```bash
# 尚未克隆时执行；已经克隆则直接进入现有仓库。
git clone https://github.com/kuschzzp/swiss-knife.git
cd swiss-knife

# 从仓库根目录进入前端目录；若已在此目录，不要重复 cd。
cd swiss-knife-frontend
npm ci
npm run dev
```

网站地址：

- 创作台：<http://localhost:5173/create>
- 管理后台：<http://localhost:5173/admin>
- 经前端代理的健康检查：<http://localhost:5173/healthz/>

`npm ci` 按 `package-lock.json` 安装，不需要自己升级依赖。`npm run dev` 会持续运行并自动更新页面；结束时按 `Ctrl+C`。默认端口被占用时，Vite 可能选择下一个可用端口，请以终端实际输出为准。

## 与后端联调

默认代理地址是 `http://127.0.0.1:8000`，无需额外创建配置文件。若后端运行在8001端口，在当前前端目录新建 `.env.local`：

```dotenv
BACKEND_URL=http://127.0.0.1:8001
```

重启 `npm run dev` 后生效。前端 `.env.local` 只放联调设置；后端密钥和数据库配置放在仓库根目录 `.env`，不要复制到前端代码中。

打开 `/admin`，使用根目录 `.env` 中的初始管理员账号和密码登录。在“渠道与模型”填写自己的生图服务地址、Key，拉取并启用模型；然后回到创作台生图。刚初始化的数据库没有旧服务器的账号、渠道或历史图片。

页面能打开但接口报错时，先检查后端是否启动，以及 <http://localhost:5173/healthz/> 是否返回成功。能提交任务但一直排队时，检查 Worker。模型列表为空时，检查后台渠道配置。

## 在 PyCharm 中运行

在 PyCharm 中打开整个仓库，在底部 Terminal 进入 `swiss-knife-frontend` 后执行 `npm ci`、`npm run dev`。也可打开本目录 `package.json`，点击 `dev` 脚本旁的运行按钮。前端使用 Node.js，不使用后端 Python 解释器。

## 检查和构建

以下命令均在 `swiss-knife-frontend` 目录执行：

```bash
npm test             # 不调用真实上游的单元测试
npm run typecheck    # TypeScript / Vue 类型检查
npm run check        # 排版检查、测试、类型检查与生产构建
npm run build        # 生成 dist/，用于发布
npm run preview      # 本机预览 dist/，默认端口4173
npm audit            # 查看开发和生产依赖的安全通告
npm audit --omit=dev # 单独检查生产依赖
```

`preview` 用于检查构建结果，服务器部署使用 Docker 中的 Nginx，步骤见 [根 README](../README.md)。

截至2026-11-18，开发工具链间接依赖 picomatch 存在[尚无修复版本的 ReDoS 通告](https://github.com/advisories/GHSA-fc5q-39xc-vjpf)，安装时可能显示6条连锁告警；应等待上游修复后更新锁文件。不要为清除告警直接运行会改变主要版本的 `npm audit fix --force`。功能测试通过不代表依赖审计已清零。

`public/library/` 中约400 MB 的案例与缩略图是实际运行资源，需要随代码保留；`node_modules/`、`dist/` 和 `.env.local` 是本地生成内容，不进入仓库。
