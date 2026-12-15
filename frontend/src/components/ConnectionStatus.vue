<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '../i18n'
import { backend, internet, lastCheck, retryNow, site, siteVia } from '../lib/connection'
import Button from './Button.vue'
import Icon from './Icon.vue'

/**
 * Header status: the dot shows the engine (green connected, amber reconnecting, red disconnected), the glyph shows access to
 * the Pisheyar server (pisheyar.com, or the direct fallback when Cloudflare is blocked; wifi, crossed wifi when neither answers, dimmed while unknown). A polite live region announces changes
 * only; no toast is ever involved.
 */
const open = ref(false)
const root = ref<HTMLElement>()
const label = computed(() => t('cn_' + backend.value))
const viaHost = computed(() => (siteVia.value ? new URL(siteVia.value).host : ''))
const siteLabel = computed(() => (site.value === 'reachable' ? `${t('cn_siteOk')} (${viaHost.value})` : t(site.value === 'unreachable' ? 'cn_siteDown' : 'cn_siteUnknown')))
const summary = computed(() => `${t('cn_engine')}: ${label.value}. ${t('cn_site')}: ${siteLabel.value}`)
const clock = computed(() => (lastCheck.value ? new Date(lastCheck.value).toLocaleTimeString() : '-'))

const announce = ref('')
watch(backend, (b, was) => { if (b === 'connected' && was !== 'connected') announce.value = t('cn_announceConnected'); else if (b === 'disconnected') announce.value = t('cn_announceDisconnected') })
watch(internet, (i) => { announce.value = t(i === 'online' ? 'cn_announceOnline' : 'cn_announceOffline') })
watch(site, (s, was) => { if (s !== 'unknown' && was !== 'unknown') announce.value = t(s === 'reachable' ? 'cn_announceSiteOk' : 'cn_announceSiteDown') })

const onDoc = (e: Event): void => { if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false }
watch(open, (o) => { if (o) document.addEventListener('pointerdown', onDoc); else document.removeEventListener('pointerdown', onDoc) })
onBeforeUnmount(() => document.removeEventListener('pointerdown', onDoc))
</script>

<template>
  <div ref="root" class="conn" @keydown.esc="open = false">
    <button type="button" class="icon-btn conn-btn" :class="backend" data-testid="conn-btn" :aria-label="`${t('cn_label')}: ${summary}`" :aria-expanded="open" :data-tip="summary" @click="open = !open">
      <Icon :name="site === 'unreachable' ? 'wifi-off' : 'wifi'" :size="19" :class="['site', site]" />
      <span class="dot" :class="backend" aria-hidden="true" />
    </button>
    <div v-if="open" class="conn-pop" role="dialog" :aria-label="t('cn_label')" data-testid="conn-pop">
      <dl>
        <dt>{{ t('cn_engine') }}</dt><dd><span class="dot inline" :class="backend" aria-hidden="true" />{{ label }}</dd>
        <dt>{{ t('cn_site') }}</dt><dd>{{ siteLabel }}</dd>
        <dt>{{ t('cn_internet') }}</dt><dd>{{ t(internet === 'online' ? 'cn_online' : 'cn_offline') }}</dd>
        <dt>{{ t('cn_lastCheck') }}</dt><dd dir="ltr">{{ clock }}</dd>
      </dl>
      <Button size="sm" icon="refresh" data-testid="conn-retry" @click="retryNow">{{ t('cn_retry') }}</Button>
    </div>
    <span class="sr-only" role="status" aria-live="polite" data-testid="conn-live">{{ announce }}</span>
  </div>
</template>

<style scoped>
.conn { position: relative; }
.site.unknown { opacity: .55; } .site.unreachable { color: var(--danger); }
.dot { position: absolute; inset-block-end: 6px; inset-inline-end: 6px; width: 9px; height: 9px; border-radius: 50%; box-shadow: 0 0 0 2px var(--bg); background: var(--ok); }
.dot.reconnecting { background: var(--cta); } .dot.disconnected { background: var(--danger); }
.dot.inline { position: static; display: inline-block; margin-inline-end: .4rem; box-shadow: none; }
.conn-pop { position: absolute; inset-inline-end: 0; top: calc(100% + 8px); z-index: 70; min-width: 16rem; display: grid; gap: .6rem; padding: .8rem; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); box-shadow: var(--shadow-3); }
dl { display: grid; grid-template-columns: auto 1fr; gap: .25rem 1rem; margin: 0; font-size: var(--fs-sm); } dt { color: var(--muted); } dd { margin: 0; }
@media (max-width: 720px) { .conn-pop { position: fixed; inset-inline: .6rem; top: 60px; } }
</style>
