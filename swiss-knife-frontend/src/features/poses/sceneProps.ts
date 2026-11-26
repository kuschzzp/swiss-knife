import type { ScenePropKind, Vec3 } from './sceneTypes.ts'

type PropCategory = '家具与支撑' | '面部与配饰' | '手持道具' | '随身物品'

interface PropDefinition {
  label: string
  category: PropCategory
  keywords: readonly string[]
  bounds: readonly [Vec3, Vec3]
  surface: number
}

export const scenePropDefinitions: Record<ScenePropKind, PropDefinition> = {
  chair: {
    label: '椅子',
    category: '家具与支撑',
    keywords: ['坐姿', '靠背'],
    bounds: [
      [-0.24, 0, -0.19],
      [0.24, 0.9, 0.28],
    ],
    surface: 0.4525,
  },
  table: {
    label: '桌子',
    category: '家具与支撑',
    keywords: ['桌面', '扶桌'],
    bounds: [
      [-0.57, 0, -0.34],
      [0.57, 0.75, 0.34],
    ],
    surface: 0.735,
  },
  step: {
    label: '台阶',
    category: '家具与支撑',
    keywords: ['楼梯', '垫脚', '坐姿'],
    bounds: [
      [-0.35, 0, -0.3],
      [0.35, 0.18, 0.3],
    ],
    surface: 0.17,
  },
  bench: {
    label: '长凳',
    category: '家具与支撑',
    keywords: ['长椅', '双人', '坐姿'],
    bounds: [
      [-0.55, 0, -0.23],
      [0.55, 0.43, 0.23],
    ],
    surface: 0.43,
  },
  stool: {
    label: '圆凳',
    category: '家具与支撑',
    keywords: ['凳子', '坐姿'],
    bounds: [
      [-0.23, 0, -0.23],
      [0.23, 0.46, 0.23],
    ],
    surface: 0.46,
  },
  eyes: {
    label: '眼睛',
    category: '面部与配饰',
    keywords: ['双眼', '眼球', '五官'],
    bounds: [
      [-0.09, -0.034, -0.021],
      [0.09, 0.034, 0.023],
    ],
    surface: 0,
  },
  glasses: {
    label: '眼镜',
    category: '面部与配饰',
    keywords: ['圆框', '镜片', '镜架'],
    bounds: [
      [-0.09, -0.036, -0.11],
      [0.09, 0.036, 0.027],
    ],
    surface: 0,
  },
  sunglasses: {
    label: '墨镜',
    category: '面部与配饰',
    keywords: ['太阳镜', '眼镜', '镜片'],
    bounds: [
      [-0.1, -0.04, -0.11],
      [0.1, 0.04, 0.027],
    ],
    surface: 0,
  },
  umbrella: {
    label: '雨伞',
    category: '手持道具',
    keywords: ['伞', '雨天', '遮阳'],
    bounds: [
      [-0.45, -0.1, -0.45],
      [0.45, 0.9, 0.45],
    ],
    surface: 0,
  },
  fan: {
    label: '折扇',
    category: '手持道具',
    keywords: ['扇子', '扇面', '扇柄'],
    bounds: [
      [-0.29, -0.035, -0.06],
      [0.29, 0.32, 0.06],
    ],
    surface: 0,
  },
  flower: {
    label: '鲜花',
    category: '手持道具',
    keywords: ['花束', '花朵', '拍照'],
    bounds: [
      [-0.16, -0.08, -0.16],
      [0.16, 0.52, 0.16],
    ],
    surface: 0,
  },
  book: {
    label: '书本',
    category: '随身物品',
    keywords: ['书', '读书', '封面'],
    bounds: [
      [-0.14, -0.13, -0.05],
      [0.14, 0.18, 0.05],
    ],
    surface: 0,
  },
  phone: {
    label: '手机',
    category: '随身物品',
    keywords: ['自拍', '电话', '屏幕'],
    bounds: [
      [-0.05, -0.08, -0.03],
      [0.05, 0.1, 0.03],
    ],
    surface: 0,
  },
  camera: {
    label: '相机',
    category: '随身物品',
    keywords: ['摄影', '拍照', '镜头'],
    bounds: [
      [-0.12, -0.075, -0.06],
      [0.12, 0.085, 0.15],
    ],
    surface: 0,
  },
  bag: {
    label: '手提包',
    category: '随身物品',
    keywords: ['包', '包包', '挎包'],
    bounds: [
      [-0.17, -0.34, -0.09],
      [0.17, 0.045, 0.09],
    ],
    surface: 0,
  },
}

export const scenePropKinds = Object.keys(scenePropDefinitions) as ScenePropKind[]
export const scenePropCatalog = scenePropKinds.map((kind) => ({
  kind,
  ...scenePropDefinitions[kind],
}))
