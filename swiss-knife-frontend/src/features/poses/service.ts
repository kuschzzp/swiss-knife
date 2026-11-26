/** 私人姿势沿用素材存储：PNG与可编辑关节快照始终在同一次请求中保存。 */
import { ApiError, api } from '../../shared/http.ts'
import type { LibraryAsset, AssetPage } from '../library/types'
import type { PoseExport, PoseState } from './types'
import { createPoseState, parsePoseDocument, poseDescription } from './poses.ts'
import { parseSceneDocument, sceneDescription, toScene } from './sceneDocument.ts'
import type { ScenePoseDocument } from './sceneTypes.ts'
import { safeAssetUrl } from '../generation/references.ts'

type PoseDocument = PoseState | ScenePoseDocument

export interface PersonalPose extends LibraryAsset {
  pose_document: PoseDocument | null
}

/** 旧版只有PNG的姿势仍可使用，但不伪造可编辑的关节数据。 */
export function editablePose(asset: PersonalPose): PoseState | null {
  if (asset.pose_document?.version !== 1) return null
  try {
    const state = parsePoseDocument(JSON.stringify(asset.pose_document))
    state.name = asset.name
    return state
  } catch {
    return null
  }
}

export function editableScene(asset: PersonalPose): ScenePoseDocument | null {
  if (asset.pose_document?.version === 1) {
    const state = editablePose(asset)
    return state && toScene(state)
  }
  if (!asset.pose_document) return null
  try {
    const scene = parseSceneDocument(JSON.stringify(asset.pose_document))
    scene.name = asset.name
    return scene
  } catch {
    return null
  }
}

/** 私有素材服务规范化为WebP；读取原始MIME，不套用工具接口的PNG响应限制。 */
export async function personalPoseExport(asset: PersonalPose): Promise<PoseExport> {
  if (!safeAssetUrl(asset.url)) throw new ApiError('姿势图片地址无效，请重新选择。', 0)
  const response = await fetch(asset.url, {
    credentials: 'same-origin',
    signal: AbortSignal.timeout(30_000),
  }).catch(() => {
    throw new ApiError('连接中断，请检查网络后重试。', 0)
  })
  if (!response.ok) throw new ApiError('姿势图片读取失败，请重新加载图库。', response.status)
  const blob = await response.blob()
  if (!['image/png', 'image/webp', 'image/jpeg'].includes(blob.type) || !blob.size)
    throw new ApiError('姿势图片格式无效，请重新保存。', response.status)
  const scene = asset.pose_document?.version === 2 ? editableScene(asset) : null
  const state = editablePose(asset) || { ...createPoseState(), name: asset.name }
  const extension = blob.type === 'image/png' ? 'png' : blob.type === 'image/webp' ? 'webp' : 'jpg'
  return {
    file: new File([blob], `${asset.name}.${extension}`, { type: blob.type }),
    name: asset.name,
    description: scene ? sceneDescription(scene) : poseDescription(state),
  }
}

export const poseService = {
  async list() {
    const page = await api<Omit<AssetPage, 'items'> & { items: PersonalPose[] }>('library/assets/')
    return page.items.filter((asset) => asset.kind === 'pose')
  },
  save(file: File, state: PoseDocument, id?: string) {
    const data = new FormData()
    data.append('image', file)
    data.append('name', state.name.trim())
    data.append('kind', 'pose')
    data.append('pose_document', JSON.stringify(state))
    if (id)
      return api<PersonalPose>(`library/assets/${encodeURIComponent(id)}/`, data, 'json', 'PATCH')
    return api<PersonalPose>('library/assets/', data)
  },
}
