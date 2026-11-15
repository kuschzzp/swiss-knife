import { ref } from 'vue'
import { api } from '../../api'
import type { Model } from '../../api'

export function useCatalog(getVersion: () => number, selectedId: () => string, requiresReference: () => boolean, selectModel: (id: string) => void) {
  const models = ref<Model[]>([])
  const modelsError = ref('')
  const modelsLoading = ref(false)
  async function loadModels() {
    const version = getVersion()
    modelsLoading.value = true
    modelsError.value = ''
    try {
      const loaded = await api<Model[]>('models/')
      if (version !== getVersion()) return
      models.value = loaded
      if (!models.value.some(model => String(model.id) === selectedId())) {
        const model = requiresReference()
          ? models.value.find(model => model.supports_reference) || models.value[0]
          : models.value[0]
        if (model) selectModel(String(model.id))
      } else {
        selectModel(selectedId())
      }
    } catch (error) {
      if (version === getVersion()) modelsError.value = (error as Error).message
    } finally {
      if (version === getVersion()) modelsLoading.value = false
    }
  }

  return { models, modelsError, modelsLoading, loadModels }
}
