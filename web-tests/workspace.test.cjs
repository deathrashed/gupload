// Run with node --test web-tests/*.test.cjs and playwright-core on NODE_PATH.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { chromium } = require('playwright-core')
const { createServer } = require('node:http')
const { readFile } = require('node:fs/promises')
const path = require('node:path')

test('browse the uploads index, play, edit, download and plan an upload', async (t) => {
  const types = {
    '.json': 'application/json',
    '.html': 'text/html',
    '.js': 'text/javascript',
    '.svg': 'image/svg+xml',
    '.css': 'text/css',
    '.webp': 'image/webp',
  }
  const server = createServer(async (req, res) => {
    const file = req.url === '/' ? 'index.html' : path.basename(req.url.split('?')[0])
    const folder = req.url.startsWith('/posters/') ? 'posters' : ''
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
  let live = false
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url())
    if (url.origin === origin) return route.continue()
    if (url.pathname.endsWith('/New%20upload.mp4'))
      return route.fulfill({
        path: path.join(__dirname, '../uploads/video/reels/Origin-Staring-From-the-Abyss-reel.mp4'),
        headers: { 'Access-Control-Allow-Origin': '*' },
      })
    if (url.hostname === 'api.github.com' && live)
      return route.fulfill({
        json: {
          tree: [
            { type: 'blob', path: 'uploads/video/reels/New upload.mp4', size: 90, sha: 'abc' },
            { type: 'blob', path: 'src/private.txt', size: 2, sha: 'xyz' },
          ],
        },
        headers: { 'Access-Control-Allow-Origin': '*' },
      })
    if (url.hostname === 'api.github.com')
      return route.fulfill({ status: 403, headers: { 'Access-Control-Allow-Origin': '*' } })
    if (
      url.hostname === 'raw.githubusercontent.com' &&
      url.pathname.startsWith('/deathrashed/gupload/main/uploads/')
    ) {
      const filename = decodeURIComponent(url.pathname.slice('/deathrashed/gupload/main/'.length))
      if (!filename.includes('..'))
        return route.fulfill({
          path: path.join(__dirname, '..', filename),
          headers: { 'Access-Control-Allow-Origin': '*' },
        })
    }
    external.push(route.request().url())
    return route.abort()
  })
  const errors = []
  page.on('pageerror', (err) => errors.push(err.message))
  page.setDefaultTimeout(4500)
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  assert.equal((await page.goto(origin)).status(), 200)
  await page.getByText('Offline index · 342 files').waitFor()
  await page.getByRole('heading', { name: 'All Files' }).waitFor()
  assert.equal(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight), true)
  await page.getByRole('link', { name: 'Reels', exact: true }).click()
  await page.getByRole('heading', { name: 'Reels' }).waitFor()
  assert.equal(await page.locator('#tiles button').count(), 34)
  await page.getByRole('button', { name: 'Origin-Staring-From-the-Abyss-reel.mp4' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.locator('video').evaluate(async (v) => {
    v.muted = true
    await v.play()
  })
  await page.waitForFunction(() => document.querySelector('dialog video').currentTime > 0)
  await click('Edit')
  await page.getByLabel('End (seconds)').fill('1.5')
  const clip = page.waitForEvent('download', { timeout: 9500 })
  await click('Export Clip')
  const video = await clip
  assert.match(video.suggestedFilename(), /-clip.webm$/)
  assert.ok((await readFile(await video.path())).length > 5000)
  await click('Done')
  await click('Next File')
  assert.match(await dialog.innerText(), /Paris/)
  await page.keyboard.press('Escape')
  await page.getByRole('link', { name: 'Images', exact: true }).click()
  await page.getByRole('heading', { name: 'Images' }).waitFor()
  await page.getByRole('searchbox').fill('agents-repo')
  await page.getByRole('button', { name: 'agents-repo.png', exact: true }).click()
  await dialog.locator('img').waitFor()
  await click('Copy Link')
  assert.equal(
    await page.evaluate(() => navigator.clipboard.readText()),
    'https://raw.githubusercontent.com/deathrashed/gupload/main/uploads/images/agents-repo.png',
  )
  const download = page.waitForEvent('download')
  await click('Download')
  const original = await download
  assert.equal(original.suggestedFilename(), 'agents-repo.png')
  assert.deepEqual(
    await readFile(await original.path()),
    await readFile(path.join(__dirname, '../uploads/images/agents-repo.png')),
  )
  await click('Edit')
  await click('Rotate Right')
  const output = page.waitForEvent('download')
  await click('Export PNG')
  const result = await output
  assert.equal(result.suggestedFilename(), 'agents-repo-edited.png')
  const png = await readFile(await result.path())
  const source = await readFile(await original.path())
  assert.equal(png.readUInt32BE(16), source.readUInt32BE(20))
  assert.equal(png.readUInt32BE(20), source.readUInt32BE(16))
  await page.keyboard.press('Escape')
  for (const width of [320, 375, 768, 1440]) {
    await page.setViewportSize({ width, height: 800 })
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  }
  await page.setViewportSize({ width: 1280, height: 800 })
  live = true
  await page.getByRole('link', { name: 'All Files', exact: true }).click()
  await page.getByRole('heading', { name: 'All Files' }).waitFor()
  await click('Refresh from GitHub')
  await page.waitForFunction(() => !document.querySelector('#refresh').disabled)
  await page.getByRole('button', { name: 'New upload.mp4' }).waitFor()
  assert.equal(await page.locator('#tiles button').count(), 1)
  await page.getByRole('button', { name: 'New upload.mp4' }).locator('video').waitFor()
  await page.getByRole('link', { name: 'Upload', exact: true }).click()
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
