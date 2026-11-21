/**
 * 灵感模板、个人素材与配方到生成草稿的应用服务。
 * 文件读取完成且账号身份未改变后才更新草稿，避免半完成状态或跨账号回写。
 */
import type { Ref } from 'vue'
import { ApiError } from '../../shared/http.ts'
import type { DraftReference, Model } from '../../domain/types.ts'
import { referenceLimit } from '../../domain/generation.ts'
import { safeAssetUrl, validateReferences, validateReferencePrompt } from './references.ts'
import { MAX_PROMPT_LENGTH } from '../../domain/prompt.ts'
import type {
  ApplyMode,
  LibraryAsset,
  LibraryItem,
  LibraryRecipe,
  TemplateValues,
} from '../library/types.ts'
import { defaultValues, renderTemplate } from '../library/template.ts'
import { libraryService } from '../library/service.ts'
import type { useDraft } from './useDraft.ts'

type DraftContext = ReturnType<typeof useDraft>

export function useLibraryBindings(
  context: DraftContext,
  models: Ref<Model[]>,
  identityVersion: () => number,
) {
  const { draft, selectedModel, selectModel, appendReferences } = context

  /** 优先保留当前兼容模型，否则切换到第一个支持参考图的模型。 */
  function chooseReferenceModel() {
    const count = Math.max(1, draft.references.length)
    const model =
      referenceLimit(selectedModel.value) >= count
        ? selectedModel.value
        : models.value.find((item) => referenceLimit(item) >= count)
    if (model) selectModel(String(model.id))
  }

  /** 私人素材只允许从本站受保护地址读取，不能借素材字段访问任意外部URL。 */
  async function loadAssetFile(asset: LibraryAsset): Promise<File> {
    if (!safeAssetUrl(asset.url)) throw new Error('素材地址无效，请重新选择。')
    const response = await fetch(asset.url, {
      credentials: 'same-origin',
      signal: AbortSignal.timeout(30_000),
    }).catch(() => {
      throw new ApiError('素材下载中断，请检查网络后重试。', 0)
    })
    if (!response.ok)
      throw new ApiError(
        response.status === 404 ? '这份素材已被删除，请重新选择参考图。' : '无法读取这份素材。',
        response.status,
      )
    const blob = await response.blob()
    if (
      !['image/webp', 'image/png', 'image/jpeg'].includes(blob.type) ||
      !blob.size ||
      blob.size > 10 * 1024 * 1024
    )
      throw new Error('素材格式或大小不符合参考图要求。')
    return new File(
      [blob],
      `${asset.name}.${blob.type === 'image/webp' ? 'webp' : blob.type === 'image/png' ? 'png' : 'jpg'}`,
      { type: blob.type },
    )
  }

  /** 保留可替换占位文字并校验合并长度，再一次性写入提示词、变量与参考图需求。 */
  function applyInspiration(
    item: LibraryItem,
    values: TemplateValues,
    mode: ApplyMode = 'replace',
  ) {
    const fields = defaultValues(item, values)
    // 未填写的变量仍保留原始占位文本，套用后可在工作台直接修改。
    const replacements = Object.fromEntries(
      Object.entries(fields).filter(([, value]) => value.trim()),
    )
    const prompt = renderTemplate(item.prompt, replacements).trim()
    const next =
      mode === 'append' && draft.prompt.trim() ? `${draft.prompt.trim()}\n\n${prompt}` : prompt
    if (!next || next.length > MAX_PROMPT_LENGTH)
      throw new Error(`合并后的提示词应在 1 到 ${MAX_PROMPT_LENGTH} 字符以内，请精简内容。`)
    draft.prompt = next
    draft.libraryItemId = item.id
    draft.templateValues = fields
    draft.templateRequiresReference =
      mode === 'append'
        ? draft.templateRequiresReference || item.requires_reference
        : item.requires_reference
    if (mode !== 'append') {
      draft.requiredReferenceCount = 0
      draft.pendingReferenceDescriptions = []
    }
    draft.libraryNotice = `已${mode === 'append' ? '追加' : '套用'}「${item.title}」，可继续编辑提示词。`
  }

  /** 下载完成且草稿与账号均未变动时追加，失败保留原来的全部参考图。 */
  async function setLibraryAsset(asset: LibraryAsset) {
    const version = identityVersion()
    const revision = context.revision()
    const file = await loadAssetFile(asset)
    if (version !== identityVersion()) throw new Error('账号已发生变化，请重新选择素材。')
    if (revision !== context.revision()) throw new Error('当前草稿已更新，请重新选择素材。')
    appendReferences([{ file, source: 'asset', assetId: asset.id }])
    draft.libraryNotice = `已添加「${asset.name}」作为参考图。`
  }

  /** 只有用户明确选择才下载案例参考图；身份和草稿变动后不回写旧下载结果。 */
  async function addCatalogReference(item: LibraryItem, index: number) {
    const version = identityVersion()
    const revision = context.revision()
    const reference = item.reference_images?.[index]
    if (
      !reference ||
      !item.requires_reference ||
      reference.role === 'result' ||
      reference.url === item.cover_url ||
      item.images?.some((image) => image.role === 'result' && image.url === reference.url)
    )
      throw new Error('此图片是生成示例，不能作为原案例参考图。')
    const blob = await libraryService.reference(item.id, index)
    if (version !== identityVersion()) throw new Error('账号已发生变化，请重新选择参考图。')
    if (revision !== context.revision()) throw new Error('草稿已更新，请重新选择参考图。')
    if (!blob.size || blob.size > 10 * 1024 * 1024) throw new Error('参考图须在 10 MB 以内。')
    const extension =
      blob.type === 'image/jpeg' ? 'jpg' : blob.type === 'image/webp' ? 'webp' : 'png'
    const file = new File([blob], `reference-${index + 1}.${extension}`, { type: blob.type })
    appendReferences([{ file, source: 'upload' }])
    chooseReferenceModel()
    draft.libraryNotice = `已添加「${item.title}」的第 ${index + 1} 张参考图。`
  }

  /** 姿势为独立参考图；说明在提交时按当前序号拼接，删除图片时一并移除。 */
  function setPoseReference(file: File, description: string) {
    // 私人素材会规范化为WebP，编辑器直接导出为PNG；两种来源都遵循统一图片校验。
    if (
      !file.size ||
      file.size > 10 * 1024 * 1024 ||
      !['image/png', 'image/webp', 'image/jpeg'].includes(file.type)
    )
      throw new Error('请选择有效的姿势参考图。')
    if (!description.trim() || description.length > 1000)
      throw new Error('姿势说明应在 1 到 1000 字符以内。')
    appendReferences([{ file, source: 'pose', poseDescription: description.trim() }])
  }

  /** 先恢复参考文件，再恢复文字和参数；原素材不存在时保留需要重传的显式状态。 */
  async function applyRecipe(recipe: LibraryRecipe) {
    const version = identityVersion()
    const revision = context.revision()
    const assets =
      recipe.reference_assets ?? (recipe.reference_asset ? [recipe.reference_asset] : [])
    const expected = Math.max(
      assets.length,
      recipe.reference_asset_ids?.length ?? 0,
      recipe.required_reference_count ?? 0,
      recipe.reference_asset_id || recipe.reference_missing ? 1 : 0,
    )
    let missing = 0
    const references: DraftReference[] = []
    for (const [index, asset] of assets.entries()) {
      if (!asset) {
        missing++
        continue
      }
      try {
        const file = await loadAssetFile(asset)
        const poseDescription = recipe.reference_descriptions?.[index] || undefined
        references.push({
          id: `recipe-${recipe.id}-${index}-${revision}`,
          file,
          source: poseDescription ? 'pose' : 'asset',
          assetId: asset.id,
          poseDescription,
        })
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) missing++
        else throw error
      }
    }
    missing = Math.max(missing, expected - references.length, recipe.reference_missing_count ?? 0)
    if (version !== identityVersion()) throw new Error('账号已发生变化，请重新打开配方。')
    if (revision !== context.revision()) throw new Error('当前草稿已更新，请重新套用配方。')
    const problem = validateReferences(references)
    if (problem) throw new Error(problem)
    validateReferencePrompt(recipe.prompt, references)
    // 缺少任意一张时整组重传，避免[A,C]再追加B成为[A,C,B]。
    if (missing) references.length = 0
    const originalModel = models.value.find((item) => String(item.id) === recipe.options.model)
    const model = originalModel || selectedModel.value || models.value[0]
    draft.prompt = recipe.prompt
    draft.libraryItemId = recipe.template_id
    draft.templateValues = { ...recipe.values }
    draft.references = references
    draft.editSource = null
    draft.templateRequiresReference = !!missing || !!recipe.requires_reference
    draft.requiredReferenceCount = missing ? expected : 0
    draft.pendingReferenceDescriptions = missing ? [...(recipe.reference_descriptions || [])] : []
    Object.assign(draft, recipe.options, { model: model ? String(model.id) : '' })
    if (model) selectModel(String(model.id))
    if (references.length) chooseReferenceModel()
    draft.libraryNotice = [
      `已套用配方「${recipe.name}」。`,
      !originalModel ? '原模型暂不可用，已保留当前可用模型，请检查画图设置。' : '',
      missing
        ? `原素材缺少 ${missing} 张，可直接使用提示词生成；如需还原参考效果，可按原顺序添加 ${expected} 张参考图。`
        : '',
    ]
      .filter(Boolean)
      .join(' ')
  }

  return { applyInspiration, setLibraryAsset, addCatalogReference, setPoseReference, applyRecipe }
}
