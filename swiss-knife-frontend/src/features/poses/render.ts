/** 将当前三维画布的PNG编码为工作台和私人素材使用的文件契约。 */
import { poseDescription } from './poses.ts'
import { sceneDescription } from './sceneDocument.ts'
import type { ScenePoseDocument } from './sceneTypes.ts'
import type { PoseExport, PoseState } from './types.ts'
export type { PoseExport } from './types.ts'
export function createPoseExport(blob: Blob, state: PoseState): PoseExport {
  if (blob.type !== 'image/png' || !blob.size) throw Error('三维画布未返回有效PNG。')
  return {
    file: new File([blob], `依墨-三维姿势-${state.presetId}.png`, { type: 'image/png' }),
    name: state.name,
    description: poseDescription(state),
  }
}

/** 从图库直接使用预设时才临时创建导出画布，结束后总是释放视口和DOM。 */
export async function exportPoseState(state: PoseState): Promise<PoseExport> {
  const { createPoseViewport } = await import('./viewport')
  const host = document.createElement('div')
  host.style.cssText =
    'position:fixed;left:-10000px;top:0;width:768px;height:1024px;pointer-events:none'
  host.setAttribute('aria-hidden', 'true')
  document.body.appendChild(host)
  let viewport: ReturnType<typeof createPoseViewport> | undefined
  try {
    viewport = createPoseViewport(host, state, {
      select: () => {},
      rotate: () => {},
      camera: () => {},
      commit: () => {},
      error: (message) => {
        throw new Error(message)
      },
    })
    return createPoseExport(await viewport.exportPng(), state)
  } finally {
    viewport?.dispose()
    host.remove()
  }
}

export async function exportSceneReference(scene: ScenePoseDocument): Promise<PoseExport> {
  if (!scene.figures.some((figure) => figure.visible))
    throw new Error('请至少显示一个人物再导出姿势。')
  const { exportScenePng } = await import('./sceneViewport')
  const png = await exportScenePng(scene)
  if (png.type !== 'image/png' || !png.size) throw new Error('三维画布未返回有效 PNG。')
  return {
    file: new File([png], '依墨-姿势参考.png', { type: 'image/png' }),
    name: scene.name,
    description: sceneDescription(scene),
  }
}
