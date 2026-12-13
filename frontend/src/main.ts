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
import PlaylistsView from './views/PlaylistsView.vue'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (to) => (to.hash ? { el: to.hash, behavior: 'smooth' } : undefined),
  routes: [
    { path: '/', component: LibraryView },
    { path: '/playlists', component: PlaylistsView },
    { path: '/playlists/:pid', component: PlaylistsView, props: true },
    { path: '/watch/:id', component: WatchView, props: true },
    { path: '/settings', component: SettingsView },
  ],
})
setLocale(locale.value)
installSpring()
createApp(App).use(router).mount('#app')
