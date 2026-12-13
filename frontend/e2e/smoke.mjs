// Browser smoke test against a running app (default http://127.0.0.1:8000, built frontend served by FastAPI).
//   node e2e/smoke.mjs [baseUrl] [screenshotDir]
// Uses any installed Chromium (PLAYWRIGHT_CHROMIUM or the Playwright cache).
import { chromium } from 'playwright-core'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { findChromium } from './browser.mjs'

const base = process.argv[2] ?? 'http://127.0.0.1:8000'
const out = process.argv[3] ?? 'e2e/screenshots'
mkdirSync(out, { recursive: true })

const browser = await chromium.launch({ executablePath: findChromium() })
const failures = []
async function visit(path, name, { mobile = false, tablet, check } = {}) {
  const viewport = tablet ?? (mobile ? { width: 390, height: 844 } : { width: 1440, height: 1000 })
  const page = await browser.newPage({ viewport, deviceScaleFactor: mobile || tablet ? 2 : 1 })
  mobile ||= !!tablet
  const errors = []
  page.on('pageerror', e => errors.push(String(e)))
  page.on('console', m => m.type() === 'error' && errors.push(m.text()))
  page.on('request', r => { if (!r.url().startsWith(base) && !r.url().startsWith('data:') && !r.url().startsWith('blob:')) errors.push('external request: ' + r.url()) })
  await page.goto(base + path, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
  try { if (check) await check(page) } catch (e) { errors.push('check: ' + e.message) }
  if (mobile) {                                                 // phones: no cut-off text, no sideways scrolling
    const cut = await page.evaluate(() => [...document.querySelectorAll('.truncate, [class*="line-clamp"]')]
      .filter(el => el.offsetParent && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1))
      .map(el => el.textContent.trim().slice(0, 40)))
    if (cut.length) errors.push('cut-off text: ' + cut.slice(0, 5).join(' | '))
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) errors.push('page scrolls sideways')
    if (tablet && await page.getByText('Haushaltsbuch').isVisible()) errors.push('tablet shows the desktop sidebar')
  }
  await page.screenshot({ path: join(out, `${name}.png`), fullPage: !mobile })
  console.log(`${errors.length ? 'FAIL' : 'ok  '} ${name.padEnd(22)} ${path}${errors.length ? '\n     ' + errors.join('\n     ') : ''}`)
  if (errors.length) failures.push(name)
  await page.close()
}

const receipts = await (await fetch(`${base}/api/receipts?limit=1000`)).json()
const today = new Date().toISOString().slice(0, 10)
const withPhoto = receipts.find(r => r.source === 'photo' && r.status === 'done' && r.items >= 10) ?? receipts[0]
const review = receipts.find(r => r.status === 'needs_review')
const products = await (await fetch(`${base}/api/products`)).json()

await visit('/', 'start', {
  check: async p => {
    await p.getByText('Beleg fotografieren').waitFor()
    await p.getByRole('heading', { name: /^KW \d+$/ }).waitFor()
    await p.locator('canvas').first().waitFor()
  },
})
await visit('/', 'start-mobile', { mobile: true, check: async p => { await p.getByText('Beleg fotografieren').waitFor() } })
await visit('/analyse', 'analyse-week', {
  check: async p => {
    await p.getByText(/^KW \d+$/).waitFor()
    await p.locator('canvas').first().waitFor()
    await p.getByRole('button', { name: 'Monat', exact: true }).click()
    await p.getByRole('button', { name: 'Woche', exact: true }).waitFor()
    if (!p.url().includes('p=month')) throw new Error('period switch not in URL')
  },
})
await visit('/analyse?p=month', 'analyse-month', {
  check: async p => {
    const card = p.locator('.card', { hasText: 'Kategorien' })
    const products = p.getByRole('heading', { name: 'Produkte', exact: true })
    for (let depth = 0; depth < 4 && !(await products.isVisible()); depth++) {   // drill down to a leaf
      await card.locator('li button:enabled').first().click()
      await p.waitForTimeout(400)
    }
    await products.waitFor({ timeout: 5000 })
  },
})
await visit('/analyse?p=month', 'drill-category', {
  mobile: true,
  check: async p => {                                        // category -> its receipts with the category's share
    const card = p.locator('.card', { hasText: 'Kategorien' })
    await card.locator('li button:enabled').first().click()
    await card.getByRole('link', { name: 'Belege', exact: true }).click()
    await p.waitForURL(/\/receipts\?.*cat=/)
    await p.getByLabel('Filter entfernen').waitFor()
    await p.getByText(/^davon /).first().waitFor()
  },
})
await visit('/', 'drill-market', {
  mobile: true,
  check: async p => {                                        // market bar -> that market's receipts this week
    await p.locator('section', { hasText: 'Märkte' }).locator('li button:enabled').first().click()
    await p.waitForURL(/\/receipts\?.*market=/)
    await p.getByLabel('Filter entfernen').waitFor()
    if (!(await p.locator('a[href^="/receipts/"]').count())) throw new Error('no receipts for the market')
  },
})
await visit('/analyse?p=month', 'analyse-export', {
  check: async p => {
    await p.locator('summary', { hasText: 'CSV' }).first().click()
    const [download] = await Promise.all([p.waitForEvent('download'), p.locator('a[href^="/api/export/items"]').click()])
    const stream = await download.createReadStream()
    let text = ''
    for await (const chunk of stream) text += chunk
    if (!text.startsWith('\uFEFFDatum;Markt;Artikel') || text.split('\r\n').length < 3) throw new Error('export csv looks wrong')
  },
})
await visit('/analyse?view=insights', 'analyse-insights', {
  check: async p => {
    await p.getByRole('heading', { name: 'Wochentage' }).waitFor()
    await p.getByRole('heading', { name: 'Günstigster Markt', exact: true }).waitFor()
  },
})
await visit('/analyse?view=insights&from=2026-01-01', 'insights-price-mobile', {
  mobile: true,
  check: async p => {
    await p.getByRole('button', { name: 'Produkte wählen' }).click()
    await p.getByRole('button', { name: /Molkerei/ }).click()
    await p.getByRole('button', { name: /^Alle in Molkerei/ }).click()
    await p.locator('section', { hasText: 'Preisentwicklung' }).locator('canvas').waitFor()
    await p.getByText('Günstigster Markt für die Auswahl').waitFor()
  },
})
await visit(`/analyse?p=week&sel=${today}`, 'analyse-day')
await visit('/analyse?p=year', 'analyse-year')
await visit('/analyse?view=range', 'analyse-range', {
  check: async p => {
    await p.locator('canvas').first().waitFor()
    if ((await p.locator('tbody tr').count()) < 2) throw new Error('pivot table empty')
  },
})
await visit('/analyse?view=range&from=2026-01-01', 'range-categories-mobile', {
  mobile: true,
  check: async p => {
    await p.getByRole('button', { name: 'Alle Kategorien' }).click()
    await p.getByRole('button', { name: 'Keine' }).click()
    await p.getByText('Keine Kategorie gewählt.').waitFor()
    await p.getByRole('group', { name: 'Kategorien wählen' }).getByLabel(/Molkerei/).check()
    await p.waitForFunction(() => document.querySelectorAll('tbody tr').length === 1)
    const row = await p.locator('tbody tr').first().innerText()
    if (!row.includes('Molkerei')) throw new Error(`range table should only show the chosen category, got ${row}`)
  },
})
await visit('/analyse?view=range&by=store&g=month&from=2026-06-01', 'analyse-stores', {
  check: async p => { await p.getByText('Ausgaben nach Markt').waitFor(); await p.waitForFunction(() => document.querySelectorAll('tbody tr').length > 2) },
})
await visit('/capture', 'uploads-mobile', { mobile: true })
await visit('/receipts', 'receipts', {
  check: async p => {
    if ((await p.locator('a[href^="/receipts/"]').count()) < 2) throw new Error('no rows')
    await p.getByRole('button', { name: 'Prüfen', exact: true }).click()
    await p.waitForTimeout(500)
    await p.getByPlaceholder('Artikel suchen').fill('zzzz-nothing')
    await p.getByText(/Keine Belege/).waitFor()
  },
})
await visit('/receipts', 'receipts-mobile', { mobile: true })
for (const [path, name] of [['/review', 'review-mobile'], ['/analyse', 'analyse-mobile'], ['/analyse?view=insights', 'insights-mobile'],
                            ['/analyse?view=range', 'range-mobile'], ['/products', 'products-mobile']]) await visit(path, name, { mobile: true })
await visit('/review', 'review', {
  check: async p => {
    if (review) await p.getByRole('link', { name: /^Starten/ }).waitFor()
    if (await p.getByText('Unsichere Produktzuordnungen').count()) throw new Error('second review list still shown')
  },
})
for (const [label, tablet] of [['portrait', { width: 820, height: 1180 }], ['landscape', { width: 1180, height: 820 }]]) {
  await visit('/', `tablet-${label}-start`, { tablet })
  await visit('/analyse?p=month', `tablet-${label}-analyse`, { tablet })
  if (withPhoto) await visit(`/receipts/${withPhoto.id}`, `tablet-${label}-receipt`, { tablet })
}
if (withPhoto) {
  await visit(`/receipts/${withPhoto.id}`, 'receipt-detail', {
    check: async p => {
      await p.locator('img').first().waitFor()
      if ((await p.getByText(/€\/(kg|l)/).count()) < 1) throw new Error('no price per kg/l shown')
      await p.locator('tbody tr').nth(1).click()           // select an item -> its OCR boxes must light up
      await p.waitForTimeout(300)
      const n = await p.locator('polygon[data-hl="1"]').count()
      if (n < 1) throw new Error('clicking an item highlighted no OCR box')
    },
  })
  await visit(`/receipts/${withPhoto.id}/debug`, 'debug', {
    check: async p => {
      await p.locator('polygon').first().waitFor()
      await p.locator('.font-mono > div').nth(5).click()
      if ((await p.locator('polygon[data-hl="1"]').count()) < 1) throw new Error('row click highlighted nothing')
    },
  })
}
const reviewPhoto = receipts.find(r => r.status === 'needs_review' && r.source === 'photo') ?? review
if (reviewPhoto) await visit(`/receipts/${reviewPhoto.id}?review=true`, 'receipt-review', {
  check: async p => {
    await p.locator('polygon').first().waitFor()
    await p.getByText(/^\d+ \/ \d+$/).waitFor()                 // review progress
    for (const word of ['MwSt', 'Uhrzeit']) if (await p.getByText(word).count()) throw new Error(`${word} still shown`)
    const lines = () => p.locator('tr[data-line]').count()
    const before = await lines()
    const amount = p.getByLabel('Betrag').first()
    await amount.fill('99,99')                                  // edit -> footer difference + live re-check
    await p.getByText(/^Δ/).waitFor({ timeout: 3000 })
    await p.waitForTimeout(900)
    if ((await p.locator('polygon[data-mark="error"]').count()) < 1) throw new Error('edited line not marked as problem on the photo')
    if ((await p.getByText('Betrag nicht im Bon').count()) < 1) throw new Error('no problem text on the edited line')
    await p.locator('polygon[data-mark="error"]').first().click()
    if ((await p.locator('polygon[data-hl="1"]').count()) < 1) throw new Error('photo click selected nothing')
    const adopt = p.getByRole('button', { name: 'Übernehmen' }).first()
    if (await adopt.count()) { await adopt.click(); if ((await lines()) !== before + 1) throw new Error('adopting a row added no line') }
    p.once('dialog', d => void d.accept())
    await p.getByRole('button', { name: 'Änderungen verwerfen' }).click()
    if ((await lines()) !== before) throw new Error('discard did not restore the lines')
  },
})
if (reviewPhoto) await visit(`/receipts/${reviewPhoto.id}?review=true`, 'receipt-review-mobile', {
  mobile: true,
  check: async p => {
    await p.locator('li button[data-line]').first().click()     // line card -> edit sheet
    await p.getByRole('dialog', { name: 'Zeile bearbeiten' }).waitFor()
    await p.getByRole('button', { name: 'Fertig' }).click()
    await p.getByRole('button', { name: /Foto/ }).first().click()
    await p.locator('polygon').first().waitFor()
  },
})
if (reviewPhoto) await visit(`/receipts/${reviewPhoto.id}?review=true`, 'assistant-mobile', {
  mobile: true,
  check: async p => {                                           // model answers are mocked: no LLM call, no write
    const proposals = [{ type: 'create_category', id: 'x', parent_id: 'food', name: 'Testkategorie', synonyms: [], label: 'Neue Kategorie „Testkategorie“ in Lebensmittel mit einem sehr langen Pfadnamen' },
                       { type: 'assign_item', item_id: 1, product_name: 'Test', category_id: 'x', label: 'Nur diese Zeile → neues Produkt „Test“ in Testkategorie' }]
    await p.route('**/api/assistant', r => r.fulfill({ json: { reply: 'Passt so.', proposals, usage: { rounds: 1, tools: [] } } }))
    let flaggedText = ''
    let applied = false                                         // after apply the receipt comes back with a new product
    let remembered = null
    await p.route('**/api/assistant/apply', r => { applied = true; remembered = r.request().postDataJSON().remember_item_id; r.fulfill({ json: { applied: [] } }) })
    await p.route('**/api/items/*/remember', r => r.fulfill({ json: { remembered: 1 } }))
    await p.route(`**/api/receipts/${reviewPhoto.id}`, async r => {
      const j = await (await r.fetch()).json()
      const it = j.items.find(i => i.type === 'product')               // same id and category, new name = a rename
      Object.assign(it, { match_source: 'alias_check', remember_store: 'Teststore' })   // a flagged big rename
      flaggedText = it.raw_text
      if (applied) it.product = { ...it.product, name: 'Assistentenprodukt' }
      await r.fulfill({ json: j })
    })
    await p.reload({ waitUntil: 'networkidle' })                 // load the receipt through the mocks
    await p.locator('li button[data-line]', { hasText: flaggedText }).first().click()
    const sheet = p.getByRole('dialog', { name: 'Zeile bearbeiten' })
    await sheet.getByRole('button', { name: 'Stimmt · bei Teststore merken' }).click()   // flagged line: confirm per store
    await p.getByText('Gemerkt für Teststore').waitFor()
    await sheet.getByPlaceholder('Produkt (allgemein)').fill('Ganz anderer Name')
    await sheet.getByText('Bei Teststore merken', { exact: true }).waitFor()
    await sheet.getByRole('button', { name: 'Assistent' }).click()
    const chat = p.getByRole('dialog', { name: 'Assistent' })
    await chat.getByLabel('Nachricht an den Assistenten').fill('Das ist Kürbispüree')
    await chat.getByRole('button', { name: 'Senden' }).click()
    await chat.getByText('Testkategorie“ in Lebensmittel').waitFor()
    await chat.getByText('Bei Teststore merken, nicht mehr fragen').click()
    await chat.getByRole('button', { name: 'Übernehmen' }).click()
    await chat.getByText('Übernommen', { exact: true }).waitFor()
    if (!remembered) throw new Error('apply did not send remember_item_id')
    await chat.getByRole('button', { name: 'Schließen' }).click()
    const field = p.getByRole('dialog', { name: 'Zeile bearbeiten' }).getByPlaceholder('Produkt (allgemein)')
    await p.waitForFunction(() => document.querySelector('[placeholder="Produkt (allgemein)"]')?.value === 'Assistentenprodukt', null, { timeout: 5000 })
      .catch(async () => { throw new Error(`line not refreshed after apply: ${await field.inputValue()}`) })
  },
})
const noDate = receipts.find(r => !r.date)
if (noDate) await visit(`/receipts/${noDate.id}`, 'receipt-no-date', {
  check: async p => { await p.getByText('Datum fehlt').waitFor({ timeout: 5000 }) },
})
await visit('/review', 'review-date-prompt', {
  check: async p => { if (noDate) await p.getByText('ohne Datum').first().waitFor({ timeout: 5000 }) },
})
await visit('/products', 'products-tree', {
  check: async p => {
    await p.getByRole('button', { name: /Molkereiprodukte/ }).first().click()
    await p.getByRole('button', { name: 'Alle aufklappen' }).click()
    await p.locator('a[href^="/products/"]').first().waitFor()
    await p.getByRole('button', { name: /: Aktionen$/ }).first().click()
    await p.getByRole('menuitem', { name: 'Bearbeiten' }).click()
    await p.getByRole('button', { name: 'Kategorie wählen' }).click()   // navigate up one level, search, close
    await p.getByRole('button', { name: 'Zurück' }).click()
    await p.getByLabel('Kategorie suchen').fill('skyr')
    await p.getByRole('group', { name: 'Kategorie wählen' }).getByRole('button', { name: /Joghurt & Quark/ }).waitFor()
    await p.getByRole('button', { name: 'Abbrechen' }).click()
    const name = `Smoketest ${Date.now()}`                       // create -> rename -> delete (unused products only)
    await p.getByRole('button', { name: 'Neues Produkt' }).click()
    await p.getByLabel('Produktname').fill(name)
    await p.getByRole('button', { name: 'Kategorie wählen' }).click()
    const tree = p.getByRole('group', { name: 'Kategorie wählen' })
    await tree.getByRole('button', { name: /^Molkereiprodukte/ }).click()
    await tree.getByRole('button', { name: /^Joghurt & Quark/ }).click()
    await p.getByText('Molkereiprodukte & Eier › Joghurt & Quark').first().waitFor()
    await p.getByRole('button', { name: 'Anlegen' }).click()
    const row = p.locator('li', { hasText: name }).last()
    await row.waitFor()
    await row.getByRole('button', { name: /: Aktionen$/ }).click()
    await p.getByRole('menuitem', { name: 'Bearbeiten' }).click()
    await p.getByLabel('Produktname').fill(name + ' neu')
    await p.getByRole('button', { name: 'Speichern' }).click()
    const renamed = p.locator('li', { hasText: name + ' neu' }).last()
    await renamed.waitFor()
    p.once('dialog', d => void d.accept())
    await renamed.getByRole('button', { name: /: Aktionen$/ }).click()
    await p.getByRole('menuitem', { name: 'Löschen' }).click()
    await p.waitForFunction(n => !document.body.innerText.includes(n), name + ' neu')
    const cat = `Smokekategorie ${Date.now()}`                  // category: create under a parent -> delete
    await p.getByRole('button', { name: /^Molkereiprodukte & Eier: Kategorie-Aktionen$/ }).click()
    await p.getByRole('menuitem', { name: 'Unterkategorie' }).click()
    await p.getByLabel('Neue Unterkategorie').fill(cat)
    await p.getByRole('button', { name: 'Speichern' }).click()
    await p.getByRole('button', { name: new RegExp(`^${cat}`) }).click()      // actions show on open categories
    p.once('dialog', d => void d.accept())
    await p.getByRole('button', { name: `${cat}: Kategorie-Aktionen` }).click()
    await p.getByRole('menuitem', { name: 'Löschen' }).click()
    await p.waitForFunction(n => !document.body.innerText.includes(n), cat)
    await p.getByPlaceholder('Produkt suchen').fill('milch')
    if (!(await p.locator('a[href^="/products/"]').count())) throw new Error('search found no product in the tree')
  },
})
if (products[0]) await visit(`/products/${products[0].id}`, 'product')
await visit('/products', 'markets-mobile', {
  mobile: true,
  check: async p => {
    await p.getByRole('button', { name: 'Märkte' }).click()
    await p.getByRole('button', { name: /^Netto \d+ Belege/ }).click()
    await p.getByRole('combobox', { name: /^Markt für / }).first().waitFor()
  },
})
await visit('/receipts/new', 'manual-entry', {
  mobile: true,
  check: async p => {                                        // catalog product -> saved with that product, no AI needed
    const product = products.find(x => x.category_path)
    await p.getByLabel('Markt', { exact: true }).selectOption({ index: 1 })
    await p.getByLabel('Produkt', { exact: true }).fill(product.name)
    await p.getByText(product.category_path).waitFor()
    await p.getByLabel('Einzelpreis').fill('1,99')
    await p.getByRole('button', { name: 'Speichern' }).click()
    await p.waitForURL(/\/receipts\/\d+$/)
    const id = p.url().split('/').pop()
    const saved = await (await fetch(`${base}/api/receipts/${id}`)).json()
    await p.goto(base + '/receipts')                         // leave before deleting, the detail page keeps polling
    await fetch(`${base}/api/receipts/${id}`, { method: 'DELETE' })
    const item = saved.items[0]
    if (item?.product?.id !== product.id || item.match_source !== 'user' || saved.total !== 1.99)
      throw new Error(`manual line saved as ${JSON.stringify(item?.product)} (${item?.match_source}), total ${saved.total}`)
  },
})

{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.route('**/api/auth/me', r => r.fulfill({ status: 401, body: '{}' }))
  await page.goto(base + '/', { waitUntil: 'networkidle' })
  const ok = await page.getByRole('link', { name: 'Mit Authentik anmelden' }).isVisible()
  const nav = await page.locator('nav').count()
  console.log(`${ok && !nav ? 'ok  ' : 'FAIL'} login-page (logged out shows only the login)`)
  if (!ok || nav) failures.push('login-page')
  await page.close()
}

await browser.close()
console.log(failures.length ? `\n${failures.length} page(s) failed` : '\nall pages ok')
process.exit(failures.length ? 1 : 0)
