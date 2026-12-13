<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import VideoPlayer from '../components/VideoPlayer.vue'
import { t } from '../i18n'
import { parseCues, type Cue } from '../lib/cues'
import { onJobFinished } from '../stores'
import type { PlaylistDetail, Video } from '../types'

const props = defineProps<{ id: string }>()
const route = useRoute(); const router = useRouter()
const video = ref<Video | null>(null)
const fa = ref<Cue[]>([]); const en = ref<Cue[]>([])
const playlist = ref<PlaylistDetail | null>(null)
const autoplay = ref(localStorage.getItem('pardeh.autoplay') !== '0')
const err = ref('')
const cats = ref(''); const tagText = ref('')
const startAt = ref(0)
let ctl = new AbortController()

watch(autoplay, (v) => localStorage.setItem('pardeh.autoplay', v ? '1' : '0'))

async function loadSubs(v: Video): Promise<void> {
  ctl.abort(); ctl = new AbortController()           // stale subtitle responses from a previous video are dropped
  const signal = ctl.signal
  const [f, e] = await Promise.all([api.subtitleText(v.id, 'fa', signal), api.subtitleText(v.id, 'en', signal)])
  if (signal.aborted || video.value?.id !== v.id) return
  fa.value = f ? parseCues(f) : []; en.value = e ? parseCues(e) : []
}
async function load(): Promise<void> {
  try {
    const v = await api.video(Number(props.id))
    video.value = v; startAt.value = v.position
    cats.value = v.categories.join(', '); tagText.value = v.tags.join(', ')
    if (route.query.pl) playlist.value = await api.playlist(Number(route.query.pl))
    await loadSubs(v)
  } catch (e) { err.value = (e as Error).message }
}
const off = onJobFinished(() => { if (video.value) void api.video(video.value.id).then((v) => { video.value = v; return loadSubs(v) }).catch(() => undefined) })
onMounted(load)
onBeforeUnmount(() => { off(); ctl.abort() })

const index = computed(() => playlist.value?.videos.findIndex((v) => v.id === Number(props.id)) ?? -1)
const neighbour = (d: number) => { const l = playlist.value?.videos ?? []; for (let i = index.value + d; i >= 0 && i < l.length; i += d) if (l[i].playable) return l[i]; return undefined }
const prev = computed(() => neighbour(-1)); const next = computed(() => neighbour(1))
const go = (v?: Video) => { if (v) void router.push({ path: `/watch/${v.id}`, query: route.query }) }
const onEnded = () => { if (autoplay.value) go(next.value) }

let saving = false
async function savePos(sec: number): Promise<void> {
  if (saving) return; saving = true
  try { await api.savePosition(Number(props.id), sec) } catch { /* best effort */ } finally { saving = false }
}
const hasEn = computed(() => video.value?.subtitles.some((s) => s.lang === 'en'))
const run = async (fn: () => Promise<unknown>) => { err.value = ''; try { await fn() } catch (e) { err.value = (e as Error).message } }
const split = (s: string) => s.split(/[,،]/).map((x) => x.trim()).filter(Boolean)
const saveMeta = () => run(async () => { video.value = await api.patchVideo(Number(props.id), { categories: split(cats.value), tags: split(tagText.value) }) })
const remove = () => run(async () => { if (confirm(t('deleteConfirm'))) { await api.deleteVideo(Number(props.id)); await router.push('/') } })
</script>

<template>
  <p v-if="err" class="error">{{ err }}</p>
  <div v-if="video" class="watch">
    <section>
      <VideoPlayer v-if="video.playable" :src="`/api/videos/${video.id}/stream`" :poster="video.has_thumb ? `/api/videos/${video.id}/thumb` : undefined"
        :fa="fa" :en="en" :start-at="startAt" :has-prev="!!prev" :has-next="!!next" :autoplay="autoplay"
        @ended="onEnded" @next="go(next)" @prev="go(prev)" @position="savePos" />
      <p v-else class="muted">{{ t('pending') }}</p>
      <h2>{{ video.title }}</h2>
      <p class="muted" style="font-size:.85rem">{{ t('keys') }}</p>
    </section>
    <aside>
      <div class="panel">
        <div class="row">
          <button :disabled="hasEn || !video.playable" @click="run(() => api.generate(video!.id))">{{ t('generateEn') }}</button>
          <button :disabled="!video.playable" @click="run(() => api.translate(video!.id))">{{ t('translateFa') }}</button>
        </div>
        <p>
          <span v-for="s in video.subtitles" :key="s.lang" class="chip" :class="[s.lang, s.kind]">{{ s.lang.toUpperCase() }} · {{ t('kind_' + s.kind) }}</span>
          <span v-if="!video.subtitles.length" class="muted">{{ t('noSub') }}</span>
        </p>
        <div class="row">
          <a v-for="s in video.subtitles" :key="s.lang" :href="`/api/videos/${video.id}/subtitles/${s.lang}?format=srt`" download>{{ t('exportSrt') }} ({{ s.lang }})</a>
        </div>
      </div>
      <div class="panel form" style="grid-template-columns:6rem 1fr">
        <label>{{ t('categories') }}</label><input v-model="cats" />
        <label>{{ t('tags') }}</label><input v-model="tagText" />
        <span /><div class="row"><button @click="saveMeta">{{ t('save') }}</button><button class="danger" @click="remove">{{ t('delete') }}</button></div>
      </div>
      <div v-if="playlist" class="panel">
        <div class="row"><strong class="grow">{{ playlist.name }}</strong><label><input v-model="autoplay" type="checkbox" /> {{ t('autoplay') }}</label></div>
        <router-link v-for="v in playlist.videos" :key="v.id" class="pl-item" :class="{ current: v.id === video.id }"
          :to="{ path: `/watch/${v.id}`, query: route.query }">
          <img v-if="v.has_thumb" :src="`/api/videos/${v.id}/thumb`" alt="" /><span v-else />
          <span style="font-size:.85rem">{{ v.title }}</span>
        </router-link>
      </div>
    </aside>
  </div>
</template>
