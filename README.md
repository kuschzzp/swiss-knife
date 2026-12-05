# 依墨 · AI 图像工作室

基于 Vue 3 + TypeScript、FastAPI + SQLAlchemy 的 AI 生图站点，通过 OpenAI / Gemini 官方 Python SDK 接入生图服务。页面品牌为“依墨”，工程统一使用 `swiss-knife` 命名。

## 主要功能

- 提示词生图、最多 16 张参考图、图片编辑，支持数量、画面比例、背景、质量、PNG/WebP/JPEG 输出、压缩率、规划复杂度、内容审核、输入保真度以及遮罩/标记图高级参数。
- 灵感素材、管理员模板、个人素材与创作配方；第三方素材通过订阅更新，仓库不打包第三方图库。
- 七日生成记录，支持预览、下载、复用、重新生成及删除记录和图片。
- 账号注册、个人头像和密码管理；普通用户默认每日 50 张，后台可配置个人及全站额度，超级管理员不限额。
- 后台管理渠道、模型、模板、订阅来源、任务和配额，运营概览使用 ECharts 展示统计。渠道内的模型新增、修改和删除均在“保存渠道”后生效。

## 开始使用

| 场景                                  | 文档                                                        |
| ------------------------------------- | ----------------------------------------------------------- |
| 本地后端、PyCharm、数据库、日志和升级 | [后端启动说明](swiss-knife-backend/start.md)                |
| 本地前端、页面入口、联调和构建        | [前端启动说明](swiss-knife-frontend/start.md)               |
| Docker 部署、备份和恢复               | [部署说明](docker/README.md)                                |
| 环境变量及默认值                      | [.env.example](.env.example)                                |
| 品牌图片及生成提示词                  | [品牌素材说明](swiss-knife-frontend/public/brand/README.md) |

本地建议使用 Python **3.12**、uv、Node.js **≥22.16 且 <23** 和 npm。默认 SQLite，无需安装 PostgreSQL 或 Docker；依次启动 Web、Worker 和前端后，访问 <http://localhost:5173/create>，后台入口为 <http://localhost:5173/admin>。

首次本地运行会自动创建缺失的根目录 `.env`，初始管理员账号和密码在其中查看。新数据库需在后台添加生图渠道，填写服务地址和 API Key，再启用模型。具体操作见[配置渠道和模型](swiss-knife-frontend/start.md#配置渠道和模型)。

前台左下角的“管理后台”仅对初始化超级管理员显示，普通注册用户没有后台权限；右上角账号菜单提供个人中心和退出登录。普通用户默认每人每日 50 张，全站默认每日 1000 张，均可由管理员在站点配额中调整；按北京时间 00:00 换日，排队任务预留额度，失败释放未使用额度。

正式部署按[Docker 部署说明](docker/README.md)完成配置初始化、HTTPS 代理、渠道设置和上线检查；更新前先配套备份数据库、媒体与 `.env`。开发环境的 SQLite 数据不会自动导入 Compose 使用的 PostgreSQL。

## 工程约定

- `swiss-knife-backend/`：Web、Worker、业务模块和 Python 依赖锁文件。
- `swiss-knife-frontend/`：Vue 页面、组件、前端测试和 npm 依赖锁文件。
- `docker/`、`compose.yaml`：容器构建与部署；`tools/check.py`：本地和 CI 共用检查入口。
- 虚拟环境、依赖、构建产物、密钥、数据库、用户图片和本机 IDE 状态不进入仓库。

更新时按锁文件重新安装依赖，并重启进程；保留原 `.env`、数据库和媒体目录。从旧版本升级前先阅读[数据迁移说明](swiss-knife-backend/start.md#更新与数据迁移)。
