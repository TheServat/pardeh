<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import type { IconName } from '../lib/icons'
import { locale, setLocale, t } from '../i18n'
import ConnectionStatus from './ConnectionStatus.vue'
import SyncStatus from './SyncStatus.vue'
import { cycleTheme, theme } from '../lib/theme'

defineProps<{ jobCount: number; jobsOpen: boolean }>()
const emit = defineEmits<{ jobs: []; palette: [] }>()

interface NavItem { to: string; icon: IconName; label: () => string; exact?: boolean }
const NAV: NavItem[] = [
  { to: '/', icon: 'library', label: () => t('library'), exact: true },
  { to: '/playlists', icon: 'playlist', label: () => t('playlists') },
  { to: '/search', icon: 'search', label: () => t('searchPage') },
  { to: '/subscriptions', icon: 'subscriptions', label: () => t('subscriptions') },
  { to: '/vocabulary', icon: 'vocabulary', label: () => t('ln_vocabulary') },
  { to: '/stats', icon: 'stats', label: () => t('st_title') },
]

const route = useRoute()
const isActive = (n: NavItem) => (n.exact ? route.path === n.to : route.path.startsWith(n.to))

// Sliding highlight under the active tab: measured from the link itself so it follows any label length or language.
const navEl = ref<HTMLElement | null>(null)
const pill = ref<{ x: number; w: number } | null>(null)
function placePill() {
  const nav = navEl.value
  const a = nav?.querySelector<HTMLElement>('a.on')
  pill.value = nav && a ? { x: a.offsetLeft, w: a.offsetWidth } : null
}
let ro: ResizeObserver | null = null
onMounted(() => {
  placePill()
  if (typeof ResizeObserver !== 'undefined' && navEl.value) { ro = new ResizeObserver(placePill); ro.observe(navEl.value) }
})
onBeforeUnmount(() => ro?.disconnect())
watch([() => route.path, locale], () => nextTick(placePill))

// The bar gains a solid surface once the page scrolls under it.
const scrolled = ref(false)
const onScroll = () => { scrolled.value = window.scrollY > 4 }
onMounted(() => { onScroll(); window.addEventListener('scroll', onScroll, { passive: true }) })
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))

const themeIcon = computed<IconName>(() => (theme.value === 'light' ? 'sun' : theme.value === 'dark' ? 'moon' : 'monitor'))
const themeName = computed(() => t(theme.value === 'light' ? 'ui_themeLight' : theme.value === 'dark' ? 'ui_themeDark' : 'ui_themeAuto'))
const toggleLang = () => setLocale(locale.value === 'fa' ? 'en' : 'fa')
</script>

<template>
  <header class="app-header" :class="{ scrolled }">
    <router-link to="/" class="brand" :aria-label="t('appName')">
      <img src="/favicon.svg" alt="" width="34" height="34" />
      <span class="word" dir="ltr">Pisheyar</span>
    </router-link>

    <nav ref="navEl" class="tabs" :aria-label="t('ui_nav')">
      <span v-if="pill" class="pill" :style="{ transform: `translateX(${pill.x}px)`, width: `${pill.w}px` }" aria-hidden="true" />
      <router-link v-for="n in NAV" :key="n.to" :to="n.to" :class="{ on: isActive(n) }" :aria-current="isActive(n) ? 'page' : undefined">
        <Icon :name="n.icon" :size="18" /><span class="lbl">{{ n.label() }}</span>
      </router-link>
    </nav>

    <div class="actions">
      <button type="button" class="find" data-testid="palette-btn" :aria-label="t('ln_palette')" @click="emit('palette')">
        <Icon name="search" :size="16" /><span class="find-lbl">{{ t('ln_palette') }}</span><kbd dir="ltr">Ctrl K</kbd>
      </button>
      <!-- Slot: top-bar status area. Sync state, update notice and similar indicators go here (one icon each, left of the jobs button). -->
      <div class="status-area" data-slot="status"><SyncStatus /><ConnectionStatus /></div>
      <button type="button" class="icon-btn jobs" :class="{ active: jobsOpen, busy: jobCount > 0 }" :data-tip="t('jobs')" :aria-label="t('jobs')"
        :aria-expanded="jobsOpen" data-testid="jobs-btn" @click="emit('jobs')">
        <Icon name="download" :size="19" />
        <span v-if="jobCount" class="count">{{ jobCount }}</span>
      </button>
      <button type="button" class="icon-btn" data-testid="theme-btn" :data-tip="`${t('ui_theme')}: ${themeName}`" :aria-label="`${t('ui_themeSwitch')} (${themeName})`" @click="cycleTheme">
        <Icon :name="themeIcon" :size="19" />
      </button>
      <button type="button" class="icon-btn lang" :data-tip="locale === 'fa' ? 'English' : 'فارسی'" :aria-label="locale === 'fa' ? 'English' : 'فارسی'" @click="toggleLang">
        <span>{{ locale === 'fa' ? 'EN' : 'فا' }}</span>
      </button>
      <router-link to="/settings" class="icon-btn" :class="{ active: route.path.startsWith('/settings') }" :data-tip="t('settings')" :aria-label="t('settings')">
        <Icon name="settings" :size="19" />
      </router-link>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  position: sticky; top: 0; z-index: 40; display: flex; align-items: center; gap: 1.2rem;
  height: var(--header-h); padding: 0 clamp(.8rem, 3vw, 2rem); border-bottom: 1px solid transparent;
  transition: border-color var(--dur-3) var(--ease), box-shadow var(--dur-3) var(--ease);
}
/* the glass lives on a pseudo-element: a backdrop-filter on the header itself would trap the fixed mobile tab bar inside it */
.app-header::before { content: ''; position: absolute; inset: 0; z-index: -1; background: var(--glass); backdrop-filter: blur(14px) saturate(1.3); -webkit-backdrop-filter: blur(14px) saturate(1.3); }
.app-header.scrolled { border-bottom-color: var(--line); box-shadow: var(--shadow-2); }

.brand { display: flex; align-items: center; gap: .55rem; flex: none; border-radius: var(--r-md); padding: .2rem .3rem; }
.brand img { border-radius: 10px; box-shadow: 0 6px 18px -8px rgba(245, 154, 78, .7); transition: transform var(--dur-3) var(--spring); }
.brand:hover img { transform: rotate(-8deg) scale(1.06); }
.word { font-weight: 800; font-size: 1.45rem; letter-spacing: -.03em; line-height: 1; color: var(--text); }

.tabs {
  position: relative; display: flex; gap: .15rem; padding: .25rem; margin-inline: auto; min-width: 0;
  background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 999px; overflow-x: auto; scrollbar-width: none;
}
.tabs::-webkit-scrollbar { display: none; }
.tabs a {
  position: relative; z-index: 1; display: flex; align-items: center; gap: .45rem; white-space: nowrap;
  padding: .38rem .95rem; border-radius: 999px; color: var(--muted); font-size: var(--fs-sm); font-weight: 500;
  transition: color var(--dur-2) var(--ease);
}
.tabs a:hover { color: var(--text); }
.tabs a.on { color: var(--indigo); font-weight: 700; }
.pill {
  position: absolute; inset-block: .25rem; left: 0; z-index: 0; border-radius: 999px;
  background: var(--surface); box-shadow: var(--shadow-1), 0 0 0 1px var(--indigo-soft);
  transition: transform .45s var(--spring), width .45s var(--spring);
}

.actions { display: flex; align-items: center; gap: .3rem; flex: none; }
.find {
  display: flex; align-items: center; gap: .5rem; height: 38px; padding: 0 .55rem 0 .8rem; border-radius: 999px;
  background: var(--surface-2); border: 1px solid var(--line-soft); color: var(--muted); font-size: var(--fs-sm);
}
.find:hover:not(:disabled) { color: var(--text); border-color: var(--indigo); }
.status-area { display: flex; align-items: center; gap: .15rem; }
.lang span { font-size: .8rem; font-weight: 700; }
.jobs.busy { color: var(--indigo); }
.jobs.busy::after { content: ''; position: absolute; inset: 3px; border-radius: 50%; border: 2px solid var(--indigo); opacity: .5; animation: oly-pulse 1.8s var(--ease) infinite; }
.count {
  position: absolute; top: -2px; inset-inline-end: -2px; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 99px;
  background: var(--cta); color: var(--on-cta); font-size: .68rem; font-weight: 800; line-height: 18px; text-align: center; box-shadow: 0 0 0 2px var(--bg);
}
@keyframes oly-pulse { 0% { transform: scale(.85); opacity: .7; } 100% { transform: scale(1.25); opacity: 0; } }

@media (max-width: 1180px) { .find-lbl { display: none; } }
@media (max-width: 980px) { .tabs .lbl { display: none; } .tabs a { padding: .42rem .7rem; } }
/* Narrow window: the sections become a tab bar at the bottom edge, within thumb reach; the header keeps brand and tools. */
@media (max-width: 720px) {
  .app-header { gap: .3rem; padding-inline: .7rem; height: 56px; }
  .word, .find kbd { display: none; }
  .brand { margin-inline-end: auto; }
  .find { width: 40px; padding: 0; justify-content: center; }
  .tabs {
    position: fixed; z-index: 45; inset: auto 0 0 0; height: var(--tabbar-h); margin: 0; padding: .3rem .4rem calc(.3rem + env(safe-area-inset-bottom));
    border-radius: 0; border: 0; border-top: 1px solid var(--line); background: var(--glass); backdrop-filter: blur(14px); justify-content: space-around; overflow: hidden;
  }
  .pill { display: none; }
  .tabs a { flex: 1; min-width: 0; flex-direction: column; justify-content: center; gap: .1rem; padding: .2rem .1rem; border-radius: var(--r-md); font-size: .66rem; line-height: 1.3; }
  .tabs .lbl { display: block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
  .tabs a.on { background: var(--indigo-soft); }
}
@media (prefers-reduced-motion: reduce) { .pill, .brand img { transition: none; } .jobs.busy::after { animation: none; } }
</style>
