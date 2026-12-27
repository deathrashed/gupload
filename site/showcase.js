'use strict'
let featured = [],
  index = 0
const names = { all: 'Showcase', ...types, [reels]: 'Reels' }
function title(file) {
  return file.name
    .replace(/\.[^.]+$/, '')
    .replace(/^(Reel|Vertical) ⋅ /, '')
    .replace(/^Origin-Staring-From-the-Abyss-reel$/, 'Origin - Staring From the Abyss')
}
function cover(file) {
  const node = new Image()
  node.alt = ''
  node.loading = 'lazy'
  node.onerror = () => node.replaceWith(icon(file.type))
  node.src = file.poster || file.src
  return node
}
function feature(i) {
  index = (i + featured.length) % featured.length
  const file = featured[index]
  const parts = title(file).split(' - ')
  $('track').textContent = parts.length > 1 ? parts.slice(1).join(' - ') : parts[0]
  $('artist').textContent = (parts.length > 1 ? parts[0] + '   /   ' : '') + clock(file.duration)
  $('wash').src = file.poster
  $('featureCount').textContent = String(index + 1).padStart(2, '0') + ' / ' + featured.length
  $('watch').onclick = () => openMedia(file)
  $('stack').replaceChildren()
  for (const offset of [-1, 1, 0]) {
    const item = featured[(index + offset + featured.length) % featured.length]
    const button = el('button')
    button.setAttribute('aria-label', offset ? 'Feature ' + title(item) : 'Watch ' + title(item))
    button.append(cover(item))
    button.onclick = () => (offset ? feature(index + offset) : openMedia(item))
    $('stack').append(button)
  }
}
function render() {
  const q = $('search').value.toLowerCase().trim()
  $('feature').hidden = scope !== 'all' || !!q || !featured.length
  const heading = names[scope] || titleCase(scope.split('/').pop())
  $('heading').textContent = heading
  for (const a of document.querySelectorAll('nav a'))
    a.setAttribute('aria-current', a.hash.slice(1) === scope ? 'page' : 'false')
  visible = library.filter(
    (f) =>
      f.type !== 'files' &&
      (scope === 'all' || scope === f.type || f.path.startsWith(scope + '/')) &&
      (!q || f.path.toLowerCase().includes(q)),
  )
  const priority = (f) =>
    f.folder === reels ? 0 : f.folder === 'uploads/images' ? 1 : f.type === 'video' ? 2 : 3
  const sort = $('sort').value
  visible.sort((a, b) =>
    sort === 'name'
      ? a.name.localeCompare(b.name)
      : sort === 'size'
        ? b.size - a.size
        : priority(a) - priority(b),
  )
  $('count').textContent = visible.length
  $('tiles').replaceChildren(
    ...visible.map((file) => {
      const card = el('button', null, 'card ' + file.type)
      card.setAttribute('aria-label', file.name)
      card.title = file.name
      const frame = el('span', null, 'art')
      if (file.poster || file.type === 'image') frame.append(cover(file))
      else frame.append(icon(file.type))
      if (file.type !== 'image') {
        const badge = el('span', file.duration ? clock(file.duration) : file.type, 'badge')
        badge.prepend(icon('play'))
        frame.append(badge)
      }
      const [artist, ...song] = title(file).split(' - ')
      card.append(
        frame,
        el('strong', artist),
        el(
          'small',
          song.join(' - ') || file.name.split('.').pop().toUpperCase() + ' · ' + bytes(file.size),
        ),
      )
      card.onclick = () => openMedia(file)
      return card
    }),
  )
  if (!visible.length) $('tiles').textContent = 'No matching media.'
}
function libraryChanged() {
  featured = library.filter((f) => f.folder === reels && f.poster)
  if (featured.length) feature(index)
  route()
}
function route() {
  let dest
  try {
    dest = decodeURIComponent(location.hash.slice(1))
  } catch {}
  const file = library.find((f) => f.path === dest && f.type !== 'files')
  scope = file?.folder || (Object.hasOwn(names, dest) || dest?.startsWith('uploads/') ? dest : 'all')
  $('search').value = ''
  render()
  if (file) openMedia(file, false)
  else $('lightbox').close()
}
function clearScreen() {
  const media = $('screen').querySelector('video,audio')
  if (media) {
    media.pause()
    media.replaceChildren()
    media.load()
  }
  $('screen').replaceChildren()
}
function openMedia(file, play = true) {
  clearScreen()
  current = file
  $('caption').textContent = title(file)
  $('info').textContent = bytes(file.size)
  $('original').disabled = false
  if (!$('lightbox').open) $('lightbox').showModal()
  const media = file.type === 'image' ? cover(file) : el(file.type)
  $('screen').append(media)
  media.onerror = () => {
    if (media.isConnected) $('info').textContent = 'Playback unavailable. Try downloading the original.'
  }
  if (file.type === 'image') media.alt = file.name
  else {
    media.controls = true
    media.playsInline = true
    if (file.type === 'video' && file.poster) media.poster = file.poster
    playback(media, file)
    if (play)
      media.play().catch(() => {
        if (media.isConnected && !media.error) $('info').textContent = 'Press Play to start.'
      })
  }
}
function move(step) {
  if (!visible.length) return
  const n = visible.findIndex((f) => f.path === current.path)
  openMedia(visible[(n + step + visible.length) % visible.length])
}
$('nextFeature').onclick = () => feature(index + 1)
$('next').onclick = () => move(1)
$('prev').onclick = () => move(-1)
$('close').onclick = () => $('lightbox').close()
$('lightbox').onclose = () => {
  if ($('lightbox').open) return
  clearScreen()
  if (location.hash === '#' + urlPath(current.path)) history.replaceState(null, '', '#' + urlPath(scope))
  current = null
}
$('lightbox').onkeydown = (e) => {
  if (e.target.matches('video,audio')) return
  if (e.key === 'ArrowRight') move(1)
  if (e.key === 'ArrowLeft') move(-1)
}
$('share').onclick = async () => {
  const url = location.origin + '/#' + urlPath(current.path)
  try {
    await navigator.clipboard.writeText(url)
    $('info').textContent = 'Copied'
  } catch {
    $('info').textContent = url
  }
}
$('original').onclick = async () => {
  const file = current
  $('original').disabled = true
  try {
    saveBlob(await getFile(file), file.name)
  } catch {
    if (current === file) $('info').textContent = 'Download failed. Try again.'
  } finally {
    if (current === file) $('original').disabled = false
  }
}
$('refresh').onclick = refresh
$('sort').onchange = $('search').oninput = render
window.addEventListener('hashchange', route)
start()
