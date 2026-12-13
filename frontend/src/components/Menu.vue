<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '../i18n'
import type { IconName } from '../lib/icons'
import { placeMenu, stepIndex, typeahead, type MenuItem } from '../lib/menu'
import Button from './Button.vue'
import Icon from './Icon.vue'

/**
 * Accessible dropdown (WAI-ARIA menu button): arrows, Home/End, typeahead, Esc, Tab, click outside,
 * sub-lists (Arrow towards the inline end opens, the opposite arrow or Esc goes back), RTL placement
 * and flipping at viewport edges. Destructive items (`confirm`) need a second activation.
 */
const props = withDefaults(defineProps<{ items: MenuItem[]; label: string; icon?: IconName; size?: 'sm' | 'md' }>(), { icon: 'more', size: 'md' })
const emit = defineEmits<{ select: [id: string]; open: [] }>()

const open = ref(false)
const trigger = ref<HTMLElement>()
const panel = ref<HTMLElement>()
const stack = ref<MenuItem[]>([])        // parents of the list being shown
const armed = ref<string | null>(null)   // confirm item waiting for its second activation
const active = ref(0)
const pos = ref({ left: 0, top: 0, above: false })
let typed = ''
let typedTimer = 0

const rtl = () => document.documentElement.dir === 'rtl'
const list = computed<MenuItem[]>(() => (stack.value.length ? stack.value[stack.value.length - 1].children ?? [] : props.items))
const rows = computed<MenuItem[]>(() => (stack.value.length
  ? [{ id: '__back', label: stack.value[stack.value.length - 1].label, icon: rtl() ? 'chevron-right' : 'chevron-left' } as MenuItem, ...list.value] : list.value))
const triggerEl = () => (trigger.value as unknown as { $el?: HTMLElement })?.$el ?? trigger.value

async function show(focus: 'first' | 'last' = 'first'): Promise<void> {
  if (open.value) return
  stack.value = []; armed.value = null
  open.value = true
  emit('open')
  await settle()
  active.value = focus === 'first' ? stepIndex(rows.value, -1, 1) : stepIndex(rows.value, 0, -1)
  focusActive()
}
function hide(refocus = true): void {
  if (!open.value) return
  open.value = false; armed.value = null; stack.value = []
  if (refocus) triggerEl()?.focus()
}
async function settle(): Promise<void> {  // measure after render, then place and flip
  await nextTick()
  const el = panel.value; const tr = triggerEl()
  if (!el || !tr) return
  const r = tr.getBoundingClientRect()
  pos.value = placeMenu(r, { width: el.offsetWidth, height: el.offsetHeight }, { width: window.innerWidth, height: window.innerHeight }, rtl())
}
function focusActive(): void {
  void nextTick(() => panel.value?.querySelectorAll<HTMLElement>('[role=menuitem]')[active.value]?.focus({ preventScroll: true }))
}
function goto(i: number): void { if (i >= 0) { active.value = i; armed.value = armed.value && rows.value[i]?.id === armed.value ? armed.value : null; focusActive() } }

async function activate(item: MenuItem): Promise<void> {
  if (item.disabled) return
  if (item.id === '__back') { stack.value.pop(); active.value = 0; await settle(); goto(stepIndex(rows.value, -1, 1)); return }
  if (item.children?.length) { stack.value.push(item); active.value = 0; await settle(); goto(stepIndex(rows.value, 0, 1) >= 0 ? 1 : 0); return }
  if (item.confirm && armed.value !== item.id) { armed.value = item.id; return }
  hide()
  emit('select', item.id)
}
const goBack = () => { if (stack.value.length) { stack.value.pop(); active.value = 0; void settle().then(() => goto(0)) } }

function onPanelKey(e: KeyboardEvent): void {
  const n = rows.value.length
  const into = rtl() ? 'ArrowLeft' : 'ArrowRight'
  const back = rtl() ? 'ArrowRight' : 'ArrowLeft'
  if (e.key === 'ArrowDown') { e.preventDefault(); goto(stepIndex(rows.value, active.value, 1)) }
  else if (e.key === 'ArrowUp') { e.preventDefault(); goto(stepIndex(rows.value, active.value, -1)) }
  else if (e.key === 'Home') { e.preventDefault(); goto(stepIndex(rows.value, -1, 1)) }
  else if (e.key === 'End') { e.preventDefault(); goto(stepIndex(rows.value, 0, -1)) }
  else if (e.key === 'Escape') {
    e.preventDefault(); e.stopPropagation()
    if (armed.value) armed.value = null; else if (stack.value.length) goBack(); else hide()
  } else if (e.key === 'Tab') hide(false)
  else if (e.key === into && rows.value[active.value]?.children?.length) { e.preventDefault(); void activate(rows.value[active.value]) }
  else if (e.key === back && stack.value.length) { e.preventDefault(); goBack() }
  else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && e.key !== ' ' && n) {
    typed += e.key; clearTimeout(typedTimer); typedTimer = window.setTimeout(() => { typed = '' }, 600)
    const k = typeahead(rows.value, typed, active.value)
    if (k >= 0) { e.preventDefault(); goto(k) }
  }
}
function onTriggerKey(e: KeyboardEvent): void {
  if (e.key === 'ArrowDown') { e.preventDefault(); void show('first') }
  else if (e.key === 'ArrowUp') { e.preventDefault(); void show('last') }
}
function onOutside(e: PointerEvent): void {
  const target = e.target as Node
  if (panel.value?.contains(target) || triggerEl()?.contains(target)) return
  hide(false)
}
const onAway = () => hide(false)
watch(open, (o) => {
  const fn = o ? 'addEventListener' : 'removeEventListener'
  document[fn]('pointerdown', onOutside as EventListener, true)
  window[fn]('resize', onAway); window[fn]('blur', onAway); window[fn]('scroll', onAway, true)
})
onBeforeUnmount(() => { clearTimeout(typedTimer); document.removeEventListener('pointerdown', onOutside as EventListener, true); window.removeEventListener('resize', onAway); window.removeEventListener('blur', onAway); window.removeEventListener('scroll', onAway, true) })
const toggle = () => (open.value ? hide() : void show('first'))
const text = (it: MenuItem) => (armed.value === it.id ? it.confirmLabel ?? t('menu_confirm') : it.label)
defineExpose({ open: show, close: hide })
</script>

<template>
  <span class="menu-wrap" @click.stop.prevent>
    <slot name="trigger" :toggle="toggle" :open="open">
      <Button ref="trigger" round variant="ghost" :size="size" :icon="icon" :label="label" aria-haspopup="menu" :aria-expanded="open" @click="toggle" @keydown="onTriggerKey" />
    </slot>
    <Teleport to="body">
      <div v-if="open" ref="panel" class="menu" :class="{ above: pos.above }" role="menu" :aria-label="label" :style="{ left: pos.left + 'px', top: pos.top + 'px' }" data-testid="menu" data-no-shortcuts @keydown="onPanelKey">
        <template v-for="(it, i) in rows" :key="it.id">
          <hr v-if="it.separatorBefore && i > 0" class="menu-sep" role="separator" />
          <button type="button" role="menuitem" class="menu-item" :class="{ danger: it.danger, armed: armed === it.id, back: it.id === '__back' }" :tabindex="i === active ? 0 : -1"
            :aria-disabled="it.disabled || undefined" :aria-haspopup="it.children ? 'menu' : undefined" :data-id="it.id" @click.stop="activate(it)" @pointermove="it.disabled || (active = i)">
            <Icon v-if="it.icon" :name="armed === it.id ? 'warning' : it.icon" :size="18" />
            <span v-else class="menu-pad" />
            <span class="grow">{{ text(it) }}</span>
            <Icon v-if="it.children" name="chevron-right" :size="16" />
          </button>
        </template>
      </div>
    </Teleport>
  </span>
</template>
