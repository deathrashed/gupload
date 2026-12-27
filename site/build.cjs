const { cpSync } = require('node:fs')
const { join } = require('node:path')
for (const name of [
  'index.html',
  'login.html',
  'showcase.css',
  'showcase.js',
  'library.js',
  'icons.js',
  'catalog.json',
  'gupload.svg',
  'streams',
  'posters',
  'examples',
  'gallery.css',
  'style.css',
  'common.js',
]) {
  cpSync(join(__dirname, name), join(__dirname, 'dist', name), { recursive: true })
}
