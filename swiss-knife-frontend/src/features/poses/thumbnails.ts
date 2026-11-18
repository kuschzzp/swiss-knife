/**
 * 缩略图使用编辑器同一套三维人偶与关节数据，不使用编号或相同装饰图代替姿态。
 * 一批请求共享一个离屏WebGL上下文，逐帧生成并在队列清空后释放GPU资源。
 */
import type { PoseState } from './types'

const cache = new Map<string, string>()
const pending = new Map<string, Promise<string>>()
const queue: {
  key: string
  state: PoseState
  resolve: (url: string) => void
  reject: (e: unknown) => void
}[] = []
let running = false

export function poseThumbnail(state: PoseState): Promise<string> {
  const key = JSON.stringify(state)
  const existing = cache.get(key)
  if (existing) return Promise.resolve(existing)
  const queued = pending.get(key)
  if (queued) return queued
  const promise = new Promise<string>((resolve, reject) => {
    queue.push({ key, state, resolve, reject })
  })
  pending.set(key, promise)
  if (!running) {
    running = true
    void renderQueue()
  }
  return promise
}

async function renderQueue() {
  let cleanup: (() => void) | undefined
  try {
    const [THREE, { createMannequin }] = await Promise.all([import('three'), import('./mannequin')])
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    const scene = new THREE.Scene()
    cleanup = () => {
      const geometries = new Set<import('three').BufferGeometry>()
      const materials = new Set<import('three').Material>()
      scene.traverse((object) => {
        const mesh = object as import('three').Mesh
        if (mesh.geometry) geometries.add(mesh.geometry)
        if (mesh.material)
          for (const material of Array.isArray(mesh.material) ? mesh.material : [mesh.material])
            materials.add(material)
      })
      geometries.forEach((geometry) => geometry.dispose())
      materials.forEach((material) => material.dispose())
      renderer.dispose()
      renderer.forceContextLoss()
    }
    renderer.setSize(240, 280)
    renderer.setPixelRatio(1)
    renderer.outputColorSpace = THREE.SRGBColorSpace
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.15
    scene.background = new THREE.Color(0xf1f4f8)
    const figure = createMannequin()
    scene.add(figure.root, figure.skeleton)
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8996a8, 2.5))
    const light = new THREE.DirectionalLight(0xfff2dc, 3.6)
    light.position.set(3, 5, 4)
    scene.add(light)
    const rim = new THREE.DirectionalLight(0xa5c6ff, 2)
    rim.position.set(-3, 2, -2)
    scene.add(rim)
    const camera = new THREE.PerspectiveCamera(35, 240 / 280, 0.02, 60)
    while (queue.length) {
      const task = queue.shift()!
      try {
        figure.update(task.state)
        figure.select('leftShoulder', false)
        // 预设统一按人体实际边界构图，坐姿和抬臂均能完整显示。
        const bounds = new THREE.Box3().setFromObject(figure.root)
        const center = bounds.getCenter(new THREE.Vector3())
        const size = bounds.getSize(new THREE.Vector3())
        const distance = Math.max(size.y, size.x / camera.aspect, size.z) * 1.95
        camera.position
          .copy(center)
          .add(new THREE.Vector3(0.32, 0.13, 1).normalize().multiplyScalar(distance))
        camera.lookAt(center)
        renderer.render(scene, camera)
        const url = renderer.domElement.toDataURL('image/png')
        cache.set(task.key, url)
        // 缓存有明确上限，避免长期编辑不同姿态后保留无界图片。
        if (cache.size > 100) cache.delete(cache.keys().next().value!)
        task.resolve(url)
      } catch (cause) {
        task.reject(cause)
      } finally {
        pending.delete(task.key)
      }
      // 背景标签页也继续收尾，避免requestAnimationFrame暂停后长期占用GPU上下文。
      if (queue.length) await new Promise<void>((resolve) => setTimeout(resolve, 0))
    }
  } catch (cause) {
    for (const task of queue.splice(0)) {
      pending.delete(task.key)
      task.reject(cause)
    }
  } finally {
    cleanup?.()
    running = false
  }
}
