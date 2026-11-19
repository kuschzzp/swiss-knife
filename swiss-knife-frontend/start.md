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

已有项目更新时，先停止前端开发服务，在仓库根目录拉取代码，再进入`swiss-knife-frontend`执行`npm ci`和`npm run dev`。本版本后端还新增官方SDK依赖，需按[后端本地更新步骤](../swiss-knife-backend/start.md#已有本地项目更新)同步Python依赖并重启Web和Worker。

## 与后端联调

默认代理地址是 `http://127.0.0.1:8000`，无需额外创建配置文件。若后端运行在8001端口，在当前前端目录新建 `.env.local`：

```dotenv
BACKEND_URL=http://127.0.0.1:8001
```

重启 `npm run dev` 后生效。前端 `.env.local` 只放联调设置；后端密钥和数据库配置放在仓库根目录 `.env`，不要复制到前端代码中。

打开 `/admin`，使用根目录 `.env` 中的初始管理员账号和密码登录。在“渠道与模型”填写自己的生图服务地址、Key，拉取并启用模型；然后回到创作台生图。刚初始化的数据库没有旧服务器的账号、渠道或历史图片。

页面能打开但接口报错时，先检查后端是否启动，以及 <http://localhost:5173/healthz/> 是否返回成功。能提交任务但一直排队时，检查 Worker。模型列表为空时，检查后台渠道配置。

## 查看浏览器控制台日志

在浏览器开发者工具的 Console 中筛选 `[折光]`。失败的 API 请求会输出 `api.failed`，包含请求方法、接口路径、状态码、耗时和 `request_id`；正常请求不输出日志。`request_id` 对应 Network 中响应头的 `X-Request-ID`，可以拿它在后端控制台查找同一次请求。网络尚未连上后端时没有该编号，状态码记为 `0`。

Vue 未处理的界面异常会输出 `ui.failed`，包含异常类型、生命周期和文件行列位置。日志不会输出提示词、密码、请求/响应正文、查询参数、Cookie、组件实例或原始异常消息。页面显示的错误提示保持原有内容；排查时优先保留请求编号和事件字段。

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

第三方案例图通过远程地址加载，不再随仓库下载。提示词数据由后端订阅并分页提供；首次查看素材库前，启动 Worker 等待首次同步，或在后台“素材与来源 → 订阅来源”点击“立即同步”。网络失败时查看来源卡片的错误信息后重试。`node_modules/`、`dist/` 和 `.env.local` 是本地生成内容，不进入仓库。

渠道配置仅支持 OpenAI、Gemini：新增时在右侧抽屉填写名称、协议、API 地址和密钥，进入模型选择器拉取或手动添加，确认后再保存渠道。取消新增不创建空渠道。已配置渠道可独立进入“管理模型”，按“已配置／上游目录”筛选，选择默认模型或删除配置。

“灵感素材”与“从素材库开始创作”的搜索筛选默认收起，展开后使用；收起保留筛选条件。后台任务记录使用日期范围组件，支持快捷范围、取消与清空，按北京时间整日查询。密码和渠道API Key输入均支持眼睛按钮切换查看；服务器已保存的渠道密钥不会回显。

生成记录、渠道及模型删除前有确认弹窗，操作成功使用顶部自动消失的提示。生成失败时，工作台、生成记录、后台任务列表及详情展示具体原因并支持复制；第三方错误以普通文本显示，密钥脱敏，最多500字符。旧任务已保存的通用错误无法追溯恢复。

界面手动验收步骤见[后端启动说明](../swiss-knife-backend/start.md#手动页面验收)，复杂页面流程由用户操作确认。
