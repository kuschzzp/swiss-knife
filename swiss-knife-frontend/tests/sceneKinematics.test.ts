import assert from 'node:assert/strict'
import { test } from 'node:test'
import { Euler, MathUtils, Quaternion, Vector3 } from 'three'
import { createFigure, createScene, handPreset } from '../src/features/poses/sceneDocument.ts'
import {
  alignSceneBalance,
  createKinematicFigure,
  getSceneBalance,
  getScenePoint,
  setSceneGroundContact,
  solveSceneContacts,
  solveScenePoint,
} from '../src/features/poses/sceneKinematics.ts'
import { createRigResources, createSceneRig } from '../src/features/poses/sceneRig.ts'
import type { Vec3 } from '../src/features/poses/sceneTypes.ts'
import type { Rotation } from '../src/features/poses/types.ts'

function near(actual: Vec3, expected: Vec3) {
  const distance = new Vector3(...actual).distanceTo(new Vector3(...expected))
  assert.ok(distance < 0.001, `${actual} differs from ${expected} by ${distance}`)
}

function orientation({ x, y, z }: Rotation) {
  return new Quaternion().setFromEuler(
    new Euler(MathUtils.degToRad(x), MathUtils.degToRad(y), MathUtils.degToRad(z)),
  )
}

test('dragging a hand preserves the artist’s wrist orientation and leaves other limbs independent', () => {
  const figure = createFigure('figure')
  const isolatedHand = structuredClone(figure.hands.right)
  const target: Vec3 = [0.37, 1.02, 0.2]
  const left = getScenePoint(figure, 'leftPalm')
  const right = getScenePoint(figure, 'rightPalm')
  const before = createKinematicFigure()
  before.update(figure)
  const originalLength = before.groups.leftWrist.position.length()
  assert.equal(solveScenePoint(figure, 'leftPalm', target, left.rotation, true), true)
  const after = createKinematicFigure()
  after.update(figure)
  near(getScenePoint(figure, 'leftPalm').position, target)
  near(getScenePoint(figure, 'rightPalm').position, right.position)
  assert.ok(
    orientation(getScenePoint(figure, 'leftPalm').rotation).angleTo(orientation(left.rotation)) <
      1e-7,
  )
  assert.equal(after.groups.leftWrist.position.length(), originalLength)
  assert.ok(figure.rotations.leftElbow.x < 0)
  assert.deepEqual(figure.hands.right, isolatedHand)
})

test('a forefoot lock holds its world position and orientation under pelvic movement', () => {
  const scene = createScene()
  const figure = scene.figures[0]!
  const anchor = getScenePoint(figure, 'rightForefoot')
  scene.contacts.push({
    id: 'foot_lock',
    source: { figureId: figure.id, point: 'rightForefoot' },
    target: { kind: 'world', ...anchor },
  })
  figure.position = [0.2, 0.82, 0.08]
  figure.rotation.y = 27
  solveSceneContacts(scene, [figure.id])
  near(getScenePoint(figure, 'rightForefoot').position, anchor.position)
  assert.ok(
    orientation(getScenePoint(figure, 'rightForefoot').rotation).angleTo(
      orientation(anchor.rotation),
    ) < 1e-7,
  )
  assert.ok(figure.rotations.rightKnee.x > 0)

  figure.position[1] += 2
  solveSceneContacts(scene, [figure.id])
  near(getScenePoint(figure, 'rightForefoot').position, anchor.position)
  assert.ok(figure.position[1] < 1)
})

test('a new standing figure can lock a nearly grounded foot', () => {
  const figure = createFigure('figure')
  const anchor = setSceneGroundContact(figure, 'leftFoot')
  assert.ok(anchor)
  assert.equal(anchor.position[1], 0)
  near(getScenePoint(figure, 'leftFoot').position, anchor.position)
  assert.equal(setSceneGroundContact(figure, 'leftPalm'), null)
})

test('a two-person hand connection drives a reachable partner and leaves a distant partner alone', () => {
  const scene = createScene()
  const a = scene.figures[0]!
  const b = createFigure('partner')
  b.position = [0.61, 0.94, 0]
  scene.figures.push(b)
  scene.contacts.push({
    id: 'holding_hands',
    source: { figureId: a.id, point: 'leftPalm' },
    target: { kind: 'figure', figureId: b.id, point: 'rightPalm' },
  })
  b.position[0] -= 0.12
  solveSceneContacts(scene, [b.id])
  near(getScenePoint(a, 'leftPalm').position, getScenePoint(b, 'rightPalm').position)

  const before = structuredClone(a)
  b.position[0] += 4
  const destination = [...b.position]
  solveSceneContacts(scene, [b.id])
  assert.deepEqual(a, before)
  assert.deepEqual(b.position, destination)
})

test('balance evaluation is read-only and explicit assistance succeeds with the support unchanged', () => {
  const scene = createScene()
  const figure = scene.figures[0]!
  const support = getScenePoint(figure, 'rightFoot')
  const initial = structuredClone(figure)
  assert.equal(getSceneBalance(figure, 'rightFoot').supported, false)
  assert.deepEqual(figure, initial)
  assert.equal(alignSceneBalance(scene, figure.id, 'rightFoot'), true)
  assert.equal(getSceneBalance(figure, 'rightFoot').supported, true)
  near(getScenePoint(figure, 'rightFoot').position, support.position)
})

test('an articulated peace sign bends the two folded digits while keeping the v digits extended', () => {
  const figure = createFigure('hand')
  figure.hands.left = handPreset('peace', 'left')
  const resources = createRigResources()
  try {
    const rig = createSceneRig(figure, resources)
    rig.update(figure, 'mannequin')
    const fingers = rig.fingerGroups.left
    assert.equal(fingers.index[1]!.rotation.x, 0)
    assert.equal(fingers.middle[1]!.rotation.x, 0)
    assert.ok(fingers.ring[1]!.rotation.x > 1)
    assert.ok(fingers.pinky[1]!.rotation.x > 1)
    assert.notEqual(fingers.index[0]!.rotation.z, fingers.middle[0]!.rotation.z)
  } finally {
    resources.dispose()
  }
})
