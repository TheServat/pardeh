<script setup lang="ts">
import { ref } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import type { LicenseInfo } from '../types'
import { onExternalClick, safeHttpUrl } from '../lib/safeUrl'

/** The app licence, the GPL source offer and the third-party notices (loaded only when the person opens them). */
const props = defineProps<{ openLink?: (e: MouseEvent, key: 'repo') => void }>()
const open = ref(false)
const info = ref<LicenseInfo | null>(null)
const failed = ref(false)
let loading = false

async function toggle(): Promise<void> {
  open.value = !open.value
  if (!open.value || info.value || loading) return  // one request at a time, once
  loading = true; failed.value = false
  try { info.value = await api.licenses() } catch { failed.value = true } finally { loading = false }
}
</script>

<template>
  <div class="lic" data-testid="licenses-card">
    <h3>{{ t('lic_title') }}</h3>
    <p class="muted small">{{ t('lic_text') }}</p>
    <p class="links">
      <a v-if="info && safeHttpUrl(info.source)" :href="safeHttpUrl(info.source)!" target="_blank" rel="noopener noreferrer" dir="ltr" @click="props.openLink?.($event, 'repo')">{{ t('lic_source') }}</a>
      <a v-if="info && safeHttpUrl(info.license_url)" :href="safeHttpUrl(info.license_url)!" target="_blank" rel="noopener noreferrer" dir="ltr" @click="onExternalClick($event, info.license_url)">{{ t('lic_gpl') }}</a>
    </p>
    <button type="button" class="quiet" :aria-expanded="open" data-testid="licenses-toggle" @click="toggle">{{ open ? t('lic_hide') : t('lic_show') }}</button>
    <div v-if="open" class="body">
      <p v-if="failed" class="small error" data-testid="licenses-failed">{{ t('lic_failed') }}</p>
      <p v-else-if="!info" class="small muted">{{ t('lic_loading') }}</p>
      <pre v-else dir="ltr" class="notices" data-testid="licenses-text">{{ info.notices }}</pre>
    </div>
  </div>
</template>

<style scoped>
.lic { margin-top: 1rem; }
.lic h3 { margin: 0 0 .3rem; font-size: 1rem; }
.links { display: flex; gap: 1rem; margin: .3rem 0 .6rem; }
.notices { max-height: 22rem; overflow: auto; white-space: pre-wrap; font-size: .75rem; background: var(--ink); border: 1px solid var(--line); border-radius: 10px; padding: .8rem; user-select: text; }
</style>
