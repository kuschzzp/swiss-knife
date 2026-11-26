<script lang="ts">
import type { ScenePoseDocument, Side } from './sceneTypes'

export type PhotoPlacement = 'replace' | 'append' | 'figure' | 'hand'

export interface PosePhotoResult {
  scene: ScenePoseDocument
  image: File
  notes: string[]
  placement: PhotoPlacement
  figureIndex: number
  sourceHand: Side
  targetHand: Side
}
</script>

<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, ref, shallowRef, useId } from 'vue'
import StudioSelect from '../../components/StudioSelect.vue'
import LibraryDialog from '../library/components/LibraryDialog.vue'

const props = defineProps<{ existing?: boolean; figureName?: string; initialImage?: File }>()
const emit = defineEmits<{ apply: [result: PosePhotoResult]; close: [] }>()
const PosePhotoDialog = defineAsyncComponent(() => import('./PosePhotoDialog.vue'))
const pending = shallowRef<PosePhotoResult>()
const choosing = ref(false)
const placement = ref<PhotoPlacement>('append')
const figureIndex = ref(0)
const sourceHand = ref<Side>('left')
const targetHand = ref<Side>('left')
const detectedHands = shallowRef<Side[]>()
const usePart = computed(() => placement.value === 'figure' || placement.value === 'hand')
const identifier = useId()
const placementOptions = computed(() => [
  { value: 'append', label: '添加到当前场景' },
  { value: 'replace', label: '用提取结果替换当前场景' },
  ...(props.figureName && !detectedHands.value
    ? [{ value: 'figure', label: `将身体与手势应用到 ${props.figureName}` }]
    : []),
  ...(props.figureName ? [{ value: 'hand', label: `只将手势应用到 ${props.figureName}` }] : []),
])
const figureOptions = computed(
  () =>
    pending.value?.scene.figures.map((figure, index) => ({ value: index, label: figure.name })) ??
    [],
)
const handOptions = [
  { value: 'left', label: '左手' },
  { value: 'right', label: '右手' },
]

async function detected(
  scene: ScenePoseDocument,
  image: File,
  notes: string[],
  handSides?: Side[],
) {
  const side = handSides?.[0] ?? 'left'
  const result: PosePhotoResult = {
    scene,
    image,
    notes,
    placement: 'replace',
    figureIndex: 0,
    sourceHand: side,
    targetHand: side,
  }
  if (!props.existing) {
    emit('apply', result)
    return
  }
  pending.value = result
  detectedHands.value = handSides
  placement.value = handSides && props.figureName ? 'hand' : 'append'
  targetHand.value = side
  // Let the detection dialog restore focus and scrolling before opening another native dialog.
  await nextTick()
  choosing.value = true
}

function apply() {
  if (!pending.value) return
  emit('apply', {
    ...pending.value,
    placement: placement.value,
    figureIndex: figureIndex.value,
    sourceHand: detectedHands.value?.[figureIndex.value] ?? sourceHand.value,
    targetHand: targetHand.value,
  })
}
</script>

<template>
  <PosePhotoDialog
    v-if="!pending"
    :initial-image="initialImage"
    @close="emit('close')"
    @apply="detected"
  />
  <LibraryDialog v-else-if="choosing" title="应用提取结果" @close="emit('close')">
    <div class="pose-photo-placement">
      <p>
        已提取 {{ pending.scene.figures.length }}
        {{ detectedHands ? '个手势' : '个人物' }}。选择如何放入当前编辑器。
      </p>
      <div class="pose-photo-field">
        <label :for="`${identifier}-placement`">应用方式</label>
        <StudioSelect
          :id="`${identifier}-placement`"
          :model-value="placement"
          :options="placementOptions"
          label="应用方式"
          @update:model-value="placement = $event as PhotoPlacement"
        />
      </div>
      <div v-if="usePart" class="pose-photo-field">
        <label :for="`${identifier}-figure`">{{ detectedHands ? '来源手势' : '来源人物' }}</label>
        <StudioSelect
          :id="`${identifier}-figure`"
          :model-value="figureIndex"
          :options="figureOptions"
          :label="detectedHands ? '来源手势' : '来源人物'"
          @update:model-value="figureIndex = Number($event)"
        />
      </div>
      <div v-if="placement === 'hand'" class="pose-photo-hands">
        <div v-if="!detectedHands" class="pose-photo-field">
          <label :for="`${identifier}-source-hand`">来源手</label>
          <StudioSelect
            :id="`${identifier}-source-hand`"
            :model-value="sourceHand"
            :options="handOptions"
            label="来源手"
            @update:model-value="sourceHand = $event as Side"
          />
        </div>
        <div class="pose-photo-field">
          <label :for="`${identifier}-target-hand`">目标手</label>
          <StudioSelect
            :id="`${identifier}-target-hand`"
            :model-value="targetHand"
            :options="handOptions"
            label="目标手"
            @update:model-value="targetHand = $event as Side"
          />
        </div>
      </div>
    </div>
    <template #footer>
      <button class="button secondary" type="button" @click="emit('close')">取消</button>
      <button class="button primary" type="button" @click="apply">
        {{ placement === 'replace' ? '替换场景' : '应用姿势' }}
      </button>
    </template>
  </LibraryDialog>
</template>

<style scoped>
.pose-photo-placement {
  display: grid;
  gap: 16px;
  padding: 22px;
  font-size: 14px;
}
.pose-photo-placement p {
  margin: 0;
  color: var(--muted);
}
.pose-photo-field {
  display: grid;
  gap: 7px;
  font-size: 13px;
  font-weight: 550;
}
.pose-photo-hands {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
</style>
