import { ref } from 'vue'

/** How many modal dialogs (the word card, ...) are open. Global player shortcuts stand down while it is above zero. */
export const modalOpen = ref(0)
