'use strict'

const $ = (id) => document.getElementById(id)
const paths = {
  layout: 'M3 4h18v16H3z M9 4v16 M15 4v16',
  book: 'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  github:
    'M9 22v-4c-4 1-4-2-6-3m12 7v-4c0-1 0-2-1-2 4-.5 7-2 7-7 0-1.6-.6-3-1.6-4 .3-1 .3-2-.2-3-1 0-3 .6-4 1.4a13 13 0 0 0-6.4 0C7.8 2.6 5.8 2 4.8 2c-.5 1-.5 2-.2 3C3.6 6 3 7.4 3 9c0 5 3 6.5 7 7-1 .5-1 1-1 2',
  download: 'M4 16v4h16v-4 M12 3v12m-5-5 5 5 5-5',
  upload: 'M6 17a5 5 0 0 1-1-9 7 7 0 0 1 13.4 1A4 4 0 0 1 19 17 M12 21V11m-4 4 4-4 4 4',
  files: 'M8 2h8l5 5v11H8z M16 2v6h5 M4 6v16h12',
  plus: 'M5 12h14 M12 5v14',
  minus: 'M5 12h14',
  close: 'M6 6l12 12M6 18 18 6',
  check: 'M4 12l5 5L20 6',
  shield: 'M12 2 4 5v6q0 7 8 11 8-4 8-11V5z M9 12l2 2 4-5',
  image: 'M3 3h18v18H3z M3 17l5-5 4 4 5-6 4 5 M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0',
  expand: 'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  fit: 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5 M7 8h10v8H7z',
  sliders:
    'M3 7h4m4 0h10M3 17h10m4 0h4 M11 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  branch:
    'M6 3v14m0 0c0-8 12-2 12-10 M8 19a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M20 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  folder: 'M3 5h7l2 3h9v12H3z',
  copy: 'M8 8h13v13H8z M15 4V3H3v12h1',
  monitor: 'M3 4h18v13H3z M12 17v4m-4 0h8',
  linux: 'M4 5h16v14H4z M7 9l3 3-3 3m6 0h4',
  apple: 'M16 2q0 3-4 4 0-3 4-4 M20 9q-3-4-8-1C4 4 1 14 8 21q1 1 4 0c3-1 4 4 8-4q-6-4 0-8',
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  for (const [key, value] of Object.entries({
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 1.7,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    'aria-hidden': true,
  }))
    svg.setAttribute(key, value)
  const path = document.createElementNS(svg.namespaceURI, 'path')
  path.setAttribute('d', paths[name])
  svg.append(path)
  return svg
}
for (const el of document.querySelectorAll('[data-icon]')) el.prepend(icon(el.dataset.icon))

const samples = Object.entries({ Twilight: 285228, Glacier: 239222, Ember: 239196, Orbit: 251440 }).map(
  ([name, size]) => ({
    name: name + '.webp',
    type: 'image/webp',
    size,
    src: 'examples/' + name + '.webp',
    folder: 'site/examples',
  }),
)
const files = []
let selected,
  format = 'Raw',
  zoom = 1,
  fitted = true
const settings = { repo: '', branch: 'main' }
const bytes = (n) =>
  n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB'
function folderFor(file) {
  const type = file.type.split('/')[0]
  if (type === 'image') return 'uploads/images'
  if (type === 'audio' || type === 'video') return 'uploads/' + type
  if (/\.(pdf|docx?|xlsx?|pptx?)$/i.test(file.name)) return 'uploads/docs'
  if (/\.(json|csv|ya?ml)$/i.test(file.name)) return 'uploads/data'
  if (/\.(zip|tar|gz|7z|rar)$/i.test(file.name)) return 'uploads/archives'
  if (/\.(js|py|sh|ts)$/i.test(file.name)) return 'uploads/scripts'
  return type === 'text' || /\.md$/i.test(file.name) ? 'uploads/documents' : 'uploads/other'
}
function row(entry) {
  const container = document.createElement('div')
  container.className = 'row'
  const choose = document.createElement('button')
  choose.onclick = () => select(entry)
  const active = selected === entry
  choose.setAttribute('aria-pressed', active)
  const thumb = document.createElement(entry.type.startsWith('image/') ? 'img' : 'span')
  thumb.className = 'thumb'
  if (thumb.tagName === 'IMG') {
    thumb.src = entry.src
    thumb.alt = ''
  } else thumb.append(icon('files'))
  const desc = document.createElement('span')
  const name = document.createElement('b'),
    size = document.createElement('small')
  name.textContent = entry.name
  size.textContent = bytes(entry.size)
  desc.append(name, size)
  choose.append(thumb, desc)
  container.append(choose)
  if (entry.file) {
    const remove = document.createElement('button')
    remove.className = 'icon'
    remove.setAttribute('aria-label', 'Remove ' + entry.name)
    remove.append(icon('close'))
    remove.onclick = () => {
      files.splice(files.indexOf(entry), 1)
      URL.revokeObjectURL(entry.src)
      if (active) select(files[0] || samples[0])
      else renderFiles()
    }
    container.append(remove)
  } else if (active) {
    const check = icon('check')
    check.classList.add('check')
    choose.append(check)
  }
  return container
}
function renderFiles() {
  $('count').textContent = files.length + samples.length
  $('queue').replaceChildren(...files.map(row))
  $('examples').replaceChildren(...samples.map(row))
}

function resize() {
  const img = $('content').querySelector('img')
  if (!img?.naturalWidth) return
  const view = $('viewport')
  if (fitted)
    zoom = Math.min(
      1,
      (view.clientWidth * (view.clientWidth < 500 ? 0.87 : 0.82)) / img.naturalWidth,
      Math.max(1, view.clientHeight - 140) / img.naturalHeight,
    )
  $('content').style.width = img.naturalWidth * zoom + 'px'
  $('scale').textContent = Math.max(1, Math.round(zoom * 100)) + '%'
  view.scrollLeft = (view.scrollWidth - view.clientWidth) / 2
  view.scrollTop = (view.scrollHeight - view.clientHeight) / 2
}
new ResizeObserver(resize).observe($('viewport'))
function setZoom(value) {
  fitted = !value
  if (value) zoom = Math.min(5, Math.max(0.01, value))
  resize()
}
$('minus').onclick = () => setZoom(zoom / 1.25)
$('zoom').onclick = () => setZoom(zoom * 1.25)
$('fit').onclick = () => setZoom()
$('scale').onclick = () => setZoom(1)
function expand() {
  const full = document.body.classList.toggle('expanded')
  $('expand').title = full ? 'Exit Preview' : 'Expand Preview'
  $('expand').setAttribute('aria-label', $('expand').title)
  document.querySelectorAll('aside,header,footer').forEach((el) => (el.inert = full))
}
$('expand').onclick = expand
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && document.body.classList.contains('expanded')) expand()
})

function preview(entry) {
  const content = $('content')
  content.className = ''
  content.style.width = ''
  content.replaceChildren()
  $('pixels').hidden = $('dimensions').hidden = document.querySelector('.tools').hidden = true
  function fallback() {
    const box = document.createElement('div')
    box.className = 'generic'
    box.append(icon('files'), entry.name, 'Preview unavailable')
    content.replaceChildren(box)
  }
  const type = entry.type.split('/')[0]
  if (type === 'image') {
    const img = new Image()
    img.alt = entry.name
    img.onload = () => {
      if (!img.isConnected) return
      content.className = 'picture'
      for (const [x, y] of [
        [0, 0],
        [0, 100],
        [100, 0],
        [100, 100],
      ]) {
        const handle = document.createElement('i')
        handle.className = 'handle'
        handle.style.left = 'calc(' + x + '% - 4px)'
        handle.style.top = 'calc(' + y + '% - 4px)'
        content.append(handle)
      }
      $('pixels').textContent = img.naturalWidth + ' × ' + img.naturalHeight + ' px'
      $('pixels').hidden = $('dimensions').hidden = document.querySelector('.tools').hidden = false
      setZoom()
    }
    img.onerror = () => {
      if (img.isConnected) fallback()
    }
    content.append(img)
    img.src = entry.src
  } else if (type === 'video' || type === 'audio') {
    const media = document.createElement(type)
    media.controls = true
    media.src = entry.src
    media.onerror = () => {
      if (media.isConnected) fallback()
    }
    content.append(media)
  } else if (type === 'text' || /\.(md|json|csv|py|ts|js|sh)$/i.test(entry.name)) {
    const pre = document.createElement('pre')
    content.append(pre)
    entry.file
      .slice(0, 65536)
      .text()
      .then((text) => {
        pre.textContent = text + (entry.size > 65536 ? '\n… (preview truncated)' : '')
      })
      .catch(() => {
        if (pre.isConnected) fallback()
      })
  } else fallback()
}
function select(entry) {
  selected = entry
  renderFiles()
  const title = document.createElement('span')
  title.textContent = entry.name
  $('current').replaceChildren(icon(entry.type.startsWith('image/') ? 'image' : 'files'), title)
  $('save').href = entry.src
  $('save').download = entry.name
  $('kind').textContent = entry.type === 'image/webp' ? 'WebP Image' : entry.type || 'File'
  $('size').textContent = bytes(entry.size)
  $('repo').value = entry.file ? settings.repo : 'deathrashed/gupload'
  $('branch').value = entry.file ? settings.branch : 'main'
  $('folder').value = entry.folder
  for (const id of ['repo', 'branch', 'folder']) $(id).readOnly = !entry.file
  $('status').textContent = entry.file ? 'Local File · Not Uploaded' : 'Sample File'
  preview(entry)
  links()
}
function add(list) {
  const added = Array.from(list, (file) => ({
    file,
    name: file.name,
    size: file.size,
    type: file.type,
    folder: folderFor(file),
    src: URL.createObjectURL(file),
  }))
  if (!added.length) return
  files.unshift(...added)
  select(added[0])
}
$('drop').onclick = $('plus').onclick = () => $('picker').click()
$('picker').onchange = (e) => {
  add(e.target.files)
  e.target.value = ''
}
document.ondragover = (e) => {
  e.preventDefault()
  document.body.classList.add('drag')
}
document.ondragleave = (e) => {
  if (!e.relatedTarget) document.body.classList.remove('drag')
}
document.ondrop = (e) => {
  e.preventDefault()
  document.body.classList.remove('drag')
  if (!$('modal').open) add(e.dataTransfer.files)
}

const encode = (value) =>
  encodeURIComponent(value).replace(/[!'()*]/g, (c) => '%' + c.charCodeAt(0).toString(16).toUpperCase())
function links() {
  const repo = $('repo').value.trim(),
    branch = $('branch').value.trim()
  const folder = $('folder')
    .value.trim()
    .replace(/^\/+|\/+$/g, '')
  const parts = folder ? folder.split('/') : []
  const { name, file, size, type } = selected
  const tooLarge = size > 25 * 1024 * 1024
  const image = type.startsWith('image/')
  let error = ''
  if (!/^[\w-]+\/[\w.-]+$/.test(repo) || /^\.+$/.test(repo.split('/')[1]))
    error = 'Enter a repository as owner/name.'
  else if (
    !/^[\w-][\w./-]*$/.test(branch) ||
    branch.startsWith('-') ||
    branch.includes('..') ||
    branch.endsWith('.') ||
    branch.split('/').some((x) => !x || x.startsWith('.') || x.endsWith('.lock'))
  )
    error = 'Enter a valid branch name.'
  else if (
    [...parts, name].some(
      (x) => !x || x === '.' || x === '..' || x.includes('\\') || /[\x00-\x1f]/.test(x),
    )
  )
    error = 'Use a valid repository path.'
  const directory = [repo, branch.split('/').map(encode).join('/'), ...parts.map(encode)].join('/')
  const raw = 'https://raw.githubusercontent.com/' + directory + '/' + encode(name)
  const cdn =
    'https://cdn.jsdelivr.net/gh/' +
    repo +
    '@' +
    encode(branch) +
    '/' +
    [...parts, name].map(encode).join('/')
  const label = name.replace(/[\\[\]`*_<>]/g, '\\$&')
  const html = name
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
  const formats = {
    Raw: raw,
    CDN: cdn,
    Markdown: (image ? '!' : '') + '[' + label + '](' + raw + ')',
    HTML: image
      ? '<img src="' + raw + '" alt="' + html + '">'
      : '<a href="' + raw + '">' + html + '</a>',
  }
  $('result').textContent = error || formats[format]
  $('copy').disabled = !!error
  $('publish').hidden = !file
  $('publish').disabled = !!error || tooLarge
  $('note').textContent = !file
    ? 'Sample hosted on GitHub. Add your own files to plan an upload.'
    : tooLarge
      ? 'Over GitHub’s 25 MiB browser limit. Use the desktop app.'
      : 'Planned link. Select this file again on GitHub to publish it.'
  $('openGit').href = 'https://github.com/' + repo + '/upload/' + directory.slice(repo.length + 1)
  $('target').textContent = repo + ' · ' + branch + ' / ' + [...parts, name].join('/')
}
for (const id of ['repo', 'branch', 'folder']) {
  $(id).oninput = () => {
    if (id === 'folder') selected.folder = $(id).value
    else settings[id] = $(id).value
    links()
  }
}
$('formats').onclick = (e) => {
  if (e.target.tagName !== 'BUTTON') return
  format = e.target.textContent
  for (const btn of $('formats').children) btn.setAttribute('aria-pressed', btn === e.target)
  links()
}
let timer
async function copy(text) {
  const output = $('modal').open ? $('feedback') : $('toast')
  clearTimeout(timer)
  try {
    await navigator.clipboard.writeText(text)
    output.textContent = 'Copied to Clipboard'
  } catch {
    output.textContent = 'Clipboard unavailable. Select and copy the text manually.'
  }
  timer = setTimeout(() => (output.textContent = ''), 2500)
}
$('copy').onclick = () => copy($('result').textContent)
$('copyCommands').onclick = () => copy($('commands').textContent)

function show(panel, title) {
  $('title').textContent = title
  for (const id of ['setup', 'help', 'confirm']) $(id).hidden = id !== panel
  $('feedback').textContent = $('toast').textContent = ''
  $('modal').showModal()
}
$('close').onclick = () => $('modal').close()
$('guide').onclick = () => show('help', 'Workspace Guide')
$('publish').onclick = () => show('confirm', 'Continue on GitHub')
$('install').onclick = $('platform').onclick = () => show('setup', 'Get gupload')
function platform(mac) {
  const os = mac ? 'macOS' : 'Linux'
  $('linux').setAttribute('aria-pressed', !mac)
  $('macos').setAttribute('aria-pressed', mac)
  $('platform').replaceChildren(icon('monitor'), mac ? 'macOS · Finder' : 'Linux · Dolphin')
  $('integration').textContent = mac ? 'Finder Quick Actions' : 'Dolphin Service Menu'
  $('actions').textContent = mac
    ? 'Right-click a file in Finder and choose Quick Actions → Gupload (Plan) for a preview. Gupload (Options) asks before uploading. Gupload alone uploads immediately.'
    : 'Right-click a file in Dolphin and choose GUpload → Preview or Upload with options. The dialogs require Zenity or KDialog.'
  const archive = 'gupload-0.1.0-' + os.toLowerCase() + '.tar.gz'
  $('download').replaceChildren(icon('download'), 'Download for ' + os + ' · v0.1.0')
  $('download').href = 'https://github.com/deathrashed/gupload/releases/download/v0.1.0/' + archive
  $('commands').textContent = 'tar -xzf ' + archive + '\ncd gupload-0.1.0\n./install.sh'
}
$('linux').onclick = () => platform(false)
$('macos').onclick = () => platform(true)
platform(/mac/i.test(navigator.userAgentData?.platform || navigator.platform))
select(samples[0])
