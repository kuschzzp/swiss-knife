<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { adminApi } from '../service';
import type { AdminChannel, ChannelInput, ChannelPreset } from '../types';
import StudioSelect from '../../../components/StudioSelect.vue';
import StudioCheck from '../../../components/StudioCheck.vue';
const props = defineProps<{ item: AdminChannel | null; busy: boolean }>();
const channel = defineModel<ChannelInput>({ required: true });
const presets = ref<ChannelPreset[]>([]);
const presetId = ref('custom');
const error = ref('');
const selected = computed(() => presets.value.find(row => row.id === presetId.value));
const protocolOptions = computed(() => [...new Map(presets.value.map(row => [row.protocol, { value: row.protocol, label: row.protocol_label }])).values()]);
const referenceOptions = [{ value: 'image', label: 'image' }, { value: 'image[]', label: 'image[]' }];
const keyRequired = computed(() => {
  if (!props.item?.has_api_key) return true;
  if (props.item.protocol !== channel.value.protocol) return true;
  try { return new URL(props.item.base_url).origin !== new URL(channel.value.base_url).origin; }
  catch { return true; }
});
function applyPreset(id: string) {
  const preset = presets.value.find(row => row.id === id);
  if (!preset) return;
  presetId.value = id;
  Object.assign(channel.value, { protocol: preset.protocol, base_url: preset.base_url, reference_field: preset.reference_field, api_key: '' });
  if (!channel.value.name || presets.value.some(row => row.name === channel.value.name)) channel.value.name = preset.id === 'custom' ? '' : preset.name;
}
onMounted(async () => {
  try { presets.value = await adminApi<ChannelPreset[]>('channel-presets/'); }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '渠道预设读取失败。'; }
});
</script>
<template>
  <div v-if="!item" class="admin-field-wide admin-preset-picker">
    <span class="admin-field-label">选择服务商</span>
    <div class="admin-preset-grid" role="group" aria-label="渠道预设">
      <button v-for="preset in presets" :key="preset.id" type="button" class="admin-button" :disabled="busy"
        :aria-pressed="presetId === preset.id" @click="applyPreset(preset.id)">{{ preset.name }}</button>
    </div>
    <p v-if="selected" class="admin-form-hint">{{ selected.description }} <a :href="selected.docs_url" target="_blank" rel="noopener noreferrer">接口文档 ↗</a></p>
    <p v-if="selected" class="admin-form-hint">{{ selected.discovery_notice }}</p>
  </div>
  <p v-if="error" class="admin-feedback admin-feedback-error admin-field-wide" role="alert">{{ error }}</p>
  <div class="admin-form-field admin-field-wide">
    <label for="admin-channel-protocol">接口协议</label>
    <StudioSelect id="admin-channel-protocol" v-model="channel.protocol" :options="protocolOptions" label="接口协议" :disabled="busy || !presets.length" />
    <small class="admin-form-hint">协议决定请求格式；模型能力需保存后按实际权限配置。</small>
  </div>

            <label
              >渠道名称<input
                v-model="channel.name"
                required
                maxlength="100"
                placeholder="例如 主生图渠道"
                autofocus
            /></label>
            <label
              >路由优先级<input
                v-model.number="channel.priority"
                type="number"
                min="-2147483648"
                max="2147483647"
                step="1"
                required
              /><small>数字越大越优先，同级按渠道名称自然排序。</small></label
            >
            <label class="admin-field-wide"
              >API 基础地址<input
                v-model="channel.base_url"
                type="url"
                required
                maxlength="500"
                placeholder="https://api.example.com/v1"
            /></label>
            <label class="admin-field-wide"
              >API Key<input
                v-model="channel.api_key"
                type="password"
                :required="keyRequired"
                maxlength="4096"
                autocomplete="new-password"
                :placeholder="
                  item?.has_api_key
                    ? '留空保留已保存的密钥'
                    : '输入渠道密钥'
                "
              /><small>{{ keyRequired && item?.has_api_key ? "来源或协议已变更，请输入对应的新密钥。" : "加密保存，提交后不会回显。" }}</small></label
            >
            <div v-if="channel.protocol === 'openai'" class="admin-form-field">
              <label for="admin-reference-field">参考图表单字段</label
              ><StudioSelect
                id="admin-reference-field"
                :model-value="channel.reference_field"
                :options="referenceOptions"
                label="参考图表单字段"
                :disabled="busy"
                @update:model-value="
                  channel.reference_field =
                    $event === 'image[]' ? 'image[]' : 'image'
                "
              />
            </div>
            <div class="admin-checks">
              <StudioCheck v-model="channel.enabled" :disabled="busy"
                >启用渠道</StudioCheck
              >
            </div>
            <p class="admin-form-hint admin-field-wide">
              保存后即可拉取此渠道的模型目录，勾选需要启用的模型。
            </p>
          </template>
<style scoped>
.admin-preset-picker { display: grid; gap: 10px; }
.admin-preset-grid { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 8px; }
.admin-preset-grid .admin-button { white-space: normal; min-width: 0; justify-content: center; }
.admin-preset-grid [aria-pressed="true"] { color: var(--blue); border-color: var(--blue); background: var(--blue-tint); }
</style>
