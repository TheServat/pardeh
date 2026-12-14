<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from './api'
import ToastHost from './components/ToastHost.vue'
import AppHeader from './components/AppHeader.vue'
import CommandPalette from './components/CommandPalette.vue'
import JobsPanel from './components/JobsPanel.vue'
import MiniPlayer from './components/MiniPlayer.vue'
import { closeMini } from './miniplayer'
import { setLocale } from './i18n'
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
</script>

<template>
  <div class="shell">
    <AppHeader :job-count="count" :jobs-open="showJobs" @jobs="showJobs = !showJobs" @palette="showPalette = true" />
    <main><router-view :key="$route.fullPath" /></main>
    <JobsPanel v-model:open="showJobs" />
    <CommandPalette v-model:open="showPalette" @jobs="showJobs = true" />
    <MiniPlayer />
    <ToastHost />
  </div>
</template>
