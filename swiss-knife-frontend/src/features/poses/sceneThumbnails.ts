import type { ScenePoseDocument } from './sceneTypes.ts'
import { exportSizes } from './types.ts'

const cache = new Map<string, string>()
const pending = new Map<string, Promise<string>>()
let queue: Promise<void> = Promise.resolve()

function imageSource(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}

export function sceneThumbnail(scene: ScenePoseDocument): Promise<string> {
  const key = JSON.stringify(scene)
  const cached = cache.get(key)
  if (cached) return Promise.resolve(cached)
  const scheduled = pending.get(key)
  if (scheduled) return scheduled

  const result = queue.then(async () => {
    const { exportScenePng } = await import('./sceneViewport')
    const [w, h] = exportSizes[scene.ratio]
    const scale = 280 / Math.max(w, h)
    const blob = await exportScenePng(scene, { width: w * scale, height: h * scale })
    const source = await imageSource(blob)
    // Keep thumbnails bounded even when the user browses many different views.
    if (cache.size >= 100) cache.delete(cache.keys().next().value!)
    cache.set(key, source)
    return source
  })
  const finish = () => {
    pending.delete(key)
  }
  pending.set(key, result)
  queue = result.then(finish, finish)
  return result
}
