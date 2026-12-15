<script setup lang="ts">
import { ref } from 'vue'
import { t } from '../i18n'
import { dismiss, toasts } from '../toasts'
import Button from './Button.vue'
import Icon from './Icon.vue'

const open = ref<number | null>(null)
</script>

<template>
  <div class="toasts" role="region" aria-live="polite" data-testid="toasts">
    <transition-group name="toast">
      <div v-for="x in toasts" :key="x.id" class="toast" :class="x.kind" :role="x.kind === 'error' ? 'alert' : 'status'">
        <span class="t-ico" aria-hidden="true"><Icon :name="x.kind === 'error' ? 'warning' : x.kind === 'success' ? 'check' : 'info'" :size="15" /></span>
        <div class="t-body">
          <p dir="auto">{{ x.text }}</p>
          <details v-if="x.detail" :open="open === x.id" @toggle="open = ($event.target as HTMLDetailsElement).open ? x.id : null">
            <summary>{{ t('details') }}</summary><code dir="ltr">{{ x.detail }}</code>
          </details>
        </div>
        <Button v-if="x.retry" variant="ghost" size="sm" icon="refresh" @click="x.retry!(); dismiss(x.id)">{{ t('retry') }}</Button>
        <Button variant="ghost" size="sm" round icon="close" :label="t('close')" @click="dismiss(x.id)" />
      </div>
    </transition-group>
  </div>
</template>
