import '@fontsource/vazirmatn/400.css'
import '@fontsource/vazirmatn/500.css'
import '@fontsource/vazirmatn/700.css'
import '@fontsource/vazirmatn/800.css'
import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { locale, setLocale } from './i18n'
import { applyTheme } from './lib/theme'
import { installSpring } from './lib/spring'
import './styles/tokens.css'
import './styles/base.css'
import './styles/buttons.css'
import './styles/progress.css'
import './styles/library.css'
import './styles/watch.css'
import './styles/player.css'
import './styles/overlays.css'
import './styles/app.css'
import LibraryView from './views/LibraryView.vue'
import SettingsView from './views/SettingsView.vue'
import WatchView from './views/WatchView.vue'
import VocabularyView from './views/VocabularyView.vue'
import PlaylistsView from './views/PlaylistsView.vue'
import SearchView from './views/SearchView.vue'
import StatsView from './views/StatsView.vue'
import SubscriptionsView from './views/SubscriptionsView.vue'
import { consumeLanToken } from './lib/lan'
import { registerServiceWorker } from './lib/pwa'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (to) => (to.hash ? { el: to.hash, behavior: 'smooth' } : undefined),
  routes: [
    { path: '/', component: LibraryView },
    { path: '/playlists', component: PlaylistsView },
    { path: '/playlists/:pid', component: PlaylistsView, props: true },
    { path: '/watch/:id', component: WatchView, props: true },
    { path: '/search', component: SearchView },
    { path: '/subscriptions', component: SubscriptionsView },
    { path: '/vocabulary', component: VocabularyView },
    { path: '/stats', component: StatsView },
    { path: '/settings', component: SettingsView },
  ],
})
applyTheme()
setLocale(locale.value)
installSpring()
// The splash stays until the first route has rendered (and at least a beat, so it never flashes), then fades out and is removed.
const splashAt = performance.now()
void consumeLanToken().finally(() => {
  createApp(App).use(router).mount('#app')
  void router.isReady().then(() => {
    const el = document.getElementById('splash'); if (!el) return
    window.setTimeout(() => { el.classList.add('done'); window.setTimeout(() => el.remove(), 700) }, Math.max(0, 600 - (performance.now() - splashAt)))
  })
})  // phone: exchange the QR token for a cookie first
registerServiceWorker()
