/** 灵感中心页面编排：URL 标签页、模板套用、私人素材选择与账号反馈。 */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useStudio } from '../../studio'
import { useSavedSelection } from '../generation/useSavedSelection'
import type { ApplyMode, LibraryItem, TemplateValues } from './types'

export function useLibraryPage() {
  const route = useRoute(),
    router = useRouter(),
    studio = useStudio()
  const { session, ready } = studio
  const error = ref('')
  const tabs = [
    { id: 'discover', name: '发现灵感' },
    { id: 'favorites', name: '我的收藏' },
    { id: 'assets', name: '我的素材' },
    { id: 'recipes', name: '创作配方' },
  ]
  // URL 保存当前标签页，刷新、后退和直接分享链接都能恢复位置。
  const view = computed(() => tabs.find((item) => item.id === route.query.view)?.id || 'discover')
  const {
    selectionBusy: busy,
    pendingSelection: pending,
    chooseSaved: select,
  } = useSavedSelection(studio, error, () => router.push({ name: 'workspace' }))

  watch(
    () => session.value.user?.username,
    () => {
      error.value = ''
    },
  )
  function fail(cause: unknown) {
    studio.handleUnauthorized(cause)
    error.value = cause instanceof Error ? cause.message : '操作未完成，请重试。'
  }

  /** 模板只变更草稿，真正消耗额度的提交仍由工作台执行。 */
  async function apply(item: LibraryItem, values: TemplateValues, mode: ApplyMode) {
    error.value = ''
    try {
      studio.applyInspiration(item, values, mode)
      await router.push({ name: 'workspace' })
    } catch (cause) {
      fail(cause)
    }
  }

  return { studio, session, ready, tabs, view, busy, error, pending, fail, apply, select }
}
