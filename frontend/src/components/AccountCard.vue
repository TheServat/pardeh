<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '../api'
import { locale, t } from '../i18n'
import { hubErrorKey, relativeTime, syncLine } from '../lib/hub'
import { useHubStatus } from '../lib/hubStatus'
import { formatBytes } from '../lib/cues'
import type { Settings } from '../types'
import Button from './Button.vue'
import ConfirmDialog from './ConfirmDialog.vue'

/**
 * Account block of Settings: device sign-in, sync status and the three consent switches.
 * The switches edit the settings form object (saved with the rest of the form). Background sync failures show here
 * as text, never as toasts; only an action the user just took (sign in, sync now) reports its own failure inline.
 */
const props = defineProps<{ settings: Pick<Settings, 'hub_sync' | 'share_subtitles' | 'hub_community'> }>()
const { status, now, refresh } = useHubStatus()
const busy = ref(false)
const actionError = ref('')
const confirmOut = ref(false)
const copied = ref(false)

async function act(fn: () => Promise<unknown>): Promise<void> {
  if (busy.value) return  // a double click must not start a second request
  busy.value = true; actionError.value = ''
  try { await fn(); await refresh() } catch { actionError.value = 'hub_signinError' } finally { busy.value = false }
}
const signin = () => act(() => api.hubSignin())
const cancelSignin = () => act(() => api.hubCancelSignin())
const openPage = () => act(() => api.hubOpenSignin())
const syncNow = () => act(() => api.hubSync())
const signout = () => act(async () => { await api.hubSignout(); confirmOut.value = false })
async function copy(): Promise<void> {
  try { await navigator.clipboard.writeText(status.value?.signin.user_code ?? ''); copied.value = true; setTimeout(() => { copied.value = false }, 2000) } catch { /* the code is shown anyway */ }
}

const pending = computed(() => status.value?.signin.phase === 'pending')
const line = computed(() => (status.value ? syncLine(status.value.sync) : 'hub_st_never'))
const lastSync = computed(() => (status.value?.sync.last_sync_at ? relativeTime(status.value.sync.last_sync_at, now.value, locale.value) : ''))
const errKey = computed(() => hubErrorKey(status.value?.sync.error ?? null))
const direct = computed(() => !!status.value?.via && status.value.servers.length > 1 && status.value.via !== status.value.servers[0])
const signinNote = computed(() => {  // why the signed-out state is shown, if there is a reason
  const s = status.value
  if (!s) return ''
  if (s.auth_error) return s.auth_error === 'revoked' ? 'hub_revoked' : 'hub_expired'
  return ({ denied: 'hub_denied', expired: 'hub_codeExpired', error: 'hub_signinError' } as Record<string, string>)[s.signin.phase] ?? ''
})
const quota = computed(() => status.value?.sync.quota ?? null)
</script>

<template>
  <div class="account" data-testid="account-card">
    <p class="muted hint">{{ t('hub_hint') }}</p>
    <p class="note" role="note" data-testid="hub-privacy">{{ t('hub_privacy') }}</p>

    <p v-if="!status" class="muted" role="status">{{ t('loading') }}</p>

    <!-- device sign-in in progress -->
    <div v-else-if="pending" class="block" data-testid="hub-pending">
      <h3>{{ t('hub_pendingTitle') }}</h3>
      <div class="code-row">
        <code class="code" dir="ltr" :aria-label="t('hub_code')" data-testid="hub-code">{{ status.signin.user_code }}</code>
        <Button size="sm" icon="copy" data-testid="hub-copy" @click="copy">{{ copied ? t('hub_copied') : t('hub_copyCode') }}</Button>
      </div>
      <p class="muted" role="status">{{ t('hub_waiting') }}</p>
      <div class="row">
        <Button variant="primary" icon="external" :disabled="busy" data-testid="hub-open" @click="openPage">{{ t('hub_openPage') }}</Button>
        <Button variant="ghost" :disabled="busy" data-testid="hub-cancel" @click="cancelSignin">{{ t('hub_cancelSignin') }}</Button>
      </div>
    </div>

    <!-- signed in -->
    <template v-else-if="status.signed_in && status.account">
      <div class="block who">
        <div><b data-testid="hub-name">{{ status.account.name }}</b><br><span class="muted" dir="ltr">{{ status.account.email }}</span></div>
        <Button variant="ghost" size="sm" data-testid="hub-signout" @click="confirmOut = true">{{ t('hub_signout') }}</Button>
      </div>
      <p v-if="status.via" class="small muted">{{ t('hub_server') }}: <span dir="ltr">{{ status.via.replace(/^https?:\/\//, '') }}</span><template v-if="direct"> · {{ t('hub_serverDirect') }}</template></p>

      <div class="block sync" role="status" aria-live="polite" :aria-label="t('hub_syncStatus')" data-testid="hub-sync">
        <p :class="{ bad: line === 'hub_st_error' }" data-testid="hub-sync-line">
          {{ t(line) }}<template v-if="line === 'hub_st_synced'">{{ ' ' }}<span data-testid="hub-last">{{ lastSync }}</span></template>
        </p>
        <p v-if="status.sync.enabled" class="small muted" data-testid="hub-pending-count">
          <template v-if="status.sync.pending">{{ status.sync.pending }} {{ t('hub_pending') }}</template><template v-else>{{ t('hub_pendingNone') }}</template>
        </p>
        <p v-if="errKey && line !== 'hub_st_disabled'" class="small error" data-testid="hub-sync-error">{{ t(errKey) }}</p>
        <p v-if="quota && quota.quota_bytes" class="small muted">{{ t('hub_quota') }}: <span dir="ltr">{{ formatBytes(quota.bytes) }} / {{ formatBytes(quota.quota_bytes) }}</span></p>
        <p v-if="!status.reachable" class="small muted">{{ t('hub_unreachable') }}</p>
        <Button size="sm" icon="refresh" :disabled="busy || !props.settings.hub_sync || status.sync.state === 'syncing'" data-testid="hub-syncnow" @click="syncNow">
          {{ line === 'hub_st_error' ? t('hub_syncRetry') : t('hub_syncNow') }}
        </Button>
      </div>

      <div class="switches">
        <label class="sw"><span><b>{{ t('hub_swSync') }}</b><small>{{ t('hub_swSyncHint') }}</small></span><input v-model="props.settings.hub_sync" type="checkbox" class="switch" data-testid="sw-sync" /></label>
        <label class="sw"><span><b>{{ t('hub_swShare') }}</b><small>{{ t('hub_swShareHint') }}</small></span><input v-model="props.settings.share_subtitles" type="checkbox" class="switch" data-testid="sw-share" /></label>
        <label class="sw"><span><b>{{ t('hub_swCommunity') }}</b><small>{{ t('hub_swCommunityHint') }}</small></span><input v-model="props.settings.hub_community" type="checkbox" class="switch" data-testid="sw-community" /></label>
      </div>
    </template>

    <!-- signed out -->
    <div v-else class="block" data-testid="hub-signedout">
      <p v-if="signinNote" class="error" role="alert" data-testid="hub-note">{{ t(signinNote) }}</p>
      <Button variant="primary" icon="link" :loading="busy" data-testid="hub-signin" @click="signin">{{ status.auth_error ? t('hub_signinAgain') : t('hub_signin') }}</Button>
      <p v-if="!status.reachable" class="small muted">{{ t('hub_unreachable') }}</p>
      <div class="switches">
        <label class="sw"><span><b>{{ t('hub_swCommunity') }}</b><small>{{ t('hub_swCommunityHint') }}</small></span><input v-model="props.settings.hub_community" type="checkbox" class="switch" data-testid="sw-community" /></label>
      </div>
    </div>

    <p v-if="actionError" class="small error" role="alert" data-testid="hub-action-error">{{ t(actionError) }}</p>

    <ConfirmDialog v-model:open="confirmOut" :title="t('hub_signoutTitle')" :body="t('hub_signoutBody')" :confirm-label="t('hub_signout')" :busy="busy" @confirm="signout" />
  </div>
</template>

<style scoped>
.account { display: grid; gap: .9rem; }
.hint { margin: 0; }
.note { margin: 0; padding: .7rem .9rem; border-radius: var(--r-md, 12px); background: var(--surface-2, var(--line-soft)); border-inline-start: 3px solid var(--indigo-solid); font-size: .9rem; line-height: 1.7; }
.block { display: grid; gap: .6rem; justify-items: start; }
.block h3 { margin: 0; font-size: 1rem; }
.block p { margin: 0; }
.who { grid-auto-flow: column; justify-content: space-between; align-items: center; justify-items: stretch; }
.row { display: flex; gap: .6rem; flex-wrap: wrap; }
.code-row { display: flex; gap: .8rem; align-items: center; flex-wrap: wrap; }
.code { font-size: 1.8rem; letter-spacing: .25em; padding: .35rem .9rem; border-radius: var(--r-md, 12px); background: var(--surface-2, var(--line-soft)); user-select: all; }
.bad, .error { color: var(--danger, #c0392b); }
.switches { display: grid; }
</style>
