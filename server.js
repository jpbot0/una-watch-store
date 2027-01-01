import {createServer} from 'node:http'
import {readFile} from 'node:fs/promises'
import {extname} from 'node:path'

const mime = {'.js':'text/javascript', '.html':'text/html', '.css':'text/css', '.woff2':'font/woff2',
  '.json':'application/json', '.png':'image/png', '.jpg':'image/jpeg', '.webp':'image/webp', '.svg':'image/svg+xml'}
const port = Number(process.env.PORT || 4173)
const host = '127.0.0.1'

createServer(async (req, res) => {
  if (!['GET', 'HEAD'].includes(req.method)) {
    res.writeHead(405, {Allow:'GET, HEAD'}).end()
    return
  }
  try {
    const path = req.url.split('?')[0]
    const file = path === '/' ? '/index.html' : path
    if (!/^\/(?:index\.html|store\.css|(?:catalog|store|icons|freshness)\.js|data\/(?:apps|status)\.json|data\/icons\/[\w-]+\.png|data\/previews\/[a-f0-9]{64}\.(?:png|jpg|webp)|assets\/community\.svg|assets\/fonts\/[\w-]+\.woff2)$/.test(file)) throw Error()
    const bytes = await readFile(new URL('.'+file, import.meta.url))
    res.writeHead(200, {'Content-Type':mime[extname(file)], 'Cache-Control':'no-cache'})
    res.end(bytes)
  } catch {
    res.writeHead(404)
    res.end('Not found')
  }
}).listen(port, host, () => console.log('Preview at http://' + host + ':' + port))
