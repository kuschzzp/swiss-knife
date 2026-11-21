<script setup lang="ts">
import { useErrorToast } from './shared/useErrorToast'

/**
 * 应用壳层：创建唯一的工作室上下文，协调前台导航、账号菜单与后台入口。
 * 响应式导航、定时轮询和全局事件只在此安装，并在卸载时成对释放。
 */
import { computed, nextTick, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  IconArrowsDiagonal,
  IconHistory,
  IconMenu2,
  IconPhoto,
  IconSettings,
  IconSparkles,
  IconUserSquareRounded,
  IconX,
  IconWalk,
  IconBookmark,
} from '@tabler/icons-vue'
import AccountMenu from './components/AccountMenu.vue'
import BrandLogo from './components/BrandLogo.vue'
import ToastMessages from './components/ToastMessages.vue'
import { createStudio, studioKey } from './studio'

const route = useRoute()
const router = useRouter()
const studio = createStudio()
provide(studioKey, studio)
const { session, sessionError, ready, authMode, initialize, pollJobs } = studio
const mobileNav = ref(false)
const railCollapsed = ref(false)
const narrowScreen = ref(false)
let mediaQuery: MediaQueryList | undefined
function resizeNavigation() {
  narrowScreen.value = Boolean(mediaQuery?.matches)
  mobileNav.value = false
}
function toggleNavigation() {
  if (narrowScreen.value) mobileNav.value = !mobileNav.value
  else railCollapsed.value = !railCollapsed.value
}
/** 手机导航打开时，将Tab焦点限制在导航内，关闭后恢复导航触发按钮。 */
function trapNavigation(event: KeyboardEvent) {
  if (!mobileNav.value || event.key !== 'Tab') return
  const links = [
    ...(event.currentTarget as HTMLElement).querySelectorAll<HTMLElement>(
      'a[href], button:not(:disabled)',
    ),
  ]
  const first = links[0],
    last = links[links.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first?.focus()
  }
}
const mainContent = ref<HTMLElement | null>(null)
const navToggle = ref<HTMLButtonElement | null>(null)
const navClose = ref<HTMLButtonElement | null>(null)
const quota = computed(() => session.value.quota)
const studioNavigation = [
  { label: '图片生成', route: 'workspace', icon: IconPhoto },
  { label: '灵感素材', route: 'library', icon: IconBookmark },
  { label: '姿势参考', route: 'poses', icon: IconWalk },
  { label: '生成记录', route: 'history', icon: IconHistory },
]
const toolsNavigation = [
  { label: '背景抠图', route: 'remove-background', icon: IconUserSquareRounded },
  { label: '图片放大', route: 'upscale', icon: IconArrowsDiagonal },
  { label: '图片增强', route: 'enhance', icon: IconSparkles },
]

// 全站只创建一个轮询时钟；各页面从同一任务缓存读取状态。
let timer: number | undefined
onMounted(() => {
  mediaQuery = window.matchMedia('(max-width: 860px)')
  resizeNavigation()
  mediaQuery.addEventListener('change', resizeNavigation)
  void initialize()
  timer = window.setInterval(() => void pollJobs(), 3000)
  document.addEventListener('visibilitychange', pollJobs)
})
onUnmounted(() => {
  mediaQuery?.removeEventListener('change', resizeNavigation)
  document.body.style.overflow = ''
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', pollJobs)
})

watch(
  () => route.fullPath,
  () => {
    mobileNav.value = false
    if (route.meta.admin) authMode.value = null
  },
)
// 所有旧入口仍可设置 authMode；由壳层统一进入完整认证页并保留返回地址和草稿。
watch(authMode, async (mode) => {
  if (!mode) return
  authMode.value = null
  if (route.meta.admin) return
  const redirect = route.meta.auth ? route.query.redirect : route.fullPath
  await router.push({
    name: mode,
    query: { redirect: typeof redirect === 'string' ? redirect : '/create' },
  })
})
watch(mobileNav, async (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
  await nextTick()
  if (open) navClose.value?.focus()
  else navToggle.value?.focus()
})

useErrorToast(sessionError)
</script>

<template>
  <RouterView v-if="route.meta.admin || route.meta.auth" />
  <div v-else class="app-shell" :class="{ 'nav-collapsed': railCollapsed }">
    <a href="#main-content" class="skip-link" @click.prevent="mainContent?.focus()">跳到主要内容</a>
    <header class="topbar" :inert="mobileNav">
      <div class="topbar-inner">
        <div class="topbar-start">
          <button
            ref="navToggle"
            class="icon-button"
            type="button"
            :aria-label="
              narrowScreen ? '打开应用导航' : railCollapsed ? '展开应用导航' : '收起应用导航'
            "
            :aria-expanded="narrowScreen ? mobileNav : !railCollapsed"
            aria-controls="studio-navigation"
            @click="toggleNavigation"
          >
            <IconMenu2 />
          </button>
          <RouterLink
            :to="{ name: 'workspace' }"
            class="mobile-topbar-brand"
            aria-label="依墨，前往图片生成"
          >
            <BrandLogo />
          </RouterLink>
        </div>
        <div class="topbar-account">
          <template v-if="session.user">
            <span v-if="quota" class="quota"
              ><IconSparkles aria-hidden="true" /><template v-if="quota.limit === null"
                ><span class="quota-label">今日额度</span><strong>不限</strong></template
              ><template v-else
                ><span class="quota-label">今日剩余</span><strong>{{ quota.remaining }}</strong
                ><span>/ {{ quota.limit }}</span></template
              ></span
            >
            <AccountMenu />
          </template>
          <template v-else
            ><button
              class="button quiet"
              type="button"
              :disabled="!ready || !!sessionError"
              @click="authMode = 'login'"
            >
              登录</button
            ><button
              class="button primary"
              type="button"
              :disabled="!ready || !!sessionError"
              @click="authMode = 'register'"
            >
              注册账号
            </button></template
          >
        </div>
      </div>
    </header>
    <button
      v-if="mobileNav"
      class="nav-scrim"
      type="button"
      tabindex="-1"
      aria-label="关闭导航"
      @click="mobileNav = false"
    ></button>
    <aside
      id="studio-navigation"
      class="studio-navigation"
      :class="{ 'mobile-open': mobileNav }"
      :role="mobileNav ? 'dialog' : undefined"
      :aria-modal="mobileNav ? true : undefined"
      aria-label="应用导航"
      :inert="narrowScreen && !mobileNav"
      @keydown.esc="mobileNav = false"
      @keydown="trapNavigation"
    >
      <div class="rail-brand">
        <RouterLink
          :to="{ name: 'workspace' }"
          aria-label="依墨，前往图片生成"
          @click="mobileNav = false"
        >
          <BrandLogo :compact="railCollapsed && !narrowScreen" />
        </RouterLink>
        <button
          ref="navClose"
          class="icon-button mobile-nav-close"
          type="button"
          aria-label="关闭导航"
          @click="mobileNav = false"
        >
          <IconX />
        </button>
      </div>
      <nav aria-label="主导航">
        <div
          v-for="group in [
            { label: '创作空间', items: studioNavigation },
            { label: '图片工具', items: toolsNavigation },
          ]"
          :key="group.label"
          class="nav-group"
        >
          <p class="nav-label">{{ group.label }}</p>
          <RouterLink
            v-for="item in group.items"
            :key="item.route"
            :to="{ name: item.route }"
            class="nav-link"
            :title="railCollapsed ? item.label : undefined"
            :aria-label="item.label"
            :class="{ active: route.name === item.route }"
            :aria-current="route.name === item.route ? 'page' : undefined"
            @click="mobileNav = false"
            ><component :is="item.icon" aria-hidden="true" /><span class="nav-copy">{{
              item.label
            }}</span></RouterLink
          >
        </div>
      </nav>
      <div class="rail-footer">
        <RouterLink
          v-if="session.user?.is_superuser"
          :to="{ name: 'admin' }"
          class="nav-link"
          aria-label="管理后台"
          ><IconSettings /><span class="nav-copy">管理后台</span></RouterLink
        >
        <div class="rail-note">
          <span class="rail-status-dot"></span><span>灵感，在这里成像</span>
        </div>
      </div>
    </aside>
    <main id="main-content" ref="mainContent" class="app-main" tabindex="-1" :inert="mobileNav">
      <div v-if="sessionError" class="feedback-actions">
        <button class="text-button" type="button" @click="initialize">重新连接</button>
      </div>
      <RouterView v-slot="{ Component }"
        ><component :is="Component" :key="String(route.name)"
      /></RouterView>
    </main>
  </div>
  <ToastMessages />
</template>
