<script setup lang="ts">
import type { Vec3 } from './sceneTypes.ts'
import type { Axis, Rotation } from './types.ts'

type Bounds = [number, number]
const props = withDefaults(
  defineProps<{
    label: string
    values: Rotation | Vec3
    range?: Bounds | Record<Axis, Bounds>
    labels?: Record<Axis, string>
    step?: number
    suffix?: string
    disabled?: boolean
    slider?: boolean
  }>(),
  { step: 1, range: () => [-180, 180], suffix: '' },
)
const emit = defineEmits<{
  change: [axis: Axis, value: number]
  preview: [axis: Axis, value: number]
  commit: []
}>()
const axes = ['x', 'y', 'z'] as const

function bounds(axis: Axis) {
  return Array.isArray(props.range) ? props.range : props.range[axis]
}

function current(axis: Axis, index: number) {
  const value = Array.isArray(props.values) ? props.values[index]! : props.values[axis]
  return Number(value.toFixed(props.step < 1 ? 3 : 1))
}

function change(axis: Axis, index: number, event: Event, preview: boolean) {
  const input = event.target as HTMLInputElement
  const [min, max] = bounds(axis)
  const value = Number.isFinite(input.valueAsNumber)
    ? Math.max(min, Math.min(max, input.valueAsNumber))
    : current(axis, index)
  if (preview) emit('preview', axis, value)
  else {
    input.value = String(value)
    emit('change', axis, value)
  }
}
</script>

<template>
  <fieldset
    class="scene-axis-fields"
    :class="{ 'scene-axis-sliders': slider }"
    :disabled="disabled"
  >
    <legend>{{ label }}</legend>
    <label v-for="(axis, index) in axes" :key="axis">
      <span class="scene-axis-caption">
        <span>{{ labels?.[axis] ?? axis.toUpperCase() }}</span>
        <span v-if="slider" class="scene-axis-value">{{ current(axis, index) }}{{ suffix }}</span>
      </span>
      <input
        :type="slider ? 'range' : 'number'"
        :aria-label="`${label} · ${labels?.[axis] ?? axis.toUpperCase()}`"
        :min="bounds(axis)[0]"
        :max="bounds(axis)[1]"
        :step="step"
        :value="current(axis, index)"
        @input="slider && change(axis, index, $event, true)"
        @change="slider ? emit('commit') : change(axis, index, $event, false)"
      />
    </label>
  </fieldset>
</template>

<style scoped>
.scene-axis-fields {
  display: grid;
  min-width: 0;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
  margin: 0;
  padding: 0;
  border: none;
}
.scene-axis-fields legend {
  margin-bottom: 5px;
  padding: 0;
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
}
.scene-axis-fields label {
  display: grid;
  min-width: 0;
  gap: 3px;
  color: var(--muted);
  font-size: 11px;
}
.scene-axis-caption {
  display: flex;
  justify-content: space-between;
  gap: 6px;
}
.scene-axis-fields input[type='number'] {
  min-width: 0;
  width: 100%;
  height: 34px;
  padding: 4px 5px;
  border: 1px solid var(--line);
  border-radius: var(--button-small-radius);
  background: var(--white);
  color: var(--ink);
  font: inherit;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.scene-axis-sliders {
  grid-template-columns: 1fr;
  gap: 5px;
}
.scene-axis-sliders input[type='range'] {
  width: 100%;
  min-height: 24px;
  margin: 0;
  accent-color: var(--primary);
}
.scene-axis-value {
  font-variant-numeric: tabular-nums;
}
</style>
