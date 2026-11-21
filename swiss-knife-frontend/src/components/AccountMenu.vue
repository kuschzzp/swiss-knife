<script setup lang="ts">
/** 前后台共用账号菜单；退出失败可重试，不清空仍有效的本地身份。 */
import { nextTick, onMounted, onUnmounted, ref, useId, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { IconChevronDown, IconLogout, IconSettings, IconUser } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import { toastError } from '../shared/toasts'
import UserAvatar from './UserAvatar.vue'
defineProps<{ admin?: boolean }>()
const { session, signOut } = useStudio()
const route = useRoute(),
  router = useRouter()
const root = ref<HTMLElement>(),
  trigger = ref<HTMLButtonElement>()
const open = ref(false),
  busy = ref(false)
const id = `account-menu-${useId()}`
function close(focus = false) {
  open.value = false
  if (focus) trigger.value?.focus()
}
function outside(event: PointerEvent) {
  if (!root.value?.contains(event.target as Node)) close()
}
async function keyboard() {
  open.value = true
  await nextTick()
  root.value?.querySelector<HTMLAnchorElement>('nav a')?.focus()
}
async function logout() {
  if (busy.value) return
  busy.value = true
  try {
    await signOut()
    close()
    await router.push({ name: 'workspace' })
  } catch (cause) {
    toastError((cause as Error).message)
  } finally {
    busy.value = false
  }
}
watch(
  () => route.fullPath,
  () => close(),
)
onMounted(() => document.addEventListener('pointerdown', outside))
onUnmounted(() => document.removeEventListener('pointerdown', outside))
</script>
<template>
  <div
    ref="root"
    class="account-menu"
    @keydown.esc.prevent="close(true)"
    @focusout="!root?.contains($event.relatedTarget as Node) && close()"
  >
    <button
      ref="trigger"
      class="account-trigger"
      type="button"
      :aria-label="`账号菜单，${session.user?.username}`"
      :aria-expanded="open"
      :aria-controls="id"
      @click="open = !open"
      @keydown.down.prevent="keyboard"
    >
      <UserAvatar :src="session.user?.avatar_url" /><span v-if="admin" class="account-username">{{
        session.user?.username
      }}</span
      ><IconChevronDown />
    </button>
    <nav v-if="open" :id="id" class="account-dropdown" aria-label="账号操作">
      <p>{{ session.user?.username }}</p>
      <RouterLink :to="{ name: 'profile' }"><IconUser />个人中心</RouterLink>
      <RouterLink v-if="!admin && session.user?.is_superuser" :to="{ name: 'admin' }"
        ><IconSettings />管理后台</RouterLink
      >
      <button type="button" :disabled="busy" @click="logout">
        <IconLogout />{{ busy ? '正在退出…' : '退出登录' }}
      </button>
    </nav>
  </div>
</template>
<style scoped>
.account-menu {
  position: relative;
  flex: none;
}
.account-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 0;
  padding: 0;
  background: transparent;
  min-height: 40px;
}
.account-trigger > svg {
  width: 14px;
  height: 14px;
  color: var(--muted);
}
.account-username {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}
.account-dropdown {
  position: absolute;
  right: 0;
  top: calc(100% + 10px);
  z-index: 50;
  min-width: 190px;
  max-width: 85vw;
  padding: 7px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  box-shadow: var(--floating-shadow);
}
.account-dropdown p {
  padding: 9px;
  margin-bottom: 5px;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.account-dropdown a,
.account-dropdown button {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  text-align: left;
  font-size: 13px;
}
.account-dropdown a:hover,
.account-dropdown button:hover {
  background: var(--accent-tint);
}
@media (max-width: 540px) {
  .account-username {
    display: none;
  }
}
</style>
