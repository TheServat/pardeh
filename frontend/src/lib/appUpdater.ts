/** The page-wide updater, wired to the shell, the saved settings and the running jobs. */
import { activeJobs } from '../stores'
import { inDesktopShell } from './desktop'
import { prefs } from './prefs'
import { createUpdater, shellBackend, type Blocker } from './updater'

const playing = (): boolean => [...document.querySelectorAll('video')].some((v) => !v.paused && !v.ended)

export function currentBlockers(): Blocker[] {
  const out: Blocker[] = []
  if (activeJobs().length) out.push('jobs')
  if (playing()) out.push('playback')
  return out
}

export const appUpdater = createUpdater(inDesktopShell() ? shellBackend : null, { autoDownload: () => prefs.autoUpdate, blockers: currentBlockers })
