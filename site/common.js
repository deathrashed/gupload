'use strict'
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

$('copyCommands').onclick = () => copy($('commands').textContent)

function show(panel, title) {
  $('title').textContent = title
  for (const id of ['setup', 'help', 'confirm']) if ($(id)) $(id).hidden = id !== panel
  $('feedback').textContent = $('toast').textContent = ''
  $('modal').showModal()
}
$('close').onclick = () => $('modal').close()
$('guide').onclick = () => show('help', 'Workspace Guide')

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
function linkFormats(name, image, raw, cdn) {
  const label = name.replace(/[\\[\]`*_<>]/g, '\\$&')
  const html = name
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
  return {
    Raw: raw,
    CDN: cdn,
    Markdown: (image ? '!' : '') + '[' + label + '](' + raw + ')',
    HTML: image
      ? '<img src="' + raw + '" alt="' + html + '">'
      : '<a href="' + raw + '">' + html + '</a>',
  }
}
