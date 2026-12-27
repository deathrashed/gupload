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
  libraryChanged()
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
// Cached WebM streams are keyed by Git blob so replacing a file never plays an old cut.
function playback(media, file) {
  const sources = []
  if (file.type === 'video' && file.poster && media.canPlayType('video/webm; codecs="vp9, opus"'))
    sources.push('streams/' + file.sha + '.webm')
  sources.push(file.src)
  for (const url of sources) {
    const source = el('source')
    source.src = url
    media.append(source)
  }
  media.lastElementChild.onerror = () => media.dispatchEvent(new Event('error'))
}
