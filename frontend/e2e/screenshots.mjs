// README screenshots from a running app filled with demo data (python -m app.cli demo); never point it at real receipts.
//   node e2e/screenshots.mjs [baseUrl] [outDir]
import { chromium } from 'playwright-core'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { findChromium } from './browser.mjs'

const base = process.argv[2] ?? 'http://127.0.0.1:8000'
const out = process.argv[3] ?? '../docs/screenshots'
mkdirSync(out, { recursive: true })

const browser = await chromium.launch({ executablePath: findChromium(), args: ['--lang=de-DE'], env: { ...process.env, LANG: 'de_DE.UTF-8', LANGUAGE: 'de' } })
async function shot(path, name, { mobile = false, prepare } = {}) {
  const page = await browser.newPage({ locale: 'de-DE', timezoneId: 'Europe/Berlin',
    ...(mobile ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 } : { viewport: { width: 1440, height: 960 } }) })
  await page.goto(base + path, { waitUntil: 'networkidle' })
  if (prepare) await prepare(page)
  await page.waitForTimeout(900)
  await page.screenshot({ path: join(out, `${name}.png`) })
  console.log('saved', name)
  await page.close()
}

const receipts = await (await fetch(`${base}/api/receipts?limit=1000`)).json()
const receipt = receipts.find(r => r.items >= 8) ?? receipts[0]

await shot('/', 'start')
await shot('/analyse?p=month', 'analyse-month')
await shot('/analyse?view=range&g=week', 'analyse-range')
await shot('/analyse?view=insights', 'insights', {
  prepare: async p => {
    await p.getByRole('button', { name: 'Produkte wählen' }).click()
    await p.getByRole('button', { name: /Molkerei/ }).click()
    await p.getByRole('button', { name: /^Alle in Molkerei/ }).click()
    await p.locator('section', { hasText: 'Preisentwicklung' }).locator('canvas').waitFor()
  },
})
await shot('/products', 'products', {
  prepare: async p => { await p.getByRole('button', { name: /Molkereiprodukte/ }).first().click() },
})
await shot('/products', 'markets', {
  prepare: async p => {
    await p.getByRole('button', { name: 'Märkte' }).click()
    await p.getByRole('button', { name: /^REWE \d+ Belege/ }).click()
  },
})
await shot(`/receipts/${receipt.id}`, 'receipt')
await shot('/products', 'assistant', {
  prepare: async p => {                                         // answer is mocked: no LLM call, nothing written
    await p.route('**/api/assistant', r => r.fulfill({ json: {
      reply: 'Skyr passt am besten unter Joghurt & Quark. Ich schlage vor, das Produkt dorthin zu verschieben.',
      proposals: [{ type: 'edit_product', product_id: 1, category_id: 'food.dairy.yogurt', label: 'Produkt „Skyr“ → Molkereiprodukte & Eier › Joghurt & Quark' }],
      usage: { rounds: 3, tools: [], steps: ['Suche „Skyr“', 'Gliederung: Molkereiprodukte & Eier', 'Produkte: Molkereiprodukte & Eier › Joghurt & Quark'] },
    } }))
    await p.getByRole('button', { name: 'Assistent öffnen' }).click()
    const chat = p.getByRole('dialog', { name: 'Assistent' })
    await chat.getByLabel('Nachricht an den Assistenten').fill('Wo gehört Skyr hin?')
    await chat.getByRole('button', { name: 'Senden' }).click()
    await chat.getByRole('button', { name: 'Übernehmen' }).waitFor()
  },
})
await shot('/', 'start-phone', { mobile: true })
await shot('/analyse', 'analyse-phone', { mobile: true })
await shot(`/receipts/${receipt.id}`, 'receipt-phone', {
  mobile: true,
  prepare: async p => {
    await p.locator('li button[data-line]').first().click()
    await p.getByRole('dialog', { name: 'Zeile bearbeiten' }).waitFor()
  },
})
await browser.close()
