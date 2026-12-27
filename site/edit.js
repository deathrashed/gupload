'use strict'
let cancelExport, clipURL
function stopEditing() {
  cancelExport?.()
  if (clipURL) URL.revokeObjectURL(clipURL)
  clipURL = null
  $('editor').hidden = true
  $('sharing').hidden = false
  $('editor').replaceChildren()
  $('edit').replaceChildren(icon('edit'), 'Edit')
  $('prev').disabled = $('next').disabled = false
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
  box.append(field)
  $('editor').append(box)
  return field
}
function exportName(suffix) {
  return current.name.replace(/\.[^.]+$/, '') + '-' + suffix
}
function imageEditor(img) {
  const canvas = el('canvas')
  const ctx = canvas.getContext('2d')
  let angle = 0,
    flip = 1
  $('stage').replaceChildren(canvas)
  const crop = input('Center Crop', 'range', 100, 10, 100)
  const brightness = input('Brightness', 'range', 100, 0, 200)
  const contrast = input('Contrast', 'range', 100, 0, 200)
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
    $('message').textContent = canvas.width + ' × ' + canvas.height + ' px'
  }
  crop.oninput = brightness.oninput = contrast.oninput = draw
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
function clipEditor(player) {
  player.preload = 'auto'
  player.pause()
  const video = player.tagName === 'VIDEO'
  const duration = player.duration
  const start = input('Start (seconds)', 'number', 0, 0, duration, 0.01)
  const end = input('End (seconds)', 'number', duration.toFixed(2), 0, duration, 0.01)
  const here = () => Math.min(duration, player.currentTime).toFixed(2)
  action('Set Start', () => (start.value = here()))
  action('Set End', () => (end.value = here()))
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
  const button = action(
    'Export Clip',
    async () => {
      const a = start.valueAsNumber,
        b = Math.min(end.valueAsNumber, duration)
      if (!Number.isFinite(a + b) || a < 0 || a >= b || end.valueAsNumber > duration + 0.01) {
        $('message').textContent = 'Choose a start before the end, within this file.'
        return
      }
      const name = exportName('clip.webm')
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
        player.controls = true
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
      player.controls = false
      $('message').textContent = 'Preparing clip…'
      try {
        player.pause()
        player.playbackRate = 1
        if (!clipURL) {
          const source = await getFile(current, controller.signal)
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
        recorder = new MediaRecorder(stream, { mimeType: mime })
        recorder.ondataavailable = (event) => {
          if (event.data.size) parts.push(event.data)
        }
        recorder.onerror = fail
        recorder.onstop = () => {
          if (canceled) return
          if (!parts.length) return fail()
          saveBlob(new Blob(parts, { type: mime }), name)
          $('message').textContent = 'Clip exported.'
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
    },
    true,
  )
}
function textEditor(pre) {
  const text = el('textarea')
  text.value = pre.textContent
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
$('edit').onclick = () => {
  if (!$('editor').hidden) {
    openFile(current)
    return
  }
  $('edit').textContent = 'Done'
  $('editor').hidden = false
  $('sharing').hidden = true
  $('prev').disabled = $('next').disabled = true
  $('message').textContent = ''
  const source = $('stage').lastElementChild
  if (source.tagName === 'IMG') imageEditor(source)
  else if (source.tagName === 'PRE') textEditor(source)
  else clipEditor(source)
}
