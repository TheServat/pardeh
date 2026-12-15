<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from './api'
import ToastHost from './components/ToastHost.vue'
import AppHeader from './components/AppHeader.vue'
import ConnectionBanner from './components/ConnectionBanner.vue'
import CommandPalette from './components/CommandPalette.vue'
import JobsPanel from './components/JobsPanel.vue'
import MiniPlayer from './components/MiniPlayer.vue'
import LanFirewallBanner from './components/LanFirewallBanner.vue'
import UpdateBanner from './components/UpdateBanner.vue'
import { closeMini } from './miniplayer'
import { setLocale, t } from './i18n'
import { startConnection } from './lib/connection'
import { activeJobs, connectJobs, jobs } from './stores'
import { bgOn } from './lib/motion'
import { appUpdater } from './lib/appUpdater'
import { applySettings } from './lib/prefs'
import { speech } from './lib/speech'
import { installSpeakShortcut } from './lib/speakTarget'

const focusMain = (): void => document.getElementById('main')?.focus()
const showJobs = ref(false)
const showPalette = ref(false)
const route = useRoute()
watch(() => route.path, (p) => { if (p.startsWith('/watch/')) closeMini() })  // the full player takes over from the corner one
// Home gets the soft aurora; reading surfaces never do. A page transition only plays when the path changes (typing in a filter must not flash).
const aurora = computed(() => bgOn.value && route.path === '/')
const pageT = ref('page')
watch(() => route.fullPath, (to, from) => { pageT.value = to.split(/[?#]/)[0] === from.split(/[?#]/)[0] ? '' : 'page' }, { flush: 'sync' })
// Settings keeps its instance when only the hash changes (a link to #set-account must not drop unsaved edits); other pages remount as before.
const viewKey = computed(() => (route.path === '/settings' ? route.path : route.fullPath))
const count = computed(() => { void jobs.size; return activeJobs().length })
let stopConn = (): void => undefined
let stopShortcut = (): void => undefined
onBeforeUnmount(() => { stopConn(); stopShortcut(); appUpdater.stop() })
onMounted(async () => {
  connectJobs()
  stopConn = startConnection()
  stopShortcut = installSpeakShortcut((text) => { void speech.speak(text) })
  appUpdater.start()  // desktop app only: a quiet, delayed first check, then every few hours
  try { // the server-side setting is the source of truth once it exists
    const s = await api.publicSettings()
    if (!localStorage.getItem('pardeh.locale')) setLocale(s.settings.ui_language)
    applySettings(s.settings)
  } catch { /* backend not reachable yet */ }
})
</script>

<template>
  <div class="shell">
    <a class="skip-link" href="#main" @click.prevent="focusMain">{{ t('ui_skip') }}</a>
    <AppHeader :job-count="count" :jobs-open="showJobs" @jobs="showJobs = !showJobs" @palette="showPalette = true" />
    <div v-if="aurora" class="aurora" aria-hidden="true"><i class="a1" /><i class="a2" /><i class="a3" /></div>
    <main id="main" tabindex="-1">
      <ConnectionBanner /><UpdateBanner /><LanFirewallBanner />
      <router-view v-slot="{ Component }"><Transition :name="pageT" mode="out-in"><component :is="Component" :key="viewKey" /></Transition></router-view>
    </main>
    <JobsPanel v-model:open="showJobs" />
    <CommandPalette v-model:open="showPalette" @jobs="showJobs = true" />
    <MiniPlayer />
    <ToastHost />
  </div>
</template>
