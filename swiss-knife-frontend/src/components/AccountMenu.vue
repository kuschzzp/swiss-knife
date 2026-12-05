<script setup lang="ts">
/** 共用账号菜单：仅保留个人中心与退出登录，后台入口统一放在应用导航底部。 */
import { ref, watch } from 'vue'
import type { ButtonInstance, DropdownInstance } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import { IconChevronDown, IconLogout, IconUser } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import { toastError } from '../shared/toasts'
import UserAvatar from './UserAvatar.vue'
defineProps<{ admin?: boolean }>()
const { session, signOut } = useStudio()
const route = useRoute(),
  router = useRouter()
const menu = ref<DropdownInstance>()
const trigger = ref<ButtonInstance>()
const busy = ref(false)
const open = ref(false)
function closeMenu() {
  menu.value?.handleClose()
  trigger.value?.ref?.focus({ preventScroll: true })
}
async function command(value: string) {
  if (busy.value) return
  if (value !== 'logout') {
    await router.push({ name: value })
    return
  }
  busy.value = true
  try {
    await signOut()
    menu.value?.handleClose()
    await router.push({ name: 'workspace' })
  } catch (cause) {
    toastError((cause as Error).message)
  } finally {
    busy.value = false
  }
}
watch(
  () => route.fullPath,
  () => menu.value?.handleClose(),
)
</script>
<template>
  <ElDropdown
    ref="menu"
    trigger="click"
    :hide-on-click="false"
    @command="command"
    @visible-change="open = $event"
  >
    <ElButton
      link
      ref="trigger"
      class="studio-action account-trigger"
      :aria-label="`账号菜单，${session.user?.username}`"
      :aria-expanded="open"
      :disabled="busy"
      @keydown.esc.stop.prevent="closeMenu"
    >
      <UserAvatar :src="session.user?.avatar_url" /><span v-if="admin" class="account-username">{{
        session.user?.username
      }}</span
      ><IconChevronDown />
    </ElButton>
    <template #dropdown>
      <ElDropdownMenu class="account-dropdown" @keydown.esc.stop.prevent="closeMenu">
        <ElDropdownItem disabled>{{ session.user?.username }}</ElDropdownItem>
        <ElDropdownItem command="profile" :disabled="busy"><IconUser />个人中心</ElDropdownItem>
        <ElDropdownItem divided command="logout" :disabled="busy"
          ><IconLogout />{{ busy ? '正在退出…' : '退出登录' }}</ElDropdownItem
        >
      </ElDropdownMenu>
    </template>
  </ElDropdown>
</template>
<style scoped>
.account-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 0;
  padding: 0;
  background: transparent;
  min-height: 40px;
}
.account-trigger :deep(> span > svg) {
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
  min-width: 190px;
  max-width: 85vw;
}
@media (max-width: 540px) {
  .account-username {
    display: none;
  }
}
</style>
