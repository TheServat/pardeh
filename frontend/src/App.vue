<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from './api'
import ToastHost from './components/ToastHost.vue'
import Button from './components/Button.vue'
import CommandPalette from './components/CommandPalette.vue'
import Icon from './components/Icon.vue'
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
        <router-link to="/"><Icon name="library" :size="17" />{{ t('library') }}</router-link>
        <router-link to="/playlists"><Icon name="playlist" :size="17" />{{ t('playlists') }}</router-link>
        <router-link to="/search"><Icon name="search" :size="17" />{{ t('searchPage') }}</router-link>
        <router-link to="/subscriptions"><Icon name="subscriptions" :size="17" />{{ t('subscriptions') }}</router-link>
        <router-link to="/vocabulary"><Icon name="vocabulary" :size="17" />{{ t('ln_vocabulary') }}</router-link>
        <router-link to="/stats"><Icon name="stats" :size="17" />{{ t('st_title') }}</router-link>
        <router-link to="/settings"><Icon name="settings" :size="17" />{{ t('settings') }}</router-link>
      </nav>
      <Button variant="ghost" size="sm" icon="command" :title="t('ln_palette')" data-testid="palette-btn" @click="showPalette = true">Ctrl K</Button>
      <Button size="sm" icon="download" @click="showJobs = !showJobs">{{ t('jobs') }}<span v-if="count" class="badge">{{ count }}</span></Button>
      <Button variant="ghost" size="sm" icon="globe" @click="toggleLang">{{ locale === 'fa' ? 'EN' : 'فا' }}</Button>
    </header>
    <main><router-view :key="$route.fullPath" /></main>
    <JobsPanel v-model:open="showJobs" />
    <CommandPalette v-model:open="showPalette" @jobs="showJobs = true" />
    <MiniPlayer />
    <ToastHost />
  </div>
</template>
