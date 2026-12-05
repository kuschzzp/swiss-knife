<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/** 独立认证路由；会话确认后展示表单，认证成功后恢复用户原先访问的本站页面。 */
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { IconArrowUpRight, IconLoader2, IconRefresh } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import AuthForm from '../components/AuthForm.vue'
import BrandLogo from '../components/BrandLogo.vue'
import LoginArtwork from '../components/LoginArtwork.vue'
import '../styles/auth.css'

const route = useRoute()
const router = useRouter()
const { session, ready, sessionError, initialize } = useStudio()
const mode = computed(() => (route.name === 'register' ? 'register' : 'login'))
const destination = computed(() => {
  const value = route.query.redirect
  // 单斜杠开头且不含控制字符或反斜杠，避免地址规范化后变成外站地址。
  if (typeof value !== 'string' || !/^\/(?!\/)[^\u0000-\u0020\\]*$/.test(value)) return '/create'
  const path = value.split(/[?#]/, 1)[0]?.replace(/\/+$/, '')
  return path === '/login' || path === '/register' ? '/create' : value
})
function openDestination() {
  return router.replace(destination.value)
}
watch(
  [ready, sessionError, () => session.value.user],
  ([loaded, error, user]) => {
    if (loaded && !error && user) void openDestination()
  },
  { immediate: true },
)

useErrorToast(sessionError)
</script>

<template>
  <div class="yimo-auth-page">
    <LoginArtwork />
    <main class="yimo-auth-main" aria-labelledby="account-auth-title">
      <nav class="yimo-auth-navigation" aria-label="登录页导航">
        <div class="yimo-auth-mobile-brand"><BrandLogo compact /></div>
        <RouterLink :to="{ name: 'workspace' }" class="yimo-auth-back"
          >返回创作台 <IconArrowUpRight aria-hidden="true"
        /></RouterLink>
      </nav>
      <div class="yimo-auth-panel">
        <header class="yimo-auth-title">
          <h1 id="account-auth-title">{{ mode === 'register' ? '开始你的创作' : '欢迎回来' }}</h1>
          <p>
            {{
              mode === 'register'
                ? '创建依墨账号，让灵感拥有更多可能。'
                : '登录依墨，继续你的创作。'
            }}
          </p>
        </header>
        <div
          v-if="!ready || (session.user && !sessionError)"
          class="yimo-auth-state"
          role="status"
          aria-busy="true"
        >
          <IconLoader2 class="yimo-auth-spinner" aria-hidden="true" />
          <p>{{ !ready ? '正在确认登录状态…' : '正在返回创作台…' }}</p>
        </div>
        <div v-else-if="sessionError" class="yimo-auth-state">
          <ElButton class="yimo-auth-submit" type="primary" @click="initialize">
            <IconRefresh aria-hidden="true" />重新连接
          </ElButton>
        </div>
        <template v-else>
          <AuthForm :mode="mode" />
          <p class="yimo-auth-switch">
            {{ mode === 'register' ? '已经有账号？' : '还没有账号？'
            }}<RouterLink
              :to="{ name: mode === 'register' ? 'login' : 'register', query: route.query }"
              >{{ mode === 'register' ? '立即登录' : '免费注册' }}</RouterLink
            >
          </p>
        </template>
        <p class="yimo-auth-meta">账号与密码仅用于本站登录。</p>
      </div>
    </main>
  </div>
</template>
