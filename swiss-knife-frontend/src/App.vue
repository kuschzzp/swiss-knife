<script setup lang="ts">
import { useErrorToast } from './shared/useErrorToast'

/**
 * 应用壳层：创建唯一的工作室上下文，协调前台导航、账号菜单与后台入口。
 * 响应式导航、定时轮询和全局事件只在此安装，并在卸载时成对释放。
 */
import { computed, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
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
  IconBookmark,
} from '@tabler/icons-vue'
import AccountMenu from './components/AccountMenu.vue'
import BrandLogo from './components/BrandLogo.vue'
import ToastMessages from './components/ToastMessages.vue'
import { createStudio, studioKey } from './studio'
import { useSideNavigation } from './shared/useSideNavigation'

const route = useRoute()
const router = useRouter()
const studio = createStudio()
provide(studioKey, studio)
const { session, sessionError, ready, authMode, initialize, pollJobs } = studio
const {
  open: mobileNav,
  collapsed: railCollapsed,
  narrowScreen,
  toggleNavigation,
  focusMobileNavigation,
  trapNavigation,
} = useSideNavigation('studio-navigation', 860)
const mainContent = ref<HTMLElement | null>(null)
const quota = computed(() => session.value.quota)
const studioNavigation = [
  { label: '图片生成', route: 'workspace', icon: IconPhoto },
  { label: '灵感素材', route: 'library', icon: IconBookmark },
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
  void initialize()
  timer = window.setInterval(() => void pollJobs(), 3000)
  document.addEventListener('visibilitychange', pollJobs)
})
onUnmounted(() => {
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
watch(
  () => [ready.value, session.value.user?.must_change_password, route.fullPath],
  () => {
    if (ready.value && session.value.user?.must_change_password && route.name !== 'profile')
      void router.replace({ name: 'profile' })
  },
  { immediate: true },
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

useErrorToast(sessionError)
</script>

<template>
  <ElConfigProvider :locale="zhCn" :z-index="3000">
    <RouterView v-if="route.meta.admin || route.meta.auth" />
    <div v-else class="app-shell" :class="{ 'nav-collapsed': railCollapsed }">
      <a href="#main-content" class="skip-link" @click.prevent="mainContent?.focus()"
        >跳到主要内容</a
      >
      <header class="topbar" :inert="mobileNav">
        <div class="topbar-inner">
          <div class="topbar-start">
            <ElButton
              link
              ref="navToggle"
              class="studio-action icon-button"
              :aria-label="
                narrowScreen ? '打开应用导航' : railCollapsed ? '展开应用导航' : '收起应用导航'
              "
              :aria-expanded="narrowScreen ? mobileNav : !railCollapsed"
              aria-controls="studio-navigation"
              @click="toggleNavigation"
            >
              <IconMenu2 />
            </ElButton>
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
              <span
                v-if="quota"
                class="quota"
                :title="
                  quota.limit === null
                    ? '管理员生图不限额'
                    : `今日免费剩余 ${quota.free_remaining ?? quota.remaining} 张，永久可用余额 ${quota.credit_available ?? 0} 张`
                "
                ><IconSparkles aria-hidden="true" /><template v-if="quota.limit === null"
                  ><span class="quota-label">今日额度</span><strong>不限</strong></template
                ><template v-else
                  ><span class="quota-label">免费</span
                  ><strong>{{
                    (quota.free_remaining ?? quota.remaining ?? 0).toLocaleString('zh-CN', {
                      notation: 'compact',
                      maximumFractionDigits: 1,
                    })
                  }}</strong
                  ><span class="quota-daily-limit">/ {{ quota.limit }}</span
                  ><span class="quota-label">余额</span
                  ><strong>{{
                    (quota.credit_available ?? 0).toLocaleString('zh-CN', {
                      notation: 'compact',
                      maximumFractionDigits: 1,
                    })
                  }}</strong></template
                ></span
              >
              <AccountMenu />
            </template>
            <template v-else
              ><ElButton text :disabled="!ready || !!sessionError" @click="authMode = 'login'">
                登录</ElButton
              >
              <ElButton
                type="primary"
                :disabled="!ready || !!sessionError"
                @click="authMode = 'register'"
              >
                注册账号
              </ElButton></template
            >
          </div>
        </div>
      </header>
      <ElButton
        link
        v-if="mobileNav"
        class="studio-action nav-scrim"
        tabindex="-1"
        aria-label="关闭导航"
        @click="mobileNav = false"
      ></ElButton>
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
        @transitionend.self="focusMobileNavigation"
      >
        <div class="rail-brand">
          <RouterLink
            :to="{ name: 'workspace' }"
            aria-label="依墨，前往图片生成"
            @click="mobileNav = false"
          >
            <BrandLogo :compact="railCollapsed && !narrowScreen" />
          </RouterLink>
          <ElButton
            link
            ref="navClose"
            class="studio-action icon-button mobile-nav-close"
            aria-label="关闭导航"
            @click="mobileNav = false"
          >
            <IconX />
          </ElButton>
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
          <div class="rail-note">
            <span class="rail-status-dot"></span><span>灵感，在这里成像</span>
          </div>
          <RouterLink
            v-if="session.user?.is_superuser"
            :to="{ name: 'admin' }"
            class="nav-link"
            aria-label="管理后台"
            ><IconSettings /><span class="nav-copy">管理后台</span></RouterLink
          >
        </div>
      </aside>
      <main id="main-content" ref="mainContent" class="app-main" tabindex="-1" :inert="mobileNav">
        <div v-if="sessionError" class="feedback-actions">
          <ElButton link class="studio-action text-button" @click="initialize">重新连接</ElButton>
        </div>
        <RouterView v-slot="{ Component }"
          ><component :is="Component" :key="String(route.name)"
        /></RouterView>
      </main>
    </div>
    <ToastMessages />
  </ElConfigProvider>
</template>
