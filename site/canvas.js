'use strict'
const stage = $('stage')
let zoom = 0,
  dragging,
  player,
  clipStart,
  clipEnd

function pressed(id, on) {
  $(id).setAttribute('aria-pressed', String(on))
}
function toggleIcon(id, label, path) {
  const button = $(id)
  button.setAttribute('aria-label', label)
  button.title = label
  button.replaceChildren(icon(path))
}
function panMode(on) {
  pressed('pointer', !on)
  pressed('hand', on)
  stage.classList.toggle('pan', on)
}
function resetCanvas() {
  player = null
  $('transport').hidden = true
  $('dimensions').textContent = ''
  $('scale').textContent = 'Fit'
  for (const id of ['scale', 'larger', 'smaller', 'fitView', 'hand']) $(id).disabled = true
  zoom = 0
  panMode(false)
}
function fitCanvas(factor = 0) {
  const visual = stage.querySelector('canvas,img,video')
  if (!visual || !stage.clientWidth) return
  const width = visual.videoWidth || visual.naturalWidth || visual.width
  const height = visual.videoHeight || visual.naturalHeight || visual.height
  if (!width || !height) return
  const fit = Math.min((stage.clientWidth - 38) / width, (stage.clientHeight - 38) / height)
  zoom = factor
  const scale = Math.max(0.01, Math.min(factor || fit, 8))
  visual.style.width = Math.round(width * scale) + 'px'
  visual.style.height = Math.round(height * scale) + 'px'
  $('scale').textContent = Math.round(100 * scale) + '%'
  $('dimensions').textContent = width + ' × ' + height + ' px'
  for (const id of ['scale', 'larger', 'smaller', 'fitView', 'hand']) $(id).disabled = false
  stage.scrollLeft = (stage.scrollWidth - stage.clientWidth) / 2
  stage.scrollTop = (stage.scrollHeight - stage.clientHeight) / 2
}
new ResizeObserver(() => fitCanvas(zoom)).observe(stage)
$('larger').onclick = () => fitCanvas(Math.min(8, parseFloat($('scale').textContent) / 80))
$('smaller').onclick = () => fitCanvas(Math.max(0.01, parseFloat($('scale').textContent) / 125))
$('fitView').onclick = () => fitCanvas()
$('scale').onclick = () => fitCanvas(zoom === 1 ? 0 : 1)
$('pointer').onclick = () => panMode(false)
$('hand').onclick = () => panMode(true)
$('dots').onclick = () => pressed('dots', !stage.classList.toggle('plain'))
pressed('dots', true)
$('focus').onclick = () => {
  const full = document.body.classList.toggle('focused')
  pressed('focus', full)
  toggleIcon('focus', full ? 'Exit Focus' : 'Expand Canvas', full ? 'fit' : 'expand')
}
stage.onpointerdown = (e) => {
  if (!stage.classList.contains('pan')) return
  stage.setPointerCapture(e.pointerId)
  dragging = [e.clientX + stage.scrollLeft, e.clientY + stage.scrollTop]
  e.preventDefault()
}
stage.onpointermove = (e) => {
  if (!dragging) return
  stage.scrollLeft = dragging[0] - e.clientX
  stage.scrollTop = dragging[1] - e.clientY
}
stage.onlostpointercapture = () => (dragging = null)
stage.ondragstart = (e) => e.preventDefault()

function markRange(a, b) {
  if (!player) return
  clipStart = Math.max(0, Math.min(a || 0, player.duration))
  clipEnd = Math.min(b || 0, player.duration)
  $('range').style.left = (100 * clipStart) / player.duration + '%'
  $('range').style.width = Math.max(0, (100 * (clipEnd - clipStart)) / player.duration) + '%'
}
function updateTime() {
  const t = player.currentTime
  if (
    !cancelExport &&
    !player.paused &&
    $('repeat').getAttribute('aria-pressed') === 'true' &&
    clipEnd > clipStart &&
    t >= clipEnd
  ) {
    player.currentTime = clipStart
  }
  $('playhead').value = t
  $('now').textContent = clock(t)
}
function videoOrAudioReady(media) {
  if (!Number.isFinite(media.duration) || media.duration <= 0) return false
  player = media
  media.controls = false
  $('transport').hidden = false
  $('length').textContent = '/ ' + clock(media.duration)
  $('playhead').max = media.duration
  $('rate').value = '1'
  media.volume = Number($('volume').value)
  media.muted = $('volume').value === '0'
  pressed('repeat', false)
  toggleIcon('play', 'Play', 'play')
  toggleIcon('mute', media.muted ? 'Unmute' : 'Mute', media.muted ? 'silent' : 'sound')
  $('ticks').replaceChildren(
    ...Array.from({ length: 7 }, (_, i) => el('span', clock((media.duration * i) / 6))),
  )
  media.onplay = () => {
    if (player === media) toggleIcon('play', 'Pause', 'pause')
  }
  media.onpause = () => {
    if (player === media) toggleIcon('play', 'Play', 'play')
  }
  media.ontimeupdate = () => {
    if (player === media) updateTime()
  }
  media.onended = () => {
    if (
      player === media &&
      !cancelExport &&
      $('repeat').getAttribute('aria-pressed') === 'true' &&
      clipEnd > clipStart
    ) {
      media.currentTime = clipStart
      playPause()
    }
  }
  media.onclick = () => {
    if (!stage.classList.contains('pan')) playPause()
  }
  updateTime()
  fitCanvas()
  return true
}
function playPause() {
  if (!player || cancelExport) return
  if (!player.paused) {
    player.pause()
    return
  }
  if (
    $('repeat').getAttribute('aria-pressed') === 'true' &&
    (player.currentTime < clipStart || player.currentTime >= clipEnd)
  )
    player.currentTime = clipStart
  player.play().catch(() => {
    if (player?.error) $('message').textContent = 'Unable to start playback.'
  })
}
$('play').onclick = playPause
$('rewind').onclick = () => {
  player.currentTime = clipStart
}
$('playhead').oninput = () => {
  player.currentTime = $('playhead').valueAsNumber
}
$('repeat').onclick = () => {
  const loop = $('repeat').getAttribute('aria-pressed') !== 'true'
  pressed('repeat', loop)
  if (loop) player.currentTime = clipStart
}
$('rate').onchange = () => {
  player.playbackRate = Number($('rate').value)
}
$('volume').oninput = () => {
  player.volume = $('volume').valueAsNumber
  player.muted = !player.volume
  toggleIcon('mute', player.muted ? 'Unmute' : 'Mute', player.muted ? 'silent' : 'sound')
}
$('mute').onclick = () => {
  if (!player.volume) {
    $('volume').value = 1
    player.volume = 1
  }
  player.muted = !player.muted
  toggleIcon('mute', player.muted ? 'Unmute' : 'Mute', player.muted ? 'silent' : 'sound')
}
