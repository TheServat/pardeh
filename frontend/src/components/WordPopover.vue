<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { t } from '../i18n'
import { modalOpen } from '../lib/modalState'
import type { WordPick } from '../learningTypes'
import Button from './Button.vue'
import SpeakButton from './SpeakButton.vue'

/**
 * The word card. On a desktop it floats next to the clicked word (above it when there is room, else below) with an arrow pointing at the
 * word; on a narrow screen it becomes a bottom sheet with a dim backdrop and a drag handle. In fullscreen only the fullscreen element is
 * painted, so the card is teleported into it. Slots: `meta` (under the meaning: pronunciation, part of speech) and `actions` (footer
 * buttons: speak, add to a deck, ...), so other features extend the card without touching this file.
 */
const props = defineProps<{ pick: WordPick; state: 'loading' | 'ready' | 'error'; meaning: string; saved: boolean; saving: boolean; error?: string }>()
const emit = defineEmits<{ save: []; close: []; retry: []; known: [] }>()

const W = 320
const narrow = ref(typeof matchMedia !== 'undefined' && matchMedia('(max-width: 720px)').matches)
const mq = typeof matchMedia !== 'undefined' ? matchMedia('(max-width: 720px)') : null
const onMq = () => { narrow.value = !!mq?.matches }
const host = (): HTMLElement => (document.fullscreenElement as HTMLElement | null) ?? document.body
const target = ref<HTMLElement>(host())

const place = computed(() => {  // keep the card inside the viewport, arrow stays on the word
  const vw = window.innerWidth; const vh = window.innerHeight
  const left = Math.min(Math.max(8, props.pick.x - W / 2), vw - W - 8)
  const roomAbove = props.pick.y > 250
  const top = props.pick.y2 ?? props.pick.y
  return {
    above: roomAbove, arrow: Math.min(Math.max(22, props.pick.x - left), W - 22),
    style: { left: left + 'px', width: W + 'px', ...(roomAbove ? { bottom: vh - props.pick.y + 12 + 'px' } : { top: top + 12 + 'px' }) },
  }
})
const dialog = ref<HTMLElement | null>(null)
let returnTo: HTMLElement | null = null
const focusables = (): HTMLElement[] => [...(dialog.value?.querySelectorAll<HTMLElement>('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])') ?? [])].filter((el) => !(el as HTMLButtonElement).disabled)
const onKey = (e: KeyboardEvent) => {
  if (e.key === 'Escape') { e.stopPropagation(); emit('close'); return }
  if (e.key !== 'Tab' || !dialog.value) return
  // Focus trap: Tab and Shift+Tab cycle inside the card (it is modal), also when focus is outside it.
  const items = focusables(); if (!items.length) { e.preventDefault(); dialog.value.focus(); return }
  const first = items[0]; const last = items[items.length - 1]; const at = document.activeElement
  if (!dialog.value.contains(at)) { e.preventDefault(); (e.shiftKey ? last : first).focus() }
  else if (e.shiftKey && (at === first || at === dialog.value)) { e.preventDefault(); last.focus() }
  else if (!e.shiftKey && at === last) { e.preventDefault(); first.focus() }
}

// Sheet: drag the handle down to dismiss (pointer events cover touch and mouse).
const drag = ref(0)
let startY = 0; let dragging = false
function down(e: PointerEvent): void { dragging = true; startY = e.clientY; (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId) }
function move(e: PointerEvent): void { if (dragging) drag.value = Math.max(0, e.clientY - startY) }
function up(): void { if (!dragging) return; dragging = false; if (drag.value > 90) emit('close'); drag.value = 0 }

onMounted(() => {
  window.addEventListener('keydown', onKey, true); mq?.addEventListener('change', onMq)
  modalOpen.value++
  returnTo = document.activeElement instanceof HTMLElement ? document.activeElement : null
  dialog.value?.focus()  // move focus into the card so keyboard and screen-reader users land on it
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey, true); mq?.removeEventListener('change', onMq)
  modalOpen.value = Math.max(0, modalOpen.value - 1)
  if (returnTo?.isConnected) returnTo.focus()  // hand focus back to the word that opened the card (if it is still on screen)
})
</script>

<template>
  <Teleport :to="target">
    <div class="word-pop-backdrop" :class="{ sheet: narrow }" @pointerdown.self="emit('close')" />
    <div ref="dialog" class="word-pop" :class="{ sheet: narrow, above: place.above }" role="dialog" aria-modal="true" tabindex="-1" :aria-label="pick.word" :style="narrow ? { transform: drag ? `translateY(${drag}px)` : undefined } : { ...place.style, '--arrow': place.arrow + 'px' }"
      data-testid="word-popover" data-no-shortcuts>
      <div v-if="narrow" class="sheet-grip" aria-hidden="true" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up"><i /></div>
      <header>
        <strong dir="ltr" class="word-title">{{ pick.word }}</strong>
        <SpeakButton :text="pick.word" />
        <span class="grow" />
        <Button variant="ghost" size="sm" round icon="close" :label="t('cancel')" @click="emit('close')" />
      </header>
      <div v-if="state === 'loading'" class="meaning-skel" aria-busy="true"><span class="skel line" /><span class="skel line short" /><span class="sr-only">{{ t('ln_loading') }}</span></div>
      <p v-else-if="state === 'error'" class="error">{{ error || t('ln_lookupFailed') }} <Button variant="ghost" size="sm" icon="refresh" @click="emit('retry')">{{ t('retry') }}</Button></p>
      <p v-else class="meaning" dir="rtl" data-testid="meaning">{{ meaning }}</p>
      <slot name="meta" />
      <p class="muted small ctx" dir="ltr">{{ pick.sentence }} <SpeakButton :text="pick.sentence" /></p>
      <footer>
        <Button variant="primary" size="sm" :icon="saved ? 'check' : 'bookmark'" :loading="saving" :disabled="state !== 'ready' || saved" data-testid="save-word" @click="emit('save')">{{ saved ? t('ln_saved') : t('ln_saveWord') }}</Button>
        <Button variant="secondary" size="sm" icon="check" :disabled="state !== 'ready'" data-testid="known-word" @click="emit('known')">{{ t('ln_iKnow') }}</Button>
        <slot name="actions" />
        <Button variant="ghost" size="sm" icon="vocabulary" to="/vocabulary">{{ t('ln_vocabulary') }}</Button>
      </footer>
    </div>
  </Teleport>
</template>
