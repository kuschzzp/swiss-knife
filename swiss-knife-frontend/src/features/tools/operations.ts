/** 本地图片工具的静态定义；路由与页面共同读取，避免页面反向依赖路由实例。 */
export const operations = {
  'remove-background': {
    title: '背景抠图',
    action: '开始抠图',
    filename: '依墨-透明背景.png',
    description: '分离主体与背景，导出带透明通道的 PNG。',
  },
  upscale: {
    title: '图片放大',
    action: '开始放大',
    filename: '依墨-放大.png',
    description: '等比放大图像，适用于需要更高分辨率的场景。',
  },
  enhance: {
    title: '图片增强',
    action: '开始增强',
    filename: '依墨-增强.png',
    description: '优化图片的对比度、锐度和色彩。',
  },
} as const

export type Operation = keyof typeof operations
