import { createPoseState, parsePoseDocument } from './poses.ts'
import { scenePropKinds } from './sceneProps.ts'
import { fingerNames } from './sceneTypes.ts'
import type { HandPose, SceneFigure, SceneJoint, ScenePoseDocument, Side } from './sceneTypes.ts'
import { jointNames } from './types.ts'
import type { PoseState, Rotation } from './types.ts'

export const sceneJointNames = [
  ...jointNames,
  'leftToe',
  'rightToe',
  'leftClavicle',
  'rightClavicle',
] as const satisfies readonly SceneJoint[]

export const sceneLimits = { figures: 16, props: 32, contacts: 64, views: 24, bytes: 256_000 }

export const handPresetNames = {
  relaxed: '放松',
  open: '张开',
  fist: '握拳',
  peace: '剪刀手',
  pinch: '捏取',
  grip: '握持',
  point: '指向',
  'thumbs-up': '点赞',
} as const
export type HandPresetId = keyof typeof handPresetNames

type FingerAngles = [base: number, middle: number, tip: number, spread?: number, twist?: number]
const handAngles: Record<
  HandPresetId,
  [FingerAngles, FingerAngles, FingerAngles, FingerAngles, FingerAngles]
> = {
  relaxed: [
    [9, 12, 10, 17],
    [8, 13, 8, 4],
    [12, 17, 10],
    [15, 21, 12, -4],
    [20, 25, 16, -8],
  ],
  open: [
    [0, 0, 0, 30],
    [0, 0, 0, 13],
    [0, 0, 0, 3],
    [0, 0, 0, -8],
    [0, 0, 0, -23],
  ],
  fist: [
    [38, 26, 32, -5, 28],
    [74, 95, 62],
    [79, 98, 65],
    [82, 100, 70],
    [84, 98, 69],
  ],
  peace: [
    [38, 26, 32, -6, 27],
    [0, 0, 0, 16],
    [0, 0, 0, -13],
    [77, 92, 65],
    [81, 94, 69],
  ],
  pinch: [
    [24, 26, 26, -4, 35],
    [30, 54, 28, 4],
    [30, 35, 24],
    [26, 31, 21, -7],
    [22, 28, 20, -13],
  ],
  grip: [
    [24, 20, 19, 6, 25],
    [42, 55, 35, 2],
    [48, 58, 37],
    [51, 60, 42, -2],
    [54, 61, 42, -6],
  ],
  point: [
    [30, 26, 26, -5, 25],
    [0, 0, 0, 1],
    [70, 86, 60],
    [76, 94, 66],
    [78, 94, 66],
  ],
  'thumbs-up': [
    [-10, 0, 0, 33, 12],
    [74, 92, 64],
    [78, 95, 66],
    [80, 96, 68],
    [83, 96, 69],
  ],
}

export const zeroRotation = (): Rotation => ({ x: 0, y: 0, z: 0 })

export function handPreset(id: HandPresetId, side: Side): HandPose {
  const direction = side === 'left' ? 1 : -1
  return Object.fromEntries(
    fingerNames.map((finger, index) => {
      const [base, middle, tip, spread = 0, twist = 0] = handAngles[id][index]!
      return [
        finger,
        [
          { x: base, y: twist * direction, z: spread * direction },
          { x: middle, y: 0, z: 0 },
          { x: tip, y: 0, z: 0 },
        ],
      ]
    }),
  ) as HandPose
}

export function createFigure(id = `person-${crypto.randomUUID()}`, name = '人物 1'): SceneFigure {
  const standing = createPoseState()
  return {
    id,
    name,
    position: [0, standing.height, 0],
    rotation: zeroRotation(),
    scale: 1,
    proportions: { torso: 1, arms: 1, legs: 1 },
    rotations: {
      ...standing.rotations,
      leftToe: zeroRotation(),
      rightToe: zeroRotation(),
      leftClavicle: zeroRotation(),
      rightClavicle: zeroRotation(),
    },
    hands: { left: handPreset('relaxed', 'left'), right: handPreset('relaxed', 'right') },
    visible: true,
    locked: false,
  }
}

export function mirrorFigurePose(figure: SceneFigure) {
  const flip = ({ x, y, z }: Rotation) => ({ x, y: -y, z: -z })
  const original = figure.rotations
  figure.rotations = Object.fromEntries(
    sceneJointNames.map((joint) => {
      const other = joint.startsWith('left')
        ? `right${joint.slice(4)}`
        : joint.startsWith('right')
          ? `left${joint.slice(5)}`
          : joint
      return [joint, flip(original[other as SceneJoint])]
    }),
  ) as SceneFigure['rotations']
  const mirrorHand = (hand: HandPose) =>
    Object.fromEntries(fingerNames.map((finger) => [finger, hand[finger].map(flip)])) as HandPose
  figure.hands = { left: mirrorHand(figure.hands.right), right: mirrorHand(figure.hands.left) }
  figure.rotation = flip(figure.rotation)
}

export function createScene(name = '未命名姿势'): ScenePoseDocument {
  return toScene({ ...createPoseState(), name })
}

export function toScene(state: PoseState): ScenePoseDocument {
  const figure = createFigure('person-1')
  figure.position[1] = state.height
  figure.rotation.y = state.yaw
  figure.scale = state.bodyScale
  for (const joint of jointNames) figure.rotations[joint] = { ...state.rotations[joint] }
  return {
    version: 2,
    name: state.name,
    figures: [figure],
    props:
      state.prop === 'chair'
        ? [
            {
              id: 'chair-1',
              kind: 'chair',
              position: [0, 0, 0],
              rotation: zeroRotation(),
              scale: [1, 1, 1],
            },
          ]
        : [],
    contacts: [],
    views: [],
    camera: {
      position: [...state.camera.position],
      target: [...state.camera.target],
      zoom: state.camera.zoom,
    },
    ratio: state.ratio,
    background: state.background,
    grid: state.grid,
    renderMode: state.skeleton ? 'skeleton' : 'mannequin',
  }
}

export function cloneScene(scene: ScenePoseDocument): ScenePoseDocument {
  return JSON.parse(JSON.stringify(scene)) as ScenePoseDocument
}

function invalid(): never {
  throw new Error('姿势文件含有无效的场景数据。')
}

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) invalid()
  return value as Record<string, unknown>
}

function shape(value: unknown, keys: readonly string[], optional: readonly string[] = []) {
  const result = record(value)
  if (
    keys.some((key) => !Object.hasOwn(result, key)) ||
    Object.keys(result).some((key) => !keys.includes(key) && !optional.includes(key))
  )
    invalid()
  return result
}

function number(value: unknown, min: number, max: number) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max) invalid()
}

function name(value: unknown) {
  if (typeof value !== 'string' || /[\0\uD800-\uDFFF]/u.test(value) || [...value].length > 120)
    invalid()
}

function choice(value: unknown, choices: readonly string[]) {
  if (typeof value !== 'string' || !choices.includes(value)) invalid()
}

function vector(value: unknown, min = -100, max = 100) {
  if (!Array.isArray(value) || value.length !== 3) invalid()
  for (const entry of value) number(entry, min, max)
}

function angles(value: unknown) {
  const axes = shape(value, ['x', 'y', 'z'])
  for (const angle of Object.values(axes)) number(angle, -180, 180)
}

function camera(value: unknown) {
  const data = shape(value, ['position', 'target', 'zoom'])
  vector(data.position)
  vector(data.target)
  number(data.zoom, 0.1, 10)
}

function items(value: unknown, size: number, required: readonly string[]) {
  if (!Array.isArray(value) || value.length > size) invalid()
  const ids = new Set<string>()
  return value.map((raw: unknown): Record<string, unknown> & { id: string } => {
    const item = shape(raw, ['id', ...required])
    if (typeof item.id !== 'string' || !/^[A-Za-z0-9._:-]{1,80}$/.test(item.id) || ids.has(item.id))
      invalid()
    ids.add(item.id)
    return { ...item, id: item.id }
  })
}

const pointNames = [
  'leftPalm',
  'rightPalm',
  'leftFoot',
  'rightFoot',
  'leftForefoot',
  'rightForefoot',
  'seat',
]
const ratios = ['portrait', 'square', 'landscape']

export function parseSceneDocument(text: string): ScenePoseDocument {
  if (new TextEncoder().encode(text).length > sceneLimits.bytes)
    throw new Error('姿势文件不能超过 256 KB。')
  let raw: unknown
  try {
    raw = JSON.parse(text)
  } catch {
    throw new Error('无法读取姿势文件，请选择有效的 JSON 文件。')
  }
  if (record(raw).version === 1) return toScene(parsePoseDocument(text))
  const scene = shape(
    raw,
    [
      'version',
      'name',
      'figures',
      'props',
      'contacts',
      'views',
      'camera',
      'ratio',
      'background',
      'grid',
      'renderMode',
    ],
    ['asset'],
  )
  if (scene.version !== 2 || typeof scene.grid !== 'boolean') invalid()
  name(scene.name)
  camera(scene.camera)
  choice(scene.ratio, ratios)
  choice(scene.background, ['paper', 'white', 'dark'])
  choice(scene.renderMode, ['mannequin', 'skeleton', 'depth'])

  const figures = items(scene.figures, sceneLimits.figures, [
    'name',
    'position',
    'rotation',
    'scale',
    'proportions',
    'rotations',
    'hands',
    'visible',
    'locked',
  ])
  if (!figures.length) invalid()
  for (const figure of figures) {
    name(figure.name)
    vector(figure.position)
    angles(figure.rotation)
    number(figure.scale, 0.25, 4)
    if (typeof figure.visible !== 'boolean' || typeof figure.locked !== 'boolean') invalid()
    for (const value of Object.values(shape(figure.proportions, ['torso', 'arms', 'legs'])))
      number(value, 0.5, 1.75)
    for (const value of Object.values(shape(figure.rotations, sceneJointNames))) angles(value)
    for (const hand of Object.values(shape(figure.hands, ['left', 'right']))) {
      for (const finger of Object.values(shape(hand, fingerNames))) {
        if (!Array.isArray(finger) || finger.length !== 3) invalid()
        for (const rotation of finger) angles(rotation)
      }
    }
  }

  const props = items(scene.props, sceneLimits.props, ['kind', 'position', 'rotation', 'scale'])
  for (const prop of props) {
    choice(prop.kind, scenePropKinds)
    vector(prop.position)
    angles(prop.rotation)
    vector(prop.scale, 0.1, 10)
  }

  function endpoint(value: Record<string, unknown>) {
    if (!figures.some((figure) => figure.id === value.figureId)) invalid()
    choice(value.point, pointNames)
    return value
  }

  const contacts = items(scene.contacts, sceneLimits.contacts, ['source', 'target'])
  for (const contact of contacts) {
    const source = endpoint(shape(contact.source, ['figureId', 'point']))
    const kind = record(contact.target).kind
    if (kind === 'figure') {
      const target = endpoint(shape(contact.target, ['kind', 'figureId', 'point']))
      if (source.figureId === target.figureId && source.point === target.point) invalid()
    } else if (kind === 'world') {
      const target = shape(contact.target, ['kind', 'position', 'rotation'])
      vector(target.position)
      angles(target.rotation)
    } else if (kind === 'prop') {
      const target = shape(contact.target, ['kind', 'propId', 'offset', 'rotation'])
      if (!props.some((prop) => prop.id === target.propId)) invalid()
      vector(target.offset)
      angles(target.rotation)
    } else invalid()
  }

  for (const view of items(scene.views, sceneLimits.views, ['name', 'camera', 'ratio'])) {
    name(view.name)
    camera(view.camera)
    choice(view.ratio, ratios)
  }
  if (Object.hasOwn(scene, 'asset')) {
    if (figures.length !== 1 || props.length || contacts.length) invalid()
    const kind = record(scene.asset).kind
    if (kind === 'hand') choice(shape(scene.asset, ['kind', 'side']).side, ['left', 'right'])
    else if (kind === 'figure') shape(scene.asset, ['kind'])
    else invalid()
  }
  return raw as ScenePoseDocument
}

export function sceneDescription(scene: ScenePoseDocument): string {
  const count = scene.figures.filter((figure) => figure.visible).length
  const scope =
    scene.asset?.kind === 'hand'
      ? '手势'
      : count > 1
        ? `${count} 人的相对站位、互动和身体姿态`
        : '人物动作和手势'
  return `${scene.name}，三维${scope}参考。请依照参考图的姿态、观察方向和构图安排人物，外貌、服装与场景以提示词为准，成图使用提示词指定的画风。`
}
