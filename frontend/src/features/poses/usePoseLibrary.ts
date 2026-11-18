/** 私人图库的账号边界与保存状态；不把登录失败悄悄降级为内存保存。 */
import { onUnmounted, ref, watch } from 'vue'
import { useStudio } from '../../studio'
import { poseService } from './service'
import type { PersonalPose } from './service'
import type { PoseState } from './types'

export function usePoseLibrary() {
  const studio = useStudio()
  const personal = ref<PersonalPose[]>([])
  const loading = ref(false)
  const saving = ref(false)
  const error = ref('')
  let request = 0
  let live = true

  async function load() {
    const current = ++request
    const owner = studio.session.value.user?.username
    personal.value = []
    error.value = ''
    if (!owner) {
      loading.value = false
      return
    }
    loading.value = true
    try {
      const items = await poseService.list()
      if (live && current === request && studio.session.value.user?.username === owner)
        personal.value = items
    } catch (cause) {
      if (live && current === request) {
        studio.handleUnauthorized(cause)
        error.value = cause instanceof Error ? cause.message : '我的姿势加载失败。'
      }
    } finally {
      if (live && current === request) loading.value = false
    }
  }

  async function save(file: File, state: PoseState, id?: string) {
    if (saving.value || !studio.requireAccount()) return null
    const owner = studio.session.value.user?.username
    saving.value = true
    error.value = ''
    try {
      const saved = await poseService.save(file, state, id)
      if (!live || owner !== studio.session.value.user?.username) return null
      personal.value = [saved, ...personal.value.filter((item) => item.id !== saved.id)]
      return saved
    } catch (cause) {
      if (live && owner === studio.session.value.user?.username) {
        studio.handleUnauthorized(cause)
        error.value = cause instanceof Error ? cause.message : '姿势保存失败，请重试。'
      }
      return null
    } finally {
      if (live) saving.value = false
    }
  }

  watch(() => studio.session.value.user?.username, load, { immediate: true })
  onUnmounted(() => {
    live = false
    request++
  })
  return { personal, loading, saving, error, load, save }
}
