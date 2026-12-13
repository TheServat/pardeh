<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from './api'
import ToastHost from './components/ToastHost.vue'
import JobsPanel from './components/JobsPanel.vue'
import { locale, setLocale, t } from './i18n'
import { activeJobs, connectJobs, jobs } from './stores'

const showJobs = ref(false)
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
        <router-link to="/settings">{{ t('settings') }}</router-link>
      </nav>
      <button @click="showJobs = !showJobs">{{ t('jobs') }}<span v-if="count" class="badge">{{ count }}</span></button>
      <button @click="toggleLang">{{ locale === 'fa' ? 'EN' : 'فا' }}</button>
    </header>
    <main><router-view :key="$route.fullPath" /></main>
    <JobsPanel v-model:open="showJobs" />
    <ToastHost />
  </div>
</template>
