/**
 * 当前账号的前台模型目录加载器。
 * 使用身份版本号丢弃旧账号请求；目录更新后保留有效选择，否则选择兼容模型。
 */
import { ref } from 'vue'
import { api } from '../../api.ts'
import type { Model } from '../../api.ts'

export function useCatalog(
  getVersion: () => number,
  selectedId: () => string,
  requiresReference: () => boolean,
  selectModel: (id: string) => void,
) {
  const models = ref<Model[]>([])
  const modelsError = ref('')
  const modelsLoading = ref(false)
  /** 目录是否已完成一次加载。加载完成（无论成败）前列表为空不代表没有可用模型。 */
  const modelsLoaded = ref(false)
  /** 按身份版本加载目录；无论成功或失败，都只影响发起请求的当前账号。 */
  async function loadModels() {
    const version = getVersion()
    modelsLoading.value = true
    modelsError.value = ''
    try {
      const loaded = await api<Model[]>('models/')
      if (version !== getVersion()) return
      models.value = loaded
      if (!models.value.some((model) => String(model.id) === selectedId())) {
        const model = requiresReference()
          ? models.value.find((model) => model.supports_reference) || models.value[0]
          : models.value[0]
        if (model) selectModel(String(model.id))
      } else {
        selectModel(selectedId())
      }
    } catch (error) {
      if (version === getVersion()) modelsError.value = (error as Error).message
    } finally {
      if (version === getVersion()) {
        modelsLoading.value = false
        modelsLoaded.value = true
      }
    }
  }

  return { models, modelsError, modelsLoading, modelsLoaded, loadModels }
}
