<script setup lang="ts">
import type { AdminEvent } from '../types'
import { eventSummary } from '../quota'
defineProps<{ events: AdminEvent[] }>()
const labels: Record<string, string> = {
  'quota.update': '调整个人额度',
  'policy.update': '修改默认规则',
  'user.ban': '封禁账号',
  'user.unban': '解除封禁',
  'user.password_reset': '重置密码',
}
</script>
<template>
  <p v-if="!events.length" class="admin-inline-empty">暂无管理操作记录。</p>
  <ol v-else class="admin-event-list">
    <li v-for="event in events" :key="event.id">
      <div class="admin-event-heading">
        <strong>{{ labels[event.action] || '管理操作' }}</strong><StudioTime
          :value="event.created_at"
        />
      </div>
      <p>{{ eventSummary(event) }}</p>
      <p v-if="event.reason" class="admin-event-reason">原因：{{ event.reason }}</p>
      <small
        >{{ event.actor }} ·
        {{ event.target_type === 'policy' ? '全站规则' : `用户 #${event.target_id}` }}</small
      >
    </li>
  </ol>
</template>
