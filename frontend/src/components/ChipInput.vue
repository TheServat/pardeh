<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ modelValue: string[]; suggestions?: string[]; placeholder?: string; label: string }>()
const emit = defineEmits<{ 'update:modelValue': [v: string[]] }>()
const draft = ref(''); const focused = ref(false)

const matches = computed(() => {
  const q = draft.value.trim().toLowerCase()
  return (props.suggestions ?? []).filter((s) => !props.modelValue.some((m) => m.toLowerCase() === s.toLowerCase()) && (!q || s.toLowerCase().includes(q))).slice(0, 6)
})
function add(v: string): void {
  const name = v.replace(/\s+/g, ' ').trim()
  draft.value = ''
  if (!name || props.modelValue.some((m) => m.toLowerCase() === name.toLowerCase())) return
  emit('update:modelValue', [...props.modelValue, name])
}
const remove = (i: number) => emit('update:modelValue', props.modelValue.filter((_, k) => k !== i))
function onKey(e: KeyboardEvent): void {
  if (e.key === 'Enter' || e.key === ',' || e.key === '،') { e.preventDefault(); add(draft.value) }
  else if (e.key === 'Backspace' && !draft.value && props.modelValue.length) remove(props.modelValue.length - 1)
}
</script>

<template>
  <div class="chipinput" :class="{ focus: focused }" :aria-label="label">
    <span v-for="(c, i) in modelValue" :key="c" class="chip-x">{{ c }}<button type="button" :aria-label="'remove ' + c" @click="remove(i)">×</button></span>
    <input v-model="draft" :placeholder="modelValue.length ? '' : placeholder" @keydown="onKey" @focus="focused = true" @blur="focused = false; add(draft)" />
    <ul v-if="focused && matches.length" class="suggest"><li v-for="s in matches" :key="s" @mousedown.prevent="add(s)">{{ s }}</li></ul>
  </div>
</template>
