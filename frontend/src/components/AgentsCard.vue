<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { formatWhen } from '../lib/dates'
import { guard, notify } from '../toasts'
import type { McpAuditEntry, McpCreated, McpSnippets, McpStatus } from '../types'

// Settings card for MCP agents. Self-contained: it talks only to /api/mcp and changes nothing else.
const st = ref<McpStatus | null>(null)
const failed = ref(false)
const auditFailed = ref(false)  // the activity log failing must not look like the whole card failing
const busy = ref(false)
const name = ref('')
const preset = ref('assistant')
const created = ref<McpCreated | null>(null)   // the token is shown once, here only
const pick = ref('')
const snippets = ref<McpSnippets | null>(null)
const tab = ref<'claude_code' | 'claude_desktop' | 'cursor'>('claude_code')
const mode = ref<'stdio' | 'http'>('stdio')
const audit = ref<McpAuditEntry[]>([])
let seq = 0  // a late answer of an older request never replaces a newer one
let chooseSeq = 0  // same for the snippets of the client chosen last
let alive = true
const enableBox = ref<HTMLInputElement | null>(null)
onBeforeUnmount(() => { alive = false })

const TABS = ['claude_code', 'claude_desktop', 'cursor'] as const
/** Tab keyboard model: arrows (and Home/End) move between tabs and select them; only the selected tab is in the tab order. */
function onTabKey(e: KeyboardEvent): void {
  const i = TABS.indexOf(tab.value)
  const next = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? i + 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? TABS.length - 1 : null
  if (next === null) return
  e.preventDefault()
  tab.value = TABS[(next + TABS.length) % TABS.length]
  void nextTick(() => document.getElementById('agt-tab-' + tab.value)?.focus())
}
const PRESETS = ['read-only', 'learning', 'assistant', 'full']
const presetKey = (p: string) => 'mcp_preset_' + (p === 'read-only' ? 'read' : p)
const clients = computed(() => st.value?.clients ?? [])
const shown = computed(() => (created.value && (pick.value === created.value.client.id || !pick.value)) ? created.value.snippets : snippets.value)
const fmt = (ts: number | null) => ts ? formatWhen(ts) : t('mcp_never')

async function load() {
  const mine = ++seq
  let enabled = false
  try {
    const s = await api.mcpStatus()
    if (!alive || mine !== seq) return
    st.value = s; failed.value = false; enabled = s.enabled
  } catch { if (alive && mine === seq) failed.value = true; return }
  if (!enabled) { audit.value = []; auditFailed.value = false; return }
  try {
    const a = await api.mcpAudit(60)
    if (alive && mine === seq) { audit.value = a.items; auditFailed.value = false }
  } catch { if (alive && mine === seq) auditFailed.value = true }
}
onMounted(load)

const setEnabled = (on: boolean) => guard(async () => {
  busy.value = true
  try {
    st.value = await api.mcpEnable(on)
    if (!on) { created.value = null; snippets.value = null; pick.value = ''; chooseSeq++; audit.value = [] }  // nothing of an enabled session may linger (the token least of all)
  } finally { busy.value = false }
}).then(load).finally(() => {
  // A failed toggle leaves the browser's checkbox on the new value; re-bind it to what the server last confirmed.
  void nextTick(() => { if (alive && enableBox.value && st.value) enableBox.value.checked = st.value.enabled })
})
const create = () => guard(async () => {
  if (!name.value.trim()) return
  busy.value = true
  try { created.value = await api.mcpCreateClient(name.value.trim(), preset.value); pick.value = created.value.client.id; name.value = '' } finally { busy.value = false }
}).then(load)
const revoke = (id: string) => {
  if (!window.confirm(t('mcp_revokeConfirm'))) return
  void guard(async () => { await api.mcpRevoke(id); if (created.value?.client.id === id) created.value = null; if (pick.value === id) { pick.value = ''; snippets.value = null } }).then(load)
}
const choose = (id: string) => guard(async () => {
  const mine = ++chooseSeq
  pick.value = id
  const sn = created.value?.client.id === id ? created.value.snippets : await api.mcpSnippets(id)
  if (alive && mine === chooseSeq) snippets.value = sn  // a slower answer for a client picked earlier is ignored
})
const copy = (text: string) => guard(async () => { await navigator.clipboard.writeText(text); notify('success', t('mcp_copied')) })
const dismiss = () => { created.value = null }
</script>

<template>
  <div class="panel agents" data-testid="agents-card">
    <h2>{{ t('mcp_title') }}</h2>
    <p class="small muted">{{ t('mcp_hint') }}</p>
    <p v-if="failed" class="small error" role="alert" data-testid="agents-failed">{{ t('mcp_failed') }}</p>
    <template v-if="st">
      <label class="row sw"><input ref="enableBox" type="checkbox" class="switch" data-testid="agents-enable" :checked="st.enabled" :disabled="busy" @change="setEnabled(($event.target as HTMLInputElement).checked)" /> <span>{{ t('mcp_enable') }}</span></label>
      <p v-if="!st.enabled" class="small muted" data-testid="agents-off">{{ t('mcp_off') }}</p>
      <template v-else>
        <p class="small muted">{{ t('mcp_endpoint') }}: <code dir="ltr">{{ st.endpoint }}</code> · {{ st.tools }} {{ t('mcp_summary') }}</p>

        <h3>{{ t('mcp_clients') }}</h3>
        <p v-if="!clients.length" class="small muted">{{ t('mcp_noClients') }}</p>
        <ul v-else class="clients">
          <li v-for="c in clients" :key="c.id" data-testid="agents-client">
            <div class="grow"><b>{{ c.name }}</b>
              <span class="small muted"> · {{ c.scopes.map((s) => t('mcp_scope_' + s)).join('، ') }} · {{ t('mcp_lastUsed') }}: {{ fmt(c.last_used_at) }}</span></div>
            <button type="button" @click="choose(c.id)">{{ t('mcp_connect') }}</button>
            <button type="button" class="danger" :aria-label="`${t('mcp_revoke')}: ${c.name}`" @click="revoke(c.id)">{{ t('mcp_revoke') }}</button>
          </li>
        </ul>
        <ul v-if="st.connected.length" class="small muted live" :aria-label="t('mcp_connectedNow')">
          <li v-for="(c, i) in st.connected" :key="i">{{ t('mcp_connectedNow') }}: {{ c.agent || c.client }}<span v-if="c.sampling"> · {{ t('mcp_sampling') }}</span></li>
        </ul>

        <form class="add" @submit.prevent="create">
          <h3>{{ t('mcp_add') }}</h3>
          <div class="row">
            <label class="f"><span class="l">{{ t('mcp_name') }}</span><input v-model="name" maxlength="40" :placeholder="t('mcp_namePh')" data-testid="agents-name" required /></label>
            <label class="f"><span class="l">{{ t('mcp_access') }}</span>
              <select v-model="preset" data-testid="agents-preset"><option v-for="p in PRESETS" :key="p" :value="p">{{ t(presetKey(p)) }}</option></select></label>
            <button type="submit" :disabled="busy || !name.trim()" data-testid="agents-create">{{ t('mcp_create') }}</button>
          </div>
          <p class="small muted">{{ t(presetKey(preset) + '_hint') }}</p>
        </form>

        <div v-if="created" class="token" role="status" data-testid="agents-token">
          <b>{{ t('mcp_tokenTitle') }}</b>
          <p class="small error">{{ t('mcp_tokenWarn') }}</p>
          <div class="row"><code dir="ltr" class="grow">{{ created.token }}</code><button type="button" @click="copy(created.token)">{{ t('mcp_copy') }}</button><button type="button" @click="dismiss">{{ t('mcp_done') }}</button></div>
        </div>

        <section v-if="shown" class="snip" data-testid="agents-snippets">
          <div class="row" role="tablist" :aria-label="t('mcp_connect')" @keydown="onTabKey">
            <button v-for="k in TABS" :key="k" :id="'agt-tab-' + k" type="button" role="tab" :aria-selected="tab === k" aria-controls="agt-panel" :tabindex="tab === k ? 0 : -1" :class="{ on: tab === k }" @click="tab = k">
              {{ k === 'claude_code' ? 'Claude Code' : k === 'claude_desktop' ? 'Claude Desktop' : 'Cursor' }}</button>
            <span class="grow" />
            <button v-for="m in (['stdio', 'http'] as const)" :key="m" type="button" :aria-pressed="mode === m" :class="{ on: mode === m }" @click="mode = m">{{ m === 'stdio' ? t('mcp_stdio') : t('mcp_http') }}</button>
          </div>
          <div id="agt-panel" role="tabpanel" :aria-labelledby="'agt-tab-' + tab">
            <p class="small muted">{{ mode === 'stdio' ? t('mcp_stdioHint') : t('mcp_httpHint') }}</p>
            <small v-if="shown[tab].file" class="muted" dir="ltr">{{ shown[tab].file }}</small>
            <pre dir="ltr" tabindex="0" data-testid="agents-snippet">{{ shown[tab][mode] }}</pre>
            <button type="button" @click="copy(shown[tab][mode])">{{ t('mcp_copy') }}</button>
          </div>
        </section>

        <h3>{{ t('mcp_activity') }} <button type="button" class="link" @click="load">{{ t('mcp_refresh') }}</button></h3>
        <p v-if="auditFailed" class="small error" role="alert" data-testid="agents-audit-failed">{{ t('mcp_auditFailed') }}</p>
        <p v-else-if="!audit.length" class="small muted">{{ t('mcp_noActivity') }}</p>
        <div v-else class="log" tabindex="0" :aria-label="t('mcp_activity')">
          <table>
            <thead><tr><th>{{ t('mcp_when') }}</th><th>{{ t('mcp_who') }}</th><th>{{ t('mcp_what') }}</th><th>{{ t('mcp_result') }}</th></tr></thead>
            <tbody><tr v-for="(e, i) in audit" :key="i" :class="{ bad: e.outcome !== 'ok' }">
              <td>{{ fmt(e.at) }}</td><td>{{ e.client }}</td><td dir="ltr">{{ e.action }}<small v-if="e.args" class="muted"> {{ e.args }}</small></td><td>{{ t('mcp_out_' + e.outcome) === 'mcp_out_' + e.outcome ? e.outcome : t('mcp_out_' + e.outcome) }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
h3 { margin: 1rem 0 .4rem; font-size: .98rem; }
.row { display: flex; gap: .5rem; align-items: end; flex-wrap: wrap; }
.grow { flex: 1; min-width: 0; }
.sw { align-items: center; }
.clients, .live { list-style: none; padding: 0; margin: 0 0 .6rem; }
.clients li { display: flex; gap: .5rem; align-items: center; padding: .4rem 0; border-bottom: 1px solid var(--line-soft); flex-wrap: wrap; }
.token { margin: .8rem 0; padding: .8rem; border: 1px solid var(--line); border-radius: var(--r-md, 10px); }
.token code, pre { word-break: break-all; white-space: pre-wrap; }
pre { background: var(--surface-2, rgba(127, 127, 127, .1)); padding: .7rem; border-radius: 10px; overflow: auto; max-height: 14rem; margin: .4rem 0; }
.snip button.on { font-weight: 700; text-decoration: underline; }
.log { max-height: 16rem; overflow: auto; }
.log table { width: 100%; border-collapse: collapse; font-size: .82rem; }
.log th, .log td { text-align: start; padding: .25rem .4rem; border-bottom: 1px solid var(--line-soft); }
.log tr.bad td { color: var(--danger, #b3261e); }
.link { background: none; border: 0; padding: 0; text-decoration: underline; cursor: pointer; font-size: .8rem; }
</style>
