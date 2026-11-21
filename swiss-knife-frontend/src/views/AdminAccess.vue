<script setup lang="ts">
/** 保留管理台会话状态机；表单共用，权限仍由服务端校验。 */
import { computed, defineAsyncComponent, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { IconArrowUpRight, IconShieldLock } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import { adminAccessState } from '../domain/adminAccess'
import AdminSessionState from '../components/AdminSessionState.vue'
import AuthForm from '../components/AuthForm.vue'
import BrandLogo from '../components/BrandLogo.vue'
import LoginArtwork from '../components/LoginArtwork.vue'
import '../styles/auth.css'

const AdminView = defineAsyncComponent({
  loader: () => import('./AdminView.vue'),
  loadingComponent: AdminSessionState,
  errorComponent: AdminSessionState,
  delay: 0,
  timeout: 20_000,
})
const route = useRoute()
const router = useRouter()
const { session, ready, sessionError, initialize } = useStudio()
const access = computed(() =>
  adminAccessState(
    ready.value,
    sessionError.value,
    !!session.value.user?.is_superuser,
    route.name === 'admin-login',
  ),
)
watch(
  [access, () => route.name],
  ([state, name]) => {
    const query = { ...route.query }
    if (state === 'signin' && name === 'admin') void router.replace({ name: 'admin-login', query })
    if (state === 'redirecting') void router.replace({ name: 'admin', query })
  },
  { immediate: true },
)
</script>

<template>
  <AdminSessionState
    v-if="access === 'checking' || access === 'redirecting'"
    :mode="access === 'checking' ? 'checking' : 'opening'"
  />
  <AdminSessionState
    v-else-if="access === 'unavailable'"
    mode="unavailable"
    :message="sessionError"
    @retry="initialize"
  />
  <AdminView v-else-if="access === 'authorized'" />
  <div v-else class="yimo-auth-page">
    <LoginArtwork />
    <main class="yimo-auth-main" aria-labelledby="admin-login-title">
      <nav class="yimo-auth-navigation" aria-label="管理员登录页导航">
        <div class="yimo-auth-mobile-brand"><BrandLogo compact /></div>
        <RouterLink :to="{ name: 'workspace' }" class="yimo-auth-back"
          >返回创作台 <IconArrowUpRight aria-hidden="true"
        /></RouterLink>
      </nav>
      <div class="yimo-auth-panel">
        <header class="yimo-auth-title">
          <span class="yimo-auth-eyebrow"><IconShieldLock aria-hidden="true" />管理员入口</span>
          <h1 id="admin-login-title">管理台登录</h1>
          <p>登录依墨，管理工作室的每一处细节。</p>
        </header>
        <p v-if="session.user && !session.user.is_superuser" class="yimo-auth-notice" role="status">
          当前账号没有管理权限，请使用管理员账号登录。
        </p>
        <AuthForm mode="admin/login" :active="access === 'signin'" />
        <p class="yimo-auth-meta">仅限站点管理员访问。</p>
      </div>
    </main>
  </div>
</template>
