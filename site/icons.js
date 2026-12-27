'use strict'

const $ = (id) => document.getElementById(id)
const paths = {
  pointer: 'M5 3l15 10-7 1-4 7z',
  hand: 'M7 13V6a1.5 1.5 0 0 1 3 0v5-7a1.5 1.5 0 0 1 3 0v7-6a1.5 1.5 0 0 1 3 0v7-4a1.5 1.5 0 0 1 3 0v8a6 6 0 0 1-6 6h-1c-3 0-5-2-7-5l-2-4q0-3 4 0z',
  zoomIn: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6M7 10h6M10 7v6',
  zoomOut: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6M7 10h6',
  dots: 'M5 5h.4M12 5h.4M19 5h.4M5 12h.4M12 12h.4M19 12h.4M5 19h.4M12 19h.4M19 19h.4',
  start: 'M5 5v14M19 5l-10 7 10 7z',
  pause: 'M7 5h3v14H7zM14 5h3v14h-3z',
  loop: 'M4 11V9a3 3 0 0 1 3-3h13l-3-3m0 6 3-3M20 13v2a3 3 0 0 1-3 3H4l3 3m0-6-3 3',
  sound: 'M3 9h4l5-5v16l-5-5H3z M16 9q3 3 0 6m3-9q5 6 0 12',
  silent: 'M3 9h4l5-5v16l-5-5H3z M16 9l6 6m0-6-6 6',

  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  list: 'M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6',
  video: 'M3 5h18v14H3z M10 9l5 3-5 3z',
  play: 'M7 4l12 8-12 8z',
  audio: 'M9 17V5l11-2v12M9 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0M20 15a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  refresh: 'M20 11a8 8 0 1 0-2 7 M20 4v7h-7',
  left: 'M15 5l-7 7 7 7',
  right: 'M9 5l7 7-7 7',
  edit: 'M4 15 16 3l5 5-12 12-6 1z M13 6l5 5',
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

const bytes = (n) =>
  n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB'
const encode = (value) =>
  encodeURIComponent(value).replace(/[!'()*]/g, (c) => '%' + c.charCodeAt(0).toString(16).toUpperCase())
