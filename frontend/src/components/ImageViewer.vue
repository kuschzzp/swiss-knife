<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { IconDownload, IconX } from '@tabler/icons-vue'

const props = defineProps<{ url: string | null; download?: string; filename?: string; label: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement | null>(null)
let trigger: HTMLElement | null = null
watch(() => props.url, async url => {
  await nextTick()
  if (url && !dialog.value?.open) {
    trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
    dialog.value?.showModal()
  } else if (!url) {
    dialog.value?.close()
    trigger?.focus()
    trigger = null
  }
})
</script>

<template>
  <dialog ref="dialog" class="modal image-viewer" aria-label="图片预览" @cancel.prevent="emit('close')" @click.self="emit('close')">
    <div class="viewer-content">
      <div class="viewer-toolbar">
        <h2>{{ label }}</h2>
        <div class="button-row">
          <a v-if="download" :href="download" :download="filename || ''" class="button secondary"><IconDownload /> 下载</a>
          <button class="icon-button" type="button" aria-label="关闭图片预览" @click="emit('close')"><IconX /></button>
        </div>
      </div>
      <img v-if="url" :src="url" :alt="label">
    </div>
  </dialog>
</template>
