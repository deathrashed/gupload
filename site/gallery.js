'use strict'
function libraryChanged() {
  if (!scope) route()
  else if (current?.local) navigation()
  else {
    navigation()
    render()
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
    if (scope === dest && ($('search').value || current?.local)) {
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
  b.onclick = () => {
    setView('workspace')
    openFile(file)
  }
  return b
}
function render(requested) {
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
  $('scroll').scrollTop = $('scroll').scrollLeft = 0
  const keep = visible.find((file) => file.path === current?.path && file.sha === current.sha)
  openFile(requested || keep || visible[0])
}
function route() {
  let dest
  try {
    dest = decodeURIComponent(location.hash.slice(1))
  } catch {
    dest = ''
  }
  const requested = library.find((f) => f.path === dest)
  scope =
    requested?.folder ||
    (['all', ...Object.keys(types), 'uploads'].includes(dest) || dest.startsWith('uploads/')
      ? dest
      : 'all')
  $('search').value = ''
  navigation()
  render(requested)
}
$('refresh').onclick = refresh
$('sort').onchange = $('search').oninput = () => render()
function setView(mode) {
  const gallery = mode !== 'workspace'
  document.body.classList.toggle('browsing', gallery)
  if (gallery) {
    $('stage').querySelector('video,audio')?.pause()
    $('tiles').classList.toggle('rows', mode === 'list')
  }
  for (const key of ['workspace', 'gallery', 'grid', 'list']) {
    $(key).setAttribute('aria-pressed', key === mode || (key === 'gallery' && gallery))
  }
  highlight()
}
for (const key of ['workspace', 'gallery', 'grid', 'list'])
  $(key).onclick = () => setView(key === 'gallery' ? 'grid' : key)
function highlight() {
  $('prev').disabled = $('next').disabled = visible.length < 2
  const idx = visible.indexOf(current)
  $('position').textContent = current?.local
    ? 'Local'
    : idx < 0
      ? '0 / 0'
      : idx + 1 + ' / ' + visible.length
  $('tiles').querySelector('[aria-pressed=true]')?.removeAttribute('aria-pressed')
  const tile = $('tiles').children[idx]
  if (tile) {
    tile.setAttribute('aria-pressed', 'true')
    if (!document.body.classList.contains('browsing')) {
      const strip = $('scroll')
      strip.scrollLeft = tile.offsetLeft - strip.clientWidth / 2 + tile.clientWidth / 2
    }
  }
}
$('browse').onclick = () => $('sidebar').classList.toggle('opened')
$('collection').addEventListener('click', (e) => {
  if (!e.target.closest('#browse')) $('sidebar').classList.remove('opened')
})
$('inspect').onclick = () => $('panel').scrollIntoView({ block: 'start' })
$('backCanvas').onclick = () => window.scrollTo(0, 0)
$('scroll').addEventListener(
  'wheel',
  (e) => {
    if (e.deltaX || e.ctrlKey || e.shiftKey || document.body.classList.contains('browsing')) return
    const before = $('scroll').scrollLeft
    $('scroll').scrollLeft += e.deltaY
    if ($('scroll').scrollLeft !== before) e.preventDefault()
  },
  { passive: false },
)
window.addEventListener('hashchange', route)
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
    if (file === current) $('original').disabled = false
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
  if (current?.local) URL.revokeObjectURL(current.src)
  stopEditing()
  const player = $('stage').querySelector('video,audio')
  if (player) {
    player.pause()
    player.replaceChildren()
    player.removeAttribute('src')
    player.load()
  }
  $('stage').replaceChildren()
}

function detail(label, value) {
  $('metadata').append(el('dt', label), el('dd', value))
}
function openFile(file) {
  if (file && file.path === current?.path && file.sha === current.sha) {
    current = file
    highlight()
    return
  }
  clearMedia()
  resetCanvas()
  current = file
  $('upload').href = 'upload.html' + (scope.startsWith('uploads') ? '?folder=' + encode(scope) : '')
  highlight()
  $('message').textContent = ''
  $('metadata').replaceChildren()
  $('properties').replaceChildren()
  $('filename').textContent = file?.name || 'No File Selected'
  $('sharing').hidden = $('original').disabled = $('github').hidden = !file
  if (!file) {
    $('stage').append(el('p', 'No files to display'))
    return
  }
  const { name, type, path, src, size, folder, poster } = file
  $('properties').append(file.local ? 'Local File' : link(folder, folder, 'folder'))
  detail('Type', name.includes('.') ? name.split('.').pop().toUpperCase() : 'File')
  detail('Size', bytes(size))
  $('github').href = 'https://github.com/' + repo + '/blob/main/' + urlPath(path)
  $('sharing').hidden = $('github').hidden = !!file.local
  if (!file.local) share()
  const stage = $('stage')
  $('panel').scrollTop = 0
  function error() {
    stopEditing()
    resetCanvas()
    stage.replaceChildren(el('p', 'Preview unavailable. Download the original or open it on GitHub.'))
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
      if (player.videoWidth) detail('Dimensions', player.videoWidth + ' × ' + player.videoHeight)
      detail('Duration', clock(player.duration))
      if (videoOrAudioReady(player)) clipEditor(player)
    }
    player.onerror = () => {
      if (player.isConnected) error()
    }
    stage.append(player)
    playback(player, file)
  } else if (type === 'image') {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.alt = name
    img.onload = () => {
      if (!img.isConnected) return
      detail('Dimensions', img.naturalWidth + ' × ' + img.naturalHeight)
      imageEditor(img)
    }
    img.onerror = () => {
      if (img.isConnected) error()
    }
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
        textEditor(text)
      })
      .catch(() => {
        if (text.isConnected) error()
      })
  } else error()
}
function move(step) {
  if (!visible.length || cancelExport) return
  openFile(visible[(visible.indexOf(current) + step + visible.length) % visible.length])
}
$('next').onclick = () => move(1)
$('prev').onclick = () => move(-1)
document.addEventListener('keydown', (e) => {
  if ($('modal').open) return
  if (e.key === 'Escape') {
    $('sidebar').classList.remove('opened')
    if (document.body.classList.contains('focused')) $('focus').click()
    else setView('workspace')
  }
  if (/INPUT|TEXTAREA|SELECT|VIDEO|AUDIO/.test(e.target.tagName) || e.altKey || e.metaKey || e.ctrlKey)
    return
  if (e.key === 'ArrowRight') move(1)
  if (e.key === 'ArrowLeft') move(-1)
  if (e.code === 'Space' && e.target.tagName !== 'BUTTON' && !$('transport').hidden) {
    e.preventDefault()
    $('play').click()
  }
})
$('local').onchange = () => {
  const file = $('local').files[0]
  if (!file || cancelExport) return
  $('local').value = ''
  const type = file.type.split('/')[0]
  if (!['image', 'video', 'audio'].includes(type)) {
    $('message').textContent = 'Choose an image, video or audio track.'
    return
  }
  setView('workspace')
  const src = URL.createObjectURL(file)
  openFile({ name: file.name, path: src, src, size: file.size, type, local: true, poster: '' })
  if (type === 'audio') $('upload').href = 'upload.html?folder=uploads%2Fvideo%2Freels'
}
window.addEventListener('DOMContentLoaded', start)
