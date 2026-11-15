# 渠道与模型接入

## 新增一个可用渠道

进入管理台「渠道与模型」，点击「新增渠道」。选择服务商预设后，系统填入协议、基础地址和参考图字段；API Key 始终由管理员填写。自定义网关可以选择 OpenAI 兼容预设，并填自己的地址。

Base URL 是接口根路径，例如 `https://api.openai.com/v1`，不要填写完整的 `/images/generations`、`/models` 或 `/chat/completions` 地址。也不要把密钥放在 URL 查询参数里。系统不接受含账号密码、查询参数或片段的渠道地址。

保存后打开模型目录，勾选实际需要的图像模型，检查显示名称、尺寸、单次张数、参考图、质量和背景参数，再保存。目录中的候选标记只是辅助筛选；文本模型也可能出现在目录中。新发现的模型默认不启用，质量与背景能力默认留空，不会根据名字推断权限。

目录没有模型或模型使用私有接入点时，可以填写「手动模型 ID」添加一行，然后显式勾选并配置。相同模型 ID 再次手动添加会打开已有行，不会生成重复记录。

## 预设与协议

| 预设 | 协议 ID | 请求及参考图方式 | 目录 |
| --- | --- | --- | --- |
| OpenAI / 自定义兼容 | `openai` | JSON `/images/generations`；参考图 multipart `/images/edits` | 远程 `GET /models` |
| Google Gemini | `gemini` | `/models/{id}:generateContent`；`contents.parts.inlineData` | 远程 `GET /models`，支持分页 |
| 阿里云百炼千问 | `qwen_image` | 同步 `/images/generations`；JSON `image` data URI | 内置参考列表 |
| 火山方舟 Seedream | `seedream` | `/images/generations`；JSON `image` data URI | 内置参考列表 |
| 硅基流动 | `siliconflow` | `/images/generations`；JSON `image`、`image_size`，读取 `images` 响应 | 远程 `GET /models` |

Gemini 使用 `x-goog-api-key` 请求头，其他适配器使用 Bearer。系统不将生图渠道密钥传给结果图片的 CDN 地址。

预设默认地址是便于起步的公共入口，仍需按账号所在地域和服务商控制台调整。百炼支持业务空间专属域名，Key、地域与模型应一致；预设不包含万相异步任务接口。火山方舟可手动填写模型 ID 或账号的推理接入点。

远程目录表示成功读取了上游目录，不证明账号可以执行每项生图能力。内置列表只是文档参考，不会验证 API Key，也不应该被视为“拉取成功并鉴权通过”。界面和 API 的 `source`、`notice` 会说明来源。

## 能力配置与限制

协议上限来自 `app/providers/capabilities.py`，它只是适配器能表达的范围。每个模型的真实能力由管理员按厂商文档和账号验证结果配置，不能直接照抄协议最大值。

| 协议 | 单次张数上限 | 显式质量 / 背景 |
| --- | --- | --- |
| OpenAI 兼容 | 10；具体模型可能更低 | `low/medium/high` 与 `opaque/transparent`，需模型实际支持 |
| Gemini | 1 | 仅默认；不发送 OpenAI 专属参数 |
| 千问同步 | 6 | 仅默认 |
| Seedream | 10 | 仅默认；多图使用组图参数 |
| 硅基流动 | 1 | 仅默认 |

系统不会把一次多图任务偷偷拆成多个付费请求。Seedream 组图的 `max_images` 是输出上限，实际图片可能更少；配额按最终保存成功的张数结算。硅基流动接口已移除 `batch_size`，本适配器限制单次一张，并保留厂商默认水印行为。

尺寸列表使用 `auto` 或 `宽x高`，如 `1024x1024`、`1536x1024`。画图设置根据这些尺寸推导比例和可选分辨率。Gemini 原生接口接受比例与分辨率档位，系统将配置的尺寸映射为约分后的比例及 1K/2K/4K 档位，**不保证输出精确等于所填像素**；`auto` 不指定 `imageConfig`。不符合支持比例的配置会被拒绝。具体模型是否支持对应档位仍需核对。

默认质量和默认背景不等于低质量或白底：它们表示交由服务决定，不发送对应 OpenAI 参数。OpenAI 透明背景会同时指定 PNG 输出；其他协议没有自动模拟透明背景，也不会在提示词里偷偷加入替代指令。

参考图当前只上传一张静态 PNG、JPEG 或 WebP，前台与后端入口限制 10 MB、2000 万像素。厂商还可能有更小的尺寸、比例或像素限制；超出时应在上传前处理。OpenAI 兼容网关可选择 `image` 或 `image[]` 表单字段，其他协议忽略该表单字段设置并使用自己的 JSON 格式。

## 多渠道路由

同一 `upstream_model` 在前台合并展示，保留各渠道的匿名能力组合 `variants`。任务必须由单个渠道完整满足尺寸、数量、参考图、质量和背景要求。不能因为 A 支持透明、B 支持高质量，就声称同一个模型可以同时使用两者。

候选渠道按优先级数字降序，同级按渠道名称自然排序，最后按记录 ID 排序。选定渠道后任务排队；Worker 执行前会再次确认账号与渠道仍可用。没有运行时自动失败转移：超时或不明确的错误可能已经产生上游费用，系统会标记“结果待确认”，避免换渠道再次计费。

## 修改与删除

编辑渠道时 API Key 留空保留原密钥。更换协议或 URL 来源（scheme、host、有效 port）必须重新输入 Key，防止原凭据被发送到另一个服务。相同来源下修改路径可以保留原 Key；管理员应自行确认新的路径属于原服务。

切换协议时，已有启用模型必须符合新协议能力上限；不兼容时先调整或停用模型，再修改渠道。修改模型、批量保存和真实执行也会分别检查协议支持范围。

停用渠道会保留模型配置。已有模型或未完成任务引用渠道时不能删除渠道；模型存在排队/运行任务时也不能删除。批量保存未勾选项会停用模型，不会删除其历史身份。只有一个全站默认模型，保存新的默认项会清除原默认标记。

## 官方参考与验证边界

接口核对日期：2026-11-15。以下是协议实现的来源，生产接入时仍应核对账号和模型的最新文档：

- [OpenAI Images](https://developers.openai.com/api/docs/guides/image-generation)
- [Gemini generateContent](https://ai.google.dev/api/generate-content) 与 [官方 REST schema](https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta)
- [千问图像同步与编辑](https://help.aliyun.com/zh/model-studio/qwen-image-generation-and-editing-api-reference)
- [火山方舟图片生成 API](https://console.volcengine.com/ark/region%3Acn-beijing/docs/image-generation-api)
- [硅基流动图片接口](https://api-docs.siliconflow.cn/docs/api/images-generations-post) 与 [接口调整公告](https://docs.siliconflow.cn/docs/release-notes/overview?release=api-service-adjustment-image-generation-api-batch_size-removal-and-default-watermark)

仓库有这些协议的 MockTransport 回归测试，验证端点、参数、认证方式和返回解析。没有配置真实凭据的厂商未做付费端到端验证；预设与测试通过不代表真实账号已开通权限。
