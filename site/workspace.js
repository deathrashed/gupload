'use strict'
const files = []
let selected,
  format = 'Raw',
  zoom = 1,
  fitted = true
const destination = new URLSearchParams(location.search).get('folder')
const settings = { repo: 'deathrashed/gupload', branch: 'main' }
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
      if (active) select(files[0])
      else renderFiles()
    }
    container.append(remove)
  }
  return container
}
function renderFiles() {
  $('count').textContent = files.length
  $('queue').replaceChildren(...files.map(row))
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
  $('empty').hidden = !!entry
  for (const el of document.querySelectorAll('.inspector section,#save,#expand,#viewport'))
    el.hidden = !entry
  if (!entry) {
    $('current').textContent = 'Upload'
    $('content').replaceChildren()
    $('status').textContent = 'No Files Selected'
    document.querySelector('.tools').hidden = true
    return
  }
  const title = document.createElement('span')
  title.textContent = entry.name
  $('current').replaceChildren(icon(entry.type.startsWith('image/') ? 'image' : 'files'), title)
  $('save').href = entry.src
  $('save').download = entry.name
  $('kind').textContent = entry.type === 'image/webp' ? 'WebP Image' : entry.type || 'File'
  $('size').textContent = bytes(entry.size)
  $('repo').value = settings.repo
  $('branch').value = settings.branch
  $('folder').value = entry.folder
  $('status').textContent = 'Local File · Not Uploaded'
  preview(entry)
  links()
}
function add(list) {
  const added = Array.from(list, (file) => ({
    file,
    name: file.name,
    size: file.size,
    type: file.type,
    folder:
      destination?.startsWith('uploads/') || destination === 'uploads' ? destination : folderFor(file),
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
  const formats = linkFormats(name, image, raw, cdn)
  $('result').textContent = error || formats[format]
  $('copy').disabled = !!error
  $('publish').hidden = !file
  $('publish').disabled = !!error || tooLarge
  $('note').textContent = tooLarge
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
$('copy').onclick = () => copy($('result').textContent)
$('publish').onclick = () => show('confirm', 'Continue on GitHub')
$('empty').onclick = $('drop').onclick
select()
