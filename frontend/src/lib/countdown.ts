import { onBeforeUnmount, ref } from 'vue'

/**
 * A one-second countdown. `start` is safe to call twice (it restarts), `cancel` and unmounting stop the
 * timer, and `onDone` runs at most once per start, so a leaving page never triggers a late navigation.
 */
export function useCountdown(seconds: number, onDone: () => void) {
  const left = ref<number | null>(null)
  let timer = 0
  const clear = (): void => { clearInterval(timer); timer = 0 }
  const cancel = (): void => { clear(); left.value = null }
  const start = (): void => {
    clear(); left.value = seconds
    timer = window.setInterval(() => {
      if (left.value === null) return clear()
      left.value -= 1
      if (left.value <= 0) { cancel(); onDone() }
    }, 1000)
  }
  onBeforeUnmount(clear)
  return { left, start, cancel }
}
