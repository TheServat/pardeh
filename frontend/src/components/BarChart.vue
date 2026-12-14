<script setup lang="ts">
import { computed } from 'vue'
import { locale } from '../i18n'
import { barGeometry } from '../lib/chart'

/** Accessible bar chart: the SVG is a described image, the same numbers are in a visually hidden table. */
const props = defineProps<{ title: string; labels: string[]; values: number[]; valueLabel: string; dayLabel: string; format: (v: number) => string }>()
const W = 600; const H = 160
const rtl = computed(() => locale.value === 'fa')
const geo = computed(() => barGeometry(props.values, W, H, rtl.value))
const id = `chart-${Math.random().toString(36).slice(2, 8)}`
</script>

<template>
  <figure class="chart" data-testid="bar-chart">
    <svg :viewBox="`0 0 ${W} ${H + 4}`" role="img" :aria-labelledby="id + '-t'" preserveAspectRatio="none">
      <title :id="id + '-t'">{{ title }}</title>
      <line x1="0" :x2="W" :y1="H + 1" :y2="H + 1" class="axis" />
      <rect v-for="b in geo.bars" :key="b.index" :x="b.x" :y="b.y" :width="b.w" :height="Math.max(b.h, b.value > 0 ? 1 : 0)" rx="2" class="bar" aria-hidden="true">
        <title>{{ labels[b.index] }}: {{ format(b.value) }}</title>
      </rect>
    </svg>
    <figcaption class="small muted"><span>{{ labels[0] }}</span><span>{{ labels[labels.length - 1] }}</span></figcaption>
    <table class="sr-only">
      <caption>{{ title }}</caption>
      <thead><tr><th scope="col">{{ dayLabel }}</th><th scope="col">{{ valueLabel }}</th></tr></thead>
      <tbody><tr v-for="(l, i) in labels" :key="l"><th scope="row">{{ l }}</th><td>{{ format(values[i]) }}</td></tr></tbody>
    </table>
  </figure>
</template>
