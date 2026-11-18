<script setup lang="ts">
/** 后台会话检查与加载边界视图；区分正在确认身份和连接失败，避免提前显示登录页。 */
import { computed } from 'vue'
import { IconAperture, IconArrowLeft, IconRefresh } from '@tabler/icons-vue'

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
  unavailable.value
    ? '暂时无法打开管理台'
    : props.mode === 'checking'
      ? '正在确认登录状态'
      : '正在打开管理台',
)
function retry() {
  if (props.error) window.location.reload()
  else emit('retry')
}
</script>

<template>
  <main class="admin-session-state" :aria-busy="!unavailable" aria-labelledby="session-state-title">
    <div class="session-state-panel" :role="unavailable ? undefined : 'status'">
      <span class="session-state-brand" :class="{ 'is-waiting': !unavailable }" aria-hidden="true"
        ><IconAperture
      /></span>
      <span class="session-state-wordmark">折光 <span>管理台</span></span>
      <h1 id="session-state-title">{{ title }}</h1>
      <p v-if="unavailable" role="alert">{{ message || '连接未能完成，请检查网络后重试。' }}</p>
      <p v-else>请稍候，即将继续你的工作。</p>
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
.admin-session-state {
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: 28px;
  color: var(--ink);
  background: #f7f8fb;
}
.session-state-panel {
  width: min(100%, 420px);
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}
.session-state-brand {
  display: grid;
  place-items: center;
  width: 58px;
  height: 58px;
  margin-bottom: 22px;
  border-radius: 19px;
  color: white;
  background: #096fdf;
  box-shadow: 0 12px 32px #096fdf20;
}
.session-state-brand svg {
  width: 34px;
  height: 34px;
}
.session-state-wordmark {
  font-size: 16px;
  font-weight: 650;
}
.session-state-wordmark span {
  margin-left: 8px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 400;
}
.session-state-panel h1 {
  margin-top: 24px;
  font-size: 19px;
  font-weight: 600;
}
.session-state-panel p {
  margin-top: 10px;
  color: var(--muted);
  font-size: 13px;
  overflow-wrap: anywhere;
}
.session-state-progress {
  width: 110px;
  height: 3px;
  margin-top: 28px;
  overflow: hidden;
  border-radius: 6px;
  background: #e2eafa;
}
.session-state-progress span {
  display: block;
  width: 45%;
  height: 100%;
  border-radius: inherit;
  background: var(--blue);
  animation: session-progress 1.2s ease-in-out infinite;
}
.is-waiting svg {
  animation: session-aperture 3s ease-in-out infinite;
}
.session-state-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 24px;
}
@keyframes session-progress {
  from {
    transform: translateX(-110%);
  }
  to {
    transform: translateX(330%);
  }
}
@keyframes session-aperture {
  50% {
    transform: rotate(45deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .is-waiting svg,
  .session-state-progress span {
    animation: none;
  }
  .session-state-progress span {
    width: 100%;
    opacity: 0.5;
  }
}
</style>
