<script setup lang="ts">
/**
 * 应用壳层：创建唯一的工作室上下文，协调前台导航、账号菜单与后台入口。
 * 响应式导航、定时轮询和全局事件只在此安装，并在卸载时成对释放。
 */
import { computed, nextTick, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  IconAperture,
  IconArrowsDiagonal,
  IconHistory,
  IconLayersIntersect,
  IconMenu2,
  IconLogout,
  IconPhoto,
  IconSettings,
  IconSparkles,
  IconUserSquareRounded,
  IconX,
  IconWalk,
  IconBookmark,
} from '@tabler/icons-vue'
import AuthDialog from './components/AuthDialog.vue'
import ToastMessages from './components/ToastMessages.vue'
import { createStudio, studioKey } from './studio'

const route = useRoute()
const router = useRouter()
const studio = createStudio()
provide(studioKey, studio)
const { session, sessionError, ready, authMode, initialize, signOut, pollJobs } = studio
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
const logoutError = ref('')
const logoutBusy = ref(false)
const accountMenu = ref<HTMLElement | null>(null)
const openedMenu = ref<'account' | null>(null)
const quota = computed(() => session.value.quota)
const studioNavigation = [
  { label: '图片生成', route: 'workspace', icon: IconPhoto },
  { label: '灵感素材', route: 'library', icon: IconBookmark },
  { label: '姿势参考', route: 'poses', icon: IconWalk },
  { label: '提示词模板', route: 'templates', icon: IconLayersIntersect },
  { label: '生成记录', route: 'history', icon: IconHistory },
]
const toolsNavigation = [
  { label: '背景抠图', route: 'remove-background', icon: IconUserSquareRounded },
  { label: '图片放大', route: 'upscale', icon: IconArrowsDiagonal },
  { label: '图片增强', route: 'enhance', icon: IconSparkles },
]

function toggleMenu(menu: 'account') {
  openedMenu.value = openedMenu.value === menu ? null : menu
}

function closeMenu(focus = false) {
  const menu = accountMenu.value
  if (!openedMenu.value) return
  openedMenu.value = null
  if (focus) menu?.querySelector<HTMLButtonElement>('button[aria-expanded]')?.focus()
}

function dismissMenus(event: PointerEvent) {
  const target = event.target
  if (!(target instanceof Node)) return
  const menu = accountMenu.value
  if (openedMenu.value && !menu?.contains(target)) closeMenu()
}

// 全站只创建一个轮询时钟；各页面从同一任务缓存读取状态。
let timer: number | undefined
onMounted(() => {
  mediaQuery = window.matchMedia('(max-width: 860px)')
  resizeNavigation()
  mediaQuery.addEventListener('change', resizeNavigation)
  void initialize()
  timer = window.setInterval(() => void pollJobs(), 3000)
  document.addEventListener('visibilitychange', pollJobs)
  document.addEventListener('pointerdown', dismissMenus)
})
onUnmounted(() => {
  mediaQuery?.removeEventListener('change', resizeNavigation)
  document.body.style.overflow = ''
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', pollJobs)
  document.removeEventListener('pointerdown', dismissMenus)
})

watch(
  () => route.fullPath,
  () => {
    mobileNav.value = false
    closeMenu()
    if (route.meta.admin) authMode.value = null
  },
)
watch(mobileNav, async (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
  await nextTick()
  if (open) navClose.value?.focus()
  else navToggle.value?.focus()
})

async function logout() {
  logoutBusy.value = true
  logoutError.value = ''
  try {
    await signOut()
    await router.push({ name: 'workspace' })
  } catch (error) {
    logoutError.value = (error as Error).message
  } finally {
    logoutBusy.value = false
  }
}
</script>

<template>
  <RouterView v-if="route.meta.admin" />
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
          <RouterLink :to="{ name: 'workspace' }" class="brand-link" aria-label="折光，前往图片生成"
            ><span class="brand-icon"><IconAperture aria-hidden="true" /></span>折光</RouterLink
          >
          <span class="brand-edition">图像工作室</span>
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
            <div ref="accountMenu" class="header-menu" @keydown.esc.prevent="closeMenu(true)">
              <button
                class="avatar-button"
                type="button"
                :aria-label="`账号菜单，${session.user.username}`"
                :aria-expanded="openedMenu === 'account'"
                aria-controls="studio-account-menu"
                @click="toggleMenu('account')"
              >
                <span aria-hidden="true">{{
                  session.user.username.slice(0, 1).toUpperCase()
                }}</span>
              </button>
              <Transition name="panel-reveal"
                ><div
                  v-show="openedMenu === 'account'"
                  id="studio-account-menu"
                  class="header-popover account-popover"
                >
                  <p class="account-name">{{ session.user.username }}</p>
                  <RouterLink
                    v-if="session.user.is_superuser"
                    class="account-action nav-link"
                    :to="{ name: 'admin' }"
                    ><IconSettings />管理后台</RouterLink
                  >
                  <button
                    class="account-action nav-link"
                    type="button"
                    :disabled="logoutBusy"
                    @click="logout"
                  >
                    <IconLogout />{{ logoutBusy ? '正在退出…' : '退出登录' }}
                  </button>
                  <p v-if="logoutError" class="inline-message error" role="alert">
                    {{ logoutError }}
                  </p>
                </div></Transition
              >
            </div>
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
      <div class="mobile-brand">
        <span class="brand-link"
          ><span class="brand-icon"><IconAperture /></span>折光</span
        ><button
          ref="navClose"
          class="icon-button"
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
      <div v-if="sessionError" class="global-error inline-message error" role="alert">
        {{ sessionError
        }}<button class="text-button" type="button" @click="initialize">重新连接</button>
      </div>
      <RouterView v-slot="{ Component }"
        ><component :is="Component" :key="String(route.name)"
      /></RouterView>
    </main>
  </div>
  <AuthDialog v-if="!route.meta.admin" />
  <ToastMessages />
</template>
