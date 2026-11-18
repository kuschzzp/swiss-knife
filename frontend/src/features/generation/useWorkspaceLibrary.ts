/** 工作台素材入口协调器；草稿转换在 useLibraryBindings，覆盖确认在 useSavedSelection。 */
import { ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { Job } from '../../domain/types.ts'
import type { StudioContext } from '../../studio.ts'
import type { ApplyMode, LibraryItem, LibraryView, TemplateValues } from '../library/types.ts'
import { useSavedSelection } from './useSavedSelection.ts'

export function useWorkspaceLibrary(studio: StudioContext, busy: Ref<boolean>, error: Ref<string>) {
  const { session, draft, requireAccount, handleUnauthorized } = studio
  const libraryOpen = ref(false)
  const libraryInitialTab = ref<LibraryView>('discover')
  const poseOpen = ref(false)
  const recipeOpen = ref(false)
  const recipeJob = ref<Job | null>(null)
  const selection = useSavedSelection(studio, error, () => {
    libraryOpen.value = false
  })

  watch(
    () => session.value.user?.username,
    () => {
      libraryOpen.value = poseOpen.value = recipeOpen.value = false
      libraryInitialTab.value = 'discover'
      recipeJob.value = null
      error.value = ''
    },
  )

  function libraryFailed(cause: unknown) {
    handleUnauthorized(cause)
    error.value = (cause as Error).message
  }

  function openLibrary(tab: LibraryView = 'discover') {
    if (!busy.value && requireAccount()) {
      error.value = ''
      libraryInitialTab.value = tab
      libraryOpen.value = true
    }
  }

  function openPose() {
    if (!busy.value && requireAccount()) {
      error.value = ''
      poseOpen.value = true
    }
  }

  function openRecipe(selected: Job | null = null) {
    if (!requireAccount()) return
    if (!(selected?.prompt || draft.prompt).trim()) {
      error.value = '先写一份提示词，再保存为配方。'
      return
    }
    recipeJob.value = selected
    recipeOpen.value = true
  }

  function savedRecipe() {
    recipeOpen.value = false
    draft.libraryNotice = '配方已保存，可以到灵感素材的“创作配方”中再次套用。'
  }

  function inspiration(item: LibraryItem, values: TemplateValues, mode: ApplyMode) {
    error.value = ''
    try {
      studio.applyInspiration(item, values, mode)
      libraryOpen.value = false
    } catch (cause) {
      error.value = (cause as Error).message
    }
  }

  function poseSelected(file: File, description: string) {
    error.value = ''
    try {
      studio.setPoseReference(file, description)
      poseOpen.value = false
    } catch (cause) {
      error.value = (cause as Error).message
    }
  }

  return {
    ...selection,
    libraryOpen,
    libraryInitialTab,
    poseOpen,
    recipeOpen,
    recipeJob,
    libraryFailed,
    openLibrary,
    openPose,
    openRecipe,
    savedRecipe,
    inspiration,
    poseSelected,
  }
}
