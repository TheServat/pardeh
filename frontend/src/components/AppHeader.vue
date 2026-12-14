<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import type { IconName } from '../lib/icons'
import { locale, setLocale, t } from '../i18n'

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

const toggleLang = () => setLocale(locale.value === 'fa' ? 'en' : 'fa')
</script>

<template>
  <header class="app-header" :class="{ scrolled }">
    <router-link to="/" class="brand" :aria-label="t('appName')">
      <img src="/favicon.svg" alt="" width="34" height="34" />
      <span class="word" dir="ltr">Oly</span>
    </router-link>

    <nav ref="navEl" class="tabs" :aria-label="t('appName')">
      <span v-if="pill" class="pill" :style="{ transform: `translateX(${pill.x}px)`, width: `${pill.w}px` }" aria-hidden="true" />
      <router-link v-for="n in NAV" :key="n.to" :to="n.to" :class="{ on: isActive(n) }" :aria-current="isActive(n) ? 'page' : undefined" :title="n.label()">
        <Icon :name="n.icon" :size="18" /><span class="lbl">{{ n.label() }}</span>
      </router-link>
    </nav>

    <div class="actions">
      <button type="button" class="find" data-testid="palette-btn" :title="t('ln_palette')" @click="emit('palette')">
        <Icon name="search" :size="16" /><span class="find-lbl">{{ t('ln_palette') }}</span><kbd dir="ltr">Ctrl K</kbd>
      </button>
      <button type="button" class="icon-btn jobs" :class="{ active: jobsOpen, busy: jobCount > 0 }" :title="t('jobs')" :aria-label="t('jobs')"
        :aria-expanded="jobsOpen" data-testid="jobs-btn" @click="emit('jobs')">
        <Icon name="download" :size="19" />
        <span v-if="jobCount" class="count">{{ jobCount }}</span>
      </button>
      <button type="button" class="icon-btn lang" :title="locale === 'fa' ? 'English' : 'فارسی'" @click="toggleLang">
        <span>{{ locale === 'fa' ? 'EN' : 'فا' }}</span>
      </button>
      <router-link to="/settings" class="icon-btn" :class="{ active: route.path.startsWith('/settings') }" :title="t('settings')" :aria-label="t('settings')">
        <Icon name="settings" :size="19" />
      </router-link>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  position: sticky; top: 0; z-index: 40; display: flex; align-items: center; gap: 1.2rem;
  height: 64px; padding: 0 1.6rem; border-bottom: 1px solid transparent;
  background: linear-gradient(180deg, rgba(11, 10, 15, .92), rgba(11, 10, 15, .55));
  backdrop-filter: blur(14px) saturate(1.3); -webkit-backdrop-filter: blur(14px) saturate(1.3);
  transition: background .25s var(--ease), border-color .25s var(--ease), box-shadow .25s var(--ease);
}
.app-header.scrolled { background: rgba(14, 12, 19, .86); border-bottom-color: var(--line); box-shadow: 0 10px 30px -18px #000; }

.brand { display: flex; align-items: center; gap: .55rem; flex: none; border-radius: 12px; padding: .2rem .3rem; }
.brand img { border-radius: 10px; box-shadow: 0 6px 18px -6px rgba(245, 154, 78, .55); transition: transform .35s var(--spring); }
.brand:hover img { transform: rotate(-8deg) scale(1.06); }
.word {
  font-weight: 800; font-size: 1.45rem; letter-spacing: -.03em; line-height: 1;
  background: linear-gradient(160deg, #ffd08a, #f59a4e 55%, #e0503f); -webkit-background-clip: text; background-clip: text; color: transparent;
}

.tabs {
  position: relative; display: flex; gap: .15rem; padding: .3rem; margin-inline: auto; min-width: 0;
  background: rgba(255, 255, 255, .035); border: 1px solid rgba(255, 255, 255, .06); border-radius: 999px;
  overflow-x: auto; scrollbar-width: none;
}
.tabs::-webkit-scrollbar { display: none; }
.tabs a {
  position: relative; z-index: 1; display: flex; align-items: center; gap: .45rem; white-space: nowrap;
  padding: .38rem .95rem; border-radius: 999px; color: var(--mute); font-size: .92rem; font-weight: 500;
  transition: color .2s var(--ease);
}
.tabs a:hover { color: var(--bone); }
.tabs a.on { color: #1b1206; font-weight: 700; }
.pill {
  position: absolute; inset-block: .3rem; left: 0; z-index: 0; border-radius: 999px;
  background: linear-gradient(160deg, #ffc46e, #f59a4e); box-shadow: 0 6px 20px -8px rgba(245, 154, 78, .8);
  transition: transform .45s var(--spring), width .45s var(--spring);
}

.actions { display: flex; align-items: center; gap: .4rem; flex: none; }
.find {
  display: flex; align-items: center; gap: .5rem; height: 38px; padding: 0 .55rem 0 .8rem; border-radius: 999px;
  background: rgba(255, 255, 255, .04); border: 1px solid rgba(255, 255, 255, .07); color: var(--mute); font-size: .88rem;
}
.find:hover:not(:disabled) { color: var(--bone); border-color: rgba(245, 154, 78, .5); }
.find kbd { background: rgba(255, 255, 255, .06); border-color: rgba(255, 255, 255, .08); font-size: .72rem; }
.icon-btn {
  position: relative; display: grid; place-items: center; width: 38px; height: 38px; padding: 0; border-radius: 50%;
  background: transparent; border: 1px solid transparent; color: var(--mute); transition: color .15s, background .15s, border-color .15s;
}
.icon-btn:hover { color: var(--bone); background: rgba(255, 255, 255, .06); border-color: transparent; }
.icon-btn.active { color: var(--amber); background: rgba(245, 154, 78, .12); }
.lang span { font-size: .8rem; font-weight: 700; }
.jobs.busy { color: var(--amber); }
.jobs.busy::after { /* a soft pulse while something downloads or translates */
  content: ''; position: absolute; inset: 3px; border-radius: 50%; border: 2px solid rgba(245, 154, 78, .45);
  animation: oly-pulse 1.8s var(--ease) infinite;
}
.count {
  position: absolute; top: -2px; inset-inline-end: -2px; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 99px;
  background: var(--amber); color: #1b1206; font-size: .68rem; font-weight: 800; line-height: 18px; text-align: center;
  box-shadow: 0 0 0 2px var(--ink);
}
@keyframes oly-pulse { 0% { transform: scale(.85); opacity: 1; } 100% { transform: scale(1.25); opacity: 0; } }

@media (max-width: 1180px) { .find-lbl { display: none; } }
@media (max-width: 980px) { .tabs .lbl { display: none; } .tabs a { padding: .42rem .7rem; } }
@media (max-width: 720px) {
  .app-header { gap: .5rem; padding: 0 .7rem; height: 58px; }
  .word, .find kbd { display: none; }
  .find { width: 38px; padding: 0; justify-content: center; }
  .tabs { margin-inline: 0; flex: 1; }
}
@media (prefers-reduced-motion: reduce) { .pill, .brand img { transition: none; } .jobs.busy::after { animation: none; } }
</style>
