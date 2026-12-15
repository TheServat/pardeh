import { ref, watch } from 'vue'

/**
 * Decorative motion switches. The animated backgrounds (word field, aurora) only ever decorate non-reading surfaces; this is the
 * one setting that turns them off, stored per device. The OS "reduce motion" preference is honoured separately and always wins.
 */
const KEY = 'oly.bg'
const read = (): boolean => { try { return localStorage.getItem(KEY) !== '0' } catch { return true } }
export const bgOn = ref(read())
watch(bgOn, (v) => { try { localStorage.setItem(KEY, v ? '1' : '0') } catch { /* private mode: keep it for this session */ } })

export const prefersReducedMotion = (): boolean => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

/** Word pairs for the background motif: English word and its Persian meaning, all from everyday spoken English. */
export const BG_PAIRS: readonly (readonly [string, string])[] = [
  ['listen', 'گوش کن'], ['story', 'داستان'], ['habit', 'عادت'], ['slowly', 'آرام'], ['remember', 'یادآوری'], ['voice', 'صدا'],
  ['meaning', 'معنی'], ['again', 'دوباره'], ['keep going', 'ادامه بده'], ['morning', 'صبح'], ['quietly', 'بی‌صدا'], ['practice', 'تمرین'],
  ['ocean', 'اقیانوس'], ['light', 'نور'], ['begin', 'شروع'], ['sentence', 'جمله'], ['understand', 'فهمیدن'], ['word', 'واژه'],
  ['tonight', 'امشب'], ['simple', 'ساده'], ['curious', 'کنجکاو'], ['learn', 'یاد بگیر'], ['dream', 'رؤیا'], ['read', 'بخوان'],
]
