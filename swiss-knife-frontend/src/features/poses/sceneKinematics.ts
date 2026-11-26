import * as THREE from 'three'
import { jointLayout } from './mannequin.ts'
import { sceneJointNames } from './sceneDocument.ts'
import { scenePropDefinitions } from './sceneProps.ts'
import { fingerNames } from './sceneTypes.ts'
import type {
  FingerName,
  SceneFigure,
  SceneJoint,
  ScenePoint,
  ScenePoseDocument,
  SceneProp,
  ScenePropKind,
  Side,
  Vec3,
} from './sceneTypes.ts'
import type { Rotation } from './types.ts'

const sides = ['left', 'right'] as const
const lowerAxis = new THREE.Vector3(0, -1, 0)
const degrees = THREE.MathUtils.radToDeg
const radians = THREE.MathUtils.degToRad

interface JointLayout {
  parent: SceneJoint | null
  offset: Vec3
}

export function getSceneJointLayout(
  figure: Pick<SceneFigure, 'proportions'>,
): Record<SceneJoint, JointLayout> {
  const { torso, arms, legs } = figure.proportions
  const layout = {} as Record<SceneJoint, JointLayout>
  for (const joint of sceneJointNames) {
    const side = joint.startsWith('left') ? 'left' : 'right'
    const sign = side === 'left' ? 1 : -1
    if (joint === 'leftClavicle' || joint === 'rightClavicle') {
      layout[joint] = { parent: 'chest', offset: [sign * 0.085, 0.14 * torso, 0] }
      continue
    }
    if (joint === 'leftShoulder' || joint === 'rightShoulder') {
      layout[joint] = { parent: `${side}Clavicle`, offset: [sign * 0.145, 0, 0] }
      continue
    }
    if (joint === 'leftToe' || joint === 'rightToe') {
      layout[joint] = { parent: `${side}Ankle`, offset: [0, -0.027, 0.102] }
      continue
    }
    const {
      parent,
      offset: [x, y, z],
    } = jointLayout[joint]
    const factor =
      joint.endsWith('Elbow') || joint.endsWith('Wrist')
        ? arms
        : joint.endsWith('Knee') || joint.endsWith('Ankle')
          ? legs
          : torso
    layout[joint] = { parent, offset: [x, y * factor, z] }
  }
  return layout
}

const fingerLengths: Record<FingerName, Vec3> = {
  thumb: [0.031, 0.024, 0.02],
  index: [0.036, 0.023, 0.018],
  middle: [0.041, 0.026, 0.019],
  ring: [0.038, 0.024, 0.018],
  pinky: [0.028, 0.019, 0.016],
}

export function getFingerLayout(side: Side, finger: FingerName) {
  const sign = side === 'left' ? 1 : -1
  const slot = fingerNames.indexOf(finger)
  const offset: Vec3 =
    finger === 'thumb'
      ? [0.033 * sign, -0.042, -0.011]
      : [(2.5 - slot) * 0.018 * sign, -0.098 + (finger === 'pinky' ? 0.008 : 0), 0]
  return {
    offset,
    lengths: fingerLengths[finger],
    bind: { x: 0, y: 0, z: finger === 'thumb' ? 32 * sign : 0 },
  }
}

type Groups = Record<SceneJoint, THREE.Group>

export function setSceneRotation(object: THREE.Object3D, { x, y, z }: Rotation) {
  object.rotation.set(radians(x), radians(y), radians(z), 'XYZ')
}

function toSceneRotation(quaternion: THREE.Quaternion): Rotation {
  const euler = new THREE.Euler().setFromQuaternion(quaternion, 'XYZ')
  return { x: degrees(euler.x), y: degrees(euler.y), z: degrees(euler.z) }
}

function fromSceneRotation({ x, y, z }: Rotation) {
  return new THREE.Quaternion().setFromEuler(
    new THREE.Euler(radians(x), radians(y), radians(z), 'XYZ'),
  )
}

export function createKinematicFigure() {
  const root = new THREE.Group()
  const groups = {} as Groups
  for (const joint of sceneJointNames) groups[joint] = new THREE.Group()
  // The hierarchy stays consistent across proportions and legacy poses.
  const restLayout = getSceneJointLayout({ proportions: { torso: 1, arms: 1, legs: 1 } })
  for (const joint of sceneJointNames) {
    const parent = restLayout[joint].parent
    const group = groups[joint]
    group.name = joint
    ;(parent ? groups[parent] : root).add(group)
  }

  function update(figure: SceneFigure) {
    root.position.set(...figure.position)
    setSceneRotation(root, figure.rotation)
    root.scale.setScalar(figure.scale)
    const layout = getSceneJointLayout(figure)
    for (const joint of sceneJointNames) {
      groups[joint].position.set(...layout[joint].offset)
      setSceneRotation(groups[joint], figure.rotations[joint])
    }
    root.updateWorldMatrix(true, true)
  }

  return { root, groups, update }
}

type Rig = ReturnType<typeof createKinematicFigure>

const pointLayout: Record<ScenePoint, { joint: SceneJoint; offset: Vec3 }> = {
  leftPalm: { joint: 'leftWrist', offset: [0, -0.056, -0.024] },
  rightPalm: { joint: 'rightWrist', offset: [0, -0.056, -0.024] },
  leftFoot: { joint: 'leftAnkle', offset: [0, -0.056, 0.027] },
  rightFoot: { joint: 'rightAnkle', offset: [0, -0.056, 0.027] },
  leftForefoot: { joint: 'leftToe', offset: [0, -0.028, 0.025] },
  rightForefoot: { joint: 'rightToe', offset: [0, -0.028, 0.025] },
  seat: { joint: 'pelvis', offset: [0, -0.123, -0.032] },
}

export function getRigPoint(rig: Rig, point: ScenePoint) {
  const { joint, offset } = pointLayout[point]
  const group = rig.groups[joint]
  return {
    position: group.localToWorld(new THREE.Vector3(...offset)).toArray() as Vec3,
    rotation: toSceneRotation(group.getWorldQuaternion(new THREE.Quaternion())),
  }
}

export function getScenePoint(figure: SceneFigure, point: ScenePoint) {
  const rig = createKinematicFigure()
  rig.update(figure)
  return getRigPoint(rig, point)
}

export function lookSceneHeadAt(figure: SceneFigure, target: Vec3) {
  if (figure.locked) return false
  const rig = createKinematicFigure()
  rig.update(figure)
  const from = rig.groups.head.getWorldPosition(new THREE.Vector3())
  const to = new THREE.Vector3(...target)
  if (from.distanceToSquared(to) < 0.000001) return false
  const orientation = new THREE.Quaternion().setFromRotationMatrix(
    new THREE.Matrix4().lookAt(to, from, THREE.Object3D.DEFAULT_UP),
  )
  const parent = rig.groups.neck.getWorldQuaternion(new THREE.Quaternion()).invert()
  const local = toSceneRotation(parent.multiply(orientation))
  figure.rotations.head = {
    x: THREE.MathUtils.clamp(local.x, -50, 50),
    y: THREE.MathUtils.clamp(local.y, -85, 85),
    z: THREE.MathUtils.clamp(local.z, -50, 50),
  }
  return true
}

/** Convert an endpoint into two rotations whose bend plane stays near the original one. */
export function solveScenePoint(
  figure: SceneFigure,
  point: ScenePoint,
  position: Vec3,
  rotation?: Rotation,
  strict = false,
) {
  if (figure.locked) return false
  const rig = createKinematicFigure()
  rig.update(figure)
  const target = new THREE.Vector3(...position)
  if (point === 'seat') {
    const current = getRigPoint(rig, point)
    figure.position = new THREE.Vector3(...figure.position)
      .add(target.sub(new THREE.Vector3(...current.position)))
      .toArray() as Vec3
    return true
  }
  const side = point.startsWith('left') ? 'left' : 'right'
  const arm = point.endsWith('Palm')
  const proximal = `${side}${arm ? 'Shoulder' : 'Hip'}` as const
  const middle = `${side}${arm ? 'Elbow' : 'Knee'}` as const
  const distal = `${side}${arm ? 'Wrist' : 'Ankle'}` as const
  const endpoint = pointLayout[point]
  const endRotation = rotation
    ? fromSceneRotation(rotation)
    : rig.groups[endpoint.joint].getWorldQuaternion(new THREE.Quaternion())
  const offset = new THREE.Vector3(...endpoint.offset).applyQuaternion(endRotation)
  const distalRotation = endRotation.clone()
  if (point.endsWith('Forefoot')) {
    const toe = rig.groups[endpoint.joint]
    distalRotation.multiply(toe.quaternion.clone().invert())
    offset.add(toe.position.clone().applyQuaternion(distalRotation))
  }
  target.addScaledVector(offset, -figure.scale)
  const upper = rig.groups[proximal]
  const lower = rig.groups[middle]
  const extremity = rig.groups[distal]
  const a = upper.getWorldPosition(new THREE.Vector3())
  const b = lower.getWorldPosition(new THREE.Vector3())
  const c = extremity.getWorldPosition(new THREE.Vector3())
  const first = a.distanceTo(b)
  const second = b.distanceTo(c)
  const requested = target.clone().sub(a)
  const distance = requested.length()
  const maxDistance = first + second
  const minDistance = Math.sqrt(
    first ** 2 + second ** 2 + 2 * first * second * Math.cos(radians(155)),
  )
  const reachable = distance >= minDistance - 0.0005 && distance <= maxDistance + 0.0005
  if (strict && !reachable) return false
  const currentRotation = upper.getWorldQuaternion(new THREE.Quaternion())
  const line = distance > 0.00001 ? requested.divideScalar(distance) : c.sub(a).normalize()
  const bendPole = b.sub(a)
  bendPole.addScaledVector(line, -bendPole.dot(line))
  if (bendPole.lengthSq() < 0.000001) {
    bendPole.set(0, 0, arm ? -1 : 1).applyQuaternion(currentRotation)
    bendPole.addScaledVector(line, -bendPole.dot(line))
  }
  if (bendPole.lengthSq() < 0.000001) {
    bendPole.set(1, 0, 0).applyQuaternion(currentRotation)
    bendPole.addScaledVector(line, -bendPole.dot(line))
  }
  bendPole.normalize()
  const solvedDistance = THREE.MathUtils.clamp(distance, minDistance, maxDistance - 0.000001)
  const projection = (first ** 2 + solvedDistance ** 2 - second ** 2) / (2 * solvedDistance)
  const height = Math.sqrt(Math.max(0, first ** 2 - projection ** 2))
  const elbowPoint = line.clone().multiplyScalar(projection).addScaledVector(bendPole, height)
  const firstDirection = elbowPoint.clone().normalize()
  const secondDirection = line.multiplyScalar(solvedDistance).sub(elbowPoint).normalize()
  const hinge = firstDirection
    .clone()
    .cross(secondDirection)
    .normalize()
    .multiplyScalar(arm ? -1 : 1)
  const up = firstDirection.negate()
  const worldUpper = new THREE.Quaternion().setFromRotationMatrix(
    new THREE.Matrix4().makeBasis(hinge, up, hinge.clone().cross(up)),
  )
  const parentRotation = upper.parent!.getWorldQuaternion(new THREE.Quaternion()).invert()
  const bend = degrees(
    lowerAxis.angleTo(secondDirection.clone().applyQuaternion(worldUpper.clone().invert())),
  )
  const lowerRotation = { x: arm ? -bend : bend, y: 0, z: 0 }
  const distalParent = worldUpper.clone().multiply(fromSceneRotation(lowerRotation)).invert()
  figure.rotations[proximal] = toSceneRotation(parentRotation.multiply(worldUpper))
  figure.rotations[middle] = lowerRotation
  figure.rotations[distal] = toSceneRotation(distalParent.multiply(distalRotation))
  return reachable
}

export function applyScenePropTransform(object: THREE.Object3D, prop: SceneProp) {
  object.position.set(...prop.position)
  setSceneRotation(object, prop.rotation)
  object.scale.set(...prop.scale)
  object.updateWorldMatrix(true, false)
}

/** Close the small gap a straight standing foot may have above the floor. */
export function setSceneGroundContact(figure: SceneFigure, point: ScenePoint) {
  const endpoint = getScenePoint(figure, point)
  const position: Vec3 = [endpoint.position[0], 0, endpoint.position[2]]
  if (solveScenePoint(figure, point, position, endpoint.rotation, true))
    return { position, rotation: endpoint.rotation }
  const height = endpoint.position[1]
  if (
    figure.locked ||
    !point.toLowerCase().endsWith('foot') ||
    Math.abs(height) > 0.075 * figure.scale
  )
    return null
  if (figure.position[1] - height < -100 || figure.position[1] - height > 100) return null
  figure.position[1] -= height
  return { position, rotation: endpoint.rotation }
}

export function getScenePropSurface(prop: SceneProp) {
  return scenePropDefinitions[prop.kind].surface
}

export function createScenePropPlacement(
  kind: ScenePropKind,
  figure?: SceneFigure,
  side: Side = 'right',
): SceneProp {
  const prop: SceneProp = {
    id: crypto.randomUUID(),
    kind,
    position: [0, 0, -0.65],
    rotation: { x: 0, y: 0, z: 0 },
    scale: [1, 1, 1],
  }
  const { category } = scenePropDefinitions[kind]
  if (category === '家具与支撑') return prop
  if (category === '面部与配饰') {
    const forward = kind === 'eyes' ? 0.078 : 0.1
    prop.position = [0, 1.7, forward]
    if (figure) {
      const rig = createKinematicFigure()
      rig.update(figure)
      const head = rig.groups.head
      prop.position = head.localToWorld(new THREE.Vector3(0, 0.091, forward)).toArray() as Vec3
      prop.rotation = toSceneRotation(head.getWorldQuaternion(new THREE.Quaternion()))
      prop.scale = [figure.scale, figure.scale, figure.scale]
    }
  } else {
    prop.position = figure
      ? getScenePoint(figure, side === 'left' ? 'leftPalm' : 'rightPalm').position
      : [0, 1.05, 0]
    if (figure) prop.scale = [figure.scale, figure.scale, figure.scale]
  }
  prop.position = prop.position.map((value) => THREE.MathUtils.clamp(value, -100, 100)) as Vec3
  return prop
}

export function getScenePropContact(prop: SceneProp, pointWorld: Vec3, rotation?: Rotation) {
  const object = new THREE.Object3D()
  applyScenePropTransform(object, prop)
  const relative = rotation
    ? object.quaternion.clone().invert().multiply(fromSceneRotation(rotation))
    : new THREE.Quaternion()
  return {
    offset: object.worldToLocal(new THREE.Vector3(...pointWorld)).toArray() as Vec3,
    rotation: toSceneRotation(relative),
  }
}

function getPropPoint(prop: SceneProp, offset: Vec3, rotation: Rotation) {
  const object = new THREE.Object3D()
  applyScenePropTransform(object, prop)
  return {
    position: object.localToWorld(new THREE.Vector3(...offset)).toArray() as Vec3,
    rotation: toSceneRotation(object.quaternion.clone().multiply(fromSceneRotation(rotation))),
  }
}

function solveFixedPoint(
  figure: SceneFigure,
  source: ScenePoint,
  target: { position: Vec3; rotation: Rotation },
) {
  const current = getScenePoint(figure, source)
  const distance = new THREE.Vector3(...current.position).distanceTo(
    new THREE.Vector3(...target.position),
  )
  const angle = fromSceneRotation(current.rotation).angleTo(fromSceneRotation(target.rotation))
  if (distance < 0.0001 && (source === 'seat' || angle < 0.0001)) return false
  if (solveScenePoint(figure, source, target.position, target.rotation, true)) return false
  // A fixed support may constrain body translation when the limb reaches full extension.
  solveScenePoint(figure, source, target.position, target.rotation)
  const reached = getScenePoint(figure, source).position
  figure.position = new THREE.Vector3(...figure.position)
    .add(new THREE.Vector3(...target.position).sub(new THREE.Vector3(...reached)))
    .clampScalar(-100, 100)
    .toArray() as Vec3
  return true
}

export function solveSceneContacts(
  document: ScenePoseDocument,
  movedFigureIds?: readonly string[],
) {
  const fixed = document.contacts.filter(({ target }) => target.kind !== 'figure')
  // The seated position is resolved before individual limbs so seat and resting hands can coexist.
  fixed.sort((a, b) => Number(b.source.point === 'seat') - Number(a.source.point === 'seat'))
  const targets = fixed.flatMap(({ source, target }) => {
    if (movedFigureIds && !movedFigureIds.includes(source.figureId)) return []
    const figure = document.figures.find(({ id }) => id === source.figureId)
    if (!figure || figure.locked || !figure.visible) return []
    if (target.kind === 'world') return [{ figure, source: source.point, target }]
    if (target.kind !== 'prop') return []
    const prop = document.props.find(({ id }) => id === target.propId)
    return prop
      ? [
          {
            figure,
            source: source.point,
            target: getPropPoint(prop, target.offset, target.rotation),
          },
        ]
      : []
  })
  for (let iteration = 0; iteration < 4; iteration++) {
    let shifted = false
    for (const { figure, source, target } of targets) {
      if (solveFixedPoint(figure, source, target)) shifted = true
    }
    if (!shifted) break
  }
  for (const { source, target } of document.contacts) {
    if (target.kind !== 'figure') continue
    const sourceMoved = movedFigureIds?.includes(source.figureId)
    const targetMoved = movedFigureIds?.includes(target.figureId)
    if (movedFigureIds && sourceMoved === targetMoved) continue
    const sourceFigure = document.figures.find(({ id }) => id === source.figureId)
    const targetFigure = document.figures.find(({ id }) => id === target.figureId)
    if (!sourceFigure?.visible || !targetFigure?.visible) continue
    const sourceFixed =
      sourceFigure.locked ||
      fixed.some(
        (item) => item.source.figureId === source.figureId && item.source.point === source.point,
      )
    const targetFixed =
      targetFigure.locked ||
      fixed.some(
        (item) => item.source.figureId === target.figureId && item.source.point === target.point,
      )
    if (sourceFixed && targetFixed) continue
    const driveFromSource = sourceFixed || (sourceMoved && !targetFixed)
    const fixedPoint = driveFromSource
      ? getScenePoint(sourceFigure, source.point)
      : getScenePoint(targetFigure, target.point)
    const movingFigure = driveFromSource ? targetFigure : sourceFigure
    const movingPoint = driveFromSource ? target.point : source.point
    // A hand that cannot reach does not clamp or revert the user's scene edit.
    solveScenePoint(movingFigure, movingPoint, fixedPoint.position, undefined, true)
  }
}

export interface SceneBalance {
  center: Vec3
  centerGround: Vec3
  supported: boolean
}

export function getSceneBalance(figure: SceneFigure, point: ScenePoint): SceneBalance {
  const rig = createKinematicFigure()
  rig.update(figure)
  const weightedPoints: [SceneJoint, SceneJoint, number][] = [
    ['pelvis', 'chest', 0.46],
    ['neck', 'head', 0.08],
  ]
  for (const side of sides) {
    weightedPoints.push(
      [`${side}Shoulder`, `${side}Elbow`, 0.03],
      [`${side}Elbow`, `${side}Wrist`, 0.02],
      [`${side}Hip`, `${side}Knee`, 0.12],
      [`${side}Knee`, `${side}Ankle`, 0.04],
      [`${side}Ankle`, `${side}Toe`, 0.02],
    )
  }
  const center = new THREE.Vector3()
  let mass = 0
  for (const [a, b, weight] of weightedPoints) {
    const start = rig.groups[a].getWorldPosition(new THREE.Vector3())
    const end = rig.groups[b].getWorldPosition(new THREE.Vector3())
    center.addScaledVector(start.lerp(end, 0.5), weight)
    mass += weight
  }
  center.divideScalar(mass)
  const support = getRigPoint(rig, point)
  const centerGround = center.clone().setY(support.position[1])
  const relative = centerGround.clone().sub(new THREE.Vector3(...support.position))
  const quaternion = fromSceneRotation(support.rotation)
  const lateral = new THREE.Vector3(1, 0, 0).applyQuaternion(quaternion).setY(0).normalize()
  const forward = new THREE.Vector3(0, 1, 0).cross(lateral).negate()
  const halfLength = point.endsWith('Forefoot') ? 0.032 : 0.102
  const supported =
    (relative.dot(lateral) / (0.052 * figure.scale)) ** 2 +
      (relative.dot(forward) / (halfLength * figure.scale)) ** 2 <=
    1
  return {
    center: center.toArray() as Vec3,
    centerGround: centerGround.toArray() as Vec3,
    supported,
  }
}

export function alignSceneBalance(
  document: ScenePoseDocument,
  figureId: string,
  point: ScenePoint,
) {
  const figure = document.figures.find(({ id }) => id === figureId)
  if (!figure || figure.locked || !point.toLowerCase().endsWith('foot')) return false
  const anchor = getScenePoint(figure, point)
  const balance = getSceneBalance(figure, point)
  if (balance.supported) return false
  const correction = new THREE.Vector3(
    anchor.position[0] - balance.centerGround[0],
    0,
    anchor.position[2] - balance.centerGround[2],
  )
  for (const depth of [0, 0.025, 0.05, 0.09, 0.14]) {
    const candidate = JSON.parse(JSON.stringify(figure)) as SceneFigure
    candidate.position = new THREE.Vector3(...candidate.position).add(correction).toArray() as Vec3
    candidate.position[1] -= depth * figure.scale
    if (!solveScenePoint(candidate, point, anchor.position, anchor.rotation, true)) continue
    Object.assign(figure, candidate)
    solveSceneContacts(document, [figureId])
    return true
  }
  return false
}
