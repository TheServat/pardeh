<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ApiError, api } from '../api'
import OfflineNote from '../components/OfflineNote.vue'
import DownloaderCard from '../components/DownloaderCard.vue'
import { quietError, toastError } from '../toasts'
import AccountCard from '../components/AccountCard.vue'
import CookiesCard from '../components/CookiesCard.vue'
import FolderList from '../components/FolderList.vue'
import LanCard from '../components/LanCard.vue'
import AgentsCard from '../components/AgentsCard.vue'
import LicensesCard from '../components/LicensesCard.vue'
import ModelCombobox from '../components/ModelCombobox.vue'
import ModelsCard from '../components/ModelsCard.vue'
import TranslationSettings from '../components/TranslationSettings.vue'
import Icon from '../components/Icon.vue'
import { appUpdater } from '../lib/appUpdater'
import { applySettings } from '../lib/prefs'
import { speech } from '../lib/speech'
import { accentsAvailable } from '../lib/tts'
import type { IconName } from '../lib/icons'
import { effectiveTaskModel, setTaskModel, TASKS, type TaskName, type TaskProvider } from '../lib/modelList'
import { formatBytes } from '../lib/cues'
import { setLocale, t } from '../i18n'
import { bgOn } from '../lib/motion'
import type { LibraryFolders, LinkKey, LlmProvider, LocalModel, Settings, SystemInfo } from '../types'

const s = ref<Settings | null>(null)
const secrets = ref<Record<string, string>>({})
const keys = ref({ openrouter_api_key: '', gemini_api_key: '' })
const sys = ref<SystemInfo | null>(null)
// The desktop webview cannot open new windows, so there the engine opens the (fixed) link in the system browser.
function openLink(e: MouseEvent, key: LinkKey) {
  if (!sys.value?.desktop) return
  e.preventDefault()
  api.openLink(key).catch(toastError)
}
const ollama = ref<{ available: boolean; models: string[] }>({ available: true, models: [] })
const modelsAvailable = ref(true)
const sttModels = ref<LocalModel[]>([])  // speech models of the catalogue, for the model select (installed ones are marked)
const tt = ref<{ text: string; bad: boolean } | null>(null)
const testTr = () => run(async () => {
  const r = await api.testTranslation()
  tt.value = r.ok ? { text: `${r.seconds} ${t('seconds')}${r.tokens_per_second ? ` · ${r.tokens_per_second} ${t('tps')}` : ''}${r.recommendation === 'slow' ? ' — ' + t('slowHint') : ''}`, bad: r.recommendation === 'slow' } : { text: r.detail ?? t('error'), bad: true }
})
const lanKey = ref(0)
const taskOf = (task: TaskName) => effectiveTaskModel(s.value!, task)
const pickProvider = (task: TaskName, provider: TaskProvider) => {
  const cur = taskOf(task)
  setTaskModel(s.value!, task, { provider, model: provider === cur.provider ? cur.model : '' })  // empty model = that provider's default
}
const providerNote = (p: TaskProvider): string =>
  p === 'builtin' ? t('builtinNote') : p === 'mcp-sampling' ? t('mcp_samplingNote') : p === 'agent' ? t('mcp_agentNote') : t('taskGoogleNote')
// The folder list saves itself (see FolderList); mirror its result into this copy and the snapshot so it is never "unsaved".
function onFolders(info: LibraryFolders): void {
  const dl = info.folders.find((f) => f.download)?.path ?? ''
  const extra = info.folders.filter((f) => !f.download).map((f) => f.path)
  if (s.value) { s.value.storage_root = dl; s.value.library_folders = extra; s.value.library_rev = info.rev }
  if (snapshot.value) { const o = JSON.parse(snapshot.value) as Settings; o.storage_root = dl; o.library_folders = extra; o.library_rev = info.rev; snapshot.value = JSON.stringify(o) }
}
const msg = ref(''); const err = ref(''); const busy = ref(false)

// Unsaved-changes tracking: a snapshot of what the server last confirmed.
const snapshot = ref('')
const dirty = computed(() => !!s.value && (JSON.stringify(s.value) !== snapshot.value || !!keys.value.openrouter_api_key || !!keys.value.gemini_api_key))
const discard = () => { if (snapshot.value) s.value = JSON.parse(snapshot.value) as Settings; keys.value = { openrouter_api_key: '', gemini_api_key: '' } }

async function load(): Promise<void> {
  const r = await api.settings(); s.value = r.settings; secrets.value = r.secrets; snapshot.value = JSON.stringify(r.settings)
  sys.value = await api.system(); ollama.value = await api.ollamaModels()
  try { sttModels.value = (await api.localModels()).models.filter((m) => m.role === 'stt') } catch (e) {
    if (e instanceof ApiError && e.status === 404) modelsAvailable.value = false  // older backend: no model manager, hide it quietly
    // any other failure: the model select just lists "automatic"; the card shows its own inline error
  }
  lanKey.value++
  await nextTick(); scrollToHash()
}
// Deep links (#set-account, #set-models): the sections only exist after the load, so the router's own scroll came too early.
const route = useRoute()
let alive = true
onBeforeUnmount(() => { alive = false })
function scrollToHash(): void {
  if (!alive || !route.hash) return
  document.getElementById(route.hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
onMounted(() => { void load().catch((e) => { quietError(e) }) })

async function run(fn: () => Promise<unknown>): Promise<void> {
  err.value = ''; msg.value = ''; busy.value = true
  try { await fn(); msg.value = t('saved') } catch (e) { toastError(e) } finally { busy.value = false }
}
const save = () => run(async () => {
  const r = await api.saveSettings(s.value as unknown as Record<string, unknown>)
  s.value = r.settings; setLocale(r.settings.ui_language); applySettings(r.settings)
  for (const k of ['openrouter_api_key', 'gemini_api_key'] as const) {
    if (keys.value[k]) { await api.setSecret(k, keys.value[k]); keys.value[k] = '' }
  }
  await load()
})
const toggleLang = (l: 'fa' | 'en') => { const a = s.value!.default_sub_langs; s.value!.default_sub_langs = a.includes(l) ? a.filter((x) => x !== l) : [...a, l] }

interface Section { id: string; icon: IconName; title: () => string }
const SECTIONS: Section[] = [
  { id: 'general', icon: 'globe', title: () => t('set_general') },
  { id: 'library', icon: 'folder', title: () => t('set_library') },
  { id: 'speech', icon: 'subtitles', title: () => t('sttEngine') },
  { id: 'models', icon: 'download', title: () => t('lm_title') },
  { id: 'ai', icon: 'sparkle', title: () => t('modelPerTask') },
  { id: 'translation', icon: 'translate', title: () => t('trTitle') },
  { id: 'summary', icon: 'summary', title: () => t('summarySettings') },
  { id: 'account', icon: 'globe', title: () => t('hub_title') },
  { id: 'pronounce', icon: 'volume', title: () => t('tts_title') },
  { id: 'devices', icon: 'wifi', title: () => t('set_devices') },
  { id: 'agents', icon: 'link', title: () => t('mcp_title') },
  { id: 'cookies', icon: 'cookies', title: () => t('cookies') },
  { id: 'system', icon: 'download', title: () => t('set_system') },
  { id: 'updates', icon: 'refresh', title: () => t('up_title') },
  { id: 'about', icon: 'info', title: () => t('about') },
]
const sections = computed(() => SECTIONS.filter((x) => (x.id !== 'models' || modelsAvailable.value) && (x.id !== 'updates' || appUpdater.enabled)))  // models: hidden on an older backend; updates: desktop app only
// Scroll-spy: the side navigation follows the section in view.
const active = ref('general')
let spy: IntersectionObserver | null = null
onMounted(async () => {
  await nextTick()
  if (typeof IntersectionObserver === 'undefined') return
  spy = new IntersectionObserver((entries) => {
    const top = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
    if (top) active.value = top.target.id.replace(/^set-/, '')
  }, { rootMargin: '-80px 0px -60% 0px' })
  const watchSections = () => SECTIONS.forEach((x) => { const el = document.getElementById(`set-${x.id}`); if (el) spy?.observe(el) })
  watchSections(); setTimeout(watchSections, 600)  // sections appear after the settings load
})
onBeforeUnmount(() => spy?.disconnect())
const go = (id: string) => { active.value = id; document.getElementById(`set-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }
// Pronunciation: voices of this system (English only), the accents that exist, and a test with the unsaved values.
onMounted(() => { void speech.load() })
const accents = computed(() => accentsAvailable(speech.voices.value))
const testVoice = () => { if (s.value) void speech.speak(t('tts_testText'), 'settings-test', { voice: s.value.tts_voice, rate: s.value.tts_rate, accent: s.value.tts_accent, pauseVideo: false }) }
// Updates: "check now" reports its result here; background checks never show errors.
const up = appUpdater
const checkingNow = ref(false)
const upStatus = computed(() => {
  const snap = up.snapshot.value
  if (checkingNow.value || snap.phase === 'checking') return t('up_checking')
  if (snap.phase === 'up_to_date') return t('up_upToDate')
  if (snap.phase === 'failed' && snap.failure.stage === 'check') return snap.failure.kind === 'offline' ? t('up_offline') : t('up_checkFailed')
  if (up.info.value && ['available', 'downloading', 'ready'].includes(snap.phase)) return t('up_available').replace('{v}', up.info.value.version)
  return ''
})
const checkNow = async () => { checkingNow.value = true; try { await up.check() } finally { checkingNow.value = false } }
const diskUsed = computed(() => (sys.value && sys.value.disk_total ? Math.round(100 * (1 - sys.value.disk_free / sys.value.disk_total)) : 0))
</script>

<template>
  <div class="settings">
    <header class="page-head">
      <div>
        <h1>{{ t('settings') }}</h1>
        <p class="muted">{{ t('set_subtitle') }}</p>
      </div>
      <div v-if="sys" class="chips">
        <span class="chip" dir="ltr">v{{ sys.version }}</span>
        <span class="chip disk" :title="t('set_disk')"><Icon name="folder" :size="14" /><span dir="ltr">{{ formatBytes(sys.disk_free) }}</span>
          <i class="meter"><b :style="{ width: diskUsed + '%' }" /></i></span>
      </div>
    </header>

    <div class="layout">
      <nav class="side" :aria-label="t('settings')">
        <a v-for="x in sections" :key="x.id" :href="`#set-${x.id}`" :class="{ on: active === x.id }" :aria-current="active === x.id ? 'true' : undefined"
          @click.prevent="go(x.id)"><Icon :name="x.icon" :size="17" /><span>{{ x.title() }}</span></a>
      </nav>

      <div class="content">
        <div v-if="!s" class="sec"><div class="skel" style="height:14rem" /></div>
        <form v-if="s" id="settings-form" @submit.prevent="save">
          <section id="set-general" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="globe" :size="18" /></span><div><h2>{{ t('set_general') }}</h2><p>{{ t('set_generalHint') }}</p></div></div>
            <div class="fields">
              <label class="f"><span class="l">{{ t('language') }}</span>
                <select v-model="s.ui_language"><option value="fa">فارسی</option><option value="en">English</option></select></label>
              <div class="f"><span class="l">{{ t('subLangs') }}</span>
                <span class="seg">
                  <button type="button" :class="{ on: s.default_sub_langs.includes('fa') }" :aria-pressed="s.default_sub_langs.includes('fa')" @click="toggleLang('fa')">{{ t('persian') }}</button>
                  <button type="button" :class="{ on: s.default_sub_langs.includes('en') }" :aria-pressed="s.default_sub_langs.includes('en')" @click="toggleLang('en')">{{ t('english') }}</button>
                </span></div>
              <label class="f"><span class="l">{{ t('ds_bgTitle') }}</span>
                <span class="seg"><button type="button" :class="{ on: bgOn }" :aria-pressed="bgOn" data-testid="bg-toggle" @click="bgOn = true">{{ t('ds_on') }}</button><button type="button" :class="{ on: !bgOn }" :aria-pressed="!bgOn" @click="bgOn = false">{{ t('ds_off') }}</button></span>
                <span class="muted small">{{ t('ds_bgHint') }}</span></label>
            </div>
          </section>

          <section id="set-library" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="folder" :size="18" /></span><div><h2>{{ t('set_library') }}</h2><p>{{ t('set_libraryHint') }}</p></div></div>
            <div class="fields">
              <div class="f wide"><span class="l">{{ t('fl_title') }}</span><FolderList @changed="onFolders" /></div>
              <label class="f"><span class="l">{{ t('maxHeight') }}</span>
                <select v-model.number="s.download_max_height"><option v-for="h in [360, 480, 720, 1080, 1440, 2160]" :key="h" :value="h">{{ h }}p</option></select></label>
              <label class="f"><span class="l">{{ t('concurrent') }}</span><input v-model.number="s.max_concurrent_downloads" type="number" min="1" max="6" class="num" /></label>
            </div>
          </section>

          <section id="set-speech" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="subtitles" :size="18" /></span><div><h2>{{ t('sttEngine') }}</h2><p>{{ t('set_speechHint') }}</p></div></div>
            <div class="fields">
              <label class="f"><span class="l">{{ t('sttEngine') }}</span>
                <select v-model="s.stt_engine"><option value="faster-whisper">faster-whisper</option><option value="parakeet" disabled>Parakeet (not implemented)</option></select></label>
              <label class="f"><span class="l">{{ t('lm_pinned') }}</span>
                <select v-model="s.stt_model" data-testid="stt-model"><option value="auto">{{ t('lm_auto') }}</option>
                  <option v-for="m in sttModels" :key="m.id" :value="m.id">{{ m.name }}{{ m.state === 'installed' ? '' : ' (' + t('lm_none') + ')' }}</option></select></label>
              <label class="f"><span class="l">{{ t('device') }}</span><select v-model="s.stt_device"><option>auto</option><option>cuda</option><option>cpu</option></select></label>
              <label class="f"><span class="l">{{ t('computeType') }}</span><select v-model="s.stt_compute_type"><option>int8</option><option>int8_float16</option><option>float16</option><option>float32</option></select></label>
            </div>
          </section>

          <section v-if="modelsAvailable" id="set-models" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="download" :size="18" /></span><div><h2>{{ t('lm_title') }}</h2><p>{{ t('lm_stt') }} · {{ t('lm_translate') }}</p></div></div>
            <ModelsCard @unavailable="modelsAvailable = false" />
          </section>

          <section id="set-ai" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="sparkle" :size="18" /></span><div><h2>{{ t('modelPerTask') }}</h2><p>{{ t('set_aiHint') }}</p></div></div>
            <div class="fields">
              <div v-for="task in TASKS" :key="task" class="f"><span class="l">{{ t('task_' + task) }}</span>
                <span class="row">
                  <select :value="taskOf(task).provider" :aria-label="t('provider')" @change="pickProvider(task, ($event.target as HTMLSelectElement).value as TaskProvider)">
                    <option v-if="task === 'translate'" value="google">{{ t('fastDefault') }} · {{ t('unofficial') }}</option>
                    <option v-if="task === 'translate'" value="builtin">{{ t('builtinProvider') }}</option>
                    <option value="openrouter">OpenRouter</option><option value="gemini">Gemini</option><option value="ollama">Ollama</option>
                    <option value="mcp-sampling">{{ t('mcp_providerSampling') }}</option>
                    <option v-if="task === 'translate'" value="agent">{{ t('mcp_providerAgent') }}</option>
                  </select>
                  <ModelCombobox v-if="!['google', 'builtin', 'mcp-sampling', 'agent'].includes(taskOf(task).provider)" :provider="taskOf(task).provider as LlmProvider" :task="task"
                    :model-value="taskOf(task).model" @update:model-value="(m: string) => setTaskModel(s!, task, { provider: taskOf(task).provider, model: m })" />
                  <small v-else class="muted">{{ providerNote(taskOf(task).provider) }}</small>
                </span></div>
              <label class="f"><span class="l">{{ t('apiKey') }} OpenRouter<small>{{ t('keyHint') }}</small></span>
                <input v-model="keys.openrouter_api_key" type="password" autocomplete="off" dir="ltr" :placeholder="secrets.openrouter_api_key || ''" /></label>
              <label class="f"><span class="l">{{ t('apiKey') }} Gemini<small>{{ t('keyHint') }}</small></span>
                <input v-model="keys.gemini_api_key" type="password" autocomplete="off" dir="ltr" :placeholder="secrets.gemini_api_key || ''" /></label>
              <label class="f"><span class="l">{{ t('ollamaUrl') }}<small v-if="!ollama.available" class="error">{{ t('ollamaDown') }}</small></span><input v-model="s.ollama_url" dir="ltr" /></label>
              <label class="f"><span class="l">{{ t('numCtx') }}</span><input v-model.number="s.ollama_num_ctx" type="number" min="1024" max="32768" step="1024" class="num" /></label>
              <label class="f"><span class="l">{{ t('polish') }}</span><input v-model="s.polish_with_llm" type="checkbox" class="switch" /></label>
              <label class="f"><span class="l">{{ t('batch') }}</span><input v-model.number="s.translate_batch_size" type="number" min="1" max="80" class="num" /></label>
            </div>
          </section>

          <section id="set-translation" class="sec embed">
            <TranslationSettings :s="s" />
            <div class="row test"><button type="button" :disabled="busy" @click="testTr"><Icon name="translate" :size="16" /> {{ t('testTranslation') }}</button>
              <span v-if="tt" :class="tt.bad ? 'error' : 'ok'">{{ tt.text }}</span></div>
          </section>

          <section id="set-summary" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="summary" :size="18" /></span><div><h2>{{ t('summarySettings') }}</h2><p>{{ t('set_summaryHint') }}</p></div></div>
            <div class="fields">
              <div class="f"><span class="l">{{ t('sumLang') }}</span>
                <span class="seg">
                  <button type="button" :class="{ on: s.summary_lang === 'fa' }" @click="s.summary_lang = 'fa'">{{ t('persian') }}</button>
                  <button type="button" :class="{ on: s.summary_lang === 'en' }" @click="s.summary_lang = 'en'">{{ t('english') }}</button>
                </span></div>
              <div class="f"><span class="l">{{ t('sumLength') }}</span>
                <span class="seg">
                  <button type="button" :class="{ on: s.summary_length === 'short' }" @click="s.summary_length = 'short'">{{ t('lenShort') }}</button>
                  <button type="button" :class="{ on: s.summary_length === 'detailed' }" @click="s.summary_length = 'detailed'">{{ t('lenDetailed') }}</button>
                </span></div>
            </div>
          </section>

          <section id="set-account" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="globe" :size="18" /></span><div><h2>{{ t('hub_title') }}</h2></div></div>
            <AccountCard :settings="s" />
          </section>

          <section id="set-pronounce" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="volume" :size="18" /></span><div><h2>{{ t('tts_title') }}</h2><p>{{ t('tts_hint') }}</p></div></div>
            <div class="fields">
              <p v-if="speech.ready.value && !speech.available.value" class="muted small" role="status" data-testid="tts-none">{{ t('tts_unavailable') }}</p>
              <label class="f"><span class="l">{{ t('tts_voice') }}</span>
                <select v-model="s.tts_voice" :disabled="!speech.available.value" data-testid="tts-voice"><option value="">{{ t('tts_default') }}</option>
                  <option v-for="v in speech.voices.value" :key="v.id" :value="v.id">{{ v.name }} ({{ v.lang }})</option></select></label>
              <label class="f"><span class="l">{{ t('tts_accent') }}<small v-if="!accents.us && !accents.gb && speech.available.value">{{ t('tts_accentNone') }}</small></span>
                <select v-model="s.tts_accent" :disabled="!!s.tts_voice || !speech.available.value" data-testid="tts-accent"><option value="">{{ t('tts_accentAny') }}</option>
                  <option value="us" :disabled="!accents.us">{{ t('tts_accentUs') }}</option><option value="gb" :disabled="!accents.gb">{{ t('tts_accentGb') }}</option></select></label>
              <label class="f"><span class="l">{{ t('tts_rate') }}</span>
                <span class="row"><input v-model.number="s.tts_rate" type="range" min="0.5" max="2" step="0.1" :aria-label="t('tts_rate')" data-testid="tts-rate" /><span dir="ltr">{{ s.tts_rate.toFixed(1) }}x</span></span></label>
              <label class="f"><span class="l">{{ t('tts_pause') }}<small>{{ t('tts_pauseHint') }}</small></span><input v-model="s.tts_pause_video" type="checkbox" class="switch" /></label>
              <div class="f"><span class="l">{{ t('tts_test') }}</span><span><button type="button" :disabled="!speech.available.value" data-testid="tts-test" @click="testVoice"><Icon name="volume" :size="16" /> {{ t('tts_test') }}</button></span></div>
            </div>
          </section>

          <section id="set-devices" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="wifi" :size="18" /></span><div><h2>{{ t('set_devices') }}</h2><p>{{ t('set_devicesHint') }}</p></div></div>
            <div class="fields">
              <label class="f"><span class="l">{{ t('subHours') }}</span><input v-model.number="s.subscription_check_hours" type="number" min="0.25" max="168" step="0.25" class="num" /></label>
              <label class="f"><span class="l">{{ t('lanEnable') }}</span><input v-model="s.lan_access" type="checkbox" class="switch" /></label>
              <label class="f"><span class="l">{{ t('lan_portTitle') }}<small>{{ t('lan_portHint') }}</small></span><input v-model.number="s.lan_port" type="number" min="1024" max="65535" step="1" class="num" data-testid="lan-port" /></label>
            </div>
            <LanCard :key="lanKey" class="nested" />
          </section>

          <section id="set-cookies" class="sec embed">
            <div class="fields first">
              <label class="f"><span class="l">{{ t('cookies') }}</span>
                <select v-model="s.cookies_from_browser"><option value="">–</option><option>firefox</option><option>chrome</option><option>edge</option><option>brave</option></select></label>
              <label class="f"><span class="l">cookies.txt</span><input v-model="s.cookies_file" dir="ltr" /></label>
            </div>
            <CookiesCard />
          </section>
        </form>

        <section id="set-agents" class="sec embed"><AgentsCard /></section>

        <section v-if="sys" id="set-system" class="sec">
          <div class="sec-head"><span class="ic"><Icon name="download" :size="18" /></span><div><h2>{{ t('set_system') }}</h2><p>{{ t('set_systemHint') }}</p></div></div>
          <div class="tools">
            <DownloaderCard />
            <div class="tool" :class="{ bad: !sys.deno }"><b dir="ltr">deno</b><span>{{ sys.deno ? '✓' : t('denoMissing') }}</span></div>
            <div class="tool" :class="{ bad: !sys.ffmpeg }"><b dir="ltr">ffmpeg</b><span>{{ sys.ffmpeg ? '✓' : '✗' }}</span></div>
          </div>
          <OfflineNote />
        </section>

        <section v-if="up.enabled" id="set-updates" class="sec">
          <div class="sec-head"><span class="ic"><Icon name="refresh" :size="18" /></span><div><h2>{{ t('up_title') }}</h2><p>{{ t('up_hint') }}</p></div></div>
          <div v-if="s && sys" class="fields">
            <div class="f"><span class="l">{{ t('up_current') }}</span><span dir="ltr">v{{ sys.version }}</span></div>
            <label class="f"><span class="l">{{ t('up_auto') }}<small>{{ t('up_autoHint') }}</small></span><input v-model="s.auto_update" type="checkbox" class="switch" data-testid="auto-update" /></label>
            <div class="f"><span class="l">{{ t('up_checkNow') }}<small role="status" data-testid="update-status">{{ upStatus }}</small></span>
              <span class="row">
                <button type="button" :disabled="checkingNow || ['checking', 'downloading', 'installing'].includes(up.snapshot.value.phase)" data-testid="check-now" @click="checkNow"><Icon name="refresh" :size="16" /> {{ t('up_checkNow') }}</button>
                <button v-if="up.snapshot.value.phase === 'available'" type="button" @click="up.download()"><Icon name="download" :size="16" /> {{ t('up_download') }}</button>
                <button v-if="up.snapshot.value.phase === 'ready'" type="button" @click="up.requestInstall()"><Icon name="refresh" :size="16" /> {{ t('up_restart') }}</button>
              </span></div>
          </div>
        </section>

        <section v-if="sys" id="set-about" class="sec about" :aria-label="t('about')">
          <img src="/favicon.svg" alt="" width="64" height="64" />
          <div>
            <h2>{{ t('appName') }} <span class="ver" dir="ltr">v{{ sys.version }}</span></h2>
            <p class="muted">{{ t('aboutText') }}</p>
            <div class="links">
              <a :href="sys.links.repo" target="_blank" rel="noopener noreferrer" @click="openLink($event, 'repo')"><Icon name="external" :size="15" /> {{ t('sourceCode') }}</a>
              <a :href="sys.links.releases" target="_blank" rel="noopener noreferrer" @click="openLink($event, 'releases')"><Icon name="download" :size="15" /> {{ t('releases') }}</a>
              <a :href="sys.links.site" target="_blank" rel="noopener noreferrer" dir="ltr" @click="openLink($event, 'site')"><Icon name="globe" :size="15" /> pisheyar.com</a>
            </div>
            <LicensesCard :open-link="openLink" />
          </div>
        </section>
      </div>
    </div>

    <Transition name="savebar">
      <div v-if="dirty || busy || msg" class="savebar" role="status">
        <span class="sb-text"><i class="dot" :class="{ clean: !dirty }" />{{ dirty ? t('set_unsaved') : msg }}</span>
        <span class="grow" />
        <button v-if="dirty" type="button" class="ghost" :disabled="busy" @click="discard">{{ t('set_discard') }}</button>
        <button v-if="dirty" type="submit" form="settings-form" class="primary" :disabled="busy"><Icon name="save" :size="16" /> {{ t('save') }}</button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.f > .small { grid-column: 2; margin-top: -.35rem; }
.settings { max-width: 1180px; margin: 0 auto; padding: 1.2rem 0 6rem; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; margin-bottom: 1.4rem; flex-wrap: wrap; }
.page-head h1 { font-size: var(--fs-2xl); }
.page-head p { margin: .2rem 0 0; }
.chips { display: flex; gap: .5rem; }
.chip { display: inline-flex; align-items: center; gap: .4rem; padding: .25rem .75rem; border-radius: 99px; background: var(--surface); border: 1px solid var(--line); color: var(--muted); font-size: var(--fs-xs); }
.meter { width: 54px; height: 5px; border-radius: 99px; background: var(--line); overflow: hidden; display: inline-block; }
.meter b { display: block; height: 100%; background: linear-gradient(90deg, var(--indigo-solid), var(--cta)); border-radius: inherit; }

.layout { display: grid; grid-template-columns: 232px 1fr; gap: 1.6rem; align-items: start; }
.side { position: sticky; top: calc(var(--header-h) + 20px); display: grid; gap: .15rem; }
.side a { display: flex; align-items: center; gap: .65rem; padding: .5rem .8rem; border-radius: 10px; color: var(--mute); font-size: .92rem;
  border-inline-start: 2px solid transparent; transition: color .15s, background .15s, border-color .2s; }
.side a:hover { color: var(--text); background: var(--hover); }
.side a.on { color: var(--indigo); font-weight: 700; background: var(--indigo-soft); border-inline-start-color: var(--indigo); }
.side a.on :deep(.icon) { color: var(--indigo); }

.content { display: grid; gap: 1.1rem; min-width: 0; }
form { display: grid; gap: 1.1rem; }
.sec { background: var(--surface); border: 1px solid var(--line-soft); box-shadow: var(--shadow-1); border-radius: var(--r-lg);
  padding: 1.25rem 1.35rem; scroll-margin-top: calc(var(--header-h) + 20px); }
.sec-head { display: flex; gap: .85rem; align-items: flex-start; margin-bottom: 1rem; }
.sec-head h2 { font-size: 1.08rem; font-weight: 700; }
.sec-head p { margin: .1rem 0 0; color: var(--mute); font-size: .88rem; }
.ic { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; flex: none; color: var(--indigo);
  background: var(--indigo-soft); }

.fields { display: grid; }
.fields.first { margin-bottom: 1rem; }
.f { display: grid; grid-template-columns: minmax(12rem, 18rem) 1fr; gap: 1rem; align-items: center; padding: .7rem 0; border-top: 1px solid var(--line-soft); }
.f:first-child { border-top: 0; padding-top: .2rem; }
.f.wide { grid-template-columns: 1fr; gap: .5rem; align-items: start; }
.l { display: grid; gap: .1rem; font-weight: 500; }
.l small { color: var(--mute); font-weight: 400; font-size: .78rem; }
.f > input:not([type=checkbox]), .f > select { width: 100%; max-width: 26rem; }
.f > input.num { max-width: 8rem; }
.f > input, .f > select, .f > span { justify-self: start; }

.seg { display: inline-flex; padding: 3px; border-radius: var(--r-md); background: var(--surface-2); border: 1px solid var(--line); }
.seg button { border: 0; background: transparent; padding: .3rem .95rem; border-radius: 9px; color: var(--muted); }
.seg button.on { background: var(--indigo-solid); color: var(--on-indigo); }


/* embedded cards (translation, LAN, cookies) blend into the section instead of nesting a second frame */
.embed :deep(.panel), .nested, :deep(.nested) { background: transparent; border: 0; padding: 0; margin: 0; }
.sec :deep(.panel h2) { font-size: 1.08rem; }
.nested { margin-top: 1rem; padding-top: 1rem !important; border-top: 1px solid var(--line-soft) !important; }
.test { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--line-soft); }

.tools { display: flex; flex-wrap: wrap; gap: .6rem; align-items: center; }
.tool { display: flex; gap: .5rem; align-items: center; padding: .45rem .8rem; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--line); font-size: var(--fs-sm); }
.tool span { color: var(--ok); } .tool.bad span { color: var(--danger); }

.about { display: flex; gap: 1.1rem; align-items: center; }
.about img { border-radius: 16px; flex: none; box-shadow: 0 10px 28px -10px rgba(245, 154, 78, .5); }
.about h2 { margin: 0 0 .2rem; font-size: 1.25rem; }
.about .ver { font-size: .8em; font-weight: 400; color: var(--mute); }
.about p { margin: 0 0 .7rem; }
.links { display: flex; gap: .5rem; flex-wrap: wrap; }
.links a { display: inline-flex; align-items: center; gap: .4rem; padding: .35rem .85rem; border-radius: 99px; border: 1px solid var(--line); font-size: .88rem; color: var(--text);
  transition: border-color .15s, background .15s; }
.links a:hover { border-color: var(--indigo); background: var(--indigo-soft); }

.savebar { position: fixed; bottom: 1.2rem; left: 50%; transform: translateX(-50%); z-index: 45; display: flex; align-items: center; gap: .6rem;
  width: min(640px, calc(100vw - 2rem)); padding: .6rem .7rem .6rem 1rem; border-radius: 14px;
  background: var(--glass); border: 1px solid var(--line); box-shadow: var(--shadow-3); backdrop-filter: blur(12px); }
.sb-text { display: flex; align-items: center; gap: .55rem; font-weight: 500; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--cta); box-shadow: 0 0 0 4px var(--amber-soft); }
.dot.clean { background: var(--ok); box-shadow: 0 0 0 4px var(--ok-bg); }
.savebar-enter-active, .savebar-leave-active { transition: transform .35s var(--spring), opacity .2s; }
.savebar-enter-from, .savebar-leave-to { transform: translate(-50%, 140%); opacity: 0; }

@media (max-width: 900px) {
  .layout { grid-template-columns: 1fr; }
  .side { position: sticky; top: 56px; z-index: 5; display: flex; overflow-x: auto; gap: .3rem; padding: .4rem 0; background: var(--bg); scrollbar-width: none; }
  .side a { white-space: nowrap; border-inline-start: 0; }
  .f { grid-template-columns: 1fr; gap: .4rem; }
}
@media (max-width: 720px) { .savebar { bottom: calc(var(--tabbar-h) + .6rem); } }
</style>
