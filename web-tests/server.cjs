require('../site/build.cjs')
const { createServer } = require('node:http')
const { readFile } = require('node:fs/promises')
const path = require('node:path')
const config = require('../site/vercel.json')
const types = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.webp': 'image/webp',
  '.css': 'text/css',
  '.webm': 'video/webm',
}
function preview() {
  return createServer(async (req, res) => {
    try {
      for (const { key, value } of config.headers[0].headers) res.setHeader(key, value)
      const url = new URL(req.url, 'http://localhost')
      const rule = config.rewrites?.find((r) => r.source === url.pathname)
      if (rule || url.pathname === '/api/owner') {
        req.query = Object.fromEntries((rule ? new URL(rule.destination, url) : url).searchParams)
        if (req.method === 'POST') {
          let body = ''
          for await (const chunk of req) {
            body += chunk
            if (body.length > 2048) return res.writeHead(413).end()
          }
          req.body = Object.fromEntries(new URLSearchParams(body))
        }
        return await require('../site/api/owner.js')(req, res)
      }
      const file = url.pathname === '/' ? 'index.html' : url.pathname.slice(1)
      const type = types[path.extname(file)]
      if (!type || file.includes('..')) return res.writeHead(404).end()
      const data = await readFile(path.join(__dirname, '../site', config.outputDirectory, file))
      res.writeHead(200, { 'Content-Type': type, 'Content-Length': data.length }).end(data)
    } catch {
      res.writeHead(404).end()
    }
  })
}
module.exports = { preview }
if (require.main === module) preview().listen(41330, '127.0.0.1')
