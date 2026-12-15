<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { t } from '../i18n'
import { useModal } from '../lib/dialog'
import Button from './Button.vue'

/** Confirmation for destructive actions: focus trapped, Escape cancels, focus returns to the opener. */
const props = defineProps<{ title: string; body?: string; confirmLabel: string; danger?: boolean; busy?: boolean }>()
const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ confirm: [] }>()
const panel = ref<HTMLElement>()
const id = useId()
const close = (): void => { if (!props.busy) open.value = false }
useModal(computed(() => open.value), panel, close, '[data-autofocus]')
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="dialog-backdrop" @pointerdown.self="close">
      <div ref="panel" class="dialog" role="alertdialog" aria-modal="true" :aria-labelledby="id + 't'" :aria-describedby="body ? id + 'b' : undefined" data-no-shortcuts data-testid="confirm-dialog">
        <h2 :id="id + 't'">{{ title }}</h2>
        <p v-if="body" :id="id + 'b'" class="muted">{{ body }}</p>
        <div class="dialog-actions">
          <Button data-autofocus :disabled="busy" @click="close">{{ t('cancel') }}</Button>
          <Button :variant="danger ? 'danger' : 'primary'" :loading="busy" data-testid="confirm-ok" @click="emit('confirm')">{{ confirmLabel }}</Button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
