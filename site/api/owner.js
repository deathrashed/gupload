const { createHmac, timingSafeEqual } = require('node:crypto')
const { readFile } = require('node:fs/promises')
const path = require('node:path')
const assets = [
  'studio.html',
  'upload.html',
  'gallery.js',
  'canvas.js',
  'edit.js',
  'workspace.js',
  'reel.js',
]
const cookie = '__Host-gupload'
const ttl = 8 * 3600
function same(a, b) {
  const left = Buffer.from(a),
    right = Buffer.from(b)
  return left.length === right.length && timingSafeEqual(left, right)
}
module.exports = async function owner(req, res) {
  res.setHeader('Cache-Control', 'private, no-store')
  res.setHeader('X-Robots-Tag', 'noindex')
  const key = process.env.GUPLOAD_OWNER_KEY
  const enabled = key && key.trim().length >= 32
  const signature = (expiry) =>
    createHmac('sha256', key)
      .update('studio:' + expiry)
      .digest('base64url')
  const now = Math.floor(Date.now() / 1000)
  function redirect(location) {
    res.writeHead(303, { Location: location }).end()
  }
  if (req.method === 'POST') {
    const host = req.headers.host
    const protocol = /^127\.0\.0\.1:\d+$/.test(host) ? 'http' : 'https'
    if (req.headers.origin !== protocol + '://' + host) return res.writeHead(403).end()
    const logout = req.body?.action === 'logout'
    if (!logout) {
      if (!enabled)
        return res
          .writeHead(503)
          .end(
            'Studio is locked. Set GUPLOAD_OWNER_KEY to a random key of at least 32 characters in Vercel.',
          )
      if (typeof req.body?.key !== 'string' || !same(req.body.key, key))
        return res.writeHead(401).end('Invalid owner key. Go back to try again.')
    }
    const expires = now + ttl
    const token = logout ? '' : expires + '.' + signature(expires)
    res.setHeader(
      'Set-Cookie',
      cookie +
        '=' +
        token +
        '; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=' +
        (logout ? 0 : ttl),
    )
    return redirect(logout ? '/' : '/studio')
  }
  if (req.method !== 'GET') return res.writeHead(405).end()
  const asset = req.query.asset
  if (!assets.includes(asset)) return res.writeHead(404).end()
  const html = asset.endsWith('.html')
  const token = req.headers.cookie
    ?.split(/; */)
    .find((c) => c.startsWith(cookie + '='))
    ?.slice(cookie.length + 1)
  const match = /^(\d{10})\.([\w-]{43})$/.exec(token)
  if (!enabled || !match || Number(match[1]) <= now || !same(match[2], signature(match[1]))) {
    if (html) return redirect('/login.html')
    return res.writeHead(401).end()
  }
  const root = process.env.VERCEL ? process.cwd() : path.join(__dirname, '..')
  const content = await readFile(path.join(root, asset))
  res.setHeader('Content-Type', html ? 'text/html; charset=utf-8' : 'text/javascript; charset=utf-8')
  res.end(content)
}
