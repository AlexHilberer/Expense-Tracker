// Finds an installed Chromium (PLAYWRIGHT_CHROMIUM or the Playwright cache) for the e2e scripts.
import { existsSync, readdirSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

export function findChromium() {
  if (process.env.PLAYWRIGHT_CHROMIUM) return process.env.PLAYWRIGHT_CHROMIUM
  const cache = join(homedir(), '.cache', 'ms-playwright')
  for (const d of existsSync(cache) ? readdirSync(cache) : []) {
    for (const p of [join(cache, d, 'chrome-headless-shell-linux64', 'chrome-headless-shell'), join(cache, d, 'chrome-linux64', 'chrome')])
      if (existsSync(p)) return p
  }
  throw new Error('no Chromium found; set PLAYWRIGHT_CHROMIUM')
}
