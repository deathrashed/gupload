// Run with node --test web-tests/*.test.cjs and playwright-core on NODE_PATH.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { chromium } = require('playwright-core')
const { createServer } = require('node:http')
const { readFile } = require('node:fs/promises')
const path = require('node:path')

test('plan locally, copy a link and choose a desktop integration', async (t) => {
  const types = {
    '.html': 'text/html',
    '.js': 'text/javascript',
    '.svg': 'image/svg+xml',
    '.css': 'text/css',
    '.webp': 'image/webp',
  }
  const server = createServer(async (req, res) => {
    const file = req.url === '/' ? 'index.html' : path.basename(req.url)
    const folder = req.url.startsWith('/examples/') ? 'examples' : ''
    try {
      const data = await readFile(path.join(__dirname, '../site', folder, file))
      const headers = require('../site/vercel.json').headers[0].headers
      for (const { key, value } of headers) res.setHeader(key, value)
      res.writeHead(200, { 'Content-Type': types[path.extname(file)] }).end(data)
    } catch {
      res.writeHead(404).end()
    }
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  t.after(() => server.close())
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM })
  t.after(() => browser.close())
  const page = await browser.newPage({ permissions: ['clipboard-read', 'clipboard-write'] })
  const origin = 'http://127.0.0.1:' + server.address().port
  const external = []
  await page.route('https://**', (route) => {
    external.push(route.request().url())
    return route.abort()
  })
  const errors = []
  page.on('pageerror', (err) => errors.push(err.message))
  page.setDefaultTimeout(2500)
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  assert.equal((await page.goto(origin)).status(), 200)
  await page.getByAltText('Twilight.webp', { exact: true }).first().waitFor()
  await click('Zoom In')
  await click('Actual Size')
  assert.equal(await page.getByRole('button', { name: 'Actual Size' }).textContent(), '100%')
  await click('Fit to View')
  await click('Expand Preview')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: /Glacier.webp/ }).click()
  await page.getByAltText('Glacier.webp').waitFor()
  await page.locator('input[type=file]').setInputFiles({
    name: 'My Notes.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('local preview'),
  })
  await page.getByText('local preview', { exact: true }).waitFor()
  await page.getByLabel('Repository', { exact: true }).fill('octocat/assets')
  await click('Markdown')
  await click('Copy Link')
  assert.equal(
    await page.evaluate(() => navigator.clipboard.readText()),
    '[My Notes.txt](https://raw.githubusercontent.com/octocat/assets/main/uploads/documents/My%20Notes.txt)',
  )
  await click('Continue on GitHub')
  const handoff = page.getByRole('link', { name: 'Open GitHub Upload' })
  assert.equal(
    await handoff.getAttribute('href'),
    'https://github.com/octocat/assets/upload/main/uploads/documents',
  )
  await click('Close')
  await page.getByLabel('Branch').fill('review')
  await page.getByLabel('Folder').fill('Art & Design/#2026')
  await click('CDN')
  assert.equal(
    await page.locator('output').textContent(),
    'https://cdn.jsdelivr.net/gh/octocat/assets@review/Art%20%26%20Design/%232026/My%20Notes.txt',
  )
  await click('Continue on GitHub')
  assert.equal(
    await handoff.getAttribute('href'),
    'https://github.com/octocat/assets/upload/review/Art%20%26%20Design/%232026',
  )
  await click('Close')
  await page.getByLabel('Folder').fill('../outside')
  assert.equal(await page.getByRole('button', { name: 'Continue on GitHub' }).isDisabled(), true)
  await page.getByLabel('Folder').fill('')
  await page.getByLabel('Repository', { exact: true }).fill('../bad')
  assert.equal(await page.getByRole('button', { name: 'Copy Link' }).isDisabled(), true)
  await click('Remove My Notes.txt')
  const drop = await page.evaluateHandle(() => {
    const data = new DataTransfer()
    data.items.add(new File(['<script>invalid()</script>'], 'a & b.txt', { type: 'text/plain' }))
    data.items.add(new File([new ArrayBuffer(25 * 1024 * 1024 + 1)], 'large.bin'))
    return data
  })
  await page.locator('main').dispatchEvent('drop', { dataTransfer: drop })
  await page.getByText('<script>invalid()</script>', { exact: true }).waitFor()
  await page.getByLabel('Repository', { exact: true }).fill('octocat/assets')
  await click('HTML')
  assert.equal(
    await page.locator('output').textContent(),
    '<a href="https://raw.githubusercontent.com/octocat/assets/review/uploads/documents/a%20%26%20b.txt">a &amp; b.txt</a>',
  )
  await page.getByRole('button', { name: /^large.bin/ }).click()
  assert.equal(await page.getByRole('button', { name: 'Continue on GitHub' }).isDisabled(), true)
  await click('Get App')
  for (const [system, integration, archive] of [
    ['macOS', 'Finder', 'macos'],
    ['Linux', 'Dolphin', 'linux'],
  ]) {
    await click(system)
    const dialog = page.getByRole('dialog')
    assert.match(await dialog.innerText(), new RegExp(integration))
    assert.match(
      await dialog.getByRole('link', { name: /Download/ }).getAttribute('href'),
      new RegExp(archive + '\\.tar\\.gz$'),
    )
  }
  await page.keyboard.press('Escape')
  for (const width of [320, 375, 768, 1440]) {
    await page.setViewportSize({ width, height: 800 })
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  }
  assert.deepEqual(errors, [])
  assert.deepEqual(external, [])
})
