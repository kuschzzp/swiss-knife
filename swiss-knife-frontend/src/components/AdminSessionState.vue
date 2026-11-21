<script setup lang="ts">
/** 后台会话检查与加载边界视图；区分正在确认身份和连接失败，避免提前显示登录页。 */
import { computed } from 'vue'
import { useErrorToast } from '../shared/useErrorToast'
import { IconArrowLeft, IconRefresh } from '@tabler/icons-vue'
import BrandLogo from './BrandLogo.vue'

const props = withDefaults(
  defineProps<{
    mode?: 'checking' | 'opening' | 'unavailable'
    message?: string
    error?: Error
  }>(),
  { mode: 'opening', message: '' },
)
const emit = defineEmits<{ retry: [] }>()
const unavailable = computed(() => props.mode === 'unavailable' || !!props.error)
const title = computed(() =>
  unavailable.value ? '管理台' : props.mode === 'checking' ? '正在确认登录状态' : '正在打开管理台',
)
function retry() {
  if (props.error) window.location.reload()
  else emit('retry')
}
useErrorToast(() =>
  unavailable.value ? props.message || props.error?.message || '连接未能完成，请重试。' : '',
)
</script>

<template>
  <main class="admin-session-state" :aria-busy="!unavailable" aria-labelledby="session-state-title">
    <div class="session-state-panel" :role="unavailable ? undefined : 'status'">
      <BrandLogo caption="管理台" class="session-state-brand" />
      <h1 id="session-state-title">{{ title }}</h1>

      <div v-if="unavailable" class="session-state-actions">
        <button class="button primary" type="button" @click="retry"><IconRefresh />重新加载</button>
        <RouterLink class="button secondary" :to="{ name: 'workspace' }"
          ><IconArrowLeft />返回创作台</RouterLink
        >
      </div>
      <span v-else class="session-state-progress" aria-hidden="true"><span></span></span>
    </div>
  </main>
</template>

<style scoped>
/* 会话边界与管理台保持同一品牌；加载只表达进度，避免品牌标志持续旋转。 */
.admin-session-state {
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: 28px;
  color: #111719;
  background: #f7f8f8;
}
.session-state-panel {
  width: min(100%, 440px);
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}
.session-state-brand {
  margin-bottom: 36px;
}
.session-state-panel h1 {
  margin: 0;
  font-size: 24px;
  line-height: 1.4;
  font-weight: 600;
  letter-spacing: -0.03em;
}
.session-state-panel p {
  margin-top: 12px;
  color: #727b80;
  font-size: 14px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.session-state-progress {
  width: 120px;
  height: 3px;
  margin-top: 30px;
  overflow: hidden;
  border-radius: 2px;
  background: #e2e6e8;
}
.session-state-progress span {
  display: block;
  width: 45%;
  height: 100%;
  border-radius: inherit;
  background: #275565;
  animation: session-progress 1.3s ease-in-out infinite;
}
.session-state-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
  margin-top: 28px;
}
@keyframes session-progress {
  from {
    transform: translateX(-110%);
  }
  to {
    transform: translateX(330%);
  }
}
@media (prefers-reduced-motion: reduce) {
  .session-state-progress span {
    width: 100%;
    opacity: 0.6;
    animation: none;
  }
}
</style>
