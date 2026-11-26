import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { cloneScene } from './sceneDocument.ts'
import {
  applyScenePropTransform,
  createKinematicFigure,
  getRigPoint,
  solveSceneContacts,
  solveScenePoint,
} from './sceneKinematics.ts'
import type { SceneBalance } from './sceneKinematics.ts'
import { scenePropDefinitions } from './sceneProps.ts'
import { createRigResources, createSceneProp, createSceneRig } from './sceneRig.ts'
import type { SceneSelection } from './sceneRig.ts'
import type { SceneCamera, ScenePoint, ScenePoseDocument, Side, Vec3 } from './sceneTypes.ts'
import { exportSizes } from './types.ts'
import type { Axis, CameraView } from './types.ts'

export type { SceneSelection } from './sceneRig.ts'
export type SceneTool = 'orbit' | 'move' | 'pose'
export type SceneView = CameraView | 'bottom'

const fieldOfView = 35
const backgrounds = { paper: 0xf0f3f7, white: 0xffffff, dark: 0x283243 }
const directions: Record<SceneView, Vec3> = {
  front: [0, 0.035, 1],
  back: [0, 0.035, -1],
  left: [1, 0.035, 0],
  right: [-1, 0.035, 0],
  'three-quarter': [0.63, 0.185, 1],
  top: [0, 1, 0.001],
  bottom: [0, -0.67, 0.74],
}

function vectorArray(vector: THREE.Vector3): Vec3 {
  return [vector.x, vector.y, vector.z]
}

export function getSceneViewCamera(document: ScenePoseDocument, view: SceneView): SceneCamera {
  const bounds = new THREE.Box3()
  const rig = createKinematicFigure()
  for (const figure of document.figures) {
    if (!figure.visible) continue
    rig.update(figure)
    for (const group of Object.values(rig.groups))
      bounds.expandByPoint(group.getWorldPosition(new THREE.Vector3()))
    const [x, y, z] = figure.position
    bounds.expandByPoint(new THREE.Vector3(x - 0.26 * figure.scale, y, z - 0.14 * figure.scale))
    bounds.expandByPoint(new THREE.Vector3(x + 0.26 * figure.scale, y, z + 0.14 * figure.scale))
  }
  for (const prop of document.props) {
    const transform = new THREE.Object3D()
    applyScenePropTransform(transform, prop)
    const [min, max] = scenePropDefinitions[prop.kind].bounds
    const local = new THREE.Box3(new THREE.Vector3(...min), new THREE.Vector3(...max))
    bounds.union(local.applyMatrix4(transform.matrixWorld))
  }
  if (bounds.isEmpty())
    bounds.setFromCenterAndSize(new THREE.Vector3(0, 0.9, 0), new THREE.Vector3(0.7, 1.7, 0.4))
  const target = bounds.getCenter(new THREE.Vector3())
  const size = bounds.getSize(new THREE.Vector3())
  const [width, height] = exportSizes[document.ratio]
  const direction = new THREE.Vector3(...directions[view]).normalize()
  const right = new THREE.Vector3().crossVectors(THREE.Object3D.DEFAULT_UP, direction).normalize()
  const up = new THREE.Vector3().crossVectors(direction, right)
  const horizontal =
    Math.abs(right.x) * size.x + Math.abs(right.y) * size.y + Math.abs(right.z) * size.z
  const vertical = Math.abs(up.x) * size.x + Math.abs(up.y) * size.y + Math.abs(up.z) * size.z
  const projection = Math.tan(THREE.MathUtils.degToRad(fieldOfView * 0.5))
  const depth =
    Math.abs(direction.x) * size.x + Math.abs(direction.y) * size.y + Math.abs(direction.z) * size.z
  const distance = Math.max(
    2.6,
    (Math.max(horizontal / (width / height), vertical) * 0.6) / projection + depth * 0.35,
  )
  const position = direction.multiplyScalar(Math.min(distance, 44)).add(target)
  return { position: vectorArray(position), target: vectorArray(target), zoom: 1 }
}

function createCamera() {
  return new THREE.PerspectiveCamera(fieldOfView, 1, 0.015, 160)
}

function createSceneRenderer() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.12
  return renderer
}

function createSceneModel() {
  const scene = new THREE.Scene()
  const resources = createRigResources()
  const figures = new Map<string, ReturnType<typeof createSceneRig>>()
  const props = new Map<string, ReturnType<typeof createSceneProp>>()
  scene.add(new THREE.HemisphereLight(0xffffff, 0xa0acbb, 2.18))
  const key = new THREE.DirectionalLight(0xfff1d9, 3.2)
  key.position.set(3.5, 6, 4)
  key.castShadow = true
  key.shadow.mapSize.set(1024, 1024)
  key.shadow.camera.left = -6
  key.shadow.camera.right = 6
  key.shadow.camera.top = 6
  key.shadow.camera.bottom = -6
  key.shadow.camera.far = 24
  key.shadow.bias = -0.0002
  key.shadow.normalBias = 0.02
  scene.add(key)
  const rim = new THREE.DirectionalLight(0xb5cdf6, 1.9)
  rim.position.set(-3, 2, -2)
  scene.add(rim)
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(100, 100),
    new THREE.ShadowMaterial({ color: 0x26374d, opacity: 0.16 }),
  )
  floor.rotation.x = -Math.PI / 2
  floor.position.y = -0.019
  floor.receiveShadow = true
  scene.add(floor)
  const grid = new THREE.GridHelper(16, 80, 0xabb7c4, 0xd7dfe7)
  grid.position.y = -0.015
  scene.add(grid)

  const balanceGuide = new THREE.Group()
  const balanceMaterial = new THREE.MeshBasicMaterial({
    color: 0x12816e,
    depthTest: false,
    depthWrite: false,
  })
  const groundMarker = new THREE.Mesh(resources.sphere, balanceMaterial)
  groundMarker.renderOrder = 6
  groundMarker.scale.set(0.047, 0.007, 0.047)
  const centerMarker = new THREE.Mesh(resources.sphere, balanceMaterial)
  centerMarker.renderOrder = 6
  centerMarker.scale.setScalar(0.025)
  const line = new THREE.Mesh(resources.cylinder, balanceMaterial)
  line.renderOrder = 6
  balanceGuide.add(groundMarker, centerMarker, line)
  scene.add(balanceGuide)

  function update(
    document: ScenePoseDocument,
    guides = false,
    selection: SceneSelection | null = null,
    balance?: SceneBalance,
  ) {
    const figureIds = new Set(document.figures.map(({ id }) => id))
    const propIds = new Set(document.props.map(({ id }) => id))
    for (const [id, actor] of figures)
      if (!figureIds.has(id)) {
        actor.assembly.removeFromParent()
        actor.dispose()
        figures.delete(id)
      }
    for (const [id, item] of props)
      if (!propIds.has(id)) {
        item.object.removeFromParent()
        props.delete(id)
      }
    const { renderMode } = document
    for (const figure of document.figures) {
      let actor = figures.get(figure.id)
      if (!actor) {
        actor = createSceneRig(figure, resources)
        figures.set(figure.id, actor)
        scene.add(actor.assembly)
      }
      actor.update(figure, renderMode)
      actor.showSelection(selection, guides, figure.locked)
    }
    for (const prop of document.props) {
      let model = props.get(prop.id)
      if (model?.kind !== prop.kind) {
        model?.object.removeFromParent()
        model = createSceneProp(prop, resources)
        props.set(prop.id, model)
        scene.add(model.object)
      }
      model.update(prop, renderMode)
    }
    scene.background = new THREE.Color(
      renderMode === 'depth' ? 0x000000 : backgrounds[document.background],
    )
    floor.visible = renderMode === 'mannequin'
    grid.visible = guides && document.grid && renderMode !== 'depth'
    balanceGuide.visible = guides && Boolean(balance)
    if (balance && balanceGuide.visible) {
      balanceMaterial.color.setHex(balance.supported ? 0x12816e : 0xc47421)
      groundMarker.position.set(...balance.centerGround).y += 0.009
      centerMarker.position.set(...balance.center)
      const delta = centerMarker.position.clone().sub(groundMarker.position)
      line.position.copy(groundMarker.position).lerp(centerMarker.position, 0.5)
      line.scale.set(0.006, delta.length(), 0.006)
      line.quaternion.setFromUnitVectors(THREE.Object3D.DEFAULT_UP, delta.normalize())
    }
  }

  function setDepthRange(camera: THREE.PerspectiveCamera) {
    camera.updateMatrixWorld()
    let nearest = Infinity
    let farthest = -Infinity
    function sample(position: THREE.Vector3) {
      const depth = -position.applyMatrix4(camera.matrixWorldInverse).z
      nearest = Math.min(depth, nearest)
      farthest = Math.max(depth, farthest)
    }
    for (const actor of figures.values()) {
      if (!actor.assembly.visible) continue
      for (const joint of Object.values(actor.groups))
        sample(joint.getWorldPosition(new THREE.Vector3()))
    }
    for (const { object } of props.values()) {
      const { min, max } = new THREE.Box3().setFromObject(object)
      for (const x of [min.x, max.x])
        for (const y of [min.y, max.y])
          for (const z of [min.z, max.z]) sample(new THREE.Vector3(x, y, z))
    }
    resources.depth.uniforms.nearDepth!.value = Number.isFinite(nearest)
      ? Math.max(camera.near, nearest - 0.15)
      : 1
    resources.depth.uniforms.farDepth!.value = Number.isFinite(farthest)
      ? Math.max(resources.depth.uniforms.nearDepth!.value + 0.3, farthest + 0.15)
      : 5
  }

  function dispose() {
    for (const actor of figures.values()) actor.dispose()
    resources.dispose()
    key.shadow.dispose()
    floor.geometry.dispose()
    floor.material.dispose()
    grid.dispose()
    balanceMaterial.dispose()
    scene.clear()
  }

  return { scene, figures, props, update, setDepthRange, dispose }
}

function applyCamera(camera: THREE.PerspectiveCamera, value: SceneCamera) {
  camera.position.set(...value.position)
  camera.zoom = value.zoom
  camera.lookAt(...value.target)
  camera.updateProjectionMatrix()
}

function pngBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(Error('图片导出失败，请重试。'))),
      'image/png',
    )
  })
}

function createPngRenderer() {
  const renderer = createSceneRenderer()
  const camera = createCamera()
  const model = createSceneModel()
  async function render(document: ScenePoseDocument, width: number, height: number) {
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    applyCamera(camera, document.camera)
    model.update(document)
    if (document.renderMode === 'depth') model.setDepthRange(camera)
    renderer.render(model.scene, camera)
    return pngBlob(renderer.domElement)
  }
  function dispose() {
    model.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
  }
  return { render, dispose }
}

let offscreen: ReturnType<typeof createPngRenderer> | undefined
let exportQueue: Promise<unknown> = Promise.resolve()
let exportCleanup: ReturnType<typeof setTimeout> | undefined
let pendingExports = 0

/** Cards and creation output render the selected document camera using the same Three.js scene. */
export function exportScenePng(
  document: ScenePoseDocument,
  options?: { width?: number; height?: number },
): Promise<Blob> {
  const snapshot = cloneScene(document)
  const [nativeWidth, nativeHeight] = exportSizes[snapshot.ratio]
  const width = Math.max(
    1,
    Math.floor(
      options?.width ??
        (options?.height ? (options.height * nativeWidth) / nativeHeight : nativeWidth),
    ),
  )
  const height = Math.max(
    1,
    Math.floor(
      options?.height ??
        (options?.width ? (options.width * nativeHeight) / nativeWidth : nativeHeight),
    ),
  )
  clearTimeout(exportCleanup)
  pendingExports++
  const operation = exportQueue.then(async () => {
    offscreen ??= createPngRenderer()
    return offscreen.render(snapshot, width, height)
  })
  exportQueue = operation.then(
    () => undefined,
    () => {
      offscreen?.dispose()
      offscreen = undefined
    },
  )
  void exportQueue.then(() => {
    pendingExports--
    if (pendingExports) return
    exportCleanup = setTimeout(() => {
      offscreen?.dispose()
      offscreen = undefined
    }, 1500)
  })
  return operation
}

interface ViewportEvents {
  select: (selection: SceneSelection) => void
  change: (document: ScenePoseDocument) => void
  commit: () => void
  error: (message: string) => void
}

interface Interaction {
  selection: SceneSelection | null
  tool: SceneTool
  balance?: SceneBalance
  group?: readonly string[]
}

function selectedPoint(selection: SceneSelection): ScenePoint | undefined {
  if (selection.kind !== 'figure') return
  switch (selection.joint) {
    case 'leftWrist':
      return 'leftPalm'
    case 'rightWrist':
      return 'rightPalm'
    case 'leftAnkle':
      return 'leftFoot'
    case 'rightAnkle':
      return 'rightFoot'
    case 'leftToe':
      return 'leftForefoot'
    case 'rightToe':
      return 'rightForefoot'
  }
}

const reposition = (position: Vec3, movement: THREE.Vector3): Vec3 =>
  vectorArray(new THREE.Vector3(...position).add(movement).clampScalar(-100, 100))

function editTranslation(
  document: ScenePoseDocument,
  selection: SceneSelection,
  movement: THREE.Vector3,
  group: readonly string[] = [],
) {
  if (selection.kind === 'prop') {
    const prop = document.props.find(({ id }) => id === selection.propId)
    if (!prop) return false
    prop.position = reposition(prop.position, movement)
    solveSceneContacts(document)
    return true
  }
  const selectedIds = group.includes(selection.figureId) ? group : [selection.figureId]
  const movedIds: string[] = []
  for (const figure of document.figures) {
    if (!selectedIds.includes(figure.id) || figure.locked || !figure.visible) continue
    figure.position = reposition(figure.position, movement)
    movedIds.push(figure.id)
  }
  solveSceneContacts(document, movedIds)
  return movedIds.length > 0
}

function editRotation(
  document: ScenePoseDocument,
  selection: SceneSelection,
  change: Partial<Record<Axis, number>>,
) {
  if (selection.kind === 'prop') return false
  const figure = document.figures.find(({ id }) => id === selection.figureId)
  if (!figure || figure.locked || !figure.visible) return false
  const rotation =
    selection.kind === 'finger'
      ? figure.hands[selection.side][selection.finger][selection.segment]
      : selection.joint
        ? figure.rotations[selection.joint]
        : figure.rotation
  for (const axis of ['x', 'y', 'z'] as const) {
    const delta = change[axis]
    if (delta !== undefined)
      rotation[axis] = THREE.MathUtils.clamp(rotation[axis] + delta, -180, 180)
  }
  solveSceneContacts(document, [figure.id])
  return true
}

export function createSceneViewport(
  host: HTMLElement,
  initial: ScenePoseDocument,
  events: ViewportEvents,
) {
  const renderer = createSceneRenderer()
  renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio ?? 1, 1.75))
  const canvas = renderer.domElement
  canvas.setAttribute('aria-label', '三维姿势场景，可旋转镜头、移动人物或编辑关节')
  canvas.tabIndex = 0
  host.appendChild(canvas)
  const model = createSceneModel()
  const camera = createCamera()
  const orbit = new OrbitControls(camera, canvas)
  orbit.minDistance = 0.19
  orbit.maxDistance = 46
  orbit.maxPolarAngle = Math.PI * 0.94
  let document = initial
  let interaction: Interaction = { selection: null, tool: 'orbit' }
  let disposed = false
  let applyingCamera = false

  let drag: {
    id: number
    x: number
    y: number
    selection: SceneSelection
    document: ScenePoseDocument
    plane: THREE.Plane
    start: THREE.Vector3
    moved: boolean
  } | null = null
  const pointer = new THREE.Vector2()
  const raycaster = new THREE.Raycaster()

  function render() {
    if (disposed) return
    if (document.renderMode === 'depth') model.setDepthRange(camera)
    renderer.render(model.scene, camera)
  }

  function refreshModels() {
    model.update(
      document,
      true,
      interaction.tool === 'orbit' ? null : interaction.selection,
      interaction.balance,
    )
    render()
  }

  function update(next: ScenePoseDocument) {
    document = next
    applyingCamera = true
    try {
      applyCamera(camera, next.camera)
      orbit.target.set(...next.camera.target)
      orbit.update()
    } finally {
      applyingCamera = false
    }
    refreshModels()
  }

  function resize() {
    const { width, height } = host.getBoundingClientRect()
    if (disposed || !width || !height) return
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
    render()
  }
  const observer = new ResizeObserver(resize)
  observer.observe(host)

  function onOrbit() {
    render()
    if (applyingCamera) return
    const next = {
      ...document,
      camera: {
        position: vectorArray(camera.position),
        target: vectorArray(orbit.target),
        zoom: camera.zoom,
      },
    }
    document = next
    events.change(next)
  }
  function onOrbitEnd() {
    if (!applyingCamera) events.commit()
  }
  orbit.addEventListener('change', onOrbit)
  orbit.addEventListener('end', onOrbitEnd)

  function setInteraction(next: Interaction) {
    interaction = next
    refreshModels()
  }

  function aim(event: PointerEvent) {
    const bounds = canvas.getBoundingClientRect()
    pointer.set(
      ((event.clientX - bounds.left) / bounds.width) * 2 - 1,
      (-(event.clientY - bounds.top) / bounds.height) * 2 + 1,
    )
    raycaster.setFromCamera(pointer, camera)
  }

  function hit(event: PointerEvent) {
    aim(event)
    const markers: THREE.Object3D[] = []
    const visuals: THREE.Object3D[] = []
    for (const actor of model.figures.values()) {
      const items = actor.pickable(document.renderMode)
      markers.push(...items.markers)
      visuals.push(...items.visual)
    }
    for (const prop of model.props.values()) visuals.push(...prop.parts)
    return (
      raycaster.intersectObjects(markers, false)[0] ?? raycaster.intersectObjects(visuals, false)[0]
    )
  }

  function onDown(event: PointerEvent) {
    if (drag || interaction.tool === 'orbit' || event.button !== 0) return
    const result = hit(event)
    const selection = result?.object.userData.selection as SceneSelection | undefined
    if (!selection || !result) return
    event.preventDefault()
    event.stopImmediatePropagation()
    canvas.focus({ preventScroll: true })
    events.select(selection)
    if (
      selection.kind !== 'prop' &&
      document.figures.find(({ id }) => id === selection.figureId)?.locked
    )
      return
    drag = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      selection,
      document: cloneScene(document),
      plane: new THREE.Plane().setFromNormalAndCoplanarPoint(
        camera.getWorldDirection(new THREE.Vector3()),
        result.point,
      ),
      start: result.point,
      moved: false,
    }
    orbit.enabled = false
    canvas.setPointerCapture(event.pointerId)
  }

  function onMove(event: PointerEvent) {
    if (!drag || drag.id !== event.pointerId) return
    const { x, y, document: before, selection, plane, start } = drag
    const dx = event.clientX - x
    const dy = event.clientY - y
    if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 3) return
    const next = cloneScene(before)
    const pointName = selectedPoint(selection)
    const translate =
      interaction.tool === 'move' ||
      selection.kind === 'prop' ||
      (selection.kind === 'figure' && selection.joint === 'pelvis')
    let changed: boolean
    if (translate || (pointName && selection.kind === 'figure')) {
      aim(event)
      const intersection = raycaster.ray.intersectPlane(plane, new THREE.Vector3())
      const movement = event.shiftKey
        ? camera
            .getWorldDirection(new THREE.Vector3())
            .multiplyScalar(dy * camera.position.distanceTo(start) * 0.003)
        : intersection?.sub(start)
      if (!movement) return
      if (!translate && pointName && selection.kind === 'figure') {
        const figure = next.figures.find(({ id }) => id === selection.figureId)
        if (!figure) return
        // The drag delta is relative to pointer-down, so recompute the anchor from that snapshot.
        const rig = createKinematicFigure()
        rig.update(figure)
        const anchor = getRigPoint(rig, pointName)
        solveScenePoint(figure, pointName, reposition(anchor.position, movement), anchor.rotation)
        solveSceneContacts(next, [figure.id])
        changed = true
      } else changed = editTranslation(next, selection, movement, interaction.group)
    } else {
      changed = editRotation(
        next,
        selection,
        event.shiftKey ? { z: dx * 0.55 } : { x: dy * 0.55, y: dx * 0.55 },
      )
    }
    if (!changed) return
    drag.moved = true
    document = next
    refreshModels()
    events.change(next)
  }

  function onUp(event: PointerEvent) {
    if (!drag || drag.id !== event.pointerId) return
    const { moved } = drag
    drag = null
    orbit.enabled = true
    if (moved) events.commit()
  }

  function onKeyDown(event: KeyboardEvent) {
    const { selection, tool, group } = interaction
    if (!selection || tool === 'orbit' || event.metaKey || event.ctrlKey) return
    const delta = event.shiftKey ? 5 : 1
    const changes: Record<string, [Axis, number]> = {
      ArrowUp: ['x', -delta],
      ArrowDown: ['x', delta],
      ArrowLeft: ['y', -delta],
      ArrowRight: ['y', delta],
    }
    const change = changes[event.key]
    if (!change) return
    event.preventDefault()
    const next = cloneScene(document)
    const [axis, value] = change
    const movement =
      axis === 'x'
        ? new THREE.Vector3(0, -value * 0.015, 0)
        : new THREE.Vector3(value * 0.015, 0, 0)
    const changed =
      tool === 'move'
        ? editTranslation(next, selection, movement, group)
        : editRotation(next, selection, { [axis]: value })
    if (!changed) return
    document = next
    refreshModels()
    events.change(next)
    events.commit()
  }

  function onContextLost(event: Event) {
    event.preventDefault()
    events.error('三维画布已中断，请重新加载视口。')
  }

  canvas.addEventListener('pointerdown', onDown, true)
  canvas.addEventListener('pointermove', onMove)
  canvas.addEventListener('pointerup', onUp)
  canvas.addEventListener('pointercancel', onUp)
  canvas.addEventListener('lostpointercapture', onUp)
  canvas.addEventListener('keydown', onKeyDown)
  canvas.addEventListener('webglcontextlost', onContextLost)

  function changeCamera(value: SceneCamera) {
    const next = { ...document, camera: value }
    update(next)
    events.change(next)
    events.commit()
  }

  function setView(view: SceneView) {
    changeCamera(getSceneViewCamera(document, view))
  }

  function zoom(factor: number) {
    const target = new THREE.Vector3(...document.camera.target)
    const offset = camera.position.clone().sub(target)
    offset.setLength(
      THREE.MathUtils.clamp(offset.length() / factor, orbit.minDistance, orbit.maxDistance),
    )
    changeCamera({ ...document.camera, position: vectorArray(target.add(offset)) })
  }

  function focusHand(figureId: string, side: Side) {
    const figure = document.figures.find(({ id, visible }) => id === figureId && visible)
    const actor = model.figures.get(figureId)
    if (!figure || !actor) return
    const joint = actor.groups[`${side}Wrist`]
    const target = joint.localToWorld(new THREE.Vector3(0, -0.086, 0))
    const mount = joint.getWorldQuaternion(new THREE.Quaternion())
    const offset = new THREE.Vector3(0.13, 0.095, -0.66)
      .multiplyScalar(figure.scale)
      .applyQuaternion(mount)
    const position = target.clone().add(offset)
    changeCamera({ position: vectorArray(position), target: vectorArray(target), zoom: 1 })
  }

  function dispose() {
    if (disposed) return
    disposed = true
    observer.disconnect()
    orbit.removeEventListener('change', onOrbit)
    orbit.removeEventListener('end', onOrbitEnd)
    orbit.dispose()
    canvas.removeEventListener('pointerdown', onDown, true)
    canvas.removeEventListener('pointermove', onMove)
    canvas.removeEventListener('pointerup', onUp)
    canvas.removeEventListener('pointercancel', onUp)
    canvas.removeEventListener('lostpointercapture', onUp)
    canvas.removeEventListener('keydown', onKeyDown)
    canvas.removeEventListener('webglcontextlost', onContextLost)
    model.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
    canvas.remove()
  }

  update(initial)
  resize()
  return {
    update,
    setInteraction,
    setView,
    zoom,
    focusHand,
    exportPng: () => exportScenePng(document),
    dispose,
  }
}
