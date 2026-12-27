// Run with node --test web-tests/*.test.cjs and playwright-core on NODE_PATH.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { chromium } = require('playwright-core')
const { randomBytes } = require('node:crypto')
const { readFile } = require('node:fs/promises')
const path = require('node:path')
const { preview } = require('./server.cjs')

test('public showcase, owner access, media editing and upload handoff', async (t) => {
  delete process.env.GUPLOAD_OWNER_KEY
  const key = randomBytes(32).toString('hex')
  const server = preview()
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
  page.setDefaultTimeout(8000)
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  assert.equal((await page.goto(origin)).status(), 200)
  await page.getByRole('heading', { name: 'Showcase' }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Upload', exact: true }).count(), 0)
  await click('Play Reel')
  const publicPlayer = page.getByRole('dialog').locator('video')
  await page.waitForFunction(() => document.querySelector('dialog video')?.currentTime > 0.2)
  assert.match(await publicPlayer.evaluate((v) => v.currentSrc), /streams\/.+\.webm$/)
  await click('Close')
  await page.getByRole('link', { name: 'Images', exact: true }).click()
  await page.getByRole('searchbox').fill('agents-repo')
  await click('agents-repo.png')
  await page.getByRole('dialog').locator('img').waitFor()
  await page.keyboard.press('Escape')
  for (const width of [320, 375, 768, 1440]) {
    await page.setViewportSize({ width, height: 800 })
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  }
  await page.setViewportSize({ width: 1280, height: 800 })
  const request = page.request
  assert.equal((await request.get(origin + '/studio.html')).status(), 404)
  assert.equal((await request.get(origin + '/edit.js')).status(), 404)
  assert.equal((await request.get(origin + '/api/owner?asset=edit.js')).status(), 401)
  assert.equal((await request.get(origin + '/upload.html', { maxRedirects: 0 })).status(), 303)
  const login = (secret) =>
    request.post(origin + '/api/owner', {
      form: { key: secret },
      headers: { Origin: origin },
      maxRedirects: 0,
    })
  assert.equal((await login(key)).status(), 503)
  process.env.GUPLOAD_OWNER_KEY = key
  t.after(() => delete process.env.GUPLOAD_OWNER_KEY)
  assert.equal((await login('wrong')).status(), 401)
  const crossSite = await request.post(origin + '/api/owner', {
    form: { key },
    headers: { Origin: 'https://example.org' },
    maxRedirects: 0,
  })
  assert.equal(crossSite.status(), 403)
  const invalidSession = await request.get(origin + '/api/owner?asset=studio.html', {
    headers: { cookie: '__Host-gupload=9999999999.' + 'a'.repeat(43) },
    maxRedirects: 0,
  })
  assert.equal(invalidSession.status(), 303)
  await page.goto(origin + '/studio')
  await page.getByLabel('Owner Key').fill(key)
  await click('Sign In')
  await page.getByText('Offline index · 342 files').waitFor()
  await page.getByRole('heading', { name: 'All Files' }).waitFor()
  assert.equal(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight), true)
  const verifyIcon = async () => {
    const image = page.locator('.brand img')
    assert.equal(await image.getAttribute('src'), 'gupload.svg')
    assert.equal(await page.locator('link[rel=icon]').getAttribute('href'), 'gupload.svg')
    assert.ok(await image.evaluate((img) => img.naturalWidth === 32))
    const color = await image.evaluate((img) => {
      const ctx = document.createElement('canvas').getContext('2d')
      ctx.drawImage(img, 0, 0)
      return [...ctx.getImageData(8, 16, 1, 1).data]
    })
    assert.deepEqual(color, [142, 0, 200, 255])
  }
  const stage = page.getByRole('region', { name: 'Canvas' })
  await stage.locator('video').waitFor()
  await verifyIcon()
  await page.getByRole('heading', { name: 'Inspector' }).waitFor()
  assert.equal(await page.getByRole('dialog').count(), 0)
  await click('Gallery')
  await page.getByRole('link', { name: 'Reels', exact: true }).click()
  await page.getByRole('heading', { name: 'Reels' }).waitFor()
  assert.equal(await page.locator('#tiles button').count(), 34)
  await page.getByRole('button', { name: 'Origin-Staring-From-the-Abyss-reel.mp4' }).click()
  await stage.locator('video').evaluate(async (v) => {
    v.muted = true
    await v.play()
  })
  await page.waitForFunction(() => document.querySelector('#stage video').currentTime > 0)
  await click('Pause')
  await page.getByRole('slider', { name: 'Playhead' }).press('Home')
  await page.getByLabel('End (seconds)').fill('1.5')
  const startHandle = page.getByRole('slider', { name: 'Trim Start' })
  await startHandle.press('ArrowRight')
  assert.equal(await page.getByLabel('Start (seconds)').inputValue(), '0.01')
  assert.equal(await page.getByRole('slider', { name: 'Trim End' }).inputValue(), '1.5')
  await click('Zoom In')
  const enlarged = await stage.locator('video').boundingBox()
  await click('Fit to View')
  assert.ok((await stage.locator('video').boundingBox()).height < enlarged.height)
  await click('Expand Canvas')
  assert.equal(await page.getByRole('heading', { name: 'Inspector' }).isVisible(), false)
  await page.keyboard.press('Escape')
  await page.getByRole('heading', { name: 'Inspector' }).waitFor()
  const clip = page.waitForEvent('download', { timeout: 9500 })
  await click('Export Clip')
  const video = await clip
  assert.match(video.suggestedFilename(), /-clip.webm$/)
  assert.ok((await readFile(await video.path())).length > 5000)
  await click('Next File')
  assert.match(await page.locator('#filename').innerText(), /Paris/)
  await page.keyboard.press('Escape')
  await page.getByRole('link', { name: 'Images', exact: true }).click()
  await page.getByRole('heading', { name: 'Images' }).waitFor()
  await page.getByRole('searchbox').fill('agents-repo')
  await page.getByRole('button', { name: 'agents-repo.png', exact: true }).click()
  await stage.locator('canvas').waitFor()
  assert.ok(await page.getByRole('button', { name: 'Next File' }).isDisabled())
  await page.getByRole('searchbox').clear()
  assert.ok(await page.getByRole('button', { name: 'Next File' }).isEnabled())
  await page.getByRole('heading', { name: 'Adjustments' }).waitFor()
  assert.equal(await page.getByRole('dialog').count(), 0)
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
  await page.getByLabel('Frame Width').fill('12')
  await click('Remove Background')
  const pixels = await stage
    .locator('canvas')
    .evaluate((c) => [...c.getContext('2d').getImageData(0, 0, 1, 1).data])
  assert.deepEqual(pixels, [191, 151, 255, 255])
  await page.getByLabel('Frame Width').fill('0')
  assert.equal(
    await stage.locator('canvas').evaluate((c) => c.getContext('2d').getImageData(0, 0, 1, 1).data[3]),
    0,
  )
  await click('Reset')
  await click('Rotate Right')
  const output = page.waitForEvent('download')
  await click('Export PNG')
  const result = await output
  assert.equal(result.suggestedFilename(), 'agents-repo-edited.png')
  const png = await readFile(await result.path())
  const source = await readFile(await original.path())
  assert.equal(png.readUInt32BE(16), source.readUInt32BE(20))
  assert.equal(png.readUInt32BE(20), source.readUInt32BE(16))
  const pending = new Promise((resolve) => page.route('**/agents-repo.png', resolve, { times: 1 }))
  await click('Download')
  const blocked = await pending
  await page.getByRole('searchbox').fill('does-not-exist')
  const finished = page.waitForEvent('download')
  await blocked.fallback()
  await finished
  assert.ok(await page.getByRole('button', { name: 'Download', exact: true }).isDisabled())
  await page.getByRole('searchbox').fill('agents-repo')
  await page.keyboard.press('Escape')
  for (const width of [320, 375, 768, 1440]) {
    await page.setViewportSize({ width, height: 800 })
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  }
  await page.setViewportSize({ width: 375, height: 800 })
  await click('Show Inspector')
  assert.ok((await page.getByRole('heading', { name: 'Inspector' }).boundingBox()).y < 200)
  await click('Back to Canvas')
  await page.setViewportSize({ width: 1280, height: 800 })
  const wav = Buffer.alloc(44 + 32000)
  wav.write('RIFF')
  wav.writeUInt32LE(wav.length - 8, 4)
  wav.write('WAVEfmt ', 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20)
  wav.writeUInt16LE(1, 22)
  wav.writeUInt32LE(8000, 24)
  wav.writeUInt32LE(16000, 28)
  wav.writeUInt16LE(2, 32)
  wav.writeUInt16LE(16, 34)
  wav.write('data', 36)
  wav.writeUInt32LE(32000, 40)
  await page
    .getByLabel('Open Media')
    .setInputFiles({ name: 'track.wav', mimeType: 'audio/wav', buffer: wav })
  await page.getByLabel('Start (seconds)').fill('0.25')
  await page.getByLabel('End (seconds)').fill('1.4')
  await page.getByLabel('Cover Art').setInputFiles(path.join(__dirname, '../site/examples/Orbit.webp'))
  await stage.locator('canvas').waitFor()
  const reel = page.waitForEvent('download', { timeout: 10000 })
  await click('Export Reel')
  const movie = await reel
  assert.equal(movie.suggestedFilename(), 'track-reel.webm')
  const encoded = await readFile(await movie.path())
  assert.ok(encoded.length > 5000)
  assert.ok(encoded.includes('A_OPUS'))
  assert.ok(encoded.includes('V_VP8') || encoded.includes('V_VP9'))
  await page.goto(origin + '/studio')
  await page.getByText('Offline index · 342 files').waitFor()
  live = true
  await page.getByRole('link', { name: 'All Files', exact: true }).click()
  await page.getByRole('heading', { name: 'All Files' }).waitFor()
  await click('Refresh from GitHub')
  await page.waitForFunction(() => !document.querySelector('#refresh').disabled)
  await page.getByRole('button', { name: 'New upload.mp4' }).waitFor()
  assert.equal(await page.locator('#tiles button').count(), 1)
  await page.getByRole('button', { name: 'New upload.mp4' }).locator('video').waitFor()
  await page.getByRole('link', { name: 'Upload', exact: true }).click()
  await verifyIcon()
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
  await click('Sign Out')
  await page.waitForURL(origin + '/')
  assert.equal((await request.get(origin + '/api/owner?asset=edit.js')).status(), 401)
  assert.deepEqual(errors, [])
  assert.deepEqual(external, [])
})
