<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { toastError } from '../toasts'
import CookiesCard from '../components/CookiesCard.vue'
import LanCard from '../components/LanCard.vue'
import ModelCombobox from '../components/ModelCombobox.vue'
import TranslationSettings from '../components/TranslationSettings.vue'
import Icon from '../components/Icon.vue'
import type { IconName } from '../lib/icons'
import { effectiveTaskModel, setTaskModel, TASKS, type TaskName, type TaskProvider } from '../lib/modelList'
import { formatBytes } from '../lib/cues'
import { setLocale, t } from '../i18n'
import type { LinkKey, LlmProvider, Settings, SystemInfo } from '../types'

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
const tt = ref<{ text: string; bad: boolean } | null>(null)
const testTr = () => run(async () => {
  const r = await api.testTranslation()
  tt.value = r.ok ? { text: `${r.seconds} ${t('seconds')}${r.tokens_per_second ? ` · ${r.tokens_per_second} ${t('tps')}` : ''}${r.recommendation === 'slow' ? ' — ' + t('slowHint') : ''}`, bad: r.recommendation === 'slow' } : { text: r.detail ?? t('error'), bad: true }
})
const rescan = () => run(async () => { const r = await api.rescan(); msg.value = `+${r.videos} / ${r.subtitles}` })
const lanKey = ref(0)
const taskOf = (task: TaskName) => effectiveTaskModel(s.value!, task)
const pickProvider = (task: TaskName, provider: TaskProvider) => {
  const cur = taskOf(task)
  setTaskModel(s.value!, task, { provider, model: provider === cur.provider ? cur.model : '' })  // empty model = that provider's default
}
const msg = ref(''); const err = ref(''); const busy = ref(false)

// Unsaved-changes tracking: a snapshot of what the server last confirmed.
const snapshot = ref('')
const dirty = computed(() => !!s.value && (JSON.stringify(s.value) !== snapshot.value || !!keys.value.openrouter_api_key || !!keys.value.gemini_api_key))
const discard = () => { if (snapshot.value) s.value = JSON.parse(snapshot.value) as Settings; keys.value = { openrouter_api_key: '', gemini_api_key: '' } }

async function load(): Promise<void> {
  const r = await api.settings(); s.value = r.settings; secrets.value = r.secrets; snapshot.value = JSON.stringify(r.settings)
  sys.value = await api.system(); ollama.value = await api.ollamaModels()
  lanKey.value++
}
onMounted(() => { void load().catch((e) => { toastError(e) }) })

async function run(fn: () => Promise<unknown>): Promise<void> {
  err.value = ''; msg.value = ''; busy.value = true
  try { await fn(); msg.value = t('saved') } catch (e) { toastError(e) } finally { busy.value = false }
}
const save = () => run(async () => {
  const r = await api.saveSettings(s.value as unknown as Record<string, unknown>)
  s.value = r.settings; setLocale(r.settings.ui_language)
  for (const k of ['openrouter_api_key', 'gemini_api_key'] as const) {
    if (keys.value[k]) { await api.setSecret(k, keys.value[k]); keys.value[k] = '' }
  }
  await load()
})
const update = () => run(async () => { const r = await api.updateDownloader(); msg.value = `yt-dlp ${r.before} → ${r.after}`; await load() })
const toggleLang = (l: 'fa' | 'en') => { const a = s.value!.default_sub_langs; s.value!.default_sub_langs = a.includes(l) ? a.filter((x) => x !== l) : [...a, l] }

interface Section { id: string; icon: IconName; title: () => string }
const SECTIONS: Section[] = [
  { id: 'general', icon: 'globe', title: () => t('set_general') },
  { id: 'library', icon: 'folder', title: () => t('set_library') },
  { id: 'speech', icon: 'subtitles', title: () => t('sttEngine') },
  { id: 'ai', icon: 'sparkle', title: () => t('modelPerTask') },
  { id: 'translation', icon: 'translate', title: () => t('trTitle') },
  { id: 'summary', icon: 'summary', title: () => t('summarySettings') },
  { id: 'devices', icon: 'wifi', title: () => t('set_devices') },
  { id: 'cookies', icon: 'cookies', title: () => t('cookies') },
  { id: 'system', icon: 'download', title: () => t('set_system') },
  { id: 'about', icon: 'info', title: () => t('about') },
]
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
        <a v-for="x in SECTIONS" :key="x.id" :href="`#set-${x.id}`" :class="{ on: active === x.id }" :aria-current="active === x.id ? 'true' : undefined"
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
            </div>
          </section>

          <section id="set-library" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="folder" :size="18" /></span><div><h2>{{ t('set_library') }}</h2><p>{{ t('set_libraryHint') }}</p></div></div>
            <div class="fields">
              <label class="f"><span class="l">{{ t('storagePath') }}</span><input v-model="s.storage_root" dir="ltr" :placeholder="sys?.storage_root" /></label>
              <label class="f"><span class="l">{{ t('maxHeight') }}</span>
                <select v-model.number="s.download_max_height"><option v-for="h in [360, 480, 720, 1080, 1440, 2160]" :key="h" :value="h">{{ h }}p</option></select></label>
              <label class="f"><span class="l">{{ t('concurrent') }}</span><input v-model.number="s.max_concurrent_downloads" type="number" min="1" max="6" class="num" /></label>
              <div class="f"><span class="l">{{ t('rescan') }}</span><span><button type="button" :disabled="busy" @click="rescan"><Icon name="refresh" :size="16" /> {{ t('rescan') }}</button></span></div>
            </div>
          </section>

          <section id="set-speech" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="subtitles" :size="18" /></span><div><h2>{{ t('sttEngine') }}</h2><p>{{ t('set_speechHint') }}</p></div></div>
            <div class="fields">
              <label class="f"><span class="l">{{ t('sttEngine') }}</span>
                <select v-model="s.stt_engine"><option value="faster-whisper">faster-whisper</option><option value="parakeet" disabled>Parakeet (not implemented)</option></select></label>
              <label class="f"><span class="l">{{ t('sttModel') }}</span><input v-model="s.stt_model" dir="ltr" list="whisper-models" />
                <datalist id="whisper-models"><option v-for="m in ['tiny', 'base', 'small', 'medium', 'large-v3-turbo', 'large-v3']" :key="m" :value="m" /></datalist></label>
              <label class="f"><span class="l">{{ t('device') }}</span><select v-model="s.stt_device"><option>auto</option><option>cuda</option><option>cpu</option></select></label>
              <label class="f"><span class="l">{{ t('computeType') }}</span><select v-model="s.stt_compute_type"><option>int8</option><option>int8_float16</option><option>float16</option><option>float32</option></select></label>
            </div>
          </section>

          <section id="set-ai" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="sparkle" :size="18" /></span><div><h2>{{ t('modelPerTask') }}</h2><p>{{ t('set_aiHint') }}</p></div></div>
            <div class="fields">
              <div v-for="task in TASKS" :key="task" class="f"><span class="l">{{ t('task_' + task) }}</span>
                <span class="row">
                  <select :value="taskOf(task).provider" :aria-label="t('provider')" @change="pickProvider(task, ($event.target as HTMLSelectElement).value as TaskProvider)">
                    <option v-if="task === 'translate'" value="google">{{ t('fastDefault') }} · {{ t('unofficial') }}</option>
                    <option value="openrouter">OpenRouter</option><option value="gemini">Gemini</option><option value="ollama">Ollama</option>
                  </select>
                  <ModelCombobox v-if="taskOf(task).provider !== 'google'" :provider="taskOf(task).provider as LlmProvider" :task="task"
                    :model-value="taskOf(task).model" @update:model-value="(m: string) => setTaskModel(s!, task, { provider: taskOf(task).provider, model: m })" />
                  <small v-else class="muted">{{ t('taskGoogleNote') }}</small>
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

          <section id="set-devices" class="sec">
            <div class="sec-head"><span class="ic"><Icon name="wifi" :size="18" /></span><div><h2>{{ t('set_devices') }}</h2><p>{{ t('set_devicesHint') }}</p></div></div>
            <div class="fields">
              <label class="f"><span class="l">{{ t('subHours') }}</span><input v-model.number="s.subscription_check_hours" type="number" min="0.25" max="168" step="0.25" class="num" /></label>
              <label class="f"><span class="l">{{ t('lanEnable') }}</span><input v-model="s.lan_access" type="checkbox" class="switch" /></label>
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

        <section v-if="sys" id="set-system" class="sec">
          <div class="sec-head"><span class="ic"><Icon name="download" :size="18" /></span><div><h2>{{ t('set_system') }}</h2><p>{{ t('set_systemHint') }}</p></div></div>
          <div class="tools">
            <div class="tool"><b dir="ltr">yt-dlp</b><span dir="ltr">{{ sys.ytdlp_version }}</span></div>
            <div class="tool" :class="{ bad: !sys.deno }"><b dir="ltr">deno</b><span>{{ sys.deno ? '✓' : t('denoMissing') }}</span></div>
            <div class="tool" :class="{ bad: !sys.ffmpeg }"><b dir="ltr">ffmpeg</b><span>{{ sys.ffmpeg ? '✓' : '✗' }}</span></div>
            <button type="button" :disabled="busy" @click="update"><Icon name="refresh" :size="16" /> {{ t('updateDownloader') }}</button>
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
              <a :href="sys.links.site" target="_blank" rel="noopener noreferrer" dir="ltr" @click="openLink($event, 'site')"><Icon name="globe" :size="15" /> oly.ir</a>
            </div>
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
.settings { max-width: 1180px; margin: 0 auto; padding: 1.2rem 0 6rem; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; margin-bottom: 1.4rem; flex-wrap: wrap; }
.page-head h1 { font-size: 1.9rem; font-weight: 800; letter-spacing: -.02em; }
.page-head p { margin: .2rem 0 0; }
.chips { display: flex; gap: .5rem; }
.chip { display: inline-flex; align-items: center; gap: .4rem; padding: .25rem .75rem; border-radius: 99px; background: var(--stage); border: 1px solid var(--line); color: var(--mute); font-size: .82rem; }
.meter { width: 54px; height: 5px; border-radius: 99px; background: var(--line); overflow: hidden; display: inline-block; }
.meter b { display: block; height: 100%; background: linear-gradient(90deg, #ffc46e, #e0503f); border-radius: inherit; }

.layout { display: grid; grid-template-columns: 232px 1fr; gap: 1.6rem; align-items: start; }
.side { position: sticky; top: 84px; display: grid; gap: .15rem; }
.side a { display: flex; align-items: center; gap: .65rem; padding: .5rem .8rem; border-radius: 10px; color: var(--mute); font-size: .92rem;
  border-inline-start: 2px solid transparent; transition: color .15s, background .15s, border-color .2s; }
.side a:hover { color: var(--bone); background: rgba(255, 255, 255, .035); }
.side a.on { color: var(--bone); background: rgba(245, 154, 78, .1); border-inline-start-color: var(--amber); }
.side a.on :deep(.icon) { color: var(--amber); }

.content { display: grid; gap: 1.1rem; min-width: 0; }
form { display: grid; gap: 1.1rem; }
.sec { background: linear-gradient(180deg, rgba(255, 255, 255, .025), transparent 40%), var(--stage); border: 1px solid var(--line); border-radius: 16px;
  padding: 1.25rem 1.35rem; scroll-margin-top: 84px; }
.sec-head { display: flex; gap: .85rem; align-items: flex-start; margin-bottom: 1rem; }
.sec-head h2 { font-size: 1.08rem; font-weight: 700; }
.sec-head p { margin: .1rem 0 0; color: var(--mute); font-size: .88rem; }
.ic { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; flex: none; color: var(--amber);
  background: rgba(245, 154, 78, .12); border: 1px solid rgba(245, 154, 78, .22); }

.fields { display: grid; }
.fields.first { margin-bottom: 1rem; }
.f { display: grid; grid-template-columns: minmax(12rem, 18rem) 1fr; gap: 1rem; align-items: center; padding: .7rem 0; border-top: 1px solid rgba(255, 255, 255, .05); }
.f:first-child { border-top: 0; padding-top: .2rem; }
.l { display: grid; gap: .1rem; font-weight: 500; }
.l small { color: var(--mute); font-weight: 400; font-size: .78rem; }
.f > input:not([type=checkbox]), .f > select { width: 100%; max-width: 26rem; }
.f > input.num { max-width: 8rem; }
.f > input, .f > select, .f > span { justify-self: start; }

.seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--ink); border: 1px solid var(--line); }
.seg button { border: 0; background: transparent; padding: .3rem .95rem; border-radius: 8px; color: var(--mute); }
.seg button.on { background: var(--raise); color: var(--bone); box-shadow: inset 0 0 0 1px rgba(245, 154, 78, .45); }

input.switch { appearance: none; width: 42px; height: 24px; border-radius: 99px; background: var(--line); border: 0; padding: 0; position: relative;
  cursor: pointer; transition: background .2s var(--ease); }
input.switch::after { content: ''; position: absolute; top: 3px; inset-inline-start: 3px; width: 18px; height: 18px; border-radius: 50%; background: var(--bone);
  transition: inset-inline-start .25s var(--spring), transform .25s var(--spring); }
input.switch:checked { background: var(--amber); }
input.switch:checked::after { inset-inline-start: 21px; background: #1b1206; }

/* embedded cards (translation, LAN, cookies) blend into the section instead of nesting a second frame */
.embed :deep(.panel), .nested, :deep(.nested) { background: transparent; border: 0; padding: 0; margin: 0; }
.sec :deep(.panel h2) { font-size: 1.08rem; }
.nested { margin-top: 1rem; padding-top: 1rem !important; border-top: 1px solid rgba(255, 255, 255, .05) !important; }
.test { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid rgba(255, 255, 255, .05); }

.tools { display: flex; flex-wrap: wrap; gap: .6rem; align-items: center; }
.tool { display: flex; gap: .5rem; align-items: center; padding: .45rem .8rem; border-radius: 10px; background: var(--ink); border: 1px solid var(--line); font-size: .88rem; }
.tool span { color: var(--ok); } .tool.bad span { color: var(--ember); }

.about { display: flex; gap: 1.1rem; align-items: center; }
.about img { border-radius: 16px; flex: none; box-shadow: 0 10px 28px -10px rgba(245, 154, 78, .6); }
.about h2 { margin: 0 0 .2rem; font-size: 1.25rem; }
.about .ver { font-size: .8em; font-weight: 400; color: var(--mute); }
.about p { margin: 0 0 .7rem; }
.links { display: flex; gap: .5rem; flex-wrap: wrap; }
.links a { display: inline-flex; align-items: center; gap: .4rem; padding: .35rem .85rem; border-radius: 99px; border: 1px solid var(--line); font-size: .88rem; color: var(--bone);
  transition: border-color .15s, background .15s; }
.links a:hover { border-color: var(--amber); background: rgba(245, 154, 78, .08); }

.savebar { position: fixed; bottom: 1.2rem; left: 50%; transform: translateX(-50%); z-index: 45; display: flex; align-items: center; gap: .6rem;
  width: min(640px, calc(100vw - 2rem)); padding: .6rem .7rem .6rem 1rem; border-radius: 14px;
  background: rgba(30, 28, 38, .92); border: 1px solid var(--line); box-shadow: 0 18px 50px -12px #000; backdrop-filter: blur(12px); }
.sb-text { display: flex; align-items: center; gap: .55rem; font-weight: 500; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 0 4px rgba(245, 154, 78, .18); }
.dot.clean { background: var(--ok); box-shadow: 0 0 0 4px rgba(108, 199, 136, .18); }
.savebar-enter-active, .savebar-leave-active { transition: transform .35s var(--spring), opacity .2s; }
.savebar-enter-from, .savebar-leave-to { transform: translate(-50%, 140%); opacity: 0; }

@media (max-width: 900px) {
  .layout { grid-template-columns: 1fr; }
  .side { position: sticky; top: 58px; z-index: 5; display: flex; overflow-x: auto; gap: .3rem; padding: .4rem 0; background: var(--ink); scrollbar-width: none; }
  .side a { white-space: nowrap; border-inline-start: 0; }
  .f { grid-template-columns: 1fr; gap: .4rem; }
}
</style>
