<script setup lang="ts">
/** 渠道基础表单：协议与服务地址分离，始终只在当前编辑会话中持有新密钥。 */
import { computed, ref, useId, watch } from 'vue'
import { IconEye, IconEyeOff } from '@tabler/icons-vue'
import type { AdminChannel, ChannelInput, ChannelProtocol } from '../types'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioToggle from '../../../components/StudioToggle.vue'
import { channelKeyRequired } from '../channelForm'
const props = defineProps<{
  item: AdminChannel | null
  busy: boolean
  protocols: ChannelProtocol[]
}>()
const channel = defineModel<ChannelInput>({ required: true })
const showApiKey = ref(false)
const apiKeyId = `channel-api-key-${useId()}`
// 查看状态只属于当前表单；切换渠道、协议或地址时重新隐藏，不读取服务端已存密钥。
watch(
  () => [props.item?.id, channel.value.protocol, channel.value.base_url],
  () => {
    showApiKey.value = false
  },
)
const options = [
  { value: 'openai', label: 'OpenAI' },
  { value: 'gemini', label: 'Gemini' },
]
const keyRequired = computed(() => channelKeyRequired(props.item, channel.value))
/** 自定义中转地址保持原样；默认官方地址随协议切换，旧密钥不带到另一协议。 */
function changeProtocol(value: string | number) {
  if (value !== 'openai' && value !== 'gemini') return
  const wasDefault =
    !channel.value.base_url ||
    props.protocols.some((entry) => entry.base_url === channel.value.base_url)
  channel.value.protocol = value
  channel.value.api_key = ''
  if (wasDefault)
    channel.value.base_url =
      props.protocols.find((entry) => entry.protocol === value)?.base_url ?? ''
}
</script>
<template>
  <ElFormItem class="admin-field-wide" label="渠道名称" prop="name">
    <ElInput v-model="channel.name" maxlength="100" placeholder="例如 我的生图渠道" autofocus />
  </ElFormItem>
  <ElFormItem class="admin-field-wide" label="渠道展示名称" prop="display_name">
    <ElInput v-model="channel.display_name" maxlength="100" placeholder="留空时显示默认序号" />
    <small>在画图设置的模型列表中标识来源渠道；留空按渠道排序显示“默认1”“默认2”…。</small>
  </ElFormItem>
  <ElFormItem class="admin-field-wide" label="接口协议" prop="protocol">
    <StudioSelect
      id="admin-channel-protocol"
      :model-value="channel.protocol"
      :options="options"
      label="接口协议"
      :disabled="busy"
      @update:model-value="changeProtocol"
    />
  </ElFormItem>
  <ElFormItem class="admin-field-wide" label="API 地址" prop="base_url">
    <ElInput
      v-model="channel.base_url"
      type="url"
      maxlength="500"
      placeholder="https://api.example.com/v1"
    />
  </ElFormItem>
  <ElFormItem class="admin-field-wide" label="API Key" prop="api_key" :for="apiKeyId">
    <div class="channel-secret-input">
      <ElInput
        :id="apiKeyId"
        v-model="channel.api_key"
        :type="showApiKey ? 'text' : 'password'"
        maxlength="4096"
        autocomplete="new-password"
        autocapitalize="none"
        :spellcheck="false"
        :placeholder="item?.has_api_key && !keyRequired ? '留空保留已保存的密钥' : '输入渠道密钥'"
      />
      <ElButton
        link
        class="channel-secret-toggle"
        :aria-label="showApiKey ? '隐藏 API Key' : '显示 API Key'"
        :aria-controls="apiKeyId"
        :aria-pressed="showApiKey"
        :disabled="busy"
        @click="showApiKey = !showApiKey"
      >
        <component :is="showApiKey ? IconEyeOff : IconEye" aria-hidden="true" />
      </ElButton>
    </div>
  </ElFormItem>
  <ElFormItem class="channel-priority-field" label="路由优先级" prop="priority">
    <ElInput
      v-model.number="channel.priority"
      type="number"
      min="-2147483648"
      max="2147483647"
      step="1"
    />
    <small>数值越大，越优先使用此渠道。</small>
  </ElFormItem>
  <ElFormItem class="admin-checks admin-field-wide" prop="enabled">
    <StudioToggle v-model="channel.enabled" :disabled="busy">启用渠道</StudioToggle>
  </ElFormItem>
</template>
<style scoped>
.channel-secret-input {
  position: relative;
  min-width: 0;
}
.channel-secret-input :deep(.el-input__inner) {
  width: 100%;
  padding-right: 38px;
}
.channel-secret-toggle {
  position: absolute;
  top: 50%;
  right: 6px;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  padding: 0;
  transform: translateY(-50%);
  border: 0;
  border-radius: var(--button-small-radius);
  background: transparent;
  color: var(--admin-muted);
}
.channel-secret-toggle:hover:not(:disabled) {
  background: var(--admin-tint);
  color: var(--admin-primary);
}
.channel-secret-toggle:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: 1px;
}
</style>
