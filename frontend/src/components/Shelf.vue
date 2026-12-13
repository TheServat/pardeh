<script setup lang="ts">
defineProps<{ title: string; to?: string }>()
</script>

<template>
  <section class="shelf">
    <header><h2><router-link v-if="to" :to="to">{{ title }}</router-link><template v-else>{{ title }}</template></h2></header>
    <div class="rail"><slot /></div>
  </section>
</template>
