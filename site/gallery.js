'use strict'
const repo = 'deathrashed/gupload'
const rawHost = 'https://raw.githubusercontent.com/' + repo + '/main/'
const types = { image: 'Images', video: 'Videos', audio: 'Audio', files: 'Other Files' }
const reels = 'uploads/video/reels'
let library = [],
  visible = [],
  current,
  scope = '',
  format = 'Raw',
  snapshot = []
const urlPath = (s) => s.split('/').map(encode).join('/')
const titleCase = (name) => name.charAt(0).toUpperCase() + name.slice(1)
const clock = (seconds) =>
  Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0')
function el(tag, text, cls) {
  const node = document.createElement(tag)
  if (text != null) node.textContent = text
  if (cls) node.className = cls
  return node
}
function kind(path) {
  if (/\.(png|jpe?g|webp|avif|gif|svg|ico|bmp)$/i.test(path)) return 'image'
  if (/\.(mp4|m4v|mov|webm|ogv)$/i.test(path)) return 'video'
  if (/\.(mp3|m4a|wav|flac|oga|ogg|aac|opus)$/i.test(path)) return 'audio'
  return 'files'
}
function entry(item, media) {
  const { path, sha, size } = item
  const duration = media.get(sha)
  return {
    path,
    sha,
    size,
    duration,
    poster: duration ? 'posters/' + sha + '.webp' : '',
    name: path.split('/').pop(),
    folder: path.slice(0, path.lastIndexOf('/')),
    type: kind(path),
    src: rawHost + urlPath(path),
  }
}
function link(text, dest, symbol, count) {
  const a = el('a')
  a.href = '#' + urlPath(dest)
  a.setAttribute('aria-label', text)
  if (dest === scope) a.setAttribute('aria-current', 'page')
  if (symbol) a.append(icon(symbol))
  a.append(el('span', text))
  if (count != null) a.append(el('small', count))
  a.onclick = () => {
    $('sidebar').classList.remove('opened')
    if (scope === dest && $('search').value) {
      $('search').value = ''
      render()
    }
  }
  return a
}
function subset(dest) {
  if (dest === 'all') return library
  if (Object.hasOwn(types, dest)) return library.filter((f) => f.type === dest)
  return library.filter((f) => f.path.startsWith(dest + '/'))
}
function foldersUnder(dest) {
  const dirs = new Set()
  for (const file of subset(dest)) {
    if (file.folder === dest) continue
    dirs.add(dest + '/' + file.path.slice(dest.length + 1).split('/')[0])
  }
  return [...dirs].sort((a, b) => a.localeCompare(b))
}
function navigation() {
  const top = $('library')
  top.replaceChildren(
    el('div', 'Library', 'sectionTitle'),
    link('All Files', 'all', 'grid', library.length),
  )
  for (const [type, label] of Object.entries(types)) {
    top.append(link(label, type, type, subset(type).length))
  }
  top.append(link('Reels', reels, 'play', subset(reels).length))
  function branch(dir) {
    const node = el('div')
    const branches = foldersUnder(dir)
    const row = el('div', null, 'dir')
    const text = dir.split('/').pop()
    row.append(link(text, dir, 'folder', subset(dir).length))
    node.append(row)
    if (branches.length) {
      const expand = el('button')
      expand.setAttribute('aria-label', 'Toggle ' + text)
      expand.append(icon('right'))
      row.prepend(expand)
      const children = el('div', null, 'children')
      function toggle(open) {
        expand.setAttribute('aria-expanded', open)
        children.hidden = !open
        if (open && !children.childElementCount) children.append(...branches.map(branch))
      }
      expand.onclick = () => toggle(children.hidden)
      toggle(scope === dir || scope.startsWith(dir + '/'))
      node.append(children)
    }
    return node
  }
  $('tree').replaceChildren(...foldersUnder('uploads').map(branch))
  $('crumbs').replaceChildren(link('Uploads', 'uploads', 'folder'))
  if (scope.startsWith('uploads/')) {
    let dir = 'uploads'
    for (const part of scope.split('/').slice(1)) {
      dir += '/' + part
      $('crumbs').append(icon('right'), link(part, dir))
    }
  }
  $('upload').href = 'upload.html' + (scope.startsWith('uploads') ? '?folder=' + encode(scope) : '')
}
// Only request a frame when a new video without a cached poster scrolls into view.
const thumbnails = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting) continue
    thumbnails.unobserve(target)
    target.src = target.dataset.src + '#t=0.1'
  }
})
function tile(file) {
  const b = el('button', null, 'tile ' + file.type)
  b.setAttribute('aria-label', file.name)
  b.title = file.path
  const face = el('span', null, 'face')
  const label = el('span', null, 'caption')
  const base = file.name.replace(/\.[^.]+$/, '').replace(/^(Reel|Vertical) ⋅ /, '')
  label.append(
    el('b', base),
    el(
      'small',
      file.name.includes('.')
        ? file.name.split('.').pop().toUpperCase() + ' · ' + bytes(file.size)
        : bytes(file.size),
    ),
  )
  if (file.poster || file.type === 'image') {
    const img = new Image()
    img.loading = 'lazy'
    img.alt = ''
    img.onerror = () => img.replaceWith(icon(file.type))
    img.src = file.poster || file.src
    face.append(img)
  } else if (file.type === 'video') {
    const clip = el('video')
    clip.muted = true
    clip.playsInline = true
    clip.preload = 'metadata'
    clip.dataset.src = file.src
    clip.onerror = () => clip.replaceWith(icon('video'))
    thumbnails.observe(clip)
    face.append(clip)
  } else face.append(icon(file.type))
  if (file.type === 'video' || file.type === 'audio') {
    const badge = el('span', null, 'play')
    badge.append(icon(file.type === 'video' ? 'play' : 'audio'))
    face.append(badge)
    if (file.duration) face.append(el('span', clock(file.duration), 'duration'))
  }
  b.append(face, label)
  b.onclick = () => openFile(file)
  return b
}
function render() {
  const query = $('search').value.trim().toLowerCase()
  const data = subset(scope)
  visible = data.filter((f) => !query || f.path.toLowerCase().includes(query))
  const priority = (f) =>
    f.folder === reels ? 0 : f.type === 'audio' ? 1 : f.folder === 'uploads/images' ? 2 : 3
  const sort = $('sort').value
  visible.sort((a, b) =>
    sort === 'name'
      ? a.name.localeCompare(b.name)
      : sort === 'large'
        ? b.size - a.size
        : sort === 'small'
          ? a.size - b.size
          : priority(a) - priority(b),
  )
  const heading = scope === 'all' ? 'All Files' : types[scope] || titleCase(scope.split('/').pop())
  $('heading').textContent = heading
  $('count').textContent = visible.length
  document.title = heading + ' · gupload'
  const children = scope.startsWith('uploads') && !query ? foldersUnder(scope) : []
  $('folders').replaceChildren(
    ...children.map((dir) => link(dir.split('/').pop(), dir, 'folder', subset(dir).length)),
  )
  thumbnails.disconnect()
  $('tiles').replaceChildren(...visible.map(tile))
  if (!visible.length)
    $('tiles').append(el('p', query ? 'No matches in this view.' : 'No files in this folder.'))
  $('scroll').scrollTop = 0
}
function route() {
  let dest
  try {
    dest = decodeURIComponent(location.hash.slice(1))
  } catch {
    dest = ''
  }
  const requested = library.find((f) => f.path === dest)
  if ($('viewer').open) $('viewer').close()
  scope =
    requested?.folder ||
    (['all', ...Object.keys(types), 'uploads'].includes(dest) || dest.startsWith('uploads/')
      ? dest
      : 'all')
  $('search').value = ''
  navigation()
  render()
  if (requested) openFile(requested)
}
function populate(rows) {
  const media = new Map(snapshot.filter((f) => f.duration).map((f) => [f.sha, f.duration]))
  const next = rows
    .filter(
      (f) =>
        f.path.startsWith('uploads/') &&
        !f.path.split('/').some((part) => part === '..' || part === '.' || !part) &&
        Number.isFinite(f.size),
    )
    .map((f) => entry(f, media))
  if (!next.length) throw Error('Empty library')
  if (
    next.length === library.length &&
    next.every((f, i) => library[i].sha === f.sha && library[i].path === f.path)
  )
    return
  library = next
  if (!scope) route()
  else if (!$('viewer').open) {
    navigation()
    render()
  }
}
async function refresh() {
  $('refresh').disabled = true
  $('status').textContent = 'Checking GitHub…'
  try {
    const response = await fetch(
      'https://api.github.com/repos/' + repo + '/git/trees/main?recursive=1',
      { cache: 'no-cache', signal: AbortSignal.timeout(15000) },
    )
    if (!response.ok) throw Error('GitHub unavailable')
    const data = await response.json()
    if (data.truncated) throw Error('Incomplete library')
    populate(data.tree.filter((f) => f.type === 'blob' && f.mode !== '120000'))
    $('status').textContent = 'GitHub · ' + library.length + (library.length === 1 ? ' file' : ' files')
  } catch {
    $('status').textContent = 'Offline index · ' + library.length + ' files'
    if (!library.length) $('tiles').textContent = 'Library unavailable. Refresh to retry.'
  } finally {
    $('refresh').disabled = false
  }
}
async function start() {
  try {
    snapshot = await (await fetch('catalog.json')).json()
    populate(snapshot)
  } catch {
    snapshot = []
  }
  await refresh()
}
$('refresh').onclick = refresh
$('sort').onchange = $('search').oninput = render
for (const id of ['grid', 'list'])
  $(id).onclick = () => {
    $('tiles').classList.toggle('rows', id === 'list')
    for (const key of ['grid', 'list']) $(key).setAttribute('aria-pressed', id === key)
  }
$('browse').onclick = () => $('sidebar').classList.toggle('opened')
$('scroll').onclick = () => $('sidebar').classList.remove('opened')
window.addEventListener('hashchange', route)
function saveBlob(blob, name) {
  const link = el('a')
  link.download = name
  link.href = URL.createObjectURL(blob)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 60000)
}
async function getFile(f, signal) {
  const response = await fetch(f.src, { signal })
  if (!response.ok) throw Error('Download failed')
  return response.blob()
}
$('original').onclick = async () => {
  const file = current
  $('original').disabled = true
  $('message').textContent = 'Downloading…'
  try {
    const blob = await getFile(file)
    saveBlob(blob, file.name)
    if (file === current) $('message').textContent = ''
  } catch {
    if (file === current) $('message').textContent = 'Download failed. Try View on GitHub.'
  } finally {
    $('original').disabled = false
  }
}
function share() {
  const { name, type, src, path } = current
  const cdn = 'https://cdn.jsdelivr.net/gh/' + repo + '@main/' + urlPath(path)
  $('result').textContent = linkFormats(name, type === 'image', src, cdn)[format]
}
$('formats').onclick = (e) => {
  if (e.target.tagName !== 'BUTTON') return
  format = e.target.textContent
  for (const button of $('formats').children) button.setAttribute('aria-pressed', button === e.target)
  share()
}
$('copy').onclick = () => copy($('result').textContent)
function clearMedia() {
  stopEditing()
  const player = $('stage').querySelector('video,audio')
  if (player) {
    player.pause()
    player.removeAttribute('src')
    player.load()
  }
  $('stage').replaceChildren()
}
function openFile(file) {
  clearMedia()
  current = file
  const { name, type, path, src, size, folder, poster } = file
  $('message').textContent = ''
  $('filename').textContent = name
  $('position').textContent = visible.indexOf(file) + 1 + ' / ' + visible.length
  $('properties').replaceChildren(
    el('b', name),
    link(folder, folder, 'folder'),
    el('small', bytes(size)),
  )
  $('properties').querySelector('a').onclick = () => {
    $('viewer').close()
  }
  $('github').href = 'https://github.com/' + repo + '/blob/main/' + urlPath(path)
  $('edit').disabled = true
  share()
  const stage = $('stage')
  if (!$('viewer').open) $('viewer').showModal()
  function error() {
    stage.replaceChildren(el('p', 'Preview unavailable. Download the original or open it on GitHub.'))
    $('edit').disabled = true
  }
  if (type === 'video' || type === 'audio') {
    const player = el(type)
    player.crossOrigin = 'anonymous'
    player.controls = true
    player.playsInline = true
    player.preload = 'metadata'
    if (type === 'video') player.poster = poster
    else if (poster) {
      const cover = new Image()
      cover.src = poster
      cover.alt = ''
      stage.append(cover)
    }
    player.onloadedmetadata = () => {
      if (!player.isConnected) return
      $('properties').append(
        el(
          'small',
          (player.videoWidth ? player.videoWidth + ' × ' + player.videoHeight + ' · ' : '') +
            clock(player.duration),
        ),
      )
      $('edit').disabled = false
    }
    player.onerror = () => {
      if (player.isConnected) error()
    }
    stage.append(player)
    player.src = src
  } else if (type === 'image') {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.alt = name
    img.onload = () => {
      if (!img.isConnected) return
      $('properties').append(el('small', img.naturalWidth + ' × ' + img.naturalHeight + ' px'))
      $('edit').disabled = false
    }
    img.onerror = () => {
      if (img.isConnected) error()
    }
    img.onclick = () => img.classList.toggle('actual')
    stage.append(img)
    img.src = src
  } else if (
    size < 2e6 &&
    (/\.(json|txt|md|html|css|js|csv|applescript|py|sh|ya?ml)$/i.test(name) || !name.includes('.'))
  ) {
    const text = el('pre', 'Loading…')
    stage.append(text)
    getFile(file)
      .then((blob) => blob.text())
      .then((value) => {
        if (!text.isConnected) return
        text.textContent = value
        $('edit').disabled = false
      })
      .catch(() => {
        if (text.isConnected) error()
      })
  } else error()
}
function move(step) {
  if (!$('editor').hidden) return
  openFile(visible[(visible.indexOf(current) + step + visible.length) % visible.length])
}
$('next').onclick = () => move(1)
$('prev').onclick = () => move(-1)
$('dismiss').onclick = () => $('viewer').close()
$('viewer').onclose = () => {
  if (!$('viewer').open) {
    clearMedia()
    current = null
  }
}
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') $('sidebar').classList.remove('opened')
  if (!$('viewer').open || /INPUT|TEXTAREA|VIDEO|AUDIO/.test(e.target.tagName)) return
  if (e.key === 'ArrowRight') move(1)
  if (e.key === 'ArrowLeft') move(-1)
})
start()
