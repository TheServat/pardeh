<script setup lang="ts">
import { ref } from 'vue'
import { t } from '../i18n'
import { dismiss, toasts } from '../toasts'

const open = ref<number | null>(null)
</script>

<template>
  <div class="toasts" role="region" aria-live="polite" data-testid="toasts">
    <transition-group name="toast">
      <div v-for="x in toasts" :key="x.id" class="toast" :class="x.kind" :role="x.kind === 'error' ? 'alert' : 'status'">
        <span class="t-ico" aria-hidden="true">{{ x.kind === 'error' ? '!' : x.kind === 'success' ? '✓' : 'i' }}</span>
        <div class="t-body">
          <p>{{ x.text }}</p>
          <details v-if="x.detail" :open="open === x.id" @toggle="open = ($event.target as HTMLDetailsElement).open ? x.id : null">
            <summary>{{ t('details') }}</summary><code dir="ltr">{{ x.detail }}</code>
          </details>
        </div>
        <button v-if="x.retry" class="ghost" @click="x.retry!(); dismiss(x.id)">{{ t('retry') }}</button>
        <button class="ghost" :aria-label="t('close')" @click="dismiss(x.id)">✕</button>
      </div>
    </transition-group>
  </div>
</template>
