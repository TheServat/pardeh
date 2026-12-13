<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from './api'
import ToastHost from './components/ToastHost.vue'
import CommandPalette from './components/CommandPalette.vue'
import JobsPanel from './components/JobsPanel.vue'
import MiniPlayer from './components/MiniPlayer.vue'
import { closeMini } from './miniplayer'
import { locale, setLocale, t } from './i18n'
import { activeJobs, connectJobs, jobs } from './stores'

const showJobs = ref(false)
const showPalette = ref(false)
const route = useRoute()
watch(() => route.path, (p) => { if (p.startsWith('/watch/')) closeMini() })  // the full player takes over from the corner one
const count = computed(() => { void jobs.size; return activeJobs().length })
onMounted(async () => {
  connectJobs()
  try { // the server-side setting is the source of truth once it exists
    const s = await api.settings()
    if (!localStorage.getItem('pardeh.locale')) setLocale(s.settings.ui_language)
  } catch { /* backend not reachable yet */ }
})
const toggleLang = () => setLocale(locale.value === 'fa' ? 'en' : 'fa')
</script>

<template>
  <div class="shell">
    <header class="topbar">
      <span class="brand">{{ t('appName') }}</span>
      <nav>
        <router-link to="/">{{ t('library') }}</router-link>
        <router-link to="/playlists">{{ t('playlists') }}</router-link>
        <router-link to="/search">{{ t('searchPage') }}</router-link>
        <router-link to="/subscriptions">{{ t('subscriptions') }}</router-link>
        <router-link to="/vocabulary">{{ t('ln_vocabulary') }}</router-link>
        <router-link to="/settings">{{ t('settings') }}</router-link>
      </nav>
      <button class="ghost" :title="t('ln_palette')" data-testid="palette-btn" @click="showPalette = true">Ctrl K</button>
      <button @click="showJobs = !showJobs">{{ t('jobs') }}<span v-if="count" class="badge">{{ count }}</span></button>
      <button @click="toggleLang">{{ locale === 'fa' ? 'EN' : 'فا' }}</button>
    </header>
    <main><router-view :key="$route.fullPath" /></main>
    <JobsPanel v-model:open="showJobs" />
    <CommandPalette v-model:open="showPalette" @jobs="showJobs = true" />
    <MiniPlayer />
    <ToastHost />
  </div>
</template>
