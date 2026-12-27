'use strict'
function reelEditor(audio, startTime, record) {
  const editor = $('editor')
  editor.append(
    el('h3', 'Reel Maker'),
    el(
      'p',
      'Choose artwork, mark a section above and preview with Play. Exports a vertical 720 × 1280 video.',
    ),
  )
  const label = el('label', 'Cover Art', 'artPicker')
  const picker = el('input')
  picker.type = 'file'
  picker.accept = 'image/*'
  label.append(picker)
  const libraryArt = el('select')
  libraryArt.setAttribute('aria-label', 'Library Artwork')
  libraryArt.append(new Option('Choose From Images', ''))
  for (const file of library.filter((f) => f.type === 'image'))
    libraryArt.append(new Option(file.name, file.src))
  editor.append(label, libraryArt)
  const speed = input('Spin Speed', 'range', 5, -15, 15)
  const width = input('Frame Width', 'range', 6, 0, 30)
  const color = input('Frame Color', 'color', '#bf97ff', '', '')
  const title = input('Title', 'text', current.name.replace(/\.[^.]+$/, ''), '', '', '')
  title.maxLength = 80
  const canvas = el('canvas')
  canvas.width = 720
  canvas.height = 1280
  canvas.setAttribute('aria-label', 'Reel Preview')
  const ctx = canvas.getContext('2d')
  const background = el('canvas')
  background.width = 720
  background.height = 1280
  const bg = background.getContext('2d')
  let art, frameId, chosen
  function draw() {
    speed.parentNode.querySelector('b').textContent = speed.value + ' RPM'
    width.parentNode.querySelector('b').textContent = width.value + ' px'
    if (!art || !canvas.isConnected) return
    ctx.drawImage(background, 0, 0)
    const side = Math.min(art.naturalWidth, art.naturalHeight)
    ctx.save()
    ctx.translate(360, 596)
    ctx.rotate(((audio.currentTime - (startTime() || 0)) * speed.valueAsNumber * Math.PI) / 30)
    ctx.beginPath()
    ctx.arc(0, 0, 275, 0, 2 * Math.PI)
    ctx.fillStyle = '#151318'
    ctx.fill()
    ctx.clip()
    ctx.drawImage(
      art,
      (art.naturalWidth - side) / 2,
      (art.naturalHeight - side) / 2,
      side,
      side,
      -275,
      -275,
      550,
      550,
    )
    if (width.valueAsNumber) {
      ctx.lineWidth = 2 * width.valueAsNumber
      ctx.strokeStyle = color.value
      ctx.stroke()
    }
    ctx.restore()
    ctx.fillStyle = 'white'
    ctx.font = 'bold 38px system-ui'
    ctx.textAlign = 'center'
    ctx.fillText(title.value, 360, 982, 624)
  }
  function animate() {
    draw()
    if (!audio.paused && audio.isConnected) frameId = requestAnimationFrame(animate)
  }
  audio.addEventListener('play', () => {
    cancelAnimationFrame(frameId)
    animate()
  })
  audio.addEventListener('seeked', draw)
  for (const control of [speed, width, color, title]) control.oninput = draw
  draw()
  const exportButton = action('Export Reel', () => record(canvas), true)
  exportButton.disabled = true
  function load(src, local) {
    const image = new Image()
    chosen = image
    image.crossOrigin = 'anonymous'
    image.src = src
    image
      .decode()
      .then(() => {
        if (chosen !== image || !audio.isConnected) return
        art = image
        const scale = Math.max(800 / art.naturalWidth, 1360 / art.naturalHeight)
        const w = art.naturalWidth * scale,
          h = art.naturalHeight * scale
        bg.fillStyle = '#141018'
        bg.fillRect(0, 0, 720, 1280)
        bg.filter = 'blur(24px) brightness(50%)'
        bg.drawImage(art, (720 - w) / 2, (1280 - h) / 2, w, h)
        bg.filter = 'none'
        $('stage').replaceChildren(canvas, audio)
        $('message').textContent = ''
        if ($('repeat').getAttribute('aria-pressed') !== 'true') $('repeat').click()
        exportButton.disabled = false
        draw()
        fitCanvas()
      })
      .catch(() => {
        if (audio.isConnected) $('message').textContent = 'Could not load this artwork.'
      })
      .finally(() => {
        if (local) URL.revokeObjectURL(src)
      })
  }
  picker.onchange = () => {
    if (!picker.files.length) return
    libraryArt.value = ''
    load(URL.createObjectURL(picker.files[0]), true)
  }
  libraryArt.onchange = () => {
    if (!libraryArt.value) return
    picker.value = ''
    load(libraryArt.value, false)
  }
  const link = el('a', 'Upload to Reels', 'secondary wide')
  link.href = 'upload.html?folder=uploads%2Fvideo%2Freels'
  editor.append(link)
}
