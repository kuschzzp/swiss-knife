import { Object3D, Vector3 } from 'three'
import { createPoseState, posePresets } from './poses.ts'
import { createFigure, createScene, handPreset, toScene } from './sceneDocument.ts'
import {
  applyScenePropTransform,
  createKinematicFigure,
  getScenePoint,
  getScenePropContact,
  getScenePropSurface,
  solveSceneContacts,
} from './sceneKinematics.ts'
import { scenePropDefinitions } from './sceneProps.ts'
import type { SceneCamera, SceneFigure, ScenePoseDocument, Side, Vec3 } from './sceneTypes.ts'
import { exportSizes } from './types.ts'
import type { Rotation } from './types.ts'

export const sceneCatalogViews = [
  { id: 'front', label: '正面', offset: [0, 0.06, 1] },
  { id: 'oblique', label: '斜侧', offset: [0.62, 0.2, 1] },
  { id: 'side', label: '侧面', offset: [1, 0.06, 0] },
  { id: 'top', label: '俯视', offset: [0, 1, 0.65] },
  { id: 'low', label: '仰视', offset: [0, -0.2, 1] },
] as const

export type SceneCatalogView = (typeof sceneCatalogViews)[number]['id']
export type CatalogKind = 'single' | 'group'
export type CatalogFraming = 'full' | 'upper'

export interface SceneCatalogEntry {
  id: string
  name: string
  category: string
  description: string
  tags: string[]
  kind: CatalogKind
  framing: CatalogFraming
  state: ScenePoseDocument
}

type HandPreset = Parameters<typeof handPreset>[0]
type JointAngles = Partial<Record<keyof SceneFigure['rotations'], Partial<Rotation>>>

type FigureSetup = {
  position?: Vec3
  facing?: number
  pitch?: number
  roll?: number
  joints?: JointAngles
  hands?: Partial<Record<Side, HandPreset>>
}

function figure(name: string, id: string, setup: FigureSetup): SceneFigure {
  const value = createFigure(id, name)
  if (setup.position) value.position = setup.position
  value.rotation = { x: setup.pitch ?? 0, y: setup.facing ?? 0, z: setup.roll ?? 0 }
  for (const [joint, angles] of Object.entries(setup.joints ?? {}) as [
    keyof JointAngles,
    Partial<Rotation>,
  ][]) {
    Object.assign(value.rotations[joint], angles)
  }
  if (setup.hands?.left) value.hands.left = handPreset(setup.hands.left, 'left')
  if (setup.hands?.right) value.hands.right = handPreset(setup.hands.right, 'right')
  return value
}

function fullBodyBounds(state: ScenePoseDocument) {
  const actor = createKinematicFigure()
  const samples: { position: Vector3; padding: number }[] = []
  for (const figure of state.figures) {
    if (!figure.visible) continue
    actor.update(figure)
    for (const [joint, group] of Object.entries(actor.groups)) {
      const padding = joint === 'head' || joint.endsWith('Wrist') ? 0.16 : 0.08
      samples.push({
        position: group.getWorldPosition(new Vector3()),
        padding: padding * figure.scale,
      })
    }
  }
  const object = new Object3D()
  for (const prop of state.props) {
    applyScenePropTransform(object, prop)
    const [min, max] = scenePropDefinitions[prop.kind].bounds
    for (const x of [min[0], max[0]]) {
      for (const y of [min[1], max[1]]) {
        for (const z of [min[2], max[2]]) {
          samples.push({ position: object.localToWorld(new Vector3(x, y, z)), padding: 0 })
        }
      }
    }
  }
  return samples
}

function cameraAround(
  target: Vec3,
  distance: number,
  offset: readonly [number, number, number],
  ratio: ScenePoseDocument['ratio'],
  bounds: ReturnType<typeof fullBodyBounds>,
): SceneCamera {
  const facing = new Vector3(...offset).normalize()
  if (bounds.length) {
    const center = new Vector3(...target)
    const right = new Vector3(0, 1, 0).cross(facing).normalize()
    const up = new Vector3().crossVectors(facing, right)
    // Match the viewport's 35° lens and reserve margin for the model and limbs.
    const height = Math.tan((35 * Math.PI) / 360) * 0.92
    const [w, h] = exportSizes[ratio]
    const width = (height * w) / h
    for (const sample of bounds) {
      const delta = sample.position.clone().sub(center)
      const horizontal = (Math.abs(delta.dot(right)) + sample.padding) / width
      const vertical = (Math.abs(delta.dot(up)) + sample.padding) / height
      distance = Math.max(
        distance,
        delta.dot(facing) + sample.padding + Math.max(horizontal, vertical),
      )
    }
  }
  return {
    target: [...target],
    position: [
      target[0] + facing.x * distance,
      target[1] + facing.y * distance,
      target[2] + facing.z * distance,
    ],
    zoom: 1,
  }
}

/** A card and its exported reference use exactly the same saved camera. */
export function sceneForCatalogEntry(
  entry: SceneCatalogEntry,
  view: SceneCatalogView,
): ScenePoseDocument {
  const selected = entry.state.views.find((item) => item.id === view)
  return selected ? { ...entry.state, camera: selected.camera, ratio: selected.ratio } : entry.state
}

function withViews(
  entry: Omit<SceneCatalogEntry, 'state'>,
  state: ScenePoseDocument,
  target: Vec3,
  distance: number,
  defaultView: SceneCatalogView = 'front',
): SceneCatalogEntry {
  state.grid = false
  const bounds = entry.framing === 'full' ? fullBodyBounds(state) : []
  state.views = sceneCatalogViews.map(({ id, label, offset }) => ({
    id,
    name: label,
    camera: cameraAround(target, distance, offset, state.ratio, bounds),
    ratio: state.ratio,
  }))
  state.camera = state.views.find((view) => view.id === defaultView)!.camera
  return { ...entry, state }
}

const originalEntries = posePresets.map((preset) => {
  const state = toScene(createPoseState(preset.id))
  const lowered = ['kneeling', 'crouching'].includes(preset.id)
  const seated = preset.id.startsWith('seat') || preset.id === 'sitting'
  const target: Vec3 = [
    0,
    lowered ? 0.68 : seated ? 0.78 : preset.id === 'jumping' ? 1.28 : 0.95,
    0,
  ]
  return withViews(
    {
      id: preset.id,
      name: preset.name,
      category:
        preset.category === '坐跪'
          ? seated
            ? '坐姿'
            : preset.id === 'kneeling'
              ? '跪姿'
              : '蹲姿'
          : preset.category,
      description: preset.description,
      tags: [preset.category, '全身', '单人'],
      kind: 'single',
      framing: 'full',
    },
    state,
    target,
    lowered ? 3.15 : 3.65,
    'oblique',
  )
})

type SinglePreset = {
  id: string
  name: string
  category: string
  description: string
  tags?: string[]
  pose: FigureSetup
  frame?: 'upper' | { target: Vec3; distance: number }
  prop?: ScenePoseDocument['props'][number]['kind']
  support?: 'leftFoot' | 'rightFoot' | 'leftForefoot' | 'rightForefoot'
  surfacePoints?: {
    joint: 'leftPalm' | 'rightPalm' | 'seat'
    location: [x: number, z: number]
    palmRoll?: number
  }[]
}

const additionalSingles: SinglePreset[] = [
  {
    id: 'portrait-peace',
    name: '侧身剪刀手',
    category: '人像',
    description: '肩部侧转，一手在脸侧比剪刀手。',
    tags: ['拍照', '合照', 'V 手势', '比耶'],
    frame: 'upper',
    pose: {
      facing: -20,
      joints: {
        head: { y: 22, z: -9 },
        leftShoulder: { z: 66, x: -11 },
        leftElbow: { x: -124 },
        leftWrist: { x: 33, z: -13 },
      },
      hands: { left: 'peace' },
    },
  },
  {
    id: 'portrait-cheek',
    name: '手背托腮',
    category: '人像',
    description: '头轻靠指背，肩线朝镜头倾斜。',
    tags: ['托脸', '半身', '手接触'],
    frame: 'upper',
    pose: {
      facing: 15,
      joints: {
        chest: { z: 7 },
        head: { z: 15, y: -12 },
        rightShoulder: { x: -24, z: -33 },
        rightElbow: { x: -134 },
        rightWrist: { x: 39, y: -60 },
      },
      hands: { right: 'relaxed' },
    },
  },
  {
    id: 'portrait-hair',
    name: '单手撩发',
    category: '人像',
    description: '一手抬到耳后，另一手贴腰，头转向镜头。',
    tags: ['拍照', '扶头', '手接触'],
    frame: 'upper',
    pose: {
      facing: -20,
      joints: {
        head: { y: 25, z: -8 },
        leftShoulder: { x: -28, z: 92 },
        leftElbow: { x: -92, y: 22 },
        leftWrist: { x: 38, y: -45 },
        rightShoulder: { z: -22 },
        rightElbow: { x: -70 },
        rightWrist: { y: 50 },
      },
      hands: { left: 'open', right: 'relaxed' },
    },
  },
  {
    id: 'portrait-frame',
    name: '双手框取景',
    category: '人像',
    description: '双手抬至眼前，用指尖框出取景范围。',
    tags: ['拍照', '手势', '半身'],
    frame: 'upper',
    pose: {
      joints: {
        leftShoulder: { x: -75, z: 24 },
        rightShoulder: { x: -75, z: -24 },
        leftElbow: { x: -35 },
        rightElbow: { x: -35 },
        leftWrist: { z: -40, y: -20 },
        rightWrist: { z: 40, y: 20 },
      },
      hands: { left: 'point', right: 'point' },
    },
  },
  {
    id: 'portrait-selfie',
    name: '伸手自拍',
    category: '人像',
    description: '手臂伸向镜头，另一只手靠近肩侧比耶。',
    tags: ['自拍', '拍照', '剪刀手'],
    frame: 'upper',
    pose: {
      facing: 10,
      joints: {
        rightShoulder: { x: -99, z: -4 },
        rightElbow: { x: -12 },
        rightWrist: { x: 20 },
        leftShoulder: { z: 59, x: -22 },
        leftElbow: { x: -132 },
        leftWrist: { z: -21, y: 20 },
        head: { z: -14 },
      },
      hands: { right: 'grip', left: 'peace' },
    },
  },
  {
    id: 'portrait-thumb',
    name: '侧身点赞',
    category: '人像',
    description: '肩线转开，抬起靠近镜头的一手点赞。',
    tags: ['点赞', '拇指', '半身'],
    frame: 'upper',
    pose: {
      facing: 27,
      joints: {
        rightShoulder: { x: -44, z: -25 },
        rightElbow: { x: -88 },
        rightWrist: { x: 25, y: 45 },
        head: { y: -27, z: 5 },
      },
      hands: { right: 'thumbs-up' },
    },
  },
  {
    id: 'standing-pocket',
    name: '松弛侧站',
    category: '站姿',
    description: '一腿承重，另一只脚向前轻点，手靠腿侧。',
    tags: ['拍照', '重心偏移', '点地'],
    pose: {
      facing: 18,
      joints: {
        pelvis: { z: -6 },
        spine: { z: 8 },
        head: { y: -20 },
        leftHip: { z: 6 },
        rightHip: { x: -21, z: 5 },
        rightKnee: { x: 30 },
        rightAnkle: { x: 27 },
        rightElbow: { x: -32 },
      },
    },
  },
  {
    id: 'standing-long-step',
    name: '交叉脚步转头',
    category: '站姿',
    description: '双腿交叠，肩胯错开，视线回向侧面。',
    tags: ['走拍', '交叉腿', '回眸'],
    pose: {
      facing: 45,
      joints: {
        pelvis: { y: -12, z: 5 },
        chest: { y: 22 },
        head: { y: -58 },
        leftHip: { x: -18, z: -13 },
        rightHip: { x: 14, z: 7 },
        leftKnee: { x: 9 },
        rightKnee: { x: 26 },
        rightAnkle: { x: 28 },
        rightShoulder: { x: -18 },
        leftShoulder: { x: 12 },
      },
    },
  },
  {
    id: 'standing-crossed-look',
    name: '交踝回眸',
    category: '站姿',
    description: '轻交双踝，上身和视线向身后回转。',
    tags: ['拍照', '转身', '交叉腿'],
    pose: {
      facing: 120,
      joints: {
        pelvis: { y: -10, z: 7 },
        chest: { y: -20, z: -10 },
        neck: { y: -22 },
        head: { y: -53 },
        leftHip: { x: -8, z: -15 },
        rightHip: { x: 7, z: 4 },
        leftKnee: { x: 13 },
        rightShoulder: { x: -14, z: -14 },
        leftElbow: { x: -25 },
      },
    },
  },
  {
    id: 'balance-single-peace',
    name: '单脚站立比耶',
    category: '单脚平衡',
    description: '左脚支撑，右腿向后屈起，一手举过肩比耶。',
    tags: ['单脚', '抬腿', '拍照', '剪刀手', '比耶'],
    support: 'leftFoot',
    pose: {
      position: [-0.1, 0.955, 0],
      joints: {
        leftHip: { x: 4, z: -8.5 },
        leftAnkle: { x: -4, z: 8.5 },
        rightHip: { x: 17, z: -13 },
        rightKnee: { x: 104 },
        rightAnkle: { x: 11 },
        chest: { z: 7 },
        head: { z: -9 },
        rightShoulder: { x: -31, z: -71 },
        rightElbow: { x: -115 },
        rightWrist: { y: -23, x: 29 },
        leftShoulder: { z: 28 },
      },
      hands: { right: 'peace' },
    },
  },
  {
    id: 'balance-knee-hug',
    name: '单脚抱膝',
    category: '单脚平衡',
    description: '支撑腿伸直，悬空腿屈膝抬向胸前。',
    tags: ['单脚', '抬膝', '平衡', '手接触'],
    support: 'rightFoot',
    pose: {
      position: [0.1, 0.955, 0],
      joints: {
        rightHip: { x: -4, z: 8.5 },
        rightAnkle: { x: 4, z: -8.5 },
        leftHip: { x: -112, z: 8 },
        leftKnee: { x: 128 },
        leftAnkle: { x: 12 },
        spine: { x: 9, z: -6 },
        leftShoulder: { x: -64, z: 11 },
        rightShoulder: { x: -59, z: -17 },
        leftElbow: { x: -37 },
        rightElbow: { x: -50 },
        leftWrist: { y: -38 },
        rightWrist: { y: 45 },
      },
      hands: { left: 'grip', right: 'grip' },
    },
  },
  {
    id: 'balance-side-lift',
    name: '单脚侧抬腿',
    category: '单脚平衡',
    description: '一腿外展，双臂伸开调整平衡。',
    tags: ['单脚', '舞蹈', '侧抬腿'],
    support: 'rightFoot',
    pose: {
      position: [0.1, 0.955, 0],
      joints: {
        rightHip: { x: 1.5, z: 9 },
        rightAnkle: { x: -1.5, z: -9 },
        leftHip: { x: -18, z: 62 },
        leftKnee: { x: 18 },
        leftAnkle: { x: 22 },
        spine: { z: 14 },
        chest: { z: 8 },
        head: { z: -15 },
        leftShoulder: { z: 117 },
        rightShoulder: { z: -83 },
        rightElbow: { x: -12 },
      },
    },
  },
  {
    id: 'balance-tiptoe',
    name: '踮脚伸展',
    category: '单脚平衡',
    description: '一只前脚掌支撑，双臂向上延伸，另一腿抬离地面。',
    tags: ['踮脚', '前脚掌', '跳舞', '单脚'],
    support: 'leftForefoot',
    pose: {
      position: [-0.1, 1.03, 0],
      joints: {
        leftHip: { x: 8, z: -8 },
        leftAnkle: { x: 30, z: 8 },
        leftToe: { x: -27 },
        rightHip: { x: 14, z: -21 },
        rightKnee: { x: 90 },
        leftShoulder: { z: 158 },
        rightShoulder: { z: -148 },
        leftElbow: { x: -13 },
        rightElbow: { x: -24 },
        head: { x: -13 },
      },
      hands: { left: 'open', right: 'open' },
    },
  },
  {
    id: 'balance-arabesque',
    name: '燕式平衡',
    category: '单脚平衡',
    description: '躯干前倾，后腿抬起，双手向两侧展开。',
    tags: ['舞蹈', '后抬腿', '单脚', '瑜伽'],
    support: 'leftFoot',
    pose: {
      position: [-0.1, 0.955, 0],
      joints: {
        leftHip: { x: 0.5, z: -8 },
        leftAnkle: { x: -0.5, z: 8 },
        rightHip: { x: 75, z: -8 },
        rightKnee: { x: 12 },
        rightAnkle: { x: 30 },
        spine: { x: 46 },
        chest: { x: 15 },
        head: { x: -38, y: 15 },
        leftShoulder: { z: 83 },
        rightShoulder: { z: -86 },
      },
    },
  },
  {
    id: 'seated-floor-lean',
    name: '后撑单膝坐',
    category: '坐姿',
    description: '一膝竖起，另一腿伸向前方，一只手在背后撑地。',
    tags: ['后仰', '单手撑地', '地面坐姿'],
    frame: { target: [0, 0.62, 0.22], distance: 3.42 },
    surfacePoints: [{ joint: 'rightPalm', location: [-0.347, -0.323], palmRoll: -180 }],
    pose: {
      position: [0, 0.17, 0],
      facing: -12,
      joints: {
        spine: { x: -24, z: 8 },
        chest: { x: -7 },
        leftHip: { x: -128, z: 15 },
        leftKnee: { x: 107 },
        leftAnkle: { x: 19 },
        rightHip: { x: -86, z: -14 },
        rightKnee: { x: 12 },
        rightAnkle: { x: 55 },
        leftShoulder: { x: -38, z: 12 },
        leftElbow: { x: -61 },
        rightShoulder: { x: 55, z: -20 },
        rightElbow: { x: -13 },
        rightWrist: { x: -65 },
      },
      hands: { right: 'open' },
    },
  },
  {
    id: 'seated-side-sweep',
    name: '双腿斜伸侧坐',
    category: '坐姿',
    description: '双腿朝同一侧斜伸，身体向另一侧以手支撑。',
    tags: ['地面坐姿', '手撑地', '侧坐'],
    frame: { target: [0.2, 0.63, 0.16], distance: 3.6 },
    surfacePoints: [{ joint: 'rightPalm', location: [-0.275, -0.013], palmRoll: -170 }],
    pose: {
      position: [0, 0.235, 0],
      joints: {
        pelvis: { y: 25 },
        spine: { z: 24, y: -24 },
        leftHip: { x: -98, y: 40, z: 23 },
        rightHip: { x: -93, y: 22, z: 16 },
        leftKnee: { x: 6 },
        rightKnee: { x: 17 },
        leftAnkle: { x: 53 },
        rightAnkle: { x: 52 },
        rightShoulder: { x: 5, z: -14 },
        rightWrist: { x: -57 },
        leftElbow: { x: -29 },
        head: { z: 9 },
      },
      hands: { right: 'open' },
    },
  },
  {
    id: 'seated-cross-floor',
    name: '盘腿捧脸',
    category: '坐姿',
    description: '盘腿坐地，双肘靠近膝上，抬手捧脸。',
    tags: ['盘腿', '捧脸', '地面坐姿'],
    frame: { target: [0, 0.58, 0.17], distance: 3.03 },
    pose: {
      position: [0, 0.26, 0],
      joints: {
        leftHip: { x: -99, y: 30, z: 47 },
        rightHip: { x: -97, y: -29, z: -51 },
        leftKnee: { x: 142 },
        rightKnee: { x: 147 },
        leftAnkle: { x: -24 },
        rightAnkle: { x: -20 },
        spine: { x: 25 },
        chest: { x: 13 },
        head: { x: -24 },
        leftShoulder: { x: -35, z: 22 },
        rightShoulder: { x: -35, z: -22 },
        leftElbow: { x: -144 },
        rightElbow: { x: -144 },
      },
      hands: { left: 'open', right: 'open' },
    },
  },
  {
    id: 'seated-chair-reach',
    name: '椅侧伸手',
    category: '坐姿',
    description: '坐在椅子边缘，转体向侧面伸手。',
    tags: ['道具', '椅子', '转体'],
    prop: 'chair',
    surfacePoints: [{ joint: 'seat', location: [0, 0.048] }],
    frame: { target: [0, 0.77, 0.21], distance: 3.55 },
    pose: {
      position: [0, 0.59, 0.08],
      joints: {
        leftHip: { x: -86, z: 14 },
        rightHip: { x: -94, z: -14 },
        leftKnee: { x: 86 },
        rightKnee: { x: 96 },
        spine: { y: 20 },
        chest: { y: 14, z: 10 },
        head: { y: 22 },
        leftShoulder: { z: 80, x: -35 },
        leftElbow: { x: -13 },
        rightElbow: { x: -60 },
      },
      hands: { left: 'open' },
    },
  },
  {
    id: 'seated-step',
    name: '台阶垂脚坐',
    category: '坐姿',
    description: '坐在台阶边缘，一脚落地，一脚略抬。',
    tags: ['台阶', '道具', '坐姿'],
    prop: 'step',
    surfacePoints: [{ joint: 'seat', location: [0.007, 0.189] }],
    frame: { target: [0, 0.67, 0.18], distance: 3.35 },
    pose: {
      position: [0, 0.5, 0.22],
      facing: -12,
      joints: {
        leftHip: { x: -91, z: 13 },
        rightHip: { x: -102, z: -10 },
        leftKnee: { x: 94 },
        rightKnee: { x: 65 },
        rightAnkle: { x: 22 },
        chest: { x: 8 },
        leftShoulder: { x: -29 },
        leftElbow: { x: -16 },
        rightShoulder: { x: 28, z: -16 },
        rightElbow: { x: -18 },
      },
    },
  },
  {
    id: 'kneel-hand-on-knee',
    name: '单膝跪地扶膝',
    category: '跪姿',
    description: '一膝触地，另一脚向前，一手落在抬起的大腿上。',
    tags: ['跪姿', '单膝', '扶膝'],
    frame: { target: [0, 0.66, 0.12], distance: 3.5 },
    pose: {
      position: [0, 0.52, 0],
      joints: {
        leftHip: { x: -91, z: 13 },
        leftKnee: { x: 89 },
        rightHip: { x: 6, z: -9 },
        rightKnee: { x: 99 },
        rightAnkle: { x: 25 },
        leftShoulder: { x: -35, z: 7 },
        leftElbow: { x: -43 },
        rightShoulder: { x: -14, z: -15 },
        spine: { x: 12 },
      },
    },
  },
  {
    id: 'kneel-side-support',
    name: '侧倾跪姿撑地',
    category: '跪姿',
    description: '膝盖压低，躯干向一侧倾，单手伸向地面。',
    tags: ['侧倾', '手撑地', '跪姿'],
    frame: { target: [0.13, 0.68, 0], distance: 3.45 },
    surfacePoints: [{ joint: 'leftPalm', location: [0.116, -0.088], palmRoll: -120 }],
    pose: {
      position: [0, 0.42, 0],
      roll: -13,
      joints: {
        leftHip: { x: -19, z: 18 },
        rightHip: { x: -5, z: -20 },
        leftKnee: { x: 113 },
        rightKnee: { x: 113 },
        spine: { x: 18, z: -33 },
        chest: { x: 15, z: -18 },
        leftShoulder: { z: 31, x: -17 },
        leftWrist: { x: -55, y: -25 },
        rightShoulder: { z: -72 },
        rightElbow: { x: -50 },
        head: { z: 27 },
      },
      hands: { left: 'open' },
    },
  },
  {
    id: 'squat-side-reach',
    name: '低蹲侧伸手',
    category: '蹲姿',
    description: '宽蹲降低骨盆，上身朝外侧，单臂前探。',
    tags: ['深蹲', '俯身', '伸手'],
    frame: { target: [0, 0.67, 0.2], distance: 3.52 },
    pose: {
      position: [0, 0.43, 0],
      joints: {
        leftHip: { x: -87, z: 32 },
        rightHip: { x: -74, z: -28 },
        leftKnee: { x: 122 },
        rightKnee: { x: 108 },
        leftAnkle: { x: -25 },
        rightAnkle: { x: -25 },
        spine: { x: 29 },
        chest: { y: 24 },
        leftShoulder: { x: -75, z: 63 },
        leftElbow: { x: -19 },
        rightShoulder: { x: -26 },
        head: { y: 13 },
      },
      hands: { left: 'open' },
    },
  },
  {
    id: 'lying-side-cheek',
    name: '侧卧托腮',
    category: '躺卧',
    description: '侧卧屈腿，一只手抬起托住脸侧。',
    tags: ['侧卧', '托腮', '地面'],
    frame: { target: [0, 0.37, 0.06], distance: 4.22 },
    surfacePoints: [{ joint: 'leftPalm', location: [0.08, 0.25], palmRoll: -20 }],
    pose: {
      position: [0, 0.25, 0],
      roll: -90,
      joints: {
        leftHip: { x: -31, z: 12 },
        rightHip: { x: -18, z: 4 },
        leftKnee: { x: 72 },
        rightKnee: { x: 44 },
        spine: { y: 10 },
        rightShoulder: { z: -24, x: -28 },
        rightElbow: { x: -143 },
        rightWrist: { x: 37 },
        leftShoulder: { x: -17, z: 12 },
        leftElbow: { x: -29 },
        head: { z: 21, y: -6 },
      },
    },
  },
  {
    id: 'lying-reach-up',
    name: '仰卧抬手',
    category: '躺卧',
    description: '背部着地，一只手朝上伸，另一手松放在头侧。',
    tags: ['仰卧', '伸手', '地面'],
    frame: { target: [0, 0.46, 0.04], distance: 4.28 },
    pose: {
      position: [0, 0.22, 0],
      pitch: -90,
      joints: {
        leftShoulder: { x: -86, z: 12 },
        leftElbow: { x: -6 },
        rightShoulder: { z: -141 },
        rightElbow: { x: -50 },
        leftHip: { x: -10 },
        rightHip: { z: -16 },
        head: { y: 19 },
      },
      hands: { left: 'open', right: 'relaxed' },
    },
  },
  {
    id: 'lying-knee-up',
    name: '仰卧单膝立起',
    category: '躺卧',
    description: '仰卧在地，一脚踩地屈膝，另一条腿伸直。',
    tags: ['仰卧', '单膝立起', '地面'],
    frame: { target: [0, 0.47, 0.07], distance: 4.3 },
    pose: {
      position: [0, 0.17, 0],
      pitch: -90,
      joints: {
        leftHip: { x: -51, z: 14 },
        leftKnee: { x: 100 },
        leftAnkle: { x: -30 },
        rightHip: { z: -8 },
        rightKnee: { x: 8 },
        rightShoulder: { z: -82 },
        rightElbow: { x: -20 },
        leftShoulder: { z: 38 },
        leftElbow: { x: -24 },
      },
    },
  },
  {
    id: 'lying-prone-kick',
    name: '俯卧抬小腿',
    category: '躺卧',
    description: '双肘在身前支撑，屈膝将脚抬离地面。',
    tags: ['俯卧', '抬腿', '双肘支撑'],
    frame: { target: [0, 0.47, 0.13], distance: 4.15 },
    pose: {
      position: [0, 0.26, 0],
      pitch: 83,
      joints: {
        spine: { x: -12 },
        chest: { x: -19 },
        head: { x: -24 },
        leftHip: { z: 9 },
        rightHip: { z: -10 },
        leftKnee: { x: 87 },
        rightKnee: { x: 101 },
        leftShoulder: { x: -46, z: 15 },
        rightShoulder: { x: -42, z: -18 },
        leftElbow: { x: -77 },
        rightElbow: { x: -80 },
      },
    },
  },
  {
    id: 'dance-twist',
    name: '舞步转体',
    category: '动态',
    description: '提一侧膝盖，骨盆与肩部向相反方向旋转。',
    tags: ['舞蹈', '转体', '抬膝'],
    pose: {
      facing: -29,
      joints: {
        pelvis: { y: -20, z: -6 },
        spine: { y: 18 },
        chest: { y: 23 },
        head: { y: 19 },
        leftHip: { x: -64, z: 12 },
        leftKnee: { x: 91 },
        rightKnee: { x: 12 },
        leftShoulder: { z: 147 },
        rightShoulder: { z: -62 },
        leftElbow: { x: -45 },
        rightElbow: { x: -95 },
      },
    },
  },
  {
    id: 'dance-hop',
    name: '侧跳定格',
    category: '动态',
    description: '一腿屈膝收起，一腿延伸，身体腾空侧倾。',
    tags: ['跳跃', '腾空', '舞蹈'],
    frame: { target: [0, 1.22, 0], distance: 4.18 },
    pose: {
      position: [0, 1.28, 0],
      roll: 16,
      joints: {
        leftHip: { x: -42, z: 46 },
        leftKnee: { x: 106 },
        rightHip: { x: 18, z: -26 },
        rightAnkle: { x: 34 },
        leftShoulder: { z: 131, x: -9 },
        rightShoulder: { z: -57 },
        rightElbow: { x: -37 },
        head: { z: -12 },
      },
    },
  },
  {
    id: 'running-start',
    name: '弓身起跑',
    category: '动态',
    description: '前膝弯曲，后脚伸远，躯干前倾准备蹬地。',
    tags: ['起跑', '运动', '弓步'],
    frame: { target: [0, 0.83, 0.15], distance: 3.69 },
    pose: {
      position: [0, 0.76, 0],
      facing: 50,
      joints: {
        spine: { x: 36 },
        chest: { x: 19 },
        head: { x: -29 },
        leftHip: { x: -73 },
        leftKnee: { x: 96 },
        leftAnkle: { x: -22 },
        rightHip: { x: 27 },
        rightKnee: { x: 15 },
        rightAnkle: { x: 27 },
        leftShoulder: { x: 35 },
        leftElbow: { x: -82 },
        rightShoulder: { x: -48 },
        rightElbow: { x: -99 },
      },
      hands: { left: 'fist', right: 'fist' },
    },
  },
  {
    id: 'standing-wall-lean',
    name: '靠墙屈腿',
    category: '站姿',
    description: '背部轻靠，单侧膝盖屈起，双臂松放。',
    tags: ['倚靠', '单脚', '拍照'],
    pose: {
      position: [0, 0.98, 0],
      facing: -23,
      pitch: -9,
      joints: {
        rightHip: { x: -35, z: -17 },
        rightKnee: { x: 87 },
        rightAnkle: { x: -31 },
        leftHip: { x: 9 },
        spine: { z: 5 },
        head: { x: 9, y: 22 },
        rightElbow: { x: -34 },
        leftShoulder: { z: 12 },
      },
    },
  },
  {
    id: 'lean-table',
    name: '双手扶桌前倾',
    category: '站姿',
    description: '身体向道具前倾，手掌落向桌边。',
    tags: ['扶桌', '道具', '支撑'],
    prop: 'table',
    surfacePoints: [
      { joint: 'leftPalm', location: [0.385, 0.151] },
      { joint: 'rightPalm', location: [-0.413, 0.214] },
    ],
    frame: { target: [0, 0.96, 0.15], distance: 3.75 },
    pose: {
      position: [0, 0.93, 0],
      joints: {
        spine: { x: 29 },
        chest: { x: 18 },
        head: { x: -10 },
        leftShoulder: { x: -35, z: 17 },
        rightShoulder: { x: -39, z: -18 },
        leftElbow: { x: -14 },
        rightElbow: { x: -18 },
        leftWrist: { x: -28 },
        rightWrist: { x: -28 },
      },
      hands: { left: 'open', right: 'open' },
    },
  },
  {
    id: 'bow-wave',
    name: '侧身挥手致意',
    category: '手臂',
    description: '上身略向前倾，一手抬高，张开掌心向前。',
    tags: ['打招呼', '挥手', '拍照'],
    pose: {
      facing: 15,
      joints: {
        spine: { x: 13 },
        chest: { y: -12 },
        head: { z: 7 },
        rightShoulder: { x: -18, z: -107 },
        rightElbow: { x: -77 },
        rightWrist: { y: 20, x: 20 },
        leftShoulder: { z: 14 },
      },
      hands: { right: 'open' },
    },
  },
]

function singleEntry(spec: SinglePreset): SceneCatalogEntry {
  const state = createScene(spec.name)
  const actor = figure('人物 1', 'figure-1', spec.pose)
  const upper = spec.frame === 'upper'
  const framing =
    typeof spec.frame === 'object'
      ? spec.frame
      : { target: [0, upper ? 1.36 : 0.95, 0.05] as Vec3, distance: upper ? 2.15 : 3.65 }
  state.figures = [actor]
  if (spec.prop) {
    state.props = [
      {
        id: 'prop-1',
        kind: spec.prop,
        position: [0, 0, spec.prop === 'table' ? 0.435 : spec.prop === 'step' ? 0.04 : -0.07],
        rotation: { x: 0, y: 0, z: 0 },
        scale: [1, spec.prop === 'step' ? 2.2 : 1, 1],
      },
    ]
  }
  if (spec.support) {
    const { position, rotation } = getScenePoint(actor, spec.support)
    // Keep the authored bend and set the actual support sole on the stage floor.
    actor.position[1] -= position[1]
    position[1] = 0
    state.contacts = [
      {
        id: 'contact-1',
        source: { figureId: actor.id, point: spec.support },
        target: { kind: 'world', position, rotation },
      },
    ]
  }
  if (spec.surfacePoints) {
    const [prop] = state.props
    const height = prop ? getScenePropSurface(prop) * prop.scale[1] + prop.position[1] : 0
    state.contacts = spec.surfacePoints.map(({ joint, location: [x, z], palmRoll }, index) => {
      const rotation =
        palmRoll === undefined
          ? getScenePoint(actor, joint).rotation
          : { x: -90, y: 0, z: palmRoll }
      const position: Vec3 = [x, height, z]
      return {
        id: `contact-${index + 1}`,
        source: { figureId: actor.id, point: joint },
        target: prop
          ? { kind: 'prop', propId: prop.id, ...getScenePropContact(prop, position, rotation) }
          : { kind: 'world', position, rotation },
      }
    })
    solveSceneContacts(state)
  }
  return withViews(
    {
      id: spec.id,
      name: spec.name,
      category: spec.category,
      description: spec.description,
      tags: spec.tags ?? [],
      kind: 'single',
      framing: upper ? 'upper' : 'full',
    },
    state,
    framing.target,
    framing.distance,
    upper ? 'front' : 'oblique',
  )
}

type PairPreset = {
  id: string
  name: string
  category: string
  description: string
  tags: string[]
  first: FigureSetup
  second: FigureSetup
  framing?: 'upper'
  contact?: ['leftPalm' | 'rightPalm', 'leftPalm' | 'rightPalm']
}

const pairSpecs: PairPreset[] = [
  {
    id: 'pair-handhold-peace',
    name: '牵手比耶合照',
    category: '合照',
    description: '内侧双手轻牵，外侧手抬起来比剪刀手。',
    tags: ['牵手', '拍照', '剪刀手', '比耶', '双人互动'],
    contact: ['leftPalm', 'rightPalm'],
    first: {
      position: [-0.44, 0.94, 0],
      facing: 8,
      joints: {
        leftShoulder: { z: 21, x: -11 },
        leftElbow: { x: -13 },
        leftWrist: { y: 61 },
        rightShoulder: { z: -72, x: -20 },
        rightElbow: { x: -121 },
        rightWrist: { x: 32, y: -21 },
        head: { z: -7, y: -8 },
      },
      hands: { left: 'grip', right: 'peace' },
    },
    second: {
      position: [0.44, 0.94, 0],
      facing: -8,
      joints: {
        rightShoulder: { z: -21, x: -11 },
        rightElbow: { x: -13 },
        rightWrist: { y: -61 },
        leftShoulder: { z: 72, x: -20 },
        leftElbow: { x: -121 },
        leftWrist: { x: 32, y: 21 },
        head: { z: 7, y: 8 },
      },
      hands: { right: 'grip', left: 'peace' },
    },
  },
  {
    id: 'pair-handhold-walk',
    name: '牵手并肩走',
    category: '互动',
    description: '两人错开一步向前，内侧手保持牵握。',
    tags: ['牵手', '并肩', '行走', '走路'],
    contact: ['leftPalm', 'rightPalm'],
    first: {
      position: [-0.375, 0.89, -0.077],
      facing: 12,
      joints: {
        leftShoulder: { z: 16, x: -18 },
        leftElbow: { x: -19 },
        leftWrist: { y: 56 },
        rightShoulder: { x: 26 },
        rightElbow: { x: -44 },
        leftHip: { x: -34 },
        leftKnee: { x: 13 },
        rightHip: { x: 24 },
        rightKnee: { x: 39 },
      },
      hands: { left: 'grip' },
    },
    second: {
      position: [0.375, 0.91, 0.091],
      facing: -9,
      joints: {
        rightShoulder: { z: -16, x: 8 },
        rightElbow: { x: -22 },
        rightWrist: { y: -55 },
        leftShoulder: { x: -27 },
        leftElbow: { x: -31 },
        rightHip: { x: -31 },
        rightKnee: { x: 10 },
        leftHip: { x: 18 },
        leftKnee: { x: 17 },
      },
      hands: { right: 'grip' },
    },
  },
  {
    id: 'pair-high-five',
    name: '面对面击掌',
    category: '互动',
    description: '面对面抬起手掌，在画面中间击掌。',
    tags: ['击掌', '庆祝', '手接触'],
    contact: ['leftPalm', 'rightPalm'],
    first: {
      position: [-0.49, 0.94, -0.06],
      facing: 60,
      joints: {
        leftShoulder: { x: -93, z: 9 },
        leftElbow: { x: -28 },
        leftWrist: { x: -40 },
        leftKnee: { x: 10 },
        head: { y: 11 },
      },
      hands: { left: 'open' },
    },
    second: {
      position: [0.49, 0.94, 0.06],
      facing: -60,
      joints: {
        rightShoulder: { x: -93, z: -9 },
        rightElbow: { x: -28 },
        rightWrist: { x: -40 },
        leftKnee: { x: 11 },
        head: { y: -11 },
      },
      hands: { right: 'open' },
    },
  },
  {
    id: 'pair-back-to-back',
    name: '背靠背回头',
    category: '合照',
    description: '两人各朝一侧并肩站立，头转回镜头。',
    tags: ['背靠背', '拍照', '回眸'],
    first: {
      position: [-0.23, 0.94, -0.1],
      facing: -82,
      joints: {
        head: { y: 62 },
        neck: { y: 12 },
        chest: { y: 10 },
        leftShoulder: { x: -23 },
        leftElbow: { x: -99 },
        rightElbow: { x: -17 },
        leftHip: { x: -11 },
        rightHip: { x: 10 },
      },
    },
    second: {
      position: [0.23, 0.94, 0.1],
      facing: 84,
      joints: {
        head: { y: -67 },
        neck: { y: -12 },
        chest: { y: -12 },
        rightShoulder: { x: -18 },
        rightElbow: { x: -90 },
        leftElbow: { x: -29 },
        rightHip: { x: -14 },
        leftHip: { x: 6 },
      },
    },
  },
  {
    id: 'pair-selfie',
    name: '靠近自拍',
    category: '合照',
    description: '两人靠向画面中心，一人伸手取景，一人比耶。',
    tags: ['自拍', '合影', '剪刀手', '半身'],
    framing: 'upper',
    first: {
      position: [-0.32, 0.94, 0.08],
      facing: 12,
      joints: {
        rightShoulder: { x: -101, z: -12 },
        rightElbow: { x: -11 },
        rightWrist: { x: 22 },
        chest: { z: -10 },
        head: { y: -11, z: -12 },
      },
      hands: { right: 'grip' },
    },
    second: {
      position: [0.34, 0.94, -0.1],
      facing: -19,
      joints: {
        leftShoulder: { z: 75, x: -23 },
        leftElbow: { x: -116 },
        leftWrist: { x: 28, y: 12 },
        chest: { z: 12 },
        head: { y: 17, z: 10 },
      },
      hands: { left: 'peace' },
    },
  },
  {
    id: 'pair-seated-chat',
    name: '席地交谈',
    category: '互动',
    description: '两人相向坐地，一人用手比划，另一人侧身听。',
    tags: ['坐姿', '地面', '聊天'],
    first: {
      position: [-0.55, 0.25, 0],
      facing: 51,
      joints: {
        leftHip: { x: -109, z: 21 },
        rightHip: { x: -82, z: -22 },
        leftKnee: { x: 97 },
        rightKnee: { x: 46 },
        leftShoulder: { x: -62, z: 12 },
        leftElbow: { x: -50 },
        rightElbow: { x: -17 },
        head: { y: 12 },
      },
      hands: { left: 'open' },
    },
    second: {
      position: [0.55, 0.25, 0.02],
      facing: -55,
      joints: {
        rightHip: { x: -105, z: -19 },
        leftHip: { x: -84, z: 20 },
        rightKnee: { x: 105 },
        leftKnee: { x: 41 },
        chest: { x: 11 },
        head: { y: -11, z: 8 },
        rightShoulder: { x: -32 },
        rightElbow: { x: -48 },
      },
    },
  },
]

const pairEntries = pairSpecs.map((spec) => {
  const state = createScene(spec.name)
  const first = figure('人物 1', 'figure-1', spec.first)
  const second = figure('人物 2', 'figure-2', spec.second)
  state.figures = [first, second]
  state.ratio = 'landscape'
  if (spec.contact) {
    state.contacts = [
      {
        id: 'contact-1',
        source: { figureId: first.id, point: spec.contact[0] },
        target: { kind: 'figure', figureId: second.id, point: spec.contact[1] },
      },
    ]
    solveSceneContacts(state)
  }
  const upper = spec.framing === 'upper'
  const seated = spec.id === 'pair-seated-chat'
  return withViews(
    {
      id: spec.id,
      name: spec.name,
      category: spec.category,
      description: spec.description,
      tags: spec.tags,
      kind: 'group',
      framing: upper ? 'upper' : 'full',
    },
    state,
    [0, upper ? 1.36 : seated ? 0.63 : 0.95, 0.06],
    upper ? 2.35 : 4.1,
    'front',
  )
})

export const sceneCatalog: SceneCatalogEntry[] = [
  ...pairEntries.slice(0, 1),
  ...additionalSingles.slice(0, 1).map(singleEntry),
  ...additionalSingles.filter((entry) => entry.support).map(singleEntry),
  ...additionalSingles
    .slice(1)
    .filter((entry) => !entry.support)
    .map(singleEntry),
  ...pairEntries.slice(1),
  ...originalEntries,
]

/** Match every word across labels, aliases and descriptions. */
export function matchesCatalogQuery(entry: SceneCatalogEntry, query: string) {
  const kind = entry.kind === 'group' ? '多人 双人' : '单人'
  const framing = entry.framing === 'full' ? '全身' : '半身 上半身'
  const searchable = [
    entry.name,
    entry.id,
    entry.category,
    entry.description,
    kind,
    framing,
    ...entry.tags,
  ]
    .join(' ')
    .toLocaleLowerCase()
  return query
    .trim()
    .toLocaleLowerCase()
    .split(/\s+/u)
    .every((token) => searchable.includes(token))
}
