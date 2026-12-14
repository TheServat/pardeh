import '@fontsource/vazirmatn/400.css'
import '@fontsource/vazirmatn/700.css'
import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { locale, setLocale } from './i18n'
import { installSpring } from './lib/spring'
import './style.css'
import LibraryView from './views/LibraryView.vue'
import SettingsView from './views/SettingsView.vue'
import WatchView from './views/WatchView.vue'
import VocabularyView from './views/VocabularyView.vue'
import './learning.css'
import './buttons.css'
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
setLocale(locale.value)
installSpring()
void consumeLanToken().finally(() => { createApp(App).use(router).mount('#app') })  // phone: exchange the QR token for a cookie first
registerServiceWorker()
