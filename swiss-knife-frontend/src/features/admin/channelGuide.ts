/** 渠道配置说明：区分本地能力声明与上游请求参数，取值和边界以当前适配器为准。 */
export interface ChannelGuideItem {
  name: string
  configKey?: string
  requestKey?: string
  description: string
  details?: string[]
}

export interface ChannelGuideSection {
  title: string
  items: ChannelGuideItem[]
}

export const CHANNEL_GUIDE: ChannelGuideSection[] = [
  {
    title: '连接设置',
    items: [
      {
        name: '渠道名称',
        configKey: 'name',
        description:
          '仅用于后台识别和模型路由展示，不会发送给上游。必填，最多 100 字；建议写明供应商或用途，避免与其他渠道混淆。',
      },
      {
        name: '接口协议',
        configKey: 'protocol',
        description:
          'openai 使用 OpenAI Images 协议，适用于官方接口和兼容网关；gemini 使用 Gemini 原生 generateContent 协议。不能只根据供应商名称选择，要确认其实际接口格式。',
        details: [
          '切换协议会清空本次填写的 API Key；官方默认地址随协议切换，自定义网关地址会保留，需要自行核对。',
          '当前系统中 OpenAI 单次最多生成 10 张、最多 16 张参考图；Gemini 单次生成 1 张、最多 8 张参考图。模型实际能力可能低于这些协议上限。',
        ],
      },
      {
        name: 'API 地址',
        configKey: 'base_url',
        description:
          '填写服务根地址，不要填写某一次生成请求的完整路径。OpenAI 常见地址为 https://api.openai.com/v1；兼容网关按其文档填写。Gemini 请使用界面提供的默认地址或网关指定的原生协议地址。',
        details: [
          'OpenAI 文生图由 SDK 调用 images.generate，带参考图时调用 images.edit，无需在地址末尾追加 /images/generations 或 /images/edits。',
          '修改协议、域名或端口后，原密钥不会自动沿用，必须重新填写；同一来源下仅修改路径时可以保留原密钥。',
        ],
      },
      {
        name: 'API Key',
        configKey: 'api_key',
        description:
          '用于上游认证的密钥，由对应协议 SDK 发送。保存后在服务端加密存储，管理接口不会返回完整密钥；输入框的显示按钮只能查看本次输入的内容。',
        details: [
          '新建渠道必须填写。编辑时，若协议和地址来源未变，留空表示保留已保存的密钥；输入新值则替换旧密钥。',
          '密钥最多 4096 个字符，应粘贴密钥本身，不附加 Bearer 前缀或其他请求头内容。',
        ],
      },
      {
        name: '路由优先级',
        configKey: 'priority',
        description:
          '同一上游模型存在多个可用渠道时，数值越大越优先，默认 0。例如 10 会排在 0 前面；相同时按渠道名称自然顺序和编号稳定排序。此字段不发送给上游。',
        details: [
          '系统先排除不支持当前参数组合的渠道，再比较优先级；高优先级不会绕过参考图或高级参数的能力校验。',
        ],
      },
      {
        name: '启用渠道',
        configKey: 'enabled',
        description:
          'true 表示启用，false 表示停用，默认启用。关闭后该渠道不参与新任务路由；维护密钥或暂停服务时可以临时关闭，已有历史任务和图片会保留。',
      },
    ],
  },
  {
    title: '模型列表',
    items: [
      {
        name: '搜索名称或模型 ID',
        description:
          '在「选择模型」步骤中按显示名称或上游模型 ID 过滤目录。仅用于本地查找，不发送为生图参数，也不会修改已选模型的配置。',
      },
      {
        name: '拉取模型 / 重新拉取',
        description:
          '使用当前协议、地址和密钥读取上游模型目录，不会保存渠道，也不会自动启用模型。目录中列出的模型不一定支持生图或参考图，仍需核对文档和实际请求。',
      },
      {
        name: '未选模型 / 已选择 / 确定选择',
        description:
          '在「选择模型」中，将左侧未选模型加入右侧已选择列表；点击「确定选择」后进入配置步骤。「全选当前结果」只加入当前搜索结果，「取消选择」放弃本轮选择变更。',
        details: [
          '目录中已移除的模型不代表本地配置已删除。请确认上游是否仍接受该 ID，再决定停用或删除。',
        ],
      },
      {
        name: '启用模型',
        configKey: 'enabled',
        description:
          '模型自身的启用开关，与渠道的 enabled 独立。渠道和模型均启用时才参与新任务路由；关闭模型会保留其配置，重新开启即可恢复。',
      },
      {
        name: '默认模型',
        configKey: 'is_default',
        description:
          'true 表示全站默认模型，默认 false。全站只能有一个默认模型，且必须启用；默认模型会排在前台模型目录前面，但不会改变同一模型下多渠道的优先级。',
      },
      {
        name: '配置',
        description:
          '打开该模型的参数弹窗。弹窗中的修改先写入草稿，点击「应用配置」后才回到模型列表，仍需点击「保存渠道」才真正提交到服务端。',
      },
      {
        name: '删除模型配置 / 移除模型草稿',
        description:
          '已保存的模型配置在确认后立即删除，不必再点击「保存渠道」；未保存的模型只从本次草稿中移除。历史任务和图片会保留，有待处理任务时需等待任务结束后再删除。',
      },
      {
        name: '手动添加模型 / 上游模型 ID',
        configKey: 'upstream_model',
        requestKey: 'model',
        description:
          '填写上游实际接受的模型 ID，例如 gpt-image-2。该值用于请求中的 model，与显示名称不同；必填，最多 150 字，同一渠道内不能重复。目录没有列出模型时也可以手动添加。',
        details: [
          '手动添加不验证模型是否存在，也不会开通上游权限。请按网关文档配置能力，再通过实际生成验证。',
        ],
      },
    ],
  },
  {
    title: '模型高级配置',
    items: [
      {
        name: '显示名称',
        configKey: 'name',
        description:
          '前台模型目录展示的名称，不作为上游 model 参数发送。必填，最多 100 字；可以使用容易识别的中文名称，上游请求仍使用 upstream_model。',
      },
      {
        name: '单次最多张数',
        configKey: 'max_images',
        requestKey: 'n',
        description:
          '记录该模型在目录中的生成张数能力，默认 1。配置范围为 OpenAI 1–10、Gemini 固定 1；OpenAI 请求的实际张数通过 n 发送。',
        details: [
          '当前生成张数属于公共画图设置，提交时按协议上限校验，不按旧目录的 max_images 缩减用户选择；此字段不能替代上游自身的数量限制。',
        ],
      },
      {
        name: '参考图上限',
        configKey: 'max_references',
        description:
          '限制此模型可接受的参考图数量。默认 0，表示使用协议上限，不表示禁止参考图：OpenAI 最多 16 张，Gemini 最多 8 张。实际可用数量取配置值与协议上限的较小值。',
        details: [
          '必须同时开启 supports_reference；关闭参考图开关后不接受参考图，max_references 也不再生效。这个数字不作为独立字段发送给上游。',
        ],
      },
      {
        name: '可用尺寸',
        configKey: 'sizes',
        requestKey: 'size',
        description:
          '配置 1–20 个不重复的尺寸，格式为 auto 或宽x高，例如 1024x1024。auto 表示由上游决定画幅；OpenAI 请求使用 size，尺寸列表本身不会整体发送。',
        details: [
          'GPT Image 1 系列仅允许 auto、1024x1024、1536x1024、1024x1536。GPT Image 2 系列可使用符合服务端规则的其他尺寸；未知网关模型可通过此列表声明额外尺寸白名单。',
          '前台会合并公共画幅和已配置尺寸，列表不是所有模型通用的尺寸白名单；真正可用性仍在提交时按模型代际、能力声明和协议规则校验。',
          'Gemini 会转换为 imageConfig.aspectRatio 和 imageConfig.imageSize（1K / 2K / 4K），不保证精确输出所填像素；最长边须不超过 4096，比例须受协议支持。auto 不发送 imageConfig。',
          'Gemini 按最长边选择分辨率档位：不超过 1024 为 1K，不超过 2048 为 2K，其余为 4K。例如 1536x1024 转换为 3:2 和 2K，并非要求精确输出 1536x1024。',
        ],
      },
      {
        name: '添加画幅 / 添加尺寸',
        description:
          '从常用画幅中选择并点击「添加画幅」，或填写宽高后点击「添加尺寸」，逐项加入 sizes。点击尺寸标签的移除按钮可删除该项；添加操作不代表上游已支持该尺寸。',
        details: [
          '每个模型最多 20 个尺寸，不能重复，也不能全部删除。界面宽高输入范围为 1–99999，但保存和生成时还要满足对应协议更严格的尺寸规则。',
        ],
      },
      {
        name: '支持参考图',
        configKey: 'supports_reference',
        requestKey: 'image / image[]',
        description:
          '开启后允许带参考图生成，默认关闭。OpenAI 有参考图时改用 images.edit，由 SDK 根据单图或多图构造 image / image[]；无参考图时使用 images.generate。',
        details: [
          'Gemini 将图片作为 contents.parts.inlineData 发送。开关只声明系统权限，不会让原本只支持文本的上游模型获得图片输入能力。',
        ],
      },
      {
        name: '可选质量',
        configKey: 'quality_options',
        requestKey: 'quality',
        description:
          '后台记录的画质能力选项：low（低）、medium（中）、high（高）、xhigh（超高）、max（最高）。画质主要影响输出细节，耗时和用量取决于上游模型。',
        details: [
          '前台 quality 属于公共设置，不按旧目录 quality_options 限制。auto 表示不显式发送 quality，由上游决定；选择其他值时原样发送。',
          '当前 Gemini 适配器不支持显式 quality；xhigh、max 也不是所有 OpenAI 兼容模型都接受，请按实际模型文档选择。',
        ],
      },
      {
        name: '可选背景',
        configKey: 'background_options',
        requestKey: 'background',
        description:
          'opaque 表示不透明背景，transparent 表示透明背景；前台 auto 表示不显式发送 background，由上游决定。背景属于公共设置，不按旧目录 background_options 限制。',
        details: [
          '透明背景只能搭配 png 或 webp，不能搭配 jpeg；仅选择支持透明度的格式不等于要求透明背景，还需选择 transparent。当前 Gemini 适配器不支持显式 background。',
        ],
      },
      {
        name: '可用输出格式',
        configKey: 'output_formats',
        requestKey: 'output_format',
        description:
          '声明模型允许的输出格式：png（无损，支持透明）、webp（支持压缩和透明）、jpeg（有损，不支持透明）。默认仅 png；前台实际选择通过 output_format 发送。',
        details: [
          '格式受模型能力声明限制，至少保留一项；当前 Gemini 仅支持系统默认的 png 输出选项，适配器不发送 OpenAI 的 output_format 参数。',
        ],
      },
      {
        name: '支持输出压缩率',
        configKey: 'supports_output_compression',
        requestKey: 'output_compression',
        description:
          '这是能力开关，默认关闭；开启后用户才能设置 output_compression，取值为 0–100 的整数，仅适用于 webp 和 jpeg。PNG 不能携带该参数。',
        details: [
          '数值表示压缩输出的质量档位，数值越高通常保留更多细节、文件更大；100 不代表把体积压缩到原来的 100%。用户留空时不发送参数，由上游采用默认值，0 是有效值。',
        ],
      },
      {
        name: '规划复杂度',
        configKey: 'complexity_options',
        requestKey: 'complexity',
        description:
          '声明可选的生成规划档位：low（低）、medium（中）、high（高），对应上游 complexity。用于调节模型生成前的规划投入，与控制输出画质的 quality 是两个参数。',
        details: [
          '默认没有可选档位；用户使用默认值时不发送 complexity。更高档位可能增加耗时或用量，具体效果取决于模型；未知网关只有确认支持后才勾选。',
        ],
      },
      {
        name: '内容审核级别',
        configKey: 'moderation_options',
        requestKey: 'moderation',
        description:
          'auto 使用上游默认审核策略，当前适配器会省略 moderation；low 请求较低审核强度，但不等于关闭审核，也不保证任何内容都能生成。',
        details: [
          '后台勾选 low 后用户才能显式选择该值；未配置可选项时仍可使用默认 auto。此配置不改变站点自身的权限或额度规则。',
        ],
      },
      {
        name: '输入保真度',
        configKey: 'supports_input_fidelity',
        requestKey: 'input_fidelity',
        description:
          '控制参考图细节的保留程度，high 更重视还原输入细节，low 使用较低保真度；适用于希望保留人物面貌、标志或产品外观的参考图任务。默认关闭，用户选择默认值时不发送 input_fidelity。',
        details: [
          '需要先有参考图。gpt-image-2 系列不接受该参数；gpt-image-1-mini 只支持 low；gpt-image-1.5 可使用 high / low。未知网关按其文档配置，开启开关也不能绕过已知模型的限制。',
        ],
      },
      {
        name: '遮罩图',
        configKey: 'supports_mask',
        requestKey: 'mask',
        description:
          '用于局部编辑第一张参考图。OpenAI 遮罩用透明区域指示需要重新生成的位置，保留区域应为不透明；仅上传黑白图片不等于提供了透明遮罩。默认关闭。',
        details: [
          '必须先有参考图；遮罩须为 PNG、不超过 4 MB，并与第一张参考图同尺寸，不能和标记图同时使用。实际编辑边界和保留程度仍取决于上游模型。',
        ],
      },
      {
        name: '标记图',
        configKey: 'supports_markup',
        requestKey: 'markup',
        description:
          '为第一张参考图附加图形标注，用于配合提示词表达修改位置或意图；它不是普通的第二张参考图，也不是 mask 的同义字段。默认关闭，仅在上游明确支持 markup 时开启。',
        details: [
          '必须先有参考图；标记图须为带透明通道的 PNG、不超过 20 MB，并与第一张参考图同尺寸，不能和遮罩图同时使用。具体标注方式以该模型文档为准。',
        ],
      },
      {
        name: '允许任意合法尺寸',
        configKey: 'supports_custom_size',
        requestKey: 'size',
        description:
          '对未知 OpenAI 兼容模型，开启后允许使用 sizes 白名单以外的合法尺寸，默认关闭。该开关不会作为 supports_custom_size 发送给上游，实际请求仍使用 size。',
        details: [
          '服务端要求宽高都是 16 的倍数、比例在 1:3 到 3:1 之间、最长边不超过 3840，且总像素不超过 3840x2160。超过 2560x1440 总像素的尺寸会记录实验性警告，需确认上游是否支持。',
          'GPT Image 1 系列不能开启；服务端对已识别的 GPT Image 2 系列本身允许合法任意尺寸。未知网关只有确认支持后才开启；当前 Gemini 不开放此能力。',
        ],
      },
      {
        name: '应用配置',
        description:
          '把当前弹窗内容写入该模型的本地草稿，不会立即请求服务端；取消或关闭弹窗会放弃本次修改。',
      },
      {
        name: '保存渠道',
        description:
          '提交连接设置和全部模型草稿。保存成功后配置才会对新任务生效；失败时按提示修正字段后重试。',
      },
    ],
  },
  {
    title: '使用提示',
    items: [
      {
        name: '能力声明与实际请求',
        description:
          'supports_* 和 *_options 是本系统的能力配置，不会原样发送给上游。用户选择高级参数后，系统先验证候选渠道能否接受完整组合，再生成上游请求；不兼容的组合会被拒绝。',
        details: [
          '质量、背景和生成数量属于公共设置；输出格式、压缩率、规划、审核、保真度及附加图片按各自的能力规则校验。不要把所有参数都理解为“未勾选就自动忽略”。',
        ],
      },
      {
        name: '参考图边界',
        description:
          '单张参考图不超过 50 MB，单次最多 16 张，合计不超过 100 MB，仅支持 PNG、JPEG 和 WebP。遮罩图与标记图都不计入参考图张数。',
        details: [
          '以上是系统总体上限，Gemini 最多 8 张，单模型也可以配置更低上限。遮罩和标记图另受各自文件限制；更换参考图时需重新确认对应的遮罩或标记图。',
        ],
      },
      {
        name: '未知网关模型',
        description:
          '第三方网关的模型名称可能与官方模型相同，但能力并不保证一致。请以网关文档和实际响应为准，只在确认后开启对应能力。',
        details: [
          '拉取目录、手动添加和勾选能力都不会验证或开通上游权限；网关对新字段的支持也可能晚于官方接口。',
        ],
      },
      {
        name: '安全标识',
        requestKey: 'safety_identifier',
        description:
          '服务端使用 HMAC 为用户生成安全标识，并在 OpenAI 请求中发送，便于上游识别同一用户。无需管理员或普通用户填写，也不会直接发送原始用户编号。',
      },
      {
        name: '用量信息',
        requestKey: 'usage / usageMetadata',
        description:
          '这是上游响应信息，不是可配置的生成参数。系统会保存并展示上游返回的 token 用量；OpenAI 读取 usage，Gemini 读取 usageMetadata，缺失时不报错。',
        details: ['用量依赖上游返回内容，不能据此保证完整账单核对，当前也不计算费用。'],
      },
    ],
  },
]
