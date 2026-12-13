<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import { toastError } from '../toasts'
import CookiesCard from '../components/CookiesCard.vue'
import LanCard from '../components/LanCard.vue'
import { formatBytes } from '../lib/cues'
import { setLocale, t } from '../i18n'
import type { Settings, SystemInfo } from '../types'

const s = ref<Settings | null>(null)
const secrets = ref<Record<string, string>>({})
const keys = ref({ openrouter_api_key: '', gemini_api_key: '' })
const sys = ref<SystemInfo | null>(null)
const ollama = ref<{ available: boolean; models: string[] }>({ available: true, models: [] })
const tt = ref<{ text: string; bad: boolean } | null>(null)
const testTr = () => run(async () => {
  const r = await api.testTranslation()
  tt.value = r.ok ? { text: `${r.seconds} ${t('seconds')}${r.tokens_per_second ? ` · ${r.tokens_per_second} ${t('tps')}` : ''}${r.recommendation === 'slow' ? ' — ' + t('slowHint') : ''}`, bad: r.recommendation === 'slow' } : { text: r.detail ?? t('error'), bad: true }
})
const rescan = () => run(async () => { const r = await api.rescan(); msg.value = `+${r.videos} / ${r.subtitles}` })
const lanKey = ref(0)
const msg = ref(''); const err = ref(''); const busy = ref(false)

async function load(): Promise<void> {
  const r = await api.settings(); s.value = r.settings; secrets.value = r.secrets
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
</script>

<template>
  <form v-if="s" @submit.prevent="save">
    <div class="panel form">
      <h2 style="grid-column:1/-1">{{ t('settings') }}</h2>
      <label>{{ t('language') }}</label>
      <select v-model="s.ui_language"><option value="fa">فارسی</option><option value="en">English</option></select>
      <label>{{ t('storagePath') }}</label><input v-model="s.storage_root" dir="ltr" :placeholder="sys?.storage_root" />
      <label>{{ t('freeSpace') }}</label><span v-if="sys" dir="ltr">{{ formatBytes(sys.disk_free) }} / {{ formatBytes(sys.disk_total) }}</span>
      <label>{{ t('subLangs') }}</label>
      <span><label><input type="checkbox" :checked="s.default_sub_langs.includes('fa')" @change="toggleLang('fa')" /> {{ t('persian') }}</label>
        <label style="margin-inline-start:1rem"><input type="checkbox" :checked="s.default_sub_langs.includes('en')" @change="toggleLang('en')" /> {{ t('english') }}</label></span>
      <label>{{ t('maxHeight') }}</label>
      <select v-model.number="s.download_max_height"><option v-for="h in [360, 480, 720, 1080, 1440, 2160]" :key="h" :value="h">{{ h }}p</option></select>
      <label>{{ t('cookies') }}</label>
      <select v-model="s.cookies_from_browser"><option value="">–</option><option>firefox</option><option>chrome</option><option>edge</option><option>brave</option></select>
      <label>cookies.txt</label><input v-model="s.cookies_file" dir="ltr" />
      <label>{{ t('concurrent') }}</label><input v-model.number="s.max_concurrent_downloads" type="number" min="1" max="6" />
    </div>

    <div class="panel form">
      <h2 style="grid-column:1/-1">{{ t('sttEngine') }}</h2>
      <label>{{ t('sttEngine') }}</label>
      <select v-model="s.stt_engine"><option value="faster-whisper">faster-whisper</option><option value="parakeet" disabled>Parakeet (not implemented)</option></select>
      <label>{{ t('sttModel') }}</label>
      <input v-model="s.stt_model" dir="ltr" list="whisper-models" />
      <datalist id="whisper-models"><option v-for="m in ['tiny', 'base', 'small', 'medium', 'large-v3-turbo', 'large-v3']" :key="m" :value="m" /></datalist>
      <label>{{ t('device') }}</label><select v-model="s.stt_device"><option>auto</option><option>cuda</option><option>cpu</option></select>
      <label>{{ t('computeType') }}</label><select v-model="s.stt_compute_type"><option>int8</option><option>int8_float16</option><option>float16</option><option>float32</option></select>
    </div>

    <div class="panel form">
      <h2 style="grid-column:1/-1">{{ t('provider') }}</h2>
      <label>{{ t('provider') }}</label>
      <select v-model="s.translation_provider">
        <option value="google">{{ t('fastDefault') }} · {{ t('unofficial') }}</option><option value="ollama">Ollama (local, context-aware)</option>
        <option value="openrouter">OpenRouter</option><option value="gemini">Gemini</option>
      </select>
      <template v-if="s.translation_provider === 'ollama'">
        <label>{{ t('ollamaUrl') }}</label><input v-model="s.ollama_url" dir="ltr" />
        <label>{{ t('numCtx') }}</label><input v-model.number="s.ollama_num_ctx" type="number" min="1024" max="32768" step="1024" />
        <label>{{ t('sttModel') }}</label>
        <span><input v-model="s.ollama_model" dir="ltr" list="ollama-models" /><datalist id="ollama-models"><option v-for="m in ollama.models" :key="m" :value="m" /></datalist>
          <span v-if="!ollama.available" class="error"> {{ t('ollamaDown') }}</span></span>
      </template>
      <template v-if="s.translation_provider === 'openrouter'">
        <label>{{ t('sttModel') }}</label><input v-model="s.openrouter_model" dir="ltr" />
        <label>{{ t('apiKey') }}</label><span><input v-model="keys.openrouter_api_key" type="password" autocomplete="off" dir="ltr" :placeholder="secrets.openrouter_api_key || ''" /> <small class="muted">{{ t('keyHint') }}</small></span>
      </template>
      <template v-if="s.translation_provider === 'gemini'">
        <label>{{ t('sttModel') }}</label><input v-model="s.gemini_model" dir="ltr" />
        <label>{{ t('apiKey') }}</label><span><input v-model="keys.gemini_api_key" type="password" autocomplete="off" dir="ltr" :placeholder="secrets.gemini_api_key || ''" /> <small class="muted">{{ t('keyHint') }}</small></span>
      </template>
      <label>{{ t('polish') }}</label><span><input v-model="s.polish_with_llm" type="checkbox" />
        <select v-model="s.polish_provider" :disabled="!s.polish_with_llm"><option>gemini</option><option>openrouter</option><option>ollama</option></select></span>
      <label>{{ t('batch') }}</label><input v-model.number="s.translate_batch_size" type="number" min="1" max="80" />
    </div>
    <div class="panel form">
      <h2 style="grid-column:1/-1">{{ t('summarySettings') }}</h2>
      <label>{{ t('sumProvider') }}</label>
      <select v-model="s.summary_provider"><option value="gemini">Gemini</option><option value="openrouter">OpenRouter</option><option value="ollama">Ollama</option></select>
      <label>{{ t('sumLang') }}</label>
      <select v-model="s.summary_lang"><option value="fa">{{ t('persian') }}</option><option value="en">{{ t('english') }}</option></select>
      <label>{{ t('sumLength') }}</label>
      <select v-model="s.summary_length"><option value="short">{{ t('lenShort') }}</option><option value="detailed">{{ t('lenDetailed') }}</option></select>
      <label>{{ t('sumOllamaModel') }}</label>
      <span><input v-model="s.summary_ollama_model" dir="ltr" list="sum-models" :placeholder="s.ollama_model" /><datalist id="sum-models"><option v-for="m in ollama.models" :key="m" :value="m" /></datalist><br /><small class="muted">{{ t('sumModelHint') }}</small></span>
    </div>

    <div class="panel form">
      <h2 style="grid-column:1/-1">{{ t('subSettings') }}</h2>
      <label>{{ t('subHours') }}</label><input v-model.number="s.subscription_check_hours" type="number" min="0.25" max="168" step="0.25" />
      <h2 style="grid-column:1/-1">{{ t('lanTitle') }}</h2>
      <label>{{ t('lanEnable') }}</label><input v-model="s.lan_access" type="checkbox" />
    </div>
    <div class="row"><button class="primary" :disabled="busy">{{ t('save') }}</button>
      <button type="button" :disabled="busy" @click="testTr">{{ t('testTranslation') }}</button>
      <button type="button" :disabled="busy" @click="rescan">{{ t('rescan') }}</button>
      <span class="ok">{{ msg }}</span><span v-if="tt" :class="tt.bad ? 'error' : 'ok'">{{ tt.text }}</span></div>
  </form>

  <LanCard :key="lanKey" style="margin-top:1rem" />

  <CookiesCard style="margin-top:1rem" />

  <div v-if="sys" class="panel" style="margin-top:1rem">
    <h2>{{ t('updateDownloader') }}</h2>
    <div class="row"><span dir="ltr">yt-dlp {{ sys.ytdlp_version }} · deno {{ sys.deno ? '✓' : '✗' }} <span v-if="!sys.deno" class="error">{{ t('denoMissing') }}</span> · ffmpeg {{ sys.ffmpeg ? '✓' : '✗' }}</span>
      <button :disabled="busy" @click="update">{{ t('updateDownloader') }}</button></div>
  </div>
</template>
