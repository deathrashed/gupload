'use strict'
let cancelExport, clipURL
function stopEditing() {
  cancelExport?.()
  if (clipURL) URL.revokeObjectURL(clipURL)
  clipURL = null
  $('editor').hidden = true
  $('editor').replaceChildren()
}
function toolsFor(title) {
  $('editor').hidden = false
  $('editor').replaceChildren(el('h3', title))
}
function action(label, fn, primary = false) {
  const button = el('button', label, primary ? 'primary wide' : 'secondary')
  button.onclick = fn
  $('editor').append(button)
  return button
}
function input(label, type, value, min, max, step = 1) {
  const box = el('label', label)
  const field = el('input')
  Object.assign(field, { type, value, min, max, step })
  if (type === 'range') box.append(el('b'))
  box.append(field)
  $('editor').append(box)
  return field
}
function exportName(suffix) {
  return current.name.replace(/\.[^.]+$/, '') + '-' + suffix
}
function imageEditor(img) {
  const canvas = el('canvas')
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  let angle = 0,
    flip = 1
  toolsFor('Adjustments')
  canvas.setAttribute('aria-label', img.alt)
  canvas.setAttribute('role', 'img')
  const crop = input('Center Crop', 'range', 100, 10, 100)
  const brightness = input('Brightness', 'range', 100, 0, 200)
  const contrast = input('Contrast', 'range', 100, 0, 200)
  const frame = input('Frame Width', 'range', 0, 0, 80)
  const color = input('Frame Color', 'color', '#bf97ff', '', '')
  const remove = action('Remove Background', () => {
    const on = remove.getAttribute('aria-pressed') !== 'true'
    remove.setAttribute('aria-pressed', on)
    tolerance.parentNode.hidden = !on
    draw()
  })
  const tolerance = input('Background Tolerance', 'range', 28, 0, 150)
  tolerance.parentNode.hidden = true
  remove.title = 'Clear connected background colors from the four corners'
  const hint = el('p', 'Removes matching colors connected to the corners. Best with a plain backdrop.')
  $('editor').append(hint)
  function draw() {
    const w = (img.naturalWidth * crop.value) / 100,
      h = (img.naturalHeight * crop.value) / 100
    canvas.width = Math.max(1, Math.round(angle % 2 ? h : w))
    canvas.height = Math.max(1, Math.round(angle % 2 ? w : h))
    ctx.translate(canvas.width / 2, canvas.height / 2)
    ctx.rotate((angle * Math.PI) / 2)
    ctx.scale(flip, 1)
    ctx.filter = 'brightness(' + brightness.value + '%) contrast(' + contrast.value + '%)'
    ctx.drawImage(
      img,
      (img.naturalWidth - w) / 2,
      (img.naturalHeight - h) / 2,
      w,
      h,
      -w / 2,
      -h / 2,
      w,
      h,
    )
    const cutout = remove.getAttribute('aria-pressed') === 'true'
    if (cutout) clearCorners(ctx, tolerance.valueAsNumber)
    const border = frame.valueAsNumber
    if (border) {
      ctx.resetTransform()
      ctx.filter = 'none'
      ctx.lineWidth = 2 * border
      ctx.strokeStyle = color.value
      ctx.strokeRect(0, 0, canvas.width, canvas.height)
    }
    frame.parentNode.querySelector('b').textContent = border + ' px'
    tolerance.parentNode.querySelector('b').textContent = tolerance.value
    const native =
      !cutout &&
      !border &&
      angle === 0 &&
      flip === 1 &&
      crop.valueAsNumber === 100 &&
      brightness.valueAsNumber === 100 &&
      contrast.valueAsNumber === 100 &&
      /\.(gif|svg|webp)$/i.test(img.alt)
    const visual = native ? img : canvas
    if (!visual.isConnected) $('stage').replaceChildren(visual)
    fitCanvas(zoom)
    $('dimensions').textContent = canvas.width + ' × ' + canvas.height + ' px'
    for (const input of [crop, brightness, contrast])
      input.parentNode.querySelector('b').textContent = input.value + '%'
  }
  frame.oninput =
    color.oninput =
    tolerance.oninput =
    crop.oninput =
    brightness.oninput =
    contrast.oninput =
      draw
  action('Rotate Right', () => {
    angle = (angle + 1) % 4
    draw()
  })
  action('Flip', () => {
    flip = -flip
    draw()
  })
  action('Reset', () => {
    angle = 0
    flip = 1
    frame.value = 0
    color.value = '#bf97ff'
    remove.setAttribute('aria-pressed', false)
    tolerance.value = 28
    tolerance.parentNode.hidden = true
    crop.value = brightness.value = contrast.value = 100
    draw()
  })
  action(
    'Export PNG',
    () => {
      const name = exportName('edited.png')
      try {
        canvas.toBlob((blob) => {
          if (blob) saveBlob(blob, name)
          else $('message').textContent = 'Unable to export this image.'
        })
      } catch {
        $('message').textContent = 'Unable to export this image.'
      }
    },
    true,
  )
  draw()
}
// Only clear connected regions, preserving similar colors inside the subject.
function clearCorners(ctx, tolerance) {
  const { width: w, height: h } = ctx.canvas
  const image = ctx.getImageData(0, 0, w, h),
    data = image.data
  const queue = new Uint32Array(w * h)
  for (const seed of [0, w - 1, w * (h - 1), w * h - 1]) {
    const [r, g, b] = data.subarray(seed * 4, seed * 4 + 3)
    let tail = 0
    function visit(p) {
      const i = 4 * p
      if (
        !data[i + 3] ||
        Math.max(Math.abs(data[i] - r), Math.abs(data[i + 1] - g), Math.abs(data[i + 2] - b)) > tolerance
      )
        return
      data[i + 3] = 0
      queue[tail++] = p
    }
    visit(seed)
    for (let j = 0; j < tail; j++) {
      const p = queue[j]
      if (p % w) visit(p - 1)
      if (p % w !== w - 1) visit(p + 1)
      if (p >= w) visit(p - w)
      if (p < w * (h - 1)) visit(p + w)
    }
  }
  ctx.putImageData(image, 0, 0)
}
function clipEditor(player) {
  toolsFor('Trim Clip')
  const video = player.tagName === 'VIDEO'
  const duration = player.duration
  const start = input('Start (seconds)', 'number', 0, 0, duration, 0.01)
  const end = input('End (seconds)', 'number', duration.toFixed(2), 0, duration, 0.01)
  const here = () => Math.min(duration, player.currentTime).toFixed(2)
  const sync = () => {
    markRange(start.valueAsNumber, end.valueAsNumber)
    $('trimStart').value = start.value
    $('trimEnd').value = end.value
  }
  for (const [handle, field] of [
    [$('trimStart'), start],
    [$('trimEnd'), end],
  ]) {
    handle.max = duration.toFixed(2)
    handle.oninput = () => {
      const t =
        handle === $('trimStart')
          ? Math.max(0, Math.min(handle.valueAsNumber, end.valueAsNumber - 0.01))
          : Math.min(duration, Math.max(handle.valueAsNumber, start.valueAsNumber + 0.01))
      field.value = t.toFixed(2)
      sync()
    }
    handle.onchange = () => {
      player.currentTime = field.valueAsNumber
    }
  }
  start.oninput = end.oninput = sync
  action('Set Start', () => {
    start.value = here()
    sync()
  })
  action('Set End', () => {
    end.value = here()
    sync()
  })
  action('Reset', () => {
    start.value = 0
    end.value = duration.toFixed(2)
    sync()
  })
  sync()
  start.onchange = () => {
    if (start.value) player.currentTime = start.valueAsNumber
  }
  end.onchange = () => {
    if (end.value) player.currentTime = end.valueAsNumber
  }
  const mime = video ? 'video/webm' : 'audio/webm'
  const capture = player.captureStream || player.mozCaptureStream
  const note = el(
    'p',
    'Export runs in real time. Keep this window active until the WebM download starts.',
  )
  $('editor').append(note)
  if (!capture || !window.MediaRecorder?.isTypeSupported(mime)) {
    note.textContent = 'Clip export requires a browser with WebM recording, such as desktop Chrome.'
    return
  }
  const button = action('Export Clip', () => record(), true)
  if (!video) reelEditor(player, () => start.valueAsNumber, record)
  async function record(reel) {
    const a = start.valueAsNumber,
      b = Math.min(end.valueAsNumber, duration)
    if (!Number.isFinite(a + b) || a < 0 || a >= b || end.valueAsNumber > duration + 0.01) {
      $('message').textContent = 'Choose a start before the end, within this file.'
      return
    }
    const name = exportName(reel ? 'reel.webm' : 'clip.webm')
    const parts = []
    let recorder,
      interval,
      stream,
      canceled = false
    const controller = new AbortController()
    function waitFor(event) {
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(Error('Media timed out')), 15000)
        player.addEventListener(
          event,
          () => {
            clearTimeout(timer)
            resolve()
          },
          { once: true, signal: controller.signal },
        )
        controller.signal.onabort = () => {
          clearTimeout(timer)
          reject(Error('Canceled'))
        }
      })
    }
    const finish = () => {
      controller.abort()
      clearInterval(interval)
      player.pause()
      if (recorder?.state === 'recording') recorder.stop()
      stream?.getTracks().forEach((track) => track.stop())
      cancelExport = null
      lockExport(false)
      button.disabled = start.disabled = end.disabled = false
    }
    const fail = () => {
      canceled = true
      finish()
      $('message').textContent = 'Export failed. Try the original download.'
    }
    cancelExport = () => {
      canceled = true
      finish()
    }
    button.disabled = start.disabled = end.disabled = true
    lockExport(true)
    $('message').textContent = 'Preparing clip…'
    try {
      player.pause()
      player.playbackRate = 1
      if (!clipURL && !current.local) {
        const cached = player.currentSrc.includes('/streams/')
        const preview = { src: player.currentSrc }
        let source
        try {
          const usePreview = cached && !player.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"')
          source = await getFile(usePreview ? preview : current, controller.signal)
        } catch (error) {
          if (!cached || canceled) throw error
          source = await getFile(preview, controller.signal)
        }
        if (canceled) return
        clipURL = URL.createObjectURL(source)
        player.onloadedmetadata = null
        player.src = clipURL
        await waitFor('loadedmetadata')
      }
      player.currentTime = a
      if (player.seeking) await waitFor('seeked')
      if (canceled) return
      stream = capture.call(player)
      if (reel) {
        if (!stream.getAudioTracks().length) throw Error('No audio')
        stream.addTrack(reel.captureStream(30).getVideoTracks()[0])
      }
      recorder = new MediaRecorder(
        stream,
        reel ? { mimeType: 'video/webm', videoBitsPerSecond: 1800000 } : { mimeType: mime },
      )
      recorder.ondataavailable = (event) => {
        if (event.data.size) parts.push(event.data)
      }
      recorder.onerror = fail
      recorder.onstop = () => {
        if (canceled) return
        if (!parts.length) return fail()
        saveBlob(new Blob(parts, { type: recorder.mimeType }), name)
        $('message').textContent = (reel ? 'Reel' : 'Clip') + ' exported.'
      }
      recorder.start()
      await player.play()
      if (canceled) return
      interval = setInterval(() => {
        if (player.error) return fail()
        if (player.ended || player.currentTime >= b) {
          finish()
          return
        }
        $('message').textContent =
          'Exporting · ' + Math.round((100 * (player.currentTime - a)) / (b - a)) + '%'
      }, 40)
    } catch {
      if (!canceled) fail()
    }
  }
}
function textEditor(pre) {
  toolsFor('Text Editor')
  const text = el('textarea')
  text.value = drafts.get(current.path) ?? pre.textContent
  text.oninput = () => drafts.set(current.path, text.value)
  action('Reset', () => {
    drafts.delete(current.path)
    text.value = pre.textContent
  })
  text.setAttribute('aria-label', 'Edit Text')
  $('stage').replaceChildren(text)
  action(
    'Export Text',
    () => {
      const name = current.name.replace(/(\.[^.]+)?$/, '-edited$1')
      saveBlob(new Blob([text.value], { type: 'text/plain;charset=utf-8' }), name)
    },
    true,
  )
}
const drafts = new Map()
function lockExport(locked) {
  for (const id of [
    'play',
    'trimStart',
    'trimEnd',
    'playhead',
    'rewind',
    'rate',
    'repeat',
    'sort',
    'search',
    'local',
    'mute',
    'volume',
    'refresh',
    'gallery',
    'grid',
    'list',
    'next',
    'prev',
  ])
    $(id).disabled = locked
  $('editor').inert = locked
  $('scroll').inert = $('sidebar').inert = locked
  $('cancel').hidden = !locked
  if (!locked) {
    $('prev').disabled = $('next').disabled = visible.length < 2
    $('rate').value = '1'
  }
}
$('cancel').onclick = () => {
  cancelExport?.()
  $('message').textContent = 'Export canceled.'
}
