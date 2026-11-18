/** Three.js视口边界：相机、灯光、拾取、旋转拖拽和导出；销毁时释放全部GPU资源。 */
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { createMannequin } from './mannequin.ts'
import { exportSizes } from './types.ts'
import type { Axis, CameraView, JointName, PoseState } from './types.ts'

interface ViewportEvents {
  select: (joint: JointName) => void
  rotate: (joint: JointName, axis: Axis, value: number) => void
  camera: (value: PoseState['camera']) => void
  commit: () => void
  error: (message: string) => void
}
export function createPoseViewport(host: HTMLElement, initial: PoseState, events: ViewportEvents) {
  const scene = new THREE.Scene(),
    camera = new THREE.PerspectiveCamera(35, 1, 0.02, 60)
  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    preserveDrawingBuffer: true,
    alpha: false,
  })
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.75))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.15
  const canvas = renderer.domElement
  canvas.setAttribute('aria-label', '三维人体姿势画布，可拖动旋转视角或编辑关节')
  canvas.tabIndex = 0
  host.appendChild(canvas)
  const orbit = new OrbitControls(camera, canvas)
  orbit.enableDamping = false
  orbit.minDistance = 1.7
  orbit.maxDistance = 8
  orbit.maxPolarAngle = Math.PI * 0.9
  orbit.target.set(0, 0.95, 0)
  const figure = createMannequin()
  scene.add(figure.root, figure.skeleton)
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8996a8, 2.5))
  const key = new THREE.DirectionalLight(0xfff2dc, 3.6)
  key.position.set(3, 5, 4)
  key.castShadow = true
  key.shadow.mapSize.set(1024, 1024)
  key.shadow.camera.left = -2
  key.shadow.camera.right = 2
  key.shadow.camera.top = 3
  key.shadow.camera.bottom = -2
  // 缩短深度范围并偏移自阴影，避免细小关节表面出现锯齿状阴影痤疮。
  key.shadow.camera.near = 0.1
  key.shadow.camera.far = 12
  key.shadow.bias = -0.0002
  key.shadow.normalBias = 0.015
  scene.add(key)
  const rim = new THREE.DirectionalLight(0xa5c6ff, 2)
  rim.position.set(-3, 2, -2)
  scene.add(rim)
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(50, 50),
    new THREE.ShadowMaterial({ color: 0x26374d, opacity: 0.12 }),
  )
  floor.rotation.x = -Math.PI / 2
  floor.position.y = -0.045
  floor.receiveShadow = true
  scene.add(floor)
  const grid = new THREE.GridHelper(6, 30, 0xb8c4d0, 0xdce2e9)
  grid.position.y = -0.04
  scene.add(grid)
  const chair = new THREE.Group(),
    chairMaterial = new THREE.MeshStandardMaterial({ color: 0x92a4b6, roughness: 0.7 })
  scene.add(chair)
  const box = (size: [number, number, number], position: [number, number, number]) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(...size), chairMaterial)
    m.position.set(...position)
    m.castShadow = true
    m.receiveShadow = true
    chair.add(m)
  }
  box([0.43, 0.045, 0.43], [0, 0.43, 0.045])
  box([0.43, 0.43, 0.035], [0, 0.67, -0.15])
  for (const x of [-0.17, 0.17])
    for (const z of [-0.12, 0.22]) box([0.03, 0.42, 0.03], [x, 0.21, z])
  let state = initial,
    selected: JointName = 'leftShoulder',
    editing = true,
    disposed = false,
    applyingCamera = false
  let drag: {
    pointerId: number
    joint: JointName
    x: number
    y: number
    rotation: { x: number; y: number; z: number }
    moved: boolean
  } | null = null
  const raycaster = new THREE.Raycaster(),
    pointer = new THREE.Vector2()
  const render = () => {
    if (!disposed) renderer.render(scene, camera)
  }
  function cameraState(): PoseState['camera'] {
    return {
      position: camera.position.toArray() as [number, number, number],
      target: orbit.target.toArray() as [number, number, number],
      zoom: camera.zoom,
    }
  }
  function syncCamera(value: PoseState['camera']) {
    applyingCamera = true
    camera.position.set(...value.position)
    camera.zoom = value.zoom
    orbit.target.set(...value.target)
    camera.updateProjectionMatrix()
    orbit.update()
    applyingCamera = false
  }
  function update(next: PoseState) {
    state = next
    scene.background = new THREE.Color(
      next.background === 'dark' ? 0x202b3b : next.background === 'white' ? 0xffffff : 0xf1f4f8,
    )
    figure.update(next)
    chair.visible = next.prop === 'chair'
    grid.visible = next.grid
    syncCamera(next.camera)
    render()
  }
  function resize() {
    const rect = host.getBoundingClientRect()
    if (!rect.width || !rect.height || disposed) return
    renderer.setSize(rect.width, rect.height, false)
    camera.aspect = rect.width / rect.height
    camera.updateProjectionMatrix()
    render()
  }
  const observer = new ResizeObserver(resize)
  observer.observe(host)
  function onOrbit() {
    if (!applyingCamera) {
      events.camera(cameraState())
      render()
    }
  }
  const onOrbitEnd = () => events.commit()
  orbit.addEventListener('change', onOrbit)
  orbit.addEventListener('end', onOrbitEnd)
  function pick(event: PointerEvent) {
    const r = canvas.getBoundingClientRect()
    pointer.set(
      ((event.clientX - r.left) / r.width) * 2 - 1,
      (-(event.clientY - r.top) / r.height) * 2 + 1,
    )
    raycaster.setFromCamera(pointer, camera)
    return raycaster.intersectObjects(figure.pickable, false).find((hit) => hit.object.visible)
      ?.object.userData.joint as JointName | undefined
  }
  function down(event: PointerEvent) {
    if (drag) return
    if (!editing || event.button !== 0) return
    const joint = pick(event)
    if (!joint) return
    event.preventDefault()
    event.stopImmediatePropagation()
    selected = joint
    events.select(joint)
    figure.select(joint, true)
    drag = {
      pointerId: event.pointerId,
      joint,
      x: event.clientX,
      y: event.clientY,
      rotation: { ...state.rotations[joint] },
      moved: false,
    }
    orbit.enabled = false
    canvas.setPointerCapture(event.pointerId)
    render()
  }
  function move(event: PointerEvent) {
    if (!drag || drag.pointerId !== event.pointerId) return
    const dx = event.clientX - drag.x,
      dy = event.clientY - drag.y
    if (Math.abs(dx) + Math.abs(dy) < 3) return
    drag.moved = true
    if (event.shiftKey) events.rotate(drag.joint, 'z', drag.rotation.z + dx * 0.55)
    else {
      events.rotate(drag.joint, 'x', drag.rotation.x + dy * 0.55)
      events.rotate(drag.joint, 'y', drag.rotation.y + dx * 0.55)
    }
  }
  function up(event: PointerEvent) {
    if (!drag || drag.pointerId !== event.pointerId) return
    const changed = drag.moved
    drag = null
    orbit.enabled = true
    if (changed) events.commit()
  }
  function keydown(event: KeyboardEvent) {
    if (!editing) return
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
    events.rotate(selected, change[0], state.rotations[selected][change[0]] + change[1])
    events.commit()
  }
  function contextLost(event: Event) {
    event.preventDefault()
    events.error('三维画布已中断，请重新加载视口。')
  }
  canvas.addEventListener('pointerdown', down, true)
  canvas.addEventListener('pointermove', move)
  canvas.addEventListener('pointerup', up)
  canvas.addEventListener('pointercancel', up)
  canvas.addEventListener('lostpointercapture', up)
  canvas.addEventListener('keydown', keydown)
  canvas.addEventListener('webglcontextlost', contextLost)
  function select(joint: JointName, enabled: boolean) {
    selected = joint
    editing = enabled
    figure.select(joint, enabled)
    render()
  }
  function setView(view: CameraView) {
    const target = orbit.target.clone()
    const distance = 4.2
    const directions: Record<CameraView, [number, number, number]> = {
      front: [0, 0.1, distance],
      back: [0, 0.1, -distance],
      left: [distance, 0.1, 0],
      right: [-distance, 0.1, 0],
      'three-quarter': [2.6, 0.75, 3.7],
      top: [0, distance, 0.001],
    }
    camera.position.copy(target).add(new THREE.Vector3(...directions[view]))
    camera.zoom = 1
    orbit.update()
    events.camera(cameraState())
    events.commit()
    render()
  }
  function zoom(factor: number) {
    const offset = camera.position.clone().sub(orbit.target).multiplyScalar(factor)
    const distance = Math.max(1.7, Math.min(8, offset.length()))
    offset.setLength(distance)
    camera.position.copy(orbit.target).add(offset)
    orbit.update()
    events.camera(cameraState())
    events.commit()
    render()
  }
  async function exportPng() {
    if (disposed) throw Error('三维画布未准备好。')
    const dimensions = exportSizes[state.ratio],
      rect = host.getBoundingClientRect(),
      ratio = renderer.getPixelRatio(),
      aspect = camera.aspect
    figure.setHelpersVisible(false)
    try {
      renderer.setPixelRatio(1)
      renderer.setSize(...dimensions, false)
      camera.aspect = dimensions[0] / dimensions[1]
      camera.updateProjectionMatrix()
      render()
      return await new Promise<Blob>((resolve, reject) =>
        canvas.toBlob(
          (blob) => (blob ? resolve(blob) : reject(Error('图片导出失败，请重试。'))),
          'image/png',
        ),
      )
    } finally {
      if (!disposed) {
        renderer.setPixelRatio(ratio)
        renderer.setSize(rect.width, rect.height, false)
        camera.aspect = aspect
        camera.updateProjectionMatrix()
        figure.setHelpersVisible(true)
        render()
      }
    }
  }
  function dispose() {
    if (disposed) return
    disposed = true
    observer.disconnect()
    orbit.removeEventListener('change', onOrbit)
    orbit.removeEventListener('end', onOrbitEnd)
    orbit.dispose()
    canvas.removeEventListener('pointerdown', down, true)
    canvas.removeEventListener('pointermove', move)
    canvas.removeEventListener('pointerup', up)
    canvas.removeEventListener('pointercancel', up)
    canvas.removeEventListener('lostpointercapture', up)
    canvas.removeEventListener('keydown', keydown)
    canvas.removeEventListener('webglcontextlost', contextLost)
    const geometries = new Set<THREE.BufferGeometry>(),
      materials = new Set<THREE.Material>()
    scene.traverse((o) => {
      const m = o as THREE.Mesh
      if (m.geometry) geometries.add(m.geometry)
      if (m.material)
        for (const material of Array.isArray(m.material) ? m.material : [m.material])
          materials.add(material)
    })
    geometries.forEach((g) => g.dispose())
    materials.forEach((m) => m.dispose())
    key.shadow.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
    canvas.remove()
  }
  update(initial)
  resize()
  return { update, select, setView, zoom, exportPng, dispose }
}
