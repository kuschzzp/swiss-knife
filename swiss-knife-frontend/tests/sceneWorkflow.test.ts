import { test } from 'node:test'
import assert from 'node:assert/strict'
import { PerspectiveCamera, Vector3 } from 'three'
import { createPoseState } from '../src/features/poses/poses.ts'
import {
  createFigure,
  createScene,
  parseSceneDocument,
} from '../src/features/poses/sceneDocument.ts'
import {
  matchesCatalogQuery,
  sceneCatalog,
  sceneCatalogViews,
  sceneForCatalogEntry,
} from '../src/features/poses/sceneCatalog.ts'
import {
  createKinematicFigure,
  createScenePropPlacement,
  getScenePoint,
} from '../src/features/poses/sceneKinematics.ts'
import { scenePropCatalog } from '../src/features/poses/sceneProps.ts'
import { associatePhotoHands, photoReviewAreas } from '../src/features/poses/photoDetection.ts'
import type {
  DetectedHand,
  DetectedPerson,
  PhotoPoint,
} from '../src/features/poses/photoDetection.ts'
import { fitPhotoHands, fitPhotoPeople } from '../src/features/poses/photoFit.ts'
import type { SceneJoint } from '../src/features/poses/sceneTypes.ts'
import type { ScenePoseDocument } from '../src/features/poses/sceneTypes.ts'
import { exportSizes } from '../src/features/poses/types.ts'

function assertSceneRoundTrip(scene: ScenePoseDocument) {
  const saved = JSON.stringify(scene)
  assert.equal(JSON.stringify(parseSceneDocument(saved)), saved)
}

test('旧坐姿转换后保留关节、镜头、椅子，场景可以完整存取', () => {
  const legacy = createPoseState('sitting')
  const scene = parseSceneDocument(JSON.stringify(legacy))
  assert.equal(scene.version, 2)
  assert.equal(scene.figures[0]?.position[1], legacy.height)
  assert.deepEqual(scene.figures[0]?.rotations.leftKnee, legacy.rotations.leftKnee)
  assert.deepEqual(scene.camera, legacy.camera)
  assert.equal(scene.props[0]?.kind, 'chair')
  assertSceneRoundTrip(scene)
})

test('全部预设可重开，每张卡的五个视角使用对应构图，关键词同时匹配动作和人数', () => {
  const ids = new Set(sceneCatalog.map(({ id }) => id))
  const rig = createKinematicFigure()
  assert.equal(ids.size, sceneCatalog.length)
  assert.ok(sceneCatalog.filter(({ kind }) => kind === 'single').length >= 40)
  assert.ok(sceneCatalog.every(({ state }) => state.asset?.kind !== 'hand'))
  for (const entry of sceneCatalog) {
    assertSceneRoundTrip(entry.state)
    assert.equal(entry.state.views.length, 5)
    for (const { id } of sceneCatalogViews) {
      const selected = entry.state.views.find((view) => view.id === id)!
      const scene = sceneForCatalogEntry(entry, id)
      assert.deepEqual(scene.camera, selected.camera)
      assert.equal(scene.ratio, selected.ratio)
      if (entry.framing !== 'full') continue
      const [width, height] = exportSizes[scene.ratio]
      const camera = new PerspectiveCamera(35, width / height, 0.015, 160)
      camera.position.set(...scene.camera.position)
      camera.lookAt(...scene.camera.target)
      camera.updateMatrixWorld(true)
      for (const figure of scene.figures) {
        rig.update(figure)
        for (const [joint, group] of Object.entries(rig.groups)) {
          const { x, y } = group.getWorldPosition(new Vector3()).project(camera)
          assert.ok(Math.max(Math.abs(x), Math.abs(y)) < 0.93, `${entry.id} ${id} ${joint}`)
        }
      }
    }
  }
  const pair = sceneCatalog.find(({ id }) => id === 'pair-handhold-peace')!
  assert.ok(matchesCatalogQuery(pair, '牵手 剪刀手 双人'))
  assert.ok(!matchesCatalogQuery(pair, '单人'))
  const firstHand = pair.state.figures[0]!.hands.right
  assert.equal(firstHand.index[1].x, 0)
  assert.ok(firstHand.ring[1].x > 45)
})

test('分类道具能完整保存，手持素材出现在选中手，眼镜随人物头部方向初始化', () => {
  const scene = createScene('道具合照')
  const figure = scene.figures[0]!
  figure.rotation.y = 45
  scene.props = scenePropCatalog.map(({ kind }) => createScenePropPlacement(kind, figure, 'left'))
  assert.equal(scene.props.length, 15)
  assert.equal(new Set(scenePropCatalog.map(({ category }) => category)).size, 4)
  const umbrella = scene.props.find(({ kind }) => kind === 'umbrella')!
  assert.deepEqual(umbrella.position, getScenePoint(figure, 'leftPalm').position)
  const glasses = scene.props.find(({ kind }) => kind === 'glasses')!
  assert.ok(glasses.position[1] > figure.position[1])
  assert.ok(Math.abs(glasses.rotation.y - 45) < 0.001)
  assertSceneRoundTrip(scene)
})

test('场景文档拒绝越界关节、损坏引用、重复对象与无效名称', () => {
  const scene = createScene('合照 ✌️')
  const figure = scene.figures[0]!
  assert.equal(parseSceneDocument(JSON.stringify(scene)).name, scene.name)
  figure.hands.left.index[1].x = Infinity
  assert.throws(() => parseSceneDocument(JSON.stringify(scene)), /无效/)
  figure.hands.left.index[1].x = 10
  scene.contacts = [
    {
      id: 'contact',
      source: { figureId: figure.id, point: 'leftPalm' },
      target: { kind: 'figure', figureId: 'missing', point: 'leftPalm' },
    },
  ]
  assert.throws(() => parseSceneDocument(JSON.stringify(scene)), /无效/)
  scene.contacts = []
  scene.figures.push(createFigure(figure.id, '重名人物'))
  assert.throws(() => parseSceneDocument(JSON.stringify(scene)), /无效/)
  scene.figures.pop()
  scene.name = '\ud800'
  assert.throws(() => parseSceneDocument(JSON.stringify(scene)), /无效/)
})

const landmarks: [number, SceneJoint][] = [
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

function detectedPerson(id: number, x: number, z: number): DetectedPerson {
  const figure = createFigure(`sample-${id}`)
  figure.position = [x, 0.94, z]
  const rig = createKinematicFigure()
  rig.update(figure)
  const camera = new PerspectiveCamera(35, 4 / 3, 0.015, 160)
  camera.position.set(0, 0.9, 4)
  camera.lookAt(0, 0.9, 0)
  camera.updateMatrixWorld(true)
  const missing = () => ({ x: 0, y: 0, z: 0, visibility: 0 })
  const image: PhotoPoint[] = Array.from({ length: 33 }, missing)
  const world: PhotoPoint[] = Array.from({ length: 33 }, missing)
  for (const [index, joint] of landmarks) {
    const position = rig.groups[joint].getWorldPosition(new Vector3())
    const relative = position.clone().sub(new Vector3(...figure.position))
    const screen = position.project(camera)
    image[index] = { x: (screen.x + 1) / 2, y: (1 - screen.y) / 2, z: screen.z, visibility: 1 }
    world[index] = { x: relative.x, y: -relative.y, z: -relative.z }
  }
  return { id, image, world, hands: {}, uncertainHands: [] }
}

test('照片拟合保留多人从左到右的站位和相对远近，遮挡提示可随结果进入场景', () => {
  const people = [detectedPerson(1, -0.55, 0.25), detectedPerson(2, 0.55, -0.25)]
  const result = { width: 800, height: 600, people, hands: [], partial: false }
  const { scene, notes } = fitPhotoPeople(result, [1, 2])
  assert.equal(scene.figures.length, 2)
  assert.ok(scene.figures[0]!.position[0] < scene.figures[1]!.position[0])
  assert.ok(scene.figures[0]!.position[2] > scene.figures[1]!.position[2])
  assert.deepEqual(scene.views[0]?.camera, scene.camera)
  assert.match(notes.join(' '), /待确认.*手指/)
  assertSceneRoundTrip(scene)
  assert.equal(fitPhotoPeople(result, [2]).scene.figures[0]?.name, '人物 2')
})

test('检测手按腕部归属分配，单独提取右手时保留右手来源与特写', () => {
  const person = detectedPerson(1, 0, 0)
  const wrist = person.image[16]!
  const hand: DetectedHand = {
    side: 'right',
    score: 0.99,
    image: Array.from({ length: 21 }, () => ({ ...wrist })),
    world: Array.from({ length: 21 }, (_, index) => ({
      x: (index % 4) * 0.01,
      y: Math.floor(index / 4) * 0.02,
      z: index * 0.002,
    })),
  }
  const people = associatePhotoHands([person], [hand], 4 / 3)
  assert.equal(people[0]?.hands.right, hand)
  assert.ok(photoReviewAreas(person).includes('左手手指'))
  const { scene, handSides } = fitPhotoHands(
    { width: 800, height: 600, people, hands: [hand], partial: false },
    [1],
  )
  assert.deepEqual(handSides, ['right'])
  assert.deepEqual(scene.asset, { kind: 'hand', side: 'right' })
  assert.equal(scene.ratio, 'square')
  assertSceneRoundTrip(scene)
})
