import { Euler, MathUtils, Matrix4, Quaternion, Vector3 } from 'three'
import { createFigure, createScene } from './sceneDocument.ts'
import {
  createKinematicFigure,
  getFingerLayout,
  getRigPoint,
  setSceneRotation,
} from './sceneKinematics.ts'
import { fingerNames } from './sceneTypes.ts'
import type { SceneFigure, SceneJoint, Side } from './sceneTypes.ts'
import type { Rotation } from './types.ts'
import { photoReviewAreas, visiblePhotoPoint } from './photoDetection.ts'
import type { DetectedHand, DetectedPerson, PhotoPoint, PosePhotoResult } from './photoDetection.ts'

const down = new Vector3(0, -1, 0)
const up = new Vector3(0, 1, 0)
const sides = ['left', 'right'] as const
const bodyIndices = {
  left: { shoulder: 11, elbow: 13, wrist: 15, hip: 23, knee: 25, ankle: 27, heel: 29, toe: 31 },
  right: { shoulder: 12, elbow: 14, wrist: 16, hip: 24, knee: 26, ankle: 28, heel: 30, toe: 32 },
} as const

const projectionJoints: [number, SceneJoint][] = [
  [11, 'leftShoulder'],
  [12, 'rightShoulder'],
  [13, 'leftElbow'],
  [14, 'rightElbow'],
  [15, 'leftWrist'],
  [16, 'rightWrist'],
  [23, 'leftHip'],
  [24, 'rightHip'],
  [25, 'leftKnee'],
  [26, 'rightKnee'],
  [27, 'leftAnkle'],
  [28, 'rightAnkle'],
  [31, 'leftToe'],
  [32, 'rightToe'],
]

function fromPhoto(point: PhotoPoint | undefined) {
  return point && [point.x, point.y, point.z].every(Number.isFinite)
    ? new Vector3(point.x, -point.y, -point.z)
    : undefined
}

function toRotation(quaternion: Quaternion): Rotation {
  const euler = new Euler().setFromQuaternion(quaternion, 'XYZ')
  const angle = (value: number) => Math.round(MathUtils.radToDeg(value) * 1000) / 1000
  return { x: angle(euler.x), y: angle(euler.y), z: angle(euler.z) }
}

function fromRotation(rotation: Rotation) {
  const angle = MathUtils.degToRad
  return new Quaternion().setFromEuler(
    new Euler(angle(rotation.x), angle(rotation.y), angle(rotation.z), 'XYZ'),
  )
}

function orientation(xHint: Vector3, yHint: Vector3) {
  const y = yHint.clone().normalize()
  const z = xHint.clone().cross(y).normalize()
  if (z.lengthSq() < 0.001) return undefined
  const x = y.clone().cross(z)
  return new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(x, y, z))
}

function direction(from: Vector3 | undefined, to: Vector3 | undefined) {
  return from && to && from.distanceToSquared(to) > 0.000001
    ? to.clone().sub(from).normalize()
    : undefined
}

function midpoint(left: Vector3 | undefined, right: Vector3 | undefined) {
  return left && right ? left.clone().lerp(right, 0.5) : (left?.clone() ?? right?.clone())
}

type FigureRig = ReturnType<typeof createKinematicFigure>

function setWorldRotation(
  figure: SceneFigure,
  rig: FigureRig,
  joint: SceneJoint,
  world: Quaternion,
) {
  const group = rig.groups[joint]
  const parent = group.parent!.getWorldQuaternion(new Quaternion()).invert()
  const rotation = toRotation(parent.multiply(world))
  figure.rotations[joint] = rotation
  setSceneRotation(group, rotation)
  group.updateWorldMatrix(false, true)
}

function aimLimb(
  figure: SceneFigure,
  rig: FigureRig,
  upperJoint: SceneJoint,
  lowerJoint: SceneJoint,
  first: Vector3 | undefined,
  middle: Vector3 | undefined,
  last: Vector3 | undefined,
  bendSign: number,
) {
  const upper = direction(first, middle)
  if (!upper) return
  const baseline = rig.groups[upperJoint].getWorldQuaternion(new Quaternion())
  const lower = direction(middle, last)
  const projected = lower?.clone().addScaledVector(upper, -lower.dot(upper))
  let world = new Quaternion()
    .setFromUnitVectors(down.clone().applyQuaternion(baseline), upper)
    .multiply(baseline)
  if (projected && projected.lengthSq() > 0.001) {
    const z = projected.normalize().multiplyScalar(-bendSign)
    const y = upper.clone().negate()
    const x = y.clone().cross(z)
    world = new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(x, y, z))
  }
  setWorldRotation(figure, rig, upperJoint, world)
  if (!lower) return

  const bend = Math.min(155, MathUtils.radToDeg(upper.angleTo(lower))) * bendSign
  figure.rotations[lowerJoint] = { x: bend, y: 0, z: 0 }
  setSceneRotation(rig.groups[lowerJoint], figure.rotations[lowerJoint])
  rig.groups[lowerJoint].updateWorldMatrix(false, true)
}

function fitHand(figure: SceneFigure, rig: FigureRig, side: Side, hand: DetectedHand) {
  const points = hand.world.map(fromPhoto)
  const across = direction(points[17], points[5])
  const towardWrist = direction(midpoint(points[9], points[13]), points[0])
  if (!across || !towardWrist) return
  const world = orientation(across.multiplyScalar(side === 'left' ? 1 : -1), towardWrist)
  if (!world) return
  setWorldRotation(figure, rig, `${side}Wrist`, world)

  for (const [fingerIndex, finger] of fingerNames.entries()) {
    const base = 1 + fingerIndex * 4
    let parent = world.clone().multiply(fromRotation(getFingerLayout(side, finger).bind))
    for (const segment of [0, 1, 2] as const) {
      const aim = direction(points[base + segment], points[base + segment + 1])
      if (!aim) break
      const local = new Quaternion().setFromUnitVectors(
        down,
        aim.applyQuaternion(parent.clone().invert()),
      )
      figure.hands[side][finger][segment] = toRotation(local)
      parent = parent.multiply(local)
    }
  }
}

function fitBody(figure: SceneFigure, person: DetectedPerson) {
  const rig = createKinematicFigure()
  const point = (index: number) =>
    visiblePhotoPoint(person.image[index]) ? fromPhoto(person.world[index]) : undefined
  const leftHip = point(23)
  const rightHip = point(24)
  const leftShoulder = point(11)
  const rightShoulder = point(12)
  const shoulders = midpoint(leftShoulder, rightShoulder)
  const torsoUp = direction(midpoint(leftHip, rightHip), shoulders) ?? up
  const hipsAcross = direction(rightHip, leftHip)
  const shouldersAcross = direction(rightShoulder, leftShoulder)
  const across = hipsAcross ?? shouldersAcross ?? new Vector3(1, 0, 0)
  const root = orientation(across, torsoUp)
  if (root) figure.rotation = toRotation(root)
  rig.update(figure)

  if (shouldersAcross) {
    const upperBody = orientation(shouldersAcross, torsoUp)
    if (upperBody) setWorldRotation(figure, rig, 'chest', upperBody)
  }

  const ears = [point(7), point(8)] as const
  const eyeCenter = midpoint(point(2), point(5))
  const headUp = direction(shoulders, midpoint(ears[0], ears[1])) ?? torsoUp
  const headAcross = direction(ears[1], ears[0]) ?? direction(point(5), point(2))
  if (headAcross) {
    const forward = direction(midpoint(ears[0], ears[1]), eyeCenter ?? point(0))
    const faceUp = forward ? forward.cross(headAcross).normalize() : headUp
    const head = orientation(headAcross, faceUp.lengthSq() > 0.001 ? faceUp : headUp)
    if (head) setWorldRotation(figure, rig, 'head', head)
  }

  for (const side of sides) {
    const body = bodyIndices[side]
    aimLimb(
      figure,
      rig,
      `${side}Shoulder`,
      `${side}Elbow`,
      point(body.shoulder),
      point(body.elbow),
      point(body.wrist),
      -1,
    )
    aimLimb(
      figure,
      rig,
      `${side}Hip`,
      `${side}Knee`,
      point(body.hip),
      point(body.knee),
      point(body.ankle),
      1,
    )
    const foot = direction(point(body.heel), point(body.toe))
    if (foot) {
      const footUp = foot.clone().cross(across).normalize()
      const ankle = orientation(across, footUp)
      if (ankle) setWorldRotation(figure, rig, `${side}Ankle`, ankle)
    }
    const hand = person.hands[side]
    if (hand) fitHand(figure, rig, side, hand)
  }
  return rig
}

interface FramedBody {
  x: number
  y: number
  distance: number
  floor?: number
}

/** Fit a rigid translation to all visible joints under the same perspective camera. */
function placeFigure(
  person: DetectedPerson,
  rig: FigureRig,
  aspect: number,
  imageAspect: number,
): FramedBody {
  const tangent = Math.tan(MathUtils.degToRad(35 / 2))
  const width = Math.min(aspect, imageAspect) * tangent
  const height = Math.min(1, aspect / imageAspect) * tangent
  const observations = projectionJoints.flatMap(([index, joint]) => {
    const point = person.image[index]
    if (!visiblePhotoPoint(point)) return []
    const model = rig.groups[joint].getWorldPosition(new Vector3()).sub(rig.root.position)
    const a = (2 * point.x - 1) * width
    const b = (1 - 2 * point.y) * height
    return [{ a, b, u: model.x + a * model.z, v: model.y + b * model.z }]
  })
  const count = observations.length
  const sum = { a: 0, b: 0, u: 0, v: 0 }
  for (const { a, b, u, v } of observations) {
    sum.a += a
    sum.b += b
    sum.u += u
    sum.v += v
  }
  if (!count) {
    const center = person.image[0] ?? { x: 0.5, y: 0.4 }
    return {
      x: (2 * center.x - 1) * width * 4,
      y: (1 - center.y * 2) * height * 4 - 0.6,
      distance: 4,
    }
  }
  const mean = { a: sum.a / count, b: sum.b / count, u: sum.u / count, v: sum.v / count }
  let covariance = 0
  let variance = 0
  for (const { a, b, u, v } of observations) {
    covariance += (a - mean.a) * (u - mean.u) + (b - mean.b) * (v - mean.v)
    variance += (a - mean.a) ** 2 + (b - mean.b) ** 2
  }
  const distance = MathUtils.clamp(variance > 0.000001 ? covariance / variance : 4, 0.8, 35)
  const y = mean.b * distance - mean.v
  const soles = sides.flatMap((side) => {
    if (!visiblePhotoPoint(person.image[bodyIndices[side].ankle])) return []
    return [getRigPoint(rig, `${side}Foot`).position[1] - rig.root.position.y + y]
  })
  return {
    x: mean.a * distance - mean.u,
    y,
    distance,
    floor: soles.length ? Math.min(...soles) : undefined,
  }
}

export function fitPhotoPeople(result: PosePhotoResult, ids: number[]) {
  const scene = createScene('从图片提取的姿势')
  const selected = result.people.filter(({ id }) => ids.includes(id))
  if (!selected.length) throw new Error('请选择至少一位人物。')
  const imageAspect = result.width / result.height
  scene.ratio = imageAspect > 1.12 ? 'landscape' : imageAspect < 0.89 ? 'portrait' : 'square'
  const aspect = scene.ratio === 'landscape' ? 4 / 3 : scene.ratio === 'portrait' ? 3 / 4 : 1
  const frames = selected.map((person) => {
    const figure = createFigure(undefined, `人物 ${person.id}`)
    const rig = fitBody(figure, person)
    return { figure, placement: placeFigure(person, rig, aspect, imageAspect), person }
  })
  const distances = frames.map(({ placement }) => placement.distance).sort((a, b) => a - b)
  const distance = distances[Math.floor(distances.length / 2)]!
  const soles = frames.flatMap(({ placement }) => placement.floor ?? [])
  const cameraHeight = soles.length ? Math.max(0.1, -Math.min(...soles)) : 1.1
  scene.camera = { position: [0, cameraHeight, distance], target: [0, cameraHeight, 0], zoom: 1 }
  scene.views = [{ id: 'photo-view', name: '原图视角', camera: scene.camera, ratio: scene.ratio }]
  scene.figures = frames.map(({ figure, placement }) => {
    figure.position = [placement.x, cameraHeight + placement.y, distance - placement.distance]
    return figure
  })
  const notes = frames.flatMap(({ figure, person }) => {
    const areas = photoReviewAreas(person)
    return areas.length ? [`${figure.name} · 待确认${areas.join('、')}`] : []
  })
  if (selected.length > 1) notes.unshift('多人前后距离是根据原图比例估计的，可以切到侧面检查。')
  return { scene, notes }
}

export function fitPhotoHands(result: PosePhotoResult, ids: number[]) {
  const scene = createScene('从图片提取的手势')
  const selected = result.hands.flatMap((hand, index) => {
    if (!ids.includes(index + 1)) return []
    const side = hand.side ?? 'right'
    const figure = createFigure(
      undefined,
      `手势 ${index + 1} · ${side === 'left' ? '左手' : '右手'}`,
    )
    const rig = createKinematicFigure()
    rig.update(figure)
    fitHand(figure, rig, side, hand)
    return [{ figure, side }]
  })
  if (!selected.length) throw new Error('请选择至少一个手势。')
  scene.grid = false
  scene.figures = selected.map(({ figure }, index) => {
    figure.position[0] = (index - (selected.length - 1) / 2) * 0.85
    return figure
  })
  if (selected.length === 1) {
    const { figure, side } = selected[0]!
    const rig = createKinematicFigure()
    rig.update(figure)
    const { position } = getRigPoint(rig, side === 'left' ? 'leftPalm' : 'rightPalm')
    scene.asset = { kind: 'hand', side }
    scene.ratio = 'square'
    scene.camera = {
      position: [position[0], position[1] - 0.05, position[2] + 0.48],
      target: position,
      zoom: 1,
    }
  } else {
    scene.ratio = 'landscape'
    scene.camera = {
      position: [0, 0.95, Math.max(4, selected.length * 1.2)],
      target: [0, 0.95, 0],
      zoom: 1,
    }
  }
  return {
    scene,
    handSides: selected.map(({ side }) => side),
    notes: ['图片中提取了手指姿势。人物的身体使用自然站立作为起点。'],
  }
}
