import { HandLandmarker, PoseLandmarker } from '@mediapipe/tasks-vision'
import wasmBinaryPath from '@mediapipe/tasks-vision/vision_wasm_module_internal.wasm?url'
import wasmLoaderPath from '@mediapipe/tasks-vision/vision_wasm_module_internal.js?url'
import { associatePhotoHands } from './photoDetection.ts'
import type { DetectedHand, DetectedPerson, PosePhotoResponse } from './photoDetection.ts'

const worker = self as unknown as {
  onmessage: ((event: MessageEvent<File>) => void) | null
  postMessage(message: PosePhotoResponse): void
}
const modelBase = 'https://storage.googleapis.com/mediapipe-models/'
const poseAsset = `${modelBase}pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task`
const handAsset = `${modelBase}hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
const maxPeople = 16
let poseDetector: PoseLandmarker | undefined
let handDetector: HandLandmarker | undefined

// The loader sets ModuleFactory once per module URL. Each detector must load its own instance.
function visionFiles(detector: 'pose' | 'hand') {
  const loader = new URL(wasmLoaderPath, self.location.href)
  loader.searchParams.set('detector', detector)
  return {
    wasmLoaderPath: loader.href,
    wasmBinaryPath: new URL(wasmBinaryPath, self.location.href).href,
  }
}

async function imageForDetection(file: File) {
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
  const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height))
  if (scale === 1) return bitmap

  const canvas = new OffscreenCanvas(
    Math.max(1, Math.round(bitmap.width * scale)),
    Math.max(1, Math.round(bitmap.height * scale)),
  )
  try {
    const context = canvas.getContext('2d')
    if (!context) throw new Error('无法缩放图片')
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return canvas.transferToImageBitmap()
  } finally {
    bitmap.close()
  }
}

function sortPosition(person: DetectedPerson) {
  const left = person.image[11] ?? person.image[0]
  const right = person.image[12] ?? person.image[0]
  return (left.x + right.x) / 2
}

worker.onmessage = async ({ data }) => {
  if (typeof OffscreenCanvas === 'undefined' || typeof createImageBitmap !== 'function') {
    worker.postMessage({
      type: 'error',
      message: '当前浏览器无法在本地识别，请换用支持 WebAssembly 和离屏画布的浏览器。',
    })
    return
  }

  let image: ImageBitmap
  try {
    image = await imageForDetection(data)
  } catch {
    worker.postMessage({
      type: 'error',
      message: '无法读取这张图片，请换一张 PNG、JPEG 或 WebP 图片。',
    })
    return
  }

  try {
    if (!poseDetector || !handDetector) worker.postMessage({ type: 'loading' })
    poseDetector ??= await PoseLandmarker.createFromOptions(visionFiles('pose'), {
      baseOptions: { modelAssetPath: poseAsset, delegate: 'CPU' },
      canvas: new OffscreenCanvas(1, 1),
      runningMode: 'IMAGE',
      numPoses: maxPeople,
    })
    let partial = false
    try {
      handDetector ??= await HandLandmarker.createFromOptions(visionFiles('hand'), {
        baseOptions: { modelAssetPath: handAsset, delegate: 'CPU' },
        canvas: new OffscreenCanvas(1, 1),
        runningMode: 'IMAGE',
        numHands: maxPeople * 2,
      })
    } catch {
      partial = true
    }

    worker.postMessage({ type: 'detecting' })
    const body = poseDetector.detect(image)
    const people: DetectedPerson[] = body.landmarks
      .map((points, index) => ({
        id: index + 1,
        image: points,
        world: body.worldLandmarks[index] ?? [],
        hands: {},
        uncertainHands: [],
      }))
      .filter((person) => person.image.length === 33 && person.world.length === 33)
      .sort((a, b) => sortPosition(a) - sortPosition(b))
      .map((person, index) => ({ ...person, id: index + 1 }))
    let hands: DetectedHand[] = []
    try {
      const result = handDetector?.detect(image)
      hands =
        result?.landmarks.flatMap((points, index) => {
          const world = result.worldLandmarks[index]
          if (points.length !== 21 || world?.length !== 21) return []
          const category = result.handedness[index]?.[0]
          const side = category?.categoryName?.toLowerCase()
          return [
            {
              image: points,
              world,
              side: side === 'left' || side === 'right' ? side : undefined,
              score: category?.score ?? 0,
            },
          ]
        }) ?? []
    } catch {
      partial = true
    }
    const { width, height } = image
    worker.postMessage({
      type: 'result',
      data: {
        width,
        height,
        people: associatePhotoHands(people, hands, width / height),
        hands,
        partial,
      },
    })
  } catch {
    worker.postMessage({ type: 'error', message: '本地识别没有完成，请检查网络或换一张图片重试。' })
  } finally {
    image.close()
  }
}
