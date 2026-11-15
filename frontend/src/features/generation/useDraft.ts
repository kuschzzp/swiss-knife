import { computed, reactive } from 'vue'
import type { Ref } from 'vue'
import type { ImageBackground, ImageQuality, Model, PromptTemplate } from '../../api'
import { normalizeOptions } from '../../domain/generation'

export function useDraft(models: Ref<Model[]>) {
  const draft = reactive({
    prompt: '',
    model: '',
    size: '',
    count: 1,
    quality: 'auto' as ImageQuality,
    background: 'auto' as ImageBackground,
    reference: null as File | null,
    templateRequiresReference: false,
  })
  const selectedModel = computed(() => models.value.find(model => String(model.id) === draft.model))

  function resetDraft() {
    Object.assign(draft, {
      prompt: '',
      model: models.value.length ? String(models.value[0].id) : '',
      size: models.value[0]?.sizes[0] || '',
      count: 1,
      quality: 'auto',
      background: 'auto',
      reference: null,
      templateRequiresReference: false,
    })
  }

  function applyTemplate(template: PromptTemplate) {
    draft.prompt = template.prompt
    draft.templateRequiresReference = template.requires_reference
    if (template.requires_reference && !selectedModel.value?.supports_reference) {
      const model = models.value.find(model => model.supports_reference)
      if (model) selectModel(String(model.id))
    }
  }

  function selectModel(id: string) {
    draft.model = id
    Object.assign(draft, normalizeOptions(selectedModel.value, draft, !!draft.reference))
  }

  return { draft, selectedModel, resetDraft, applyTemplate, selectModel }
}
