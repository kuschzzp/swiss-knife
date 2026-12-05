<script setup lang="ts">
/** 渠道与模型参数说明弹窗；只读展示，关闭后把焦点还给触发按钮。 */
import { onMounted, onUnmounted, ref, useId } from 'vue'
import { IconHelpCircle } from '@tabler/icons-vue'
import { CHANNEL_GUIDE } from '../channelGuide'
import StudioDialog from '../../../components/StudioDialog.vue'

const emit = defineEmits<{ close: [] }>()
const visible = ref(false)
const titleId = useId()
let opener: HTMLElement | null = null

onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  visible.value = true
})
function handleClose() {
  visible.value = false
  emit('close')
}
onUnmounted(() => {
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <StudioDialog
    append-to-body
    v-model="visible"
    class="channel-guide-dialog"
    width="760px"
    align-center
    :aria-labelledby="titleId"
    @close="handleClose"
  >
    <template #header>
      <div class="admin-dialog-title">
        <span class="admin-symbol"><IconHelpCircle /></span>
        <h2 :id="titleId">渠道与模型参数说明</h2>
      </div>
    </template>
    <div class="channel-guide">
      <p class="channel-guide-intro">
        每项列出中文含义、后台英文字段名和对应的上游参数。后台能力配置用于声明可用范围，实际请求值由用户选择；未标注上游参数的设置仅在本系统生效。
      </p>
      <section v-for="section in CHANNEL_GUIDE" :key="section.title" class="channel-guide-section">
        <h3>{{ section.title }}</h3>
        <dl>
          <div v-for="item in section.items" :key="item.name">
            <dt>{{ item.name }}</dt>
            <dd>
              <div v-if="item.configKey || item.requestKey" class="channel-guide-keys">
                <span v-if="item.configKey"
                  >后台配置 <code>{{ item.configKey }}</code></span
                >
                <span v-if="item.requestKey"
                  >上游字段 <code>{{ item.requestKey }}</code></span
                >
              </div>
              <p>{{ item.description }}</p>
              <ul v-if="item.details?.length" class="channel-guide-details">
                <li v-for="detail in item.details" :key="detail">{{ detail }}</li>
              </ul>
            </dd>
          </div>
        </dl>
      </section>
    </div>
    <template #footer>
      <ElButton type="primary" @click="handleClose">知道了</ElButton>
    </template>
  </StudioDialog>
</template>
