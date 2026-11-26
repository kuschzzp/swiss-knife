<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef } from 'vue'
import {
  IconArrowBackUp,
  IconArrowForwardUp,
  IconArrowsMove,
  IconBox,
  IconCopy,
  IconDownload,
  IconEye,
  IconEyeOff,
  IconHandMove,
  IconLock,
  IconLockOpen,
  IconMinus,
  IconPhoto,
  IconPlus,
  IconRotate3d,
  IconTrash,
  IconUpload,
} from '@tabler/icons-vue'
import StudioCheck from '../../components/StudioCheck.vue'
import StudioSelect from '../../components/StudioSelect.vue'
import { useErrorToast, useInfoToast } from '../../shared/useErrorToast'
import PosePropPicker from './PosePropPicker.vue'
import SceneAxes from './SceneAxes.vue'
import SceneViewport from './SceneViewport.vue'
import { createPoseHistory } from './history.ts'
import {
  createFigure,
  createScene,
  handPreset,
  mirrorFigurePose,
  parseSceneDocument,
  sceneLimits,
} from './sceneDocument.ts'
import type { HandPresetId } from './sceneDocument.ts'
import {
  alignSceneBalance,
  createScenePropPlacement,
  getSceneBalance,
  getScenePoint,
  getScenePropContact,
  getScenePropSurface,
  lookSceneHeadAt,
  setSceneGroundContact,
  solveSceneContacts,
} from './sceneKinematics.ts'
import { scenePropDefinitions } from './sceneProps.ts'
import { fingerNames } from './sceneTypes.ts'
import type {
  FingerName,
  HandPose,
  SceneCamera,
  SceneContact,
  SceneFigure,
  SceneJoint,
  ScenePoint,
  ScenePoseDocument,
  SceneProp,
  ScenePropKind,
  Side,
} from './sceneTypes.ts'
import type { SceneSelection } from './sceneViewport.ts'
import { exportSizes, jointLabels, jointNames, viewLabels } from './types.ts'
import type { Axis, CameraView } from './types.ts'

const props = defineProps<{
  initialScene?: ScenePoseDocument
  busy?: boolean
  referenceImage?: string
  referenceNotes?: string[]
  compact?: boolean
  showActions?: boolean
}>()

const emit = defineEmits<{
  photo: []
  browse: []
  save: [value: ScenePoseDocument]
  export: [value: ScenePoseDocument]
  use: [value: ScenePoseDocument]
  savePart: [value: ScenePoseDocument]
}>()

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value))
const eventInput = (event: Event) => event.target as HTMLInputElement
const axisIndex = { x: 0, y: 1, z: 2 } as const
const motionLabels = { x: '弯曲 (X)', y: '扭转 (Y)', z: '侧摆 (Z)' }
const handMotionLabels = { x: '屈伸 (X)', y: '旋转 (Y)', z: '张合 (Z)' }
const fingerprintLabels = {
  thumb: '拇指',
  index: '食指',
  middle: '中指',
  ring: '无名指',
  pinky: '小指',
}
const sideLabel = { left: '左手', right: '右手' }
const pointLabels: Record<ScenePoint, string> = {
  leftPalm: '左手掌',
  rightPalm: '右手掌',
  leftFoot: '左脚掌',
  rightFoot: '右脚掌',
  leftForefoot: '左前脚掌',
  rightForefoot: '右前脚掌',
  seat: '臀部',
}
const limbLabels: Record<SceneJoint, string> = {
  ...jointLabels,
  leftClavicle: '左锁骨',
  rightClavicle: '右锁骨',
  leftToe: '左前脚掌',
  rightToe: '右前脚掌',
}
const joints: SceneJoint[] = [...jointNames, 'leftClavicle', 'rightClavicle', 'leftToe', 'rightToe']
const tools = [
  { id: 'orbit', label: '视角', icon: IconRotate3d },
  { id: 'move', label: '移动', icon: IconArrowsMove },
  { id: 'pose', label: '摆姿', icon: IconHandMove },
] as const
const panels = [
  { id: 'pose', label: '姿势' },
  { id: 'hand', label: '手部' },
  { id: 'contact', label: '接触' },
  { id: 'camera', label: '构图' },
] as const
const viewOptions: Array<{ value: CameraView | 'bottom'; label: string }> = [
  ...Object.entries(viewLabels).map(([value, label]) => ({ value: value as CameraView, label })),
  { value: 'bottom', label: '仰视' },
]
const handPresets: { value: HandPresetId; label: string }[] = [
  { value: 'relaxed', label: '放松' },
  { value: 'open', label: '五指张开' },
  { value: 'fist', label: '握拳' },
  { value: 'peace', label: '剪刀手' },
  { value: 'pinch', label: '捏取' },
  { value: 'grip', label: '抓握' },
  { value: 'point', label: '指向' },
  { value: 'thumbs-up', label: '竖起拇指' },
]
const ratios = [
  { value: 'portrait', label: '竖幅 · 3:4' },
  { value: 'square', label: '方形 · 1:1' },
  { value: 'landscape', label: '横幅 · 4:3' },
]
const backgrounds = [
  { value: 'paper', label: '浅灰' },
  { value: 'white', label: '纯白' },
  { value: 'dark', label: '深色' },
]
const modes = [
  { value: 'mannequin', label: '白模' },
  { value: 'skeleton', label: '骨架' },
  { value: 'depth', label: '深度图' },
]
const proportionLabels = { torso: '躯干', arms: '手臂', legs: '腿部' }
const proportionKeys = ['torso', 'arms', 'legs'] as const
const handSegments = [0, 1, 2] as const
const contactPoints = Object.entries(pointLabels).map(([value, label]) => ({ value, label }))

const viewport = ref<InstanceType<typeof SceneViewport>>()
const upload = ref<HTMLInputElement>()
const state = shallowRef(copy(props.initialScene ?? createScene()))
const selection = ref<SceneSelection | null>(
  state.value.figures[0] ? { kind: 'figure', figureId: state.value.figures[0].id } : null,
)
const tool = ref<(typeof tools)[number]['id']>('orbit')
const panel = ref<(typeof panels)[number]['id']>(
  state.value.asset?.kind === 'hand' ? 'hand' : 'pose',
)
const group = ref<string[]>([])
const joint = ref<SceneJoint>('leftShoulder')
const side = ref<Side>(state.value.asset?.kind === 'hand' ? state.value.asset.side : 'left')
const finger = ref<FingerName>('index')
const segment = ref<0 | 1 | 2>(0)
const handCamera = shallowRef<SceneCamera>()
const propPickerOpen = ref(false)
const point = ref<ScenePoint>('leftFoot')
const targetPoint = ref<ScenePoint>('rightPalm')
const target = ref('ground')
const viewName = ref('')
const error = ref('')
const notice = ref('')
const history = createPoseHistory(state.value)
const revision = ref(0)
const downloads = new Map<string, ReturnType<typeof setTimeout>>()
let readingFile = 0

const canUndo = computed(() => Boolean(revision.value && history.canUndo))
const canRedo = computed(() => Boolean(revision.value && history.canRedo))
const activeFigure = computed(() => {
  const item = selection.value
  return item && item.kind !== 'prop'
    ? state.value.figures.find((figure) => figure.id === item.figureId)
    : undefined
})
const activeProp = computed(() => {
  const item = selection.value
  return item?.kind === 'prop'
    ? state.value.props.find((prop) => prop.id === item.propId)
    : undefined
})
const activeGroup = computed(() => {
  if (!activeFigure.value || !group.value.includes(activeFigure.value.id)) return []
  return group.value.filter((id) =>
    state.value.figures.some((item) => item.id === id && !item.locked),
  )
})
const groupNote = computed(() =>
  activeGroup.value.length > 1 ? `相对移动 ${activeGroup.value.length} 个人物` : '人物位置 · 米',
)
const relatedContacts = computed(() =>
  state.value.contacts.filter(
    ({ source, target: item }) =>
      source.figureId === activeFigure.value?.id ||
      (item.kind === 'figure' && item.figureId === activeFigure.value?.id),
  ),
)
const support = computed(() =>
  relatedContacts.value.find(
    ({ source, target: item }) =>
      source.figureId === activeFigure.value?.id &&
      item.kind !== 'figure' &&
      (source.point.endsWith('Foot') || source.point.endsWith('Forefoot')),
  ),
)
const balance = computed(() =>
  activeFigure.value?.visible && support.value
    ? getSceneBalance(activeFigure.value, support.value.source.point)
    : undefined,
)
const contactTargets = computed(() => [
  { value: 'ground', label: '地面' },
  { value: 'world', label: '固定在当前位置' },
  ...state.value.props.map((item, index) => ({
    value: `prop:${item.id}`,
    label: `${scenePropDefinitions[item.kind].label} ${index + 1}`,
  })),
  ...state.value.figures
    .filter((item) => item.id !== activeFigure.value?.id)
    .map((item) => ({ value: `figure:${item.id}`, label: item.name })),
])
const gripAmount = computed(() => {
  const hand = activeFigure.value?.hands[side.value]
  if (!hand) return 0
  return Math.round(
    (100 * (hand.index[0].x + hand.middle[0].x + hand.ring[0].x + hand.pinky[0].x)) / 320,
  )
})
const canUseScene = computed(() => state.value.figures.some((figure) => figure.visible))

function title(value: string, fallback: string) {
  return value.replaceAll('\0', '').trim().slice(0, 120) || fallback
}

function numberValue(event: Event, fallback: number, min: number, max: number) {
  const input = eventInput(event)
  const value = Number.isFinite(input.valueAsNumber)
    ? Math.min(max, Math.max(min, input.valueAsNumber))
    : fallback
  input.value = String(value)
  return value
}

function getSnapshot(): ScenePoseDocument {
  return copy(state.value)
}

function commit() {
  history.commit(state.value)
  revision.value++
}

function changeViewport(value: ScenePoseDocument) {
  if (!props.busy) state.value = value
}

function edit(
  change: (next: ScenePoseDocument) => void,
  record = true,
  solve?: readonly string[] | true,
) {
  if (props.busy) return
  const next = getSnapshot()
  change(next)
  if (solve) solveSceneContacts(next, solve === true ? undefined : solve)
  state.value = next
  if (record) commit()
}

function selectFigure(id: string) {
  selection.value = { kind: 'figure', figureId: id, joint: joint.value }
  if (target.value === `figure:${id}`) target.value = 'ground'
}

function selectProp(id: string) {
  selection.value = { kind: 'prop', propId: id }
  tool.value = 'move'
}

function selectViewport(item: SceneSelection | null) {
  if (!item || props.busy) return
  selection.value = item
  if (item.kind === 'finger') {
    side.value = item.side
    finger.value = item.finger
    segment.value = item.segment
    panel.value = 'hand'
  }
  if (item.kind === 'figure' && item.joint) {
    joint.value = item.joint
    panel.value = 'pose'
  }
  if (item.kind !== 'prop' && target.value === `figure:${item.figureId}`) target.value = 'ground'
}

function restore(value: ScenePoseDocument) {
  state.value = copy(value)
  const item = selection.value
  if (!item || (item.kind === 'prop' ? !activeProp.value : !activeFigure.value)) {
    const figure = value.figures[0]
    if (figure) selectFigure(figure.id)
    else selection.value = null
  }
  group.value = group.value.filter((id) => value.figures.some((figure) => figure.id === id))
  if (!contactTargets.value.some((item) => item.value === target.value)) target.value = 'ground'
  handCamera.value = undefined
}

function replaceScene(value: ScenePoseDocument) {
  group.value = []
  selection.value = null
  restore(value)
  commit()
}

function undo() {
  if (props.busy) return
  const value = history.undo()
  if (value) restore(value)
  revision.value++
}

function redo() {
  if (props.busy) return
  const value = history.redo()
  if (value) restore(value)
  revision.value++
}

function keyboard(event: KeyboardEvent) {
  if (
    propPickerOpen.value ||
    !(event.ctrlKey || event.metaKey) ||
    (event.target as HTMLElement).matches('input, textarea')
  )
    return
  if (event.key.toLowerCase() === 'z') {
    event.preventDefault()
    if (event.shiftKey) redo()
    else undo()
  } else if (event.key.toLowerCase() === 'y') {
    event.preventDefault()
    redo()
  }
}

function modifyFigure(change: (item: SceneFigure) => void, record = true, solve = false) {
  const id = activeFigure.value?.id
  if (!id || activeFigure.value?.locked) return
  edit(
    (next) => change(next.figures.find((item) => item.id === id)!),
    record,
    solve ? [id] : undefined,
  )
}

function resetFigurePose() {
  modifyFigure(
    (figure) => {
      const standing = createFigure(figure.id, figure.name)
      figure.rotations = standing.rotations
      figure.hands = standing.hands
    },
    true,
    true,
  )
}

function toggleGroup(id: string, checked: boolean) {
  group.value = checked ? [...group.value, id] : group.value.filter((item) => item !== id)
}

function placeNewFigure(figure: SceneFigure) {
  edit((next) => {
    next.figures.push(figure)
    delete next.asset
  })
  selectFigure(figure.id)
  tool.value = 'move'
  panel.value = 'pose'
}

function addFigure() {
  if (state.value.figures.length >= sceneLimits.figures || props.busy) return
  const figure = createFigure(crypto.randomUUID(), `人物 ${state.value.figures.length + 1}`)
  const last = [...state.value.figures].sort((a, b) => b.position[0] - a.position[0])[0]
  if (last) figure.position[0] = Math.min(last.position[0] + 0.92, 100)
  placeNewFigure(figure)
}

function duplicateFigure() {
  if (!activeFigure.value || state.value.figures.length >= sceneLimits.figures || props.busy) return
  const figure = copy(activeFigure.value)
  figure.id = crypto.randomUUID()
  figure.name = title(`${figure.name.slice(0, 115)} 副本`, '人物副本')
  figure.position[0] = Math.min(figure.position[0] + 0.84, 100)
  figure.locked = false
  placeNewFigure(figure)
}

function toggleFigure(figure: SceneFigure, field: 'locked' | 'visible') {
  edit((next) => {
    const item = next.figures.find((value) => value.id === figure.id)!
    item[field] = !item[field]
  })
  if (field === 'locked' && !figure.locked) toggleGroup(figure.id, false)
}

function removeFigure() {
  const id = activeFigure.value?.id
  if (!id || activeFigure.value?.locked || state.value.figures.length < 2) return
  edit((next) => {
    next.figures = next.figures.filter((item) => item.id !== id)
    next.contacts = next.contacts.filter(
      (item) =>
        item.source.figureId !== id &&
        (item.target.kind !== 'figure' || item.target.figureId !== id),
    )
    delete next.asset
  })
  restore(state.value)
}

function moveFigure(axis: Axis, value: number) {
  const figure = activeFigure.value
  if (!figure || figure.locked) return
  const index = axisIndex[axis]
  const moved = activeGroup.value.length ? activeGroup.value : [figure.id]
  const relevant = state.value.figures.filter((item) => moved.includes(item.id))
  const min = Math.min(...relevant.map((item) => item.position[index]))
  const max = Math.max(...relevant.map((item) => item.position[index]))
  const delta = Math.max(-100 - min, Math.min(100 - max, value - figure.position[index]))
  edit(
    (next) => {
      for (const item of next.figures) if (moved.includes(item.id)) item.position[index] += delta
    },
    true,
    moved,
  )
}

function selectJoint(value: string | number) {
  if (!activeFigure.value) return
  joint.value = value as SceneJoint
  selection.value = { kind: 'figure', figureId: activeFigure.value.id, joint: joint.value }
  tool.value = 'pose'
}

function selectFinger(
  nextSide = side.value,
  nextFinger = finger.value,
  nextSegment = segment.value,
) {
  if (!activeFigure.value) return
  side.value = nextSide
  finger.value = nextFinger
  segment.value = nextSegment
  selection.value = {
    kind: 'finger',
    figureId: activeFigure.value.id,
    side: nextSide,
    finger: nextFinger,
    segment: nextSegment,
  }
  tool.value = 'pose'
}

function focusHand() {
  if (!activeFigure.value) return
  if (!handCamera.value) handCamera.value = copy(state.value.camera)
  selectFinger()
  viewport.value?.focusHand(activeFigure.value.id, side.value)
}

function chooseHand(value: Side) {
  selectFinger(value)
  if (handCamera.value) focusHand()
}

function exitFocus() {
  const camera = handCamera.value
  if (!camera) return
  edit((next) => {
    next.camera = camera
  })
  handCamera.value = undefined
}

function setView(value: CameraView | 'bottom') {
  handCamera.value = undefined
  viewport.value?.setView(value)
}

function setGrip(event: Event) {
  const amount = Number(eventInput(event).value) / 100
  const open = handPreset('open', side.value)
  const closed = handPreset('fist', side.value)
  for (const key of fingerNames) {
    for (const index of handSegments) {
      for (const axis of ['x', 'y', 'z'] as const) {
        open[key][index][axis] += (closed[key][index][axis] - open[key][index][axis]) * amount
      }
    }
  }
  modifyFigure((item) => {
    item.hands[side.value] = open
  }, false)
}

function addProp(kind: ScenePropKind) {
  if (state.value.props.length >= sceneLimits.props || props.busy) return
  const figure = activeFigure.value?.visible
    ? activeFigure.value
    : state.value.figures.find((item) => item.visible)
  const item = selection.value
  const mountingSide =
    item?.kind === 'finger'
      ? item.side
      : item?.kind === 'figure' && item.joint?.startsWith('left')
        ? 'left'
        : 'right'
  const prop = createScenePropPlacement(kind, figure, mountingSide)
  edit((next) => {
    next.props.push(prop)
    delete next.asset
  })
  propPickerOpen.value = false
  selectProp(prop.id)
}

function modifyProp(change: (item: SceneProp) => void) {
  const id = activeProp.value?.id
  if (id) edit((next) => change(next.props.find((item) => item.id === id)!), true, true)
}

function removeProp() {
  const id = activeProp.value?.id
  if (!id) return
  edit((next) => {
    next.props = next.props.filter((item) => item.id !== id)
    next.contacts = next.contacts.filter(
      (item) => item.target.kind !== 'prop' || item.target.propId !== id,
    )
  })
  restore(state.value)
}

function addContact() {
  const figure = activeFigure.value
  if (!figure || figure.locked || state.value.contacts.length >= sceneLimits.contacts || props.busy)
    return
  const next = getSnapshot()
  const current = next.figures.find((item) => item.id === figure.id)!
  const endpoint = getScenePoint(current, point.value)
  const source = { figureId: current.id, point: point.value }
  const [kind, ...targetId] = target.value.split(':')
  const id = targetId.join(':')
  let anchor: SceneContact['target']

  if (kind === 'figure') {
    if (!next.figures.some((item) => item.id === id && item.id !== current.id)) return
    anchor = { kind: 'figure', figureId: id, point: targetPoint.value }
  } else if (kind === 'prop') {
    const prop = next.props.find((item) => item.id === id)
    if (!prop) return
    const local = getScenePropContact(prop, endpoint.position, endpoint.rotation)
    local.offset[1] = getScenePropSurface(prop)
    anchor = { kind: 'prop', propId: prop.id, ...local }
  } else if (kind === 'ground') {
    const ground = setSceneGroundContact(current, point.value)
    if (!ground) {
      error.value = '这个部位够不到地面，请先调整人物位置或姿势。'
      return
    }
    anchor = { kind: 'world', ...ground }
  } else {
    anchor = { kind: 'world', ...endpoint }
  }

  next.contacts = next.contacts.filter(
    ({ source: item }) => item.figureId !== source.figureId || item.point !== source.point,
  )
  next.contacts.push({ id: crypto.randomUUID(), source, target: anchor })
  delete next.asset
  solveSceneContacts(next)
  state.value = next
  commit()
}

function contactDescription(contact: SceneContact) {
  const source = state.value.figures.find((item) => item.id === contact.source.figureId)
  const from = `${source?.name ?? '人物'} · ${pointLabels[contact.source.point]}`
  const item = contact.target
  if (item.kind === 'figure') {
    const targetFigure = state.value.figures.find((figure) => figure.id === item.figureId)
    return `${from} → ${targetFigure?.name ?? '人物'} · ${pointLabels[item.point]}`
  }
  if (item.kind === 'prop') {
    const targetProp = state.value.props.find((prop) => prop.id === item.propId)
    return `${from} → ${targetProp ? scenePropDefinitions[targetProp.kind].label : '道具'}`
  }
  return `${from} → ${Math.abs(item.position[1]) < 0.005 ? '地面' : '固定点'}`
}

function removeContact(id: string) {
  edit((next) => {
    next.contacts = next.contacts.filter((item) => item.id !== id)
  })
}

function findBalance() {
  const figure = activeFigure.value
  const lock = support.value
  if (!figure || !lock || figure.locked || props.busy) return
  const next = getSnapshot()
  if (!alignSceneBalance(next, figure.id, lock.source.point)) {
    notice.value = '当前位置没有合适的重心调整，试试移动悬空腿或上半身。'
    return
  }
  state.value = next
  commit()
}

function saveView() {
  if (state.value.views.length >= sceneLimits.views) return
  const id = crypto.randomUUID()
  edit((next) => {
    next.views.push({
      id,
      name: title(viewName.value, `镜头 ${next.views.length + 1}`),
      camera: copy(next.camera),
      ratio: next.ratio,
    })
  })
  viewName.value = ''
}

function applyView(id: string) {
  const view = state.value.views.find((item) => item.id === id)
  if (!view) return
  handCamera.value = undefined
  edit((next) => {
    next.camera = copy(view.camera)
    next.ratio = view.ratio
  })
}

function removeView(id: string) {
  edit((next) => {
    next.views = next.views.filter((item) => item.id !== id)
  })
}

function addExtractedScene(scene: ScenePoseDocument) {
  if (!scene.figures.length) return false
  if (
    state.value.figures.length + scene.figures.length > sceneLimits.figures ||
    state.value.props.length + scene.props.length > sceneLimits.props ||
    state.value.contacts.length + scene.contacts.length > sceneLimits.contacts
  ) {
    error.value = '场景容量不足，请删除一些现有对象，或将结果打开为新场景。'
    return false
  }
  const appended = copy(scene)
  const ids = new Map<string, string>()
  for (const item of [...appended.figures, ...appended.props]) {
    ids.set(item.id, crypto.randomUUID())
    item.id = ids.get(item.id)!
  }
  for (const item of appended.contacts) {
    item.id = crypto.randomUUID()
    item.source.figureId = ids.get(item.source.figureId)!
    if (item.target.kind === 'figure') item.target.figureId = ids.get(item.target.figureId)!
    if (item.target.kind === 'prop') item.target.propId = ids.get(item.target.propId)!
  }
  const lastX = Math.max(...state.value.figures.map((item) => item.position[0]))
  const firstX = Math.min(...appended.figures.map((item) => item.position[0]))
  const lastImportedX = Math.max(...appended.figures.map((item) => item.position[0]))
  const shift = Math.max(0, Math.min(100 - lastImportedX, lastX - firstX + 0.9))
  for (const item of [...appended.figures, ...appended.props]) {
    item.position[0] = Math.min(100, item.position[0] + shift)
  }
  for (const item of appended.contacts) {
    if (item.target.kind === 'world')
      item.target.position[0] = Math.min(100, item.target.position[0] + shift)
  }
  edit((next) => {
    next.figures.push(...appended.figures)
    next.props.push(...appended.props)
    next.contacts.push(...appended.contacts)
    delete next.asset
  })
  selectFigure(appended.figures[0]!.id)
  setView('three-quarter')
  return true
}

function applyExtractedFigure(figure: SceneFigure) {
  if (!activeFigure.value || activeFigure.value.locked || props.busy) return false
  modifyFigure(
    (item) => {
      item.rotation = copy(figure.rotation)
      item.rotations = copy(figure.rotations)
      item.hands = copy(figure.hands)
    },
    true,
    true,
  )
  return true
}

function applyExtractedHand(hand: HandPose, to = side.value, from = to) {
  if (!activeFigure.value || activeFigure.value.locked || props.busy) return false
  const next = copy(hand)
  if (to !== from) {
    for (const name of fingerNames) {
      for (const rotation of next[name]) {
        rotation.y *= -1
        rotation.z *= -1
      }
    }
  }
  modifyFigure((item) => {
    item.hands[to] = next
  })
  return true
}

function saveFigure() {
  if (props.busy || !activeFigure.value) return
  const figure = copy(activeFigure.value)
  const scene = createScene(figure.name)
  figure.position = [0, figure.position[1], 0]
  figure.visible = true
  figure.locked = false
  scene.figures = [figure]
  scene.asset = { kind: 'figure' }
  scene.grid = false
  emit('savePart', scene)
}

async function importDocument(event: Event) {
  const input = eventInput(event)
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const request = ++readingFile
  try {
    if (file.size > sceneLimits.bytes) throw Error('姿势文件超过允许的大小。')
    const scene = parseSceneDocument(await file.text())
    if (request !== readingFile) return
    replaceScene(scene)
    notice.value = '姿势文件已打开，可继续编辑。'
  } catch (cause) {
    if (request === readingFile)
      error.value = cause instanceof Error ? cause.message : '无法读取姿势文件。'
  }
}

function downloadDocument() {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(getSnapshot())], { type: 'application/json' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = `依墨-${state.value.name.replace(/[<>:"/\\|?*]/g, '-')}.json`
  link.click()
  downloads.set(
    url,
    setTimeout(() => {
      URL.revokeObjectURL(url)
      downloads.delete(url)
    }, 1000),
  )
}

onUnmounted(() => {
  readingFile++
  for (const [url, timer] of downloads) {
    clearTimeout(timer)
    URL.revokeObjectURL(url)
  }
})

defineExpose({
  getSnapshot,
  getActiveFigureId: () => activeFigure.value?.id,
  replaceScene,
  addExtractedScene,
  applyExtractedFigure,
  applyExtractedHand,
})
useErrorToast(error)
useInfoToast(notice)
</script>

<template>
  <section
    class="scene-editor"
    :class="{ 'scene-editor-compact': compact }"
    aria-label="三维姿势编辑器"
    @keydown="keyboard"
  >
    <header class="scene-toolbar">
      <label class="scene-title">
        <span>场景名称</span>
        <input
          :value="state.name"
          :disabled="busy"
          maxlength="120"
          @change="
            edit((next) => {
              next.name = title(eventInput($event).value, '未命名姿势')
              eventInput($event).value = next.name
            })
          "
        />
      </label>
      <div class="scene-tool-group" role="group" aria-label="画布操作">
        <button
          v-for="item in tools"
          :key="item.id"
          type="button"
          :aria-pressed="tool === item.id"
          :disabled="busy"
          @click="tool = item.id"
        >
          <component :is="item.icon" />{{ item.label }}
        </button>
      </div>
      <div class="scene-toolbar-actions">
        <button
          class="icon-button"
          type="button"
          aria-label="撤销"
          title="撤销"
          :disabled="busy || !canUndo"
          @click="undo"
        >
          <IconArrowBackUp />
        </button>
        <button
          class="icon-button"
          type="button"
          aria-label="重做"
          title="重做"
          :disabled="busy || !canRedo"
          @click="redo"
        >
          <IconArrowForwardUp />
        </button>
        <button
          class="button small secondary"
          type="button"
          :disabled="busy"
          @click="emit('browse')"
        >
          从图库选
        </button>
        <button
          class="button small secondary"
          type="button"
          :disabled="busy"
          @click="emit('photo')"
        >
          <IconPhoto />从图片提取
        </button>
        <button
          class="icon-button boxed"
          type="button"
          aria-label="导入姿势文件"
          title="导入姿势文件"
          :disabled="busy"
          @click="upload?.click()"
        >
          <IconUpload />
        </button>
        <button
          class="icon-button boxed"
          type="button"
          aria-label="下载姿势文件"
          title="下载姿势文件"
          :disabled="busy"
          @click="downloadDocument"
        >
          <IconDownload />
        </button>
        <input
          ref="upload"
          hidden
          type="file"
          accept="application/json,.json"
          @change="importDocument"
        />
      </div>
    </header>

    <div class="scene-workspace">
      <aside class="scene-outliner" aria-label="场景对象">
        <div class="scene-section-title scene-figures-title">
          <h2>
            人物 <small>{{ state.figures.length }}</small>
          </h2>
          <button
            class="icon-button"
            type="button"
            aria-label="添加人物"
            title="添加人物"
            :disabled="busy || state.figures.length >= sceneLimits.figures"
            @click="addFigure"
          >
            <IconPlus />
          </button>
        </div>
        <ul class="scene-object-list">
          <li
            v-for="item in state.figures"
            :key="item.id"
            :data-active="activeFigure?.id === item.id"
          >
            <button
              class="scene-object-name"
              type="button"
              :aria-pressed="activeFigure?.id === item.id"
              :title="item.name"
              :disabled="busy"
              @click="selectFigure(item.id)"
            >
              {{ item.name }}
            </button>
            <button
              class="scene-mini-button"
              type="button"
              :aria-label="`${item.visible ? '隐藏' : '显示'} ${item.name}`"
              :title="item.visible ? '隐藏' : '显示'"
              :disabled="busy"
              @click="toggleFigure(item, 'visible')"
            >
              <component :is="item.visible ? IconEye : IconEyeOff" />
            </button>
            <button
              class="scene-mini-button"
              type="button"
              :aria-label="`${item.locked ? '解锁' : '锁定'} ${item.name}`"
              :title="item.locked ? '解锁' : '锁定'"
              :disabled="busy"
              @click="toggleFigure(item, 'locked')"
            >
              <component :is="item.locked ? IconLock : IconLockOpen" />
            </button>
            <label class="scene-group-check" :title="`组合移动 ${item.name}`">
              <input
                type="checkbox"
                :aria-label="`组合移动 ${item.name}`"
                :checked="group.includes(item.id)"
                :disabled="busy || item.locked"
                @change="toggleGroup(item.id, eventInput($event).checked)"
              />
              <span aria-hidden="true"></span>
            </label>
          </li>
        </ul>
        <div v-if="activeFigure" class="scene-object-actions">
          <button
            class="icon-button"
            type="button"
            aria-label="复制人物"
            title="复制人物"
            :disabled="busy || state.figures.length >= sceneLimits.figures"
            @click="duplicateFigure"
          >
            <IconCopy />
          </button>
          <button
            class="icon-button scene-danger"
            type="button"
            aria-label="删除人物"
            title="删除人物"
            :disabled="busy || activeFigure.locked || state.figures.length < 2"
            @click="removeFigure"
          >
            <IconTrash />
          </button>
        </div>

        <div class="scene-section-title scene-props-title">
          <h2>
            道具 <small>{{ state.props.length }}</small>
          </h2>
        </div>
        <ul v-if="state.props.length" class="scene-object-list scene-prop-list">
          <li
            v-for="(item, index) in state.props"
            :key="item.id"
            :data-active="activeProp?.id === item.id"
          >
            <button
              type="button"
              class="scene-object-name"
              :aria-pressed="activeProp?.id === item.id"
              :disabled="busy"
              @click="selectProp(item.id)"
            >
              <IconBox />{{ scenePropDefinitions[item.kind].label }} {{ index + 1 }}
            </button>
          </li>
        </ul>
        <div class="scene-prop-add">
          <button
            class="button secondary small"
            type="button"
            aria-haspopup="dialog"
            :disabled="busy || state.props.length >= sceneLimits.props"
            @click="propPickerOpen = true"
          >
            <IconPlus aria-hidden="true" />添加道具
          </button>
        </div>
      </aside>

      <div class="scene-stage">
        <div class="scene-stage-card">
          <div class="scene-stage-toolbar">
            <span class="scene-stage-mode"
              >{{ modes.find((item) => item.value === state.renderMode)?.label }} ·
              {{ state.figures.filter((item) => item.visible).length }} 人</span
            >
            <div role="group" aria-label="镜头缩放">
              <button
                class="icon-button"
                type="button"
                aria-label="缩小画面"
                :disabled="busy"
                @click="viewport?.zoom(0.85)"
              >
                <IconMinus />
              </button>
              <button
                class="icon-button"
                type="button"
                aria-label="放大画面"
                :disabled="busy"
                @click="viewport?.zoom(1.18)"
              >
                <IconPlus />
              </button>
            </div>
          </div>
          <div class="scene-stage-viewport" :inert="busy">
            <SceneViewport
              ref="viewport"
              :state="state"
              :selection="selection"
              :tool="tool"
              :balance="balance"
              :group="activeGroup"
              @select="selectViewport"
              @change="changeViewport"
              @commit="commit"
            />
          </div>
          <div class="scene-view-rail" role="group" aria-label="快速视角">
            <button
              v-for="item in viewOptions"
              :key="item.value"
              type="button"
              :disabled="busy"
              @click="setView(item.value)"
            >
              {{ item.label }}
            </button>
            <button v-if="handCamera" type="button" :disabled="busy" @click="exitFocus">
              退出手部近景
            </button>
          </div>
        </div>
        <p class="scene-stage-note">
          {{
            tool === 'move'
              ? '拖动选中的人物或道具。勾选多个人物可以一起移动。'
              : tool === 'pose'
                ? '点选关节进行精调，拖动手脚控制点摆姿。'
                : '拖动画布转动镜头，滚动缩放。'
          }}
        </p>
        <details v-if="referenceImage" class="scene-reference" open>
          <summary>对照原图</summary>
          <div class="scene-reference-inner">
            <img :src="referenceImage" alt="姿势提取原图" />
            <ul v-if="referenceNotes?.length" aria-label="提取提示">
              <li v-for="(note, index) in referenceNotes" :key="index">{{ note }}</li>
            </ul>
          </div>
        </details>
      </div>

      <aside class="scene-inspector" aria-label="场景设置">
        <template v-if="activeProp">
          <div class="scene-section-title">
            <h2>{{ scenePropDefinitions[activeProp.kind].label }}</h2>
            <button
              class="icon-button scene-danger"
              type="button"
              aria-label="移除道具"
              title="移除道具"
              :disabled="busy"
              @click="removeProp"
            >
              <IconTrash />
            </button>
          </div>
          <div class="scene-inspector-fields">
            <SceneAxes
              label="道具位置 · 米"
              :values="activeProp.position"
              :range="[-100, 100]"
              :step="0.05"
              :disabled="busy"
              @change="
                (axis, value) =>
                  modifyProp((item) => {
                    item.position[axisIndex[axis]] = value
                  })
              "
            />
            <SceneAxes
              label="道具旋转 · 角度"
              :values="activeProp.rotation"
              :disabled="busy"
              @change="
                (axis, value) =>
                  modifyProp((item) => {
                    item.rotation[axis] = value
                  })
              "
            />
            <SceneAxes
              label="道具缩放"
              :values="activeProp.scale"
              :range="[0.1, 10]"
              :step="0.05"
              :disabled="busy"
              @change="
                (axis, value) =>
                  modifyProp((item) => {
                    item.scale[axisIndex[axis]] = value
                  })
              "
            />
          </div>
        </template>
        <template v-else>
          <div class="scene-tool-group scene-inspector-tabs" role="group" aria-label="编辑面板">
            <button
              v-for="item in panels"
              :key="item.id"
              type="button"
              :aria-pressed="panel === item.id"
              :disabled="busy || (!activeFigure && item.id !== 'camera')"
              @click="panel = item.id"
            >
              {{ item.label }}
            </button>
          </div>

          <div v-if="panel === 'pose' && activeFigure" class="scene-inspector-fields">
            <label class="scene-field">
              <span>人物名称</span>
              <input
                :value="activeFigure.name"
                maxlength="120"
                :disabled="busy || activeFigure.locked"
                @change="
                  modifyFigure((item) => {
                    item.name = title(eventInput($event).value, item.name)
                    eventInput($event).value = item.name
                  })
                "
              />
            </label>
            <SceneAxes
              :label="groupNote"
              :values="activeFigure.position"
              :range="[-100, 100]"
              :step="0.05"
              :disabled="busy || activeFigure.locked"
              @change="moveFigure"
            />
            <SceneAxes
              label="整体旋转 · 角度"
              :values="activeFigure.rotation"
              :disabled="busy || activeFigure.locked"
              @change="
                (axis, value) =>
                  modifyFigure(
                    (item) => {
                      item.rotation[axis] = value
                    },
                    true,
                    true,
                  )
              "
            />
            <label class="scene-inline-field">
              <span>人物大小</span>
              <input
                type="number"
                :value="Number(activeFigure.scale.toFixed(3))"
                min="0.25"
                max="4"
                step="0.05"
                :disabled="busy || activeFigure.locked"
                @change="
                  modifyFigure(
                    (item) => {
                      item.scale = numberValue($event, item.scale, 0.25, 4)
                    },
                    true,
                    true,
                  )
                "
              />
            </label>
            <details class="scene-details">
              <summary>身体比例</summary>
              <label v-for="key in proportionKeys" :key="key" class="scene-inline-field">
                <span>{{ proportionLabels[key] }}</span>
                <input
                  type="number"
                  :value="Number(activeFigure.proportions[key].toFixed(3))"
                  min="0.5"
                  max="1.75"
                  step="0.05"
                  :disabled="busy || activeFigure.locked"
                  @change="
                    modifyFigure(
                      (item) => {
                        item.proportions[key] = numberValue(
                          $event,
                          item.proportions[key],
                          0.5,
                          1.75,
                        )
                      },
                      true,
                      true,
                    )
                  "
                />
              </label>
            </details>
            <div class="scene-field scene-divider">
              <span>关节</span>
              <StudioSelect
                :model-value="joint"
                label="选择身体关节"
                :options="joints.map((value) => ({ value, label: limbLabels[value] }))"
                :disabled="busy"
                @update:model-value="selectJoint"
              />
            </div>
            <SceneAxes
              :label="limbLabels[joint]"
              :values="activeFigure.rotations[joint]"
              :labels="motionLabels"
              suffix="°"
              slider
              :disabled="busy || activeFigure.locked"
              @preview="
                (axis, value) =>
                  modifyFigure(
                    (item) => {
                      item.rotations[joint][axis] = value
                    },
                    false,
                    joint !== 'leftWrist' &&
                      joint !== 'rightWrist' &&
                      joint !== 'leftAnkle' &&
                      joint !== 'rightAnkle',
                  )
              "
              @commit="commit"
            />
            <div class="scene-actions-line">
              <button
                class="button quiet small"
                type="button"
                :disabled="busy || activeFigure.locked"
                @click="modifyFigure(mirrorFigurePose, true, true)"
              >
                镜像姿势
              </button>
              <button
                class="button quiet small"
                type="button"
                :disabled="busy || activeFigure.locked"
                @click="resetFigurePose"
              >
                重置关节
              </button>
              <button
                class="button secondary small"
                type="button"
                :disabled="busy || activeFigure.locked"
                @click="
                  modifyFigure((item) => {
                    lookSceneHeadAt(item, state.camera.position)
                  })
                "
              >
                头部朝镜头
              </button>
              <button class="button quiet small" type="button" :disabled="busy" @click="saveFigure">
                另存人物
              </button>
            </div>
            <div v-if="balance" class="scene-balance">
              <span
                ><i :data-supported="balance.supported"></i
                >{{ balance.supported ? '重心在支撑范围内' : '重心偏出支撑范围' }}</span
              >
              <button
                class="text-button"
                type="button"
                :disabled="busy || activeFigure.locked"
                @click="findBalance"
              >
                辅助找平衡
              </button>
            </div>
          </div>

          <div v-else-if="panel === 'hand' && activeFigure" class="scene-inspector-fields">
            <div class="scene-hand-heading">
              <div class="scene-tool-group" role="group" aria-label="选择左右手">
                <button
                  v-for="key in ['left', 'right'] as const"
                  :key="key"
                  type="button"
                  :aria-pressed="side === key"
                  :disabled="busy"
                  @click="chooseHand(key)"
                >
                  {{ sideLabel[key] }}
                </button>
              </div>
              <button
                class="button small secondary"
                type="button"
                :disabled="busy || !activeFigure.visible"
                @click="focusHand"
              >
                手部近景
              </button>
            </div>
            <div class="scene-field">
              <span>手势预设</span>
              <StudioSelect
                model-value=""
                placeholder="选择手势"
                label="手势预设"
                :options="handPresets"
                :disabled="busy || activeFigure.locked"
                @update:model-value="
                  (value) =>
                    modifyFigure((item) => {
                      item.hands[side] = handPreset(value as HandPresetId, side)
                    })
                "
              />
            </div>
            <label class="scene-grip">
              <span
                >握合程度 <small>{{ gripAmount }}%</small></span
              >
              <input
                type="range"
                :value="gripAmount"
                min="0"
                max="100"
                step="1"
                :disabled="busy || activeFigure.locked"
                @input="setGrip"
                @change="commit"
              />
            </label>
            <div class="scene-divider scene-inspector-fields">
              <div class="scene-tool-group scene-finger-tabs" role="group" aria-label="逐指编辑">
                <button
                  v-for="key in fingerNames"
                  :key="key"
                  type="button"
                  :aria-pressed="finger === key"
                  :disabled="busy"
                  @click="selectFinger(side, key)"
                >
                  {{ fingerprintLabels[key] }}
                </button>
              </div>
              <div class="scene-tool-group" role="group" aria-label="选择手指关节">
                <button
                  v-for="(label, index) in ['指根', '中节', '指尖']"
                  :key="label"
                  type="button"
                  :aria-pressed="segment === index"
                  :disabled="busy"
                  @click="selectFinger(side, finger, handSegments[index]!)"
                >
                  {{ label }}
                </button>
              </div>
              <SceneAxes
                :label="`${sideLabel[side]} · ${fingerprintLabels[finger]}`"
                :values="activeFigure.hands[side][finger][segment]"
                :labels="handMotionLabels"
                suffix="°"
                slider
                :disabled="busy || activeFigure.locked"
                @preview="
                  (axis, value) =>
                    modifyFigure((item) => {
                      item.hands[side][finger][segment][axis] = value
                    }, false)
                "
                @commit="commit"
              />
              <div class="scene-field">
                <span>手腕</span>
                <SceneAxes
                  :label="`${sideLabel[side]}手腕角度`"
                  :values="activeFigure.rotations[`${side}Wrist`]"
                  :disabled="busy || activeFigure.locked"
                  @change="
                    (axis, value) =>
                      modifyFigure((item) => {
                        item.rotations[`${side}Wrist`][axis] = value
                      })
                  "
                />
              </div>
            </div>
          </div>

          <div v-else-if="panel === 'contact' && activeFigure" class="scene-inspector-fields">
            <div class="scene-field">
              <span>{{ activeFigure.name }}的接触部位</span>
              <StudioSelect
                v-model="point"
                label="人物的接触部位"
                :options="contactPoints"
                :disabled="busy || activeFigure.locked"
              />
            </div>
            <div class="scene-field">
              <span>接触目标</span>
              <StudioSelect
                v-model="target"
                label="接触目标"
                :options="contactTargets"
                :disabled="busy || activeFigure.locked"
              />
            </div>
            <div v-if="target.startsWith('figure:')" class="scene-field">
              <span>对方部位</span>
              <StudioSelect
                v-model="targetPoint"
                label="对方的接触部位"
                :options="contactPoints"
                :disabled="busy || activeFigure.locked"
              />
            </div>
            <button
              class="button secondary small scene-fit-button"
              type="button"
              :disabled="
                busy || activeFigure.locked || state.contacts.length >= sceneLimits.contacts
              "
              @click="addContact"
            >
              <IconPlus />添加接触点
            </button>
            <ul v-if="relatedContacts.length" class="scene-contact-list">
              <li v-for="item in relatedContacts" :key="item.id">
                <span>{{ contactDescription(item) }}</span>
                <button
                  class="icon-button"
                  type="button"
                  :aria-label="`移除接触点 ${contactDescription(item)}`"
                  title="移除接触点"
                  :disabled="busy"
                  @click="removeContact(item.id)"
                >
                  <IconTrash />
                </button>
              </li>
            </ul>
            <div v-if="balance" class="scene-balance">
              <span
                ><i :data-supported="balance.supported"></i
                >{{ balance.supported ? '重心在支撑范围内' : '重心偏出支撑范围' }}</span
              >
              <button
                class="text-button"
                type="button"
                :disabled="busy || activeFigure.locked"
                @click="findBalance"
              >
                辅助找平衡
              </button>
            </div>
          </div>

          <div v-else-if="panel === 'camera'" class="scene-inspector-fields">
            <div class="scene-field">
              <span>画幅 · {{ exportSizes[state.ratio].join(' × ') }}</span>
              <StudioSelect
                :model-value="state.ratio"
                label="画幅"
                :options="ratios"
                :disabled="busy"
                @update:model-value="
                  (value) =>
                    edit((item) => {
                      item.ratio = value as ScenePoseDocument['ratio']
                    })
                "
              />
            </div>
            <div class="scene-field">
              <span>参考图样式</span>
              <StudioSelect
                :model-value="state.renderMode"
                label="参考图样式"
                :options="modes"
                :disabled="busy"
                @update:model-value="
                  (value) =>
                    edit((item) => {
                      item.renderMode = value as ScenePoseDocument['renderMode']
                    })
                "
              />
            </div>
            <div class="scene-field">
              <span>背景</span>
              <StudioSelect
                :model-value="state.background"
                label="背景"
                :options="backgrounds"
                :disabled="busy || state.renderMode === 'depth'"
                @update:model-value="
                  (value) =>
                    edit((item) => {
                      item.background = value as ScenePoseDocument['background']
                    })
                "
              />
            </div>
            <StudioCheck
              :model-value="state.grid"
              :disabled="busy"
              @update:model-value="
                (value) =>
                  edit((item) => {
                    item.grid = value
                  })
              "
              >显示地面网格</StudioCheck
            >
            <details class="scene-details">
              <summary>精调镜头</summary>
              <SceneAxes
                label="镜头位置 · 米"
                :values="state.camera.position"
                :range="[-100, 100]"
                :step="0.05"
                :disabled="busy"
                @change="
                  (axis, value) =>
                    edit((item) => {
                      item.camera.position[axisIndex[axis]] = value
                    })
                "
              />
              <SceneAxes
                label="观察目标 · 米"
                :values="state.camera.target"
                :range="[-100, 100]"
                :step="0.05"
                :disabled="busy"
                @change="
                  (axis, value) =>
                    edit((item) => {
                      item.camera.target[axisIndex[axis]] = value
                    })
                "
              />
            </details>
            <label class="scene-field scene-divider">
              <span>镜头名称</span>
              <input
                v-model="viewName"
                placeholder="例如：合照正面"
                maxlength="120"
                :disabled="busy"
                @keydown.enter.prevent="saveView"
              />
            </label>
            <button
              class="button secondary small scene-fit-button"
              type="button"
              :disabled="busy || state.views.length >= sceneLimits.views"
              @click="saveView"
            >
              保存当前镜头
            </button>
            <ul v-if="state.views.length" class="scene-contact-list">
              <li v-for="item in state.views" :key="item.id">
                <button
                  type="button"
                  class="scene-object-name"
                  :title="item.name"
                  :disabled="busy"
                  @click="applyView(item.id)"
                >
                  {{ item.name }}
                </button>
                <button
                  class="icon-button"
                  type="button"
                  :aria-label="`删除镜头 ${item.name}`"
                  title="删除镜头"
                  :disabled="busy"
                  @click="removeView(item.id)"
                >
                  <IconTrash />
                </button>
              </li>
            </ul>
          </div>
        </template>
      </aside>
    </div>

    <footer v-if="showActions" class="scene-footer">
      <button
        class="button secondary"
        type="button"
        :disabled="busy || !canUseScene"
        @click="emit('export', getSnapshot())"
      >
        下载参考图
      </button>
      <button
        class="button secondary"
        type="button"
        :disabled="busy || !canUseScene"
        @click="emit('save', getSnapshot())"
      >
        保存场景
      </button>
      <button
        class="button primary"
        type="button"
        :disabled="busy || !canUseScene"
        @click="emit('use', getSnapshot())"
      >
        用于创作
      </button>
    </footer>
    <PosePropPicker v-if="propPickerOpen" @select="addProp" @close="propPickerOpen = false" />
  </section>
</template>

<style scoped>
.scene-editor {
  container: pose-scene / inline-size;
  width: 100%;
  min-width: 0;
  align-self: flex-start;
  overflow: clip;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--white);
  box-shadow: var(--surface-shadow);
}

.scene-toolbar,
.scene-toolbar-actions,
.scene-section-title,
.scene-stage-toolbar,
.scene-stage-toolbar > div,
.scene-actions-line,
.scene-footer {
  display: flex;
  align-items: center;
  gap: 6px;
}

.scene-toolbar {
  flex-wrap: wrap;
  gap: 9px 16px;
  padding: 12px 15px;
  border-bottom: 1px solid var(--line);
  background: var(--canvas);
}

.scene-toolbar-actions {
  flex-wrap: wrap;
  margin-inline-start: auto;
}

.scene-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 8px;
  color: var(--muted);
  font-size: 12px;
}

.scene-title > span {
  white-space: nowrap;
}

.scene-title input,
.scene-field input,
.scene-inline-field input {
  min-width: 0;
  width: 100%;
  height: 35px;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: var(--button-small-radius);
  background: var(--white);
  color: var(--ink);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.scene-title input {
  width: clamp(100px, 19cqi, 190px);
  font-weight: 550;
}

.scene-tool-group {
  display: inline-flex;
  width: fit-content;
  max-width: 100%;
  align-items: stretch;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  background: var(--panel);
}

.scene-tool-group button {
  display: inline-flex;
  min-height: 31px;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 2px 9px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--muted);
  font-size: 12px;
  font-weight: 550;
  white-space: nowrap;
}

.scene-tool-group button svg {
  width: 15px;
  height: 15px;
}

.scene-tool-group button[aria-pressed='true'] {
  background: var(--white);
  color: var(--accent);
  box-shadow: var(--surface-shadow);
}

.scene-tool-group button:hover:not(:disabled):not([aria-pressed='true']) {
  background: var(--accent-tint);
  color: var(--ink);
}

.scene-workspace {
  display: grid;
  min-width: 0;
  grid-template-columns: minmax(143px, 17%) minmax(0, 1fr) minmax(240px, 26%);
  align-items: stretch;
}

.scene-outliner,
.scene-inspector,
.scene-stage {
  min-width: 0;
  padding: 13px;
}

.scene-outliner,
.scene-inspector {
  background: var(--white);
}

.scene-outliner {
  border-inline-end: 1px solid var(--line);
}

.scene-inspector {
  border-inline-start: 1px solid var(--line);
}

.scene-section-title {
  min-height: 32px;
  justify-content: space-between;
  margin-bottom: 5px;
}

.scene-section-title h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 650;
}

.scene-section-title small {
  margin-inline-start: 3px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 450;
  font-variant-numeric: tabular-nums;
}

.scene-object-list,
.scene-contact-list {
  display: grid;
  gap: 3px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.scene-object-list {
  max-height: 220px;
  overflow-y: auto;
  scrollbar-width: thin;
}

.scene-object-list li,
.scene-contact-list li {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 2px;
  border: 1px solid transparent;
  border-radius: var(--button-small-radius);
}

.scene-object-list li[data-active='true'] {
  border-color: var(--focus-border);
  background: var(--accent-tint);
}

.scene-object-name {
  flex: 1;
  min-width: 0;
  min-height: 35px;
  overflow: hidden;
  padding: 4px 5px 4px 7px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--ink);
  font-size: 12px;
  text-align: start;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.scene-object-name:hover:not(:disabled) {
  background: var(--panel);
}

.scene-object-name[aria-pressed='true'] {
  color: var(--accent);
  font-weight: 650;
}

.scene-object-name svg {
  width: 14px;
  height: 14px;
  margin-inline-end: 5px;
  vertical-align: text-bottom;
}

.scene-mini-button,
.scene-group-check {
  display: grid;
  width: 24px;
  min-height: 30px;
  flex: 0 0 24px;
  place-items: center;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--muted);
}

.scene-mini-button:hover:not(:disabled),
.scene-group-check:hover {
  background: var(--white);
  color: var(--ink);
}

.scene-mini-button svg {
  width: 14px;
  height: 14px;
}

.scene-group-check {
  position: relative;
  cursor: pointer;
}

.scene-group-check input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: inherit;
}

.scene-group-check span {
  width: 13px;
  height: 13px;
  border: 1px solid var(--muted);
  border-radius: 4px;
  color: var(--white);
  pointer-events: none;
}

.scene-group-check input:checked + span {
  border-color: var(--accent);
  background: var(--accent);
}

.scene-group-check input:checked + span::after {
  display: block;
  width: 3px;
  height: 6px;
  margin: 1px auto;
  transform: rotate(40deg);
  border-inline-end: 1px solid currentColor;
  border-block-end: 1px solid currentColor;
  content: '';
}

.scene-group-check input:focus-visible + span::before {
  position: absolute;
  inset: auto calc(50% - 5px) -5px;
  height: 2px;
  border-radius: 2px;
  background: var(--accent);
  content: '';
}

.scene-group-check input:disabled + span {
  opacity: 0.45;
}

.scene-object-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}

.scene-section-title .icon-button,
.scene-object-actions .icon-button,
.scene-contact-list .icon-button,
.scene-stage-toolbar .icon-button {
  width: 31px;
  height: 31px;
  min-height: 31px;
  flex-basis: 31px;
}

.scene-section-title .icon-button svg,
.scene-object-actions .icon-button svg,
.scene-contact-list .icon-button svg,
.scene-stage-toolbar .icon-button svg {
  width: 15px;
  height: 15px;
}

.scene-props-title {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}

.scene-prop-add {
  margin-top: 7px;
}

.scene-prop-add .button {
  width: 100%;
  justify-content: center;
  white-space: nowrap;
}

.scene-danger:hover:not(:disabled) {
  color: var(--danger);
}

.scene-stage {
  background: var(--canvas);
}

.scene-stage-card {
  overflow: clip;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: var(--white);
}

.scene-stage-toolbar {
  min-height: 43px;
  justify-content: space-between;
  padding: 4px 8px 4px 11px;
  border-bottom: 1px solid var(--line);
}

.scene-stage-mode {
  color: var(--muted);
  font-size: 12px;
  font-weight: 550;
}

.scene-stage-viewport {
  height: clamp(330px, 56dvh, 660px);
}

.scene-editor-compact .scene-stage-viewport {
  height: clamp(300px, 48dvh, 520px);
}

.scene-view-rail {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  padding: 5px 6px;
  border-top: 1px solid var(--line);
}

.scene-view-rail button {
  min-height: 31px;
  padding: 4px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--muted);
  font-size: 11px;
}

.scene-view-rail button:hover:not(:disabled) {
  background: var(--accent-tint);
  color: var(--accent);
}

.scene-stage-note {
  margin: 8px 2px 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.55;
}

.scene-reference {
  margin-top: 12px;
  padding: 7px 10px 9px;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  background: var(--white);
}

.scene-reference summary,
.scene-details summary {
  width: fit-content;
  padding: 4px 0;
  cursor: pointer;
  font-size: 12px;
  font-weight: 550;
}

.scene-reference-inner {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(140px, 100%), 1fr));
  gap: 9px;
  align-items: start;
  margin-top: 7px;
}

.scene-reference-inner img {
  width: 100%;
  max-height: 240px;
  border-radius: 6px;
  background: var(--panel);
  object-fit: contain;
}

.scene-reference-inner ul {
  margin: 0;
  padding: 0 0 0 16px;
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}

.scene-inspector-tabs {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 12px;
}

.scene-inspector-tabs button,
.scene-finger-tabs button {
  padding-inline: 3px;
}

.scene-inspector-fields {
  display: grid;
  min-width: 0;
  gap: 10px;
}

.scene-field {
  display: grid;
  min-width: 0;
  gap: 5px;
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.scene-inline-field,
.scene-hand-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
}

.scene-hand-heading {
  flex-wrap: wrap;
}

.scene-inline-field input {
  width: 78px;
}

.scene-details {
  min-width: 0;
}

.scene-details[open] > :not(summary) {
  margin-top: 8px;
}

.scene-divider {
  padding-top: 10px;
  border-top: 1px solid var(--line);
}

.scene-actions-line {
  flex-wrap: wrap;
}

.scene-fit-button {
  justify-self: start;
  max-width: 100%;
  white-space: normal;
}

.scene-balance {
  display: grid;
  justify-items: start;
  gap: 2px;
  padding: 8px 9px;
  border-radius: var(--button-small-radius);
  background: var(--panel);
  font-size: 12px;
}

.scene-balance span {
  display: flex;
  align-items: center;
  gap: 6px;
}

.scene-balance span i {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: var(--danger);
}

.scene-balance span i[data-supported='true'] {
  background: var(--success);
}

.scene-balance .text-button {
  padding: 3px 1px;
  font-size: 12px;
}

.scene-grip {
  display: grid;
  gap: 4px;
  font-size: 12px;
}

.scene-grip > span {
  display: flex;
  justify-content: space-between;
  gap: 5px;
}

.scene-grip small {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}

.scene-grip input {
  width: 100%;
  min-height: 25px;
  margin: 0;
  accent-color: var(--primary);
}

.scene-finger-tabs {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(5, minmax(0, 1fr));
}

.scene-contact-list li {
  min-height: 35px;
  padding: 2px 2px 2px 4px;
  border-color: var(--line);
  color: var(--muted);
  font-size: 11px;
}

.scene-contact-list li > span {
  flex: 1;
  padding-inline-start: 3px;
  overflow-wrap: anywhere;
}

.scene-footer {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 15px;
  border-top: 1px solid var(--line);
  background: var(--canvas);
}

@container pose-scene (max-width: 880px) {
  .scene-workspace {
    grid-template-columns: minmax(0, 1fr) minmax(232px, 28%);
  }

  .scene-outliner {
    display: grid;
    grid-column: 1 / -1;
    grid-template-columns: auto minmax(120px, 1fr) auto auto minmax(100px, 0.5fr) auto;
    grid-template-areas: 'people figures actions props items add';
    align-items: start;
    gap: 5px 9px;
    padding-block: 7px;
    border-inline-end: 0;
    border-bottom: 1px solid var(--line);
  }

  .scene-section-title,
  .scene-props-title,
  .scene-prop-add,
  .scene-object-actions {
    margin: 0;
    padding: 0;
    border: 0;
  }

  .scene-object-list {
    grid-area: figures;
    max-height: 114px;
  }

  .scene-figures-title {
    grid-area: people;
  }

  .scene-object-actions {
    grid-area: actions;
  }

  .scene-props-title {
    grid-area: props;
  }

  .scene-prop-list {
    grid-area: items;
  }

  .scene-prop-add {
    grid-area: add;
  }
}

@container pose-scene (max-width: 610px) {
  .scene-toolbar {
    padding: 9px;
  }

  .scene-toolbar-actions {
    width: 100%;
    margin-inline-start: 0;
  }

  .scene-workspace {
    display: flex;
    flex-direction: column;
  }

  .scene-outliner {
    grid-template-columns: minmax(40px, auto) minmax(0, 1fr) auto;
    grid-template-areas:
      'people figures actions'
      'props items add';
    align-items: start;
    padding: 8px 10px;
  }

  .scene-stage,
  .scene-inspector {
    padding: 9px;
  }

  .scene-inspector {
    border-inline-start: 0;
    border-top: 1px solid var(--line);
  }

  .scene-stage-viewport,
  .scene-editor-compact .scene-stage-viewport {
    height: clamp(285px, 45dvh, 435px);
  }

  .scene-view-rail button {
    min-height: 34px;
  }
}

@container pose-scene (max-width: 365px) {
  .scene-title {
    flex: 1 0 100%;
  }

  .scene-title input {
    width: 100%;
  }
}
</style>
