/** 三维姿势的纯状态规则：预设、关节约束、镜像与安全文档导入。 */
import { posePresets } from './presets.ts'
import { jointNames } from './types.ts'
import type { Axis, JointName, PoseState, Rotation } from './types.ts'
export * from './types.ts'
export { posePresets } from './presets.ts'

/** 通用关节范围以角度表达；固定骨长由渲染骨骼层次保证。 */
export function jointLimits(joint: JointName, axis: Axis): [number, number] {
  if (joint.endsWith('Knee')) return axis === 'x' ? [0, 155] : [-15, 15]
  if (joint.endsWith('Elbow')) return axis === 'x' ? [-155, 5] : [-40, 40]
  if (joint.endsWith('Ankle')) return axis === 'x' ? [-45, 65] : [-35, 35]
  if (joint === 'head' || joint === 'neck') return axis === 'y' ? [-85, 85] : [-50, 50]
  if (joint === 'spine' || joint === 'chest') return axis === 'x' ? [-45, 60] : [-45, 45]
  if (joint === 'pelvis') return [-60, 60]
  if (joint.endsWith('Hip')) return axis === 'x' ? [-135, 85] : [-75, 75]
  return [-180, 180]
}
export function clampRotation(joint: JointName, axis: Axis, value: number): number {
  const [min, max] = jointLimits(joint, axis)
  return Math.max(min, Math.min(max, Number.isFinite(value) ? value : 0))
}
export function createPoseState(presetId = 'standing'): PoseState {
  const preset = posePresets.find((p) => p.id === presetId) || posePresets[0]!
  const rotations = Object.fromEntries(
    jointNames.map((joint) => [joint, { x: 0, y: 0, z: 0, ...preset.rotations?.[joint] }]),
  ) as Record<JointName, Rotation>
  return {
    version: 1,
    presetId: preset.id,
    name: preset.name,
    rotations,
    height: preset.height ?? 0.94,
    yaw: preset.yaw ?? 0,
    bodyScale: 1,
    background: 'paper',
    skeleton: false,
    grid: true,
    prop: preset.prop ?? 'none',
    ratio: 'portrait',
    camera: { position: [2.6, 1.7, 4], target: [0, 0.95, 0], zoom: 1 },
  }
}
/** 左右配对同时交换旋转，并反转局部Y/Z轴；做两次镜像恢复原姿态。 */
export function mirrorPose(state: PoseState): PoseState {
  const next = structuredClone(state)
  for (const joint of jointNames) {
    const paired = (
      joint.startsWith('left')
        ? joint.replace('left', 'right')
        : joint.startsWith('right')
          ? joint.replace('right', 'left')
          : joint
    ) as JointName
    const r = state.rotations[paired]
    next.rotations[joint] = { x: r.x, y: -r.y, z: -r.z }
  }
  next.yaw = -state.yaw
  return next
}
export function poseDescription(state: PoseState): string {
  return `${state.name}，三维人体动作参考。请依照参考图的身体姿态、观察方向和构图安排人物，外貌、服装与场景以提示词为准；不要生成灰色人偶、关节标记、地面网格或编辑器界面。`
}
/** JSON只接受数值姿态，不加载模型、图片、脚本或外部地址；逐字段重新构造状态。 */
export function parsePoseDocument(text: string): PoseState {
  if (text.length > 64000) throw Error('姿势文件不能超过64KB。')
  const raw = JSON.parse(text) as Record<string, unknown>
  if (
    !raw ||
    typeof raw !== 'object' ||
    raw.version !== 1 ||
    !raw.rotations ||
    typeof raw.rotations !== 'object'
  )
    throw Error('这不是有效的折光三维姿势文件。')
  const next = createPoseState()
  const finite = (v: unknown, min: number, max: number) => {
    if (typeof v !== 'number' || !Number.isFinite(v) || v < min || v > max)
      throw Error('姿势文件含有无效的角度或构图数值。')
    return v
  }
  for (const joint of jointNames) {
    const r = (raw.rotations as Record<string, unknown>)[joint] as Record<Axis, unknown>
    if (!r || typeof r !== 'object') throw Error('姿势文件缺少关节。')
    for (const axis of ['x', 'y', 'z'] as const) {
      const [min, max] = jointLimits(joint, axis)
      next.rotations[joint][axis] = finite(r[axis], min, max)
    }
  }
  next.name = typeof raw.name === 'string' ? raw.name.slice(0, 80) : '导入姿势'
  next.presetId = 'custom'
  next.height = finite(raw.height, 0.15, 1.5)
  next.yaw = finite(raw.yaw, -180, 180)
  next.bodyScale = finite(raw.bodyScale, 0.65, 1.25)
  if (['paper', 'white', 'dark'].includes(String(raw.background)))
    next.background = raw.background as PoseState['background']
  next.skeleton = raw.skeleton === true
  next.grid = raw.grid === true
  next.prop = raw.prop === 'chair' ? 'chair' : 'none'
  if (['portrait', 'square', 'landscape'].includes(String(raw.ratio)))
    next.ratio = raw.ratio as PoseState['ratio']
  const camera = raw.camera as PoseState['camera'] | undefined
  if (
    camera &&
    Array.isArray(camera.position) &&
    Array.isArray(camera.target) &&
    camera.position.length === 3 &&
    camera.target.length === 3
  ) {
    next.camera = {
      position: camera.position.map((v) => finite(v, -20, 20)) as [number, number, number],
      target: camera.target.map((v) => finite(v, -5, 5)) as [number, number, number],
      zoom: finite(camera.zoom, 0.25, 4),
    }
  }
  return next
}
