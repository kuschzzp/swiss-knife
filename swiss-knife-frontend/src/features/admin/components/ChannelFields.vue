<script setup lang="ts">
/** 渠道基础表单：协议与服务地址分离，始终只在当前编辑会话中持有新密钥。 */
import { computed, onMounted, ref, useId, watch } from 'vue'
import { IconEye, IconEyeOff } from '@tabler/icons-vue'
import { adminApi } from '../service'
import type { AdminChannel, ChannelInput, ChannelProtocol } from '../types'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioToggle from '../../../components/StudioToggle.vue'
const props = defineProps<{ item: AdminChannel | null; busy: boolean }>()
const channel = defineModel<ChannelInput>({ required: true })
const protocols = ref<ChannelProtocol[]>([])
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
const keyRequired = computed(() => {
  if (!props.item?.has_api_key || props.item.protocol !== channel.value.protocol) return true
  try {
    return new URL(props.item.base_url).origin !== new URL(channel.value.base_url).origin
  } catch {
    return true
  }
})
/** 自定义中转地址保持原样；默认官方地址随协议切换，旧密钥不带到另一协议。 */
function changeProtocol(value: string | number) {
  if (value !== 'openai' && value !== 'gemini') return
  const wasDefault =
    !channel.value.base_url ||
    protocols.value.some((entry) => entry.base_url === channel.value.base_url)
  channel.value.protocol = value
  channel.value.api_key = ''
  if (wasDefault)
    channel.value.base_url =
      protocols.value.find((entry) => entry.protocol === value)?.base_url ?? ''
}
onMounted(async () => {
  try {
    protocols.value = await adminApi<ChannelProtocol[]>('channel-protocols/')
    if (!channel.value.base_url)
      channel.value.base_url =
        protocols.value.find((entry) => entry.protocol === channel.value.protocol)?.base_url ?? ''
  } catch {
    // 目录获取失败仍可填写自定义渠道，协议枚举由前后端共同约束。
  }
})
</script>
<template>
  <label class="admin-field-wide"
    >渠道名称
    <input
      v-model="channel.name"
      required
      maxlength="100"
      placeholder="例如 我的生图渠道"
      autofocus
    />
  </label>
  <div class="admin-form-field admin-field-wide">
    <label for="admin-channel-protocol">接口协议</label>
    <StudioSelect
      id="admin-channel-protocol"
      :model-value="channel.protocol"
      :options="options"
      label="接口协议"
      :disabled="busy"
      @update:model-value="changeProtocol"
    />
  </div>
  <label class="admin-field-wide"
    >API 地址
    <input
      v-model="channel.base_url"
      type="url"
      required
      maxlength="500"
      placeholder="https://api.example.com/v1"
    />
  </label>
  <div class="admin-form-field admin-field-wide">
    <label :for="apiKeyId">API Key</label>
    <div class="channel-secret-input">
      <input
        :id="apiKeyId"
        v-model="channel.api_key"
        :type="showApiKey ? 'text' : 'password'"
        :required="keyRequired"
        maxlength="4096"
        autocomplete="new-password"
        autocapitalize="none"
        :spellcheck="false"
        :placeholder="item?.has_api_key && !keyRequired ? '留空保留已保存的密钥' : '输入渠道密钥'"
      />
      <button
        class="channel-secret-toggle"
        type="button"
        :aria-label="showApiKey ? '隐藏 API Key' : '显示 API Key'"
        :aria-controls="apiKeyId"
        :aria-pressed="showApiKey"
        :disabled="busy"
        @click="showApiKey = !showApiKey"
      >
        <component :is="showApiKey ? IconEyeOff : IconEye" aria-hidden="true" />
      </button>
    </div>
  </div>
  <details class="channel-advanced admin-field-wide">
    <summary>高级设置</summary>
    <label
      >路由优先级
      <input
        v-model.number="channel.priority"
        type="number"
        min="-2147483648"
        max="2147483647"
        step="1"
        required
      />
    </label>
  </details>
  <div class="admin-checks admin-field-wide">
    <StudioToggle v-model="channel.enabled" :disabled="busy">启用渠道</StudioToggle>
  </div>
</template>
<style scoped>
.channel-secret-input {
  position: relative;
  min-width: 0;
}
.admin-form-field .channel-secret-input > input[id] {
  width: 100%;
  padding-right: 48px;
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
